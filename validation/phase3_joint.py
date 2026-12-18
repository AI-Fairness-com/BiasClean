#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BiasClean Phase 3 benchmark (behaviour specification, section "Phase 3
benchmark protocol", approved 14 Dec 2026, decisions 1-10).

BiasClean and AIF360 each deliver training weights; the R11 reference
classifier is trained with each tool's weights on R11's five stratified
folds; Aequitas judges the same unweighted held-out rows in every arm.
Three stages, each in the environment it needs:

  1. predict (pipeline venv, Python 3.9, aif360 0.6.1 from requirements-dev.txt):
       python3 validation/phase3_benchmark.py predict --label p3
     Runs the pipeline in Audit-First mode on every dataset of
     validation/datasets.json that has R11 predictors, each in its own
     process and folder, exactly as validation/run_batch.py does. The R11
     cross-validation the pipeline runs gives the baseline and BiasClean
     arms; the same function, on the same rows, predictors and folds, is
     then run once per protected feature with AIF360's weights. Writes
     predictions.csv (one held-out prediction per row and arm) and
     predict.json per dataset.

  2. judge (Aequitas venv, Python 3.10-3.13, aequitas==1.1.0 only):
       python3 validation/phase3_benchmark.py judge RUN_FOLDER
     Aequitas counts each arm's held-out predictions per group (Group.
     get_crosstabs) and gives each group's ratio to the largest group
     (Bias.get_disparity_major_group). Writes judge.csv per dataset.

  3. score (pipeline venv):
       python3 validation/phase3_benchmark.py score RUN_FOLDER
     From Aequitas's counts: R7's Lum-corrected disparity of each rate
     (pipeline function _disparity_terms) and each group's Wilson interval
     (_wilson_interval); the mean over features per dataset; the Wilcoxon
     signed-ranks test over the four test datasets. Writes results.json,
     results_by_dataset.csv and results_by_feature.csv.

The pipeline file is never edited; its functions are called, not copied.
Fixed by the protocol (nothing here is changed after results are seen):
  - arms: baseline (no weights); BiasClean (R4 joint weights solved on each
    training fold, as R11 does); AIF360 (aif360 0.6.1 sklearn Reweighing,
    fitted on each training fold for one feature, all its groups kept,
    a blank value counted as its own group so every row has a weight);
  - predictions: R11's classifier and threshold rule (A3, R15), five folds,
    seed 0, one held-out prediction per row;
  - primary measure: R7's disparity of the predicted positive rate (Aequitas
    pprev), groups of 10 rows or more measured, blank values not measured
    but counted in the overall rate, as R7 does; secondary: TPR and FPR;
  - ratio: Aequitas's ratio to its largest group (blank values left out of
    the ratio), fair band 0.8 to 1.25; a ratio whose reference rate is 0 is
    undefined, not Aequitas's 10 (decision 8);
  - per dataset: the mean over the features where every arm is measured
    (decision 5); test: Wilcoxon signed-ranks, exact, two-sided, on
    BiasClean minus AIF360 over TEST_DATASETS (decision 4); the eight
    datasets BiasClean leaves unchanged are reported outside the test
    (decision 9).

Python 3.9 compatible.
"""

import argparse
import csv
import json
import math
import os
import platform
import subprocess
import sys
import time
import traceback
from datetime import datetime

BENCHMARK_VERSION = "1.1.0-joint"  # test C: adds a joint Kamiran-Calders arm

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
DEFAULT_PIPELINE = os.path.join(REPO_ROOT, "biasclean_v3_5_1_terminal.py")
DEFAULT_DATA_ROOT = os.path.join(REPO_ROOT, "data", "real_datasets")
DEFAULT_SETTINGS = os.path.join(HERE, "datasets.json")
DEFAULT_OUT_ROOT = os.path.join(os.path.expanduser("~"), "BiasClean_runs")

MODE = "audit_first"                                         # the reference mode
TEST_DATASETS = ("compas", "nij", "studentinfo", "acs")       # decision 4
MISSING = "__missing__"                                      # a blank group value
FAIR_BAND = (0.8, 1.25)                                      # Aequitas tau 0.8
RATES = {  # rate: (count column, size columns), from Aequitas's crosstab
    "pprev": ("pp", ("group_size",)),
    "tpr": ("tp", ("tp", "fn")),
    "fpr": ("fp", ("fp", "tn")),
}
PRIMARY = "pprev"                                            # decision 7


def _load_run_batch():
    sys.path.insert(0, HERE)
    import run_batch  # standard library only at import
    return run_batch


def _load_pipeline(path):
    import importlib.util
    d = os.path.dirname(path)
    if d not in sys.path:
        sys.path.insert(0, d)
    spec = importlib.util.spec_from_file_location("biasclean_pipeline", path)
    bc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bc)
    return bc


def _json_dump(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))


# ---------------------------------------------------------------------------
# Stage 1: predict
# ---------------------------------------------------------------------------

def _auc_block(bc, y, fold_of, s0, s1, folds):
    """The pipeline's own AUC summary (_build_utility): mean of the fold
    AUCs, DeLong variance per fold, paired difference arm minus baseline."""
    import numpy as np
    Z = bc.Z_95

    def summarise(per_fold):
        values = np.array([a for a, _ in per_fold], dtype=float)
        mean = float(values.mean())
        se = float(np.sqrt(sum(v for _, v in per_fold)) / folds)
        return {"mean": mean, "se": se, "ci_low": mean - Z * se, "ci_high": mean + Z * se,
                "by_fold": [float(a) for a in values]}

    base, arm, diff = [], [], []
    for v in range(folds):
        idx = fold_of == v
        if s1 is None:
            aucs, cov = bc._delong_auc(y[idx], s0[idx])
            base.append((aucs[0], cov[0, 0]))
        else:
            aucs, cov = bc._delong_auc(y[idx], np.vstack([s0[idx], s1[idx]]))
            base.append((aucs[0], cov[0, 0]))
            arm.append((aucs[1], cov[1, 1]))
            diff.append((aucs[1] - aucs[0], cov[0, 0] + cov[1, 1] - 2.0 * cov[0, 1]))
    out = {"baseline": summarise(base)}
    if s1 is not None:
        out["arm"] = summarise(arm)
        out["difference"] = summarise(diff)
    return out


def worker_main(job_path):
    """One dataset: the pipeline run (baseline and BiasClean arms), then one
    AIF360 arm per protected feature on the same rows and folds."""
    with open(job_path, "r", encoding="utf-8") as f:
        job = json.load(f)
    status = {"status": "error", "error": None, "traceback": None, "seconds": None}
    t0 = time.time()
    try:
        import numpy as np
        import pandas as pd
        import aif360
        from aif360.sklearn.preprocessing import Reweighing

        bc = _load_pipeline(job["pipeline"])
        captured = {"cv_calls": 0, "utility_calls": 0}
        original_cv = bc._utility_cross_validate
        original_build = bc.UniversalBiasClean._build_utility

        def recording_cv(rows, target, predictors, weight_solver=None):
            cv = original_cv(rows, target, predictors, weight_solver)
            captured["cv_calls"] += 1
            captured.update(rows=rows, target=target, predictors=list(predictors), cv=cv)
            return cv

        def recording_build(self, feature_map, target_column, diagnostic_results):
            out = original_build(self, feature_map, target_column, diagnostic_results)
            captured["utility_calls"] += 1
            captured.update(feature_map=dict(feature_map), utility=out)
            return out

        bc._utility_cross_validate = recording_cv
        bc.UniversalBiasClean._build_utility = recording_build

        pipeline = bc.UniversalBiasClean(domain=job["domain"], mode=MODE, enable_svm=bool(job["svm"]))
        kwargs = {"utility_predictors": list(job["predictors"])}
        if job.get("confirm"):
            kwargs["confirmed_mappings"] = list(job["confirm"])
        pipeline.process_dataset(file_path=job["file"], target_column=job["target"],
                                 auto_approve_threshold=float(job["threshold"]), **kwargs)

        if captured["utility_calls"] != 1 or captured["cv_calls"] != 1:
            raise RuntimeError("expected one R11 cross-validation per run, got %d (utility calls %d)"
                               % (captured["cv_calls"], captured["utility_calls"]))
        utility, cv = captured["utility"], captured["cv"]
        if cv.get("original_failed") is not None:
            raise RuntimeError("the baseline did not converge (R19): %s" % (utility.get("reason"),))
        rows, target, predictors = captured["rows"], captured["target"], captured["predictors"]
        folds = int(bc.config.THRESHOLDS["utility_folds"])
        y, fold_of = cv["y"], cv["fold_of"]
        features = {f: c for f, c in captured["feature_map"].items() if c in rows.columns}

        meta = {
            "benchmark_version": BENCHMARK_VERSION,
            "dataset": job["id"], "mode": MODE,
            "pipeline_version": getattr(bc, "__version__", None),
            "aif360_version": aif360.__version__,
            "rows_used": int(len(rows)), "target": target, "predictors": predictors,
            "features": features,
            "corrected_features": list((getattr(pipeline, "weight_summary", None) or {})
                                       .get("corrected_features") or []),
            "biasclean_status": utility.get("corrected_status"),
            "checks": {}, "arms": {},
        }

        table = pd.DataFrame({"fold": fold_of + 1, "y": y})
        group_values = {}
        for feature, column in features.items():
            g = rows[column]
            group_values[feature] = g.astype(object).where(g.notna(), MISSING).astype(str).to_numpy()
            table["group__" + feature] = group_values[feature]

        base_scores, base_pos = cv["scores"]["original"], cv["positive"]["original"]
        table["pred__baseline"] = base_pos.astype(int)
        auc = _auc_block(bc, y, fold_of, base_scores, None, folds)
        meta["arms"]["baseline"] = {"status": "measured", "auc": auc["baseline"]}
        meta["checks"]["baseline_auc_equals_audit_trail"] = (
            auc["baseline"]["mean"] == (utility.get("auc_original") or {}).get("mean"))

        if utility.get("corrected_status") == "measured":
            auc = _auc_block(bc, y, fold_of, base_scores, cv["scores"]["corrected"], folds)
            table["pred__biasclean"] = cv["positive"]["corrected"].astype(int)
            meta["arms"]["biasclean"] = {"status": "measured", "auc": auc["arm"],
                                         "auc_difference": auc["difference"],
                                         "folds": cv["folds"]}
            meta["checks"]["biasclean_auc_equals_audit_trail"] = (
                auc["arm"]["mean"] == (utility.get("auc_corrected") or {}).get("mean"))
        else:  # decision 9: BiasClean delivers no weights, so its arm is the baseline
            table["pred__biasclean"] = base_pos.astype(int)
            meta["arms"]["biasclean"] = {"status": "no weights delivered: %s" % utility.get("corrected_status"),
                                         "auc": meta["arms"]["baseline"]["auc"]}

        meta["arms"]["aif360"] = {}
        same_baseline = []
        for feature in features:
            groups = group_values[feature]

            def solver(train_positions, groups=groups):
                _, w = Reweighing(prot_attr=groups[train_positions]).fit_transform(
                    np.zeros((len(train_positions), 1)), y[train_positions])
                return {"weights": w, "converged": True, "residual": 0.0}

            cv_a = original_cv(rows, target, predictors, solver)
            same_baseline.append(bool(np.array_equal(cv_a["positive"]["original"], base_pos)))
            entry = {"folds": cv_a["folds"]}
            if cv_a.get("corrected_failed") is None:
                auc = _auc_block(bc, y, fold_of, base_scores, cv_a["scores"]["corrected"], folds)
                table["pred__aif360__" + feature] = cv_a["positive"]["corrected"].astype(int)
                entry.update(status="measured", auc=auc["arm"], auc_difference=auc["difference"])
            else:
                entry["status"] = "not measured: fold %s: %s" % (cv_a["corrected_failed"],
                                                                 cv_a.get("corrected_message"))
            meta["arms"]["aif360"][feature] = entry
        meta["checks"]["baseline_identical_in_every_aif360_run"] = all(same_baseline)

        # Test C: one joint Kamiran-Calders arm. The protected attribute is the
        # combination of the features the implementation corrected (all mapped
        # features if it corrected none), fitted on each training fold with the
        # same aif360 Reweighing, the same rows, predictors and folds.
        jf = list(meta["corrected_features"]) or list(features)
        joint = np.array(["|".join(t) for t in zip(*[group_values[f] for f in jf])])

        def jsolver(train_positions, groups=joint):
            _, w = Reweighing(prot_attr=groups[train_positions]).fit_transform(
                np.zeros((len(train_positions), 1)), y[train_positions])
            return {"weights": w, "converged": True, "residual": 0.0}

        cv_j = original_cv(rows, target, predictors, jsolver)
        meta["checks"]["baseline_identical_in_joint_run"] = bool(
            np.array_equal(cv_j["positive"]["original"], base_pos))
        meta["arms"]["joint"] = {"features": jf, "cells": int(len(set(joint))), "folds": cv_j["folds"]}
        if cv_j.get("corrected_failed") is None:
            auc = _auc_block(bc, y, fold_of, base_scores, cv_j["scores"]["corrected"], folds)
            table["pred__joint"] = cv_j["positive"]["corrected"].astype(int)
            meta["arms"]["joint"].update(status="measured", auc=auc["arm"], auc_difference=auc["difference"])
        else:
            table["pred__joint"] = base_pos.astype(int)
            meta["arms"]["joint"]["status"] = "not measured: fold %s: %s" % (
                cv_j["corrected_failed"], cv_j.get("corrected_message"))

        table.to_csv("predictions.csv", index=False)
        _json_dump(meta, "predict.json")
        status["status"] = "ok"
    except BaseException as e:
        status["error"] = "%s: %s" % (type(e).__name__, e)
        status["traceback"] = traceback.format_exc()
    status["seconds"] = round(time.time() - t0, 2)
    with open("status.json", "w", encoding="utf-8") as f:
        json.dump(status, f, indent=2)
    return 0 if status["status"] == "ok" else 1


def predict(args):
    rb = _load_run_batch()
    settings = rb.load_settings(args.settings)
    datasets = settings["datasets"]
    if args.only:
        wanted = [s.strip() for s in args.only.split(",") if s.strip()]
        unknown = [w for w in wanted if w not in {d["id"] for d in datasets}]
        if unknown:
            raise SystemExit("--only: unknown dataset id(s): %s" % ", ".join(unknown))
        datasets = [d for d in datasets if d["id"] in wanted]
    pipeline = os.path.abspath(args.pipeline)
    data_root = os.path.abspath(args.data_root)
    predictors = settings.get("predictors") or {}
    missing = [d["file"] for d in datasets if not os.path.exists(os.path.join(data_root, d["file"]))]
    if missing:
        raise SystemExit("Dataset file(s) not found under %s:\n  %s" % (data_root, "\n  ".join(missing)))

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.abspath(os.path.join(args.out_root, "%s_%s" % (stamp, args.label)))
    os.makedirs(out_dir, exist_ok=False)
    print("BiasClean Phase 3 benchmark %s, stage predict" % BENCHMARK_VERSION)
    print("Output folder: %s" % out_dir)
    manifest = {
        "benchmark_version": BENCHMARK_VERSION, "stage": "predict", "label": args.label,
        "started": datetime.now().isoformat(timespec="seconds"),
        "python": sys.version.split()[0], "platform": platform.platform(), "machine": platform.machine(),
        "packages": rb.package_versions(sys.executable),
        "pipeline": {"path": pipeline, "sha256": rb.sha256_file(pipeline), "git_commit": rb.git_commit(pipeline)},
        "benchmark_sha256": rb.sha256_file(os.path.abspath(__file__)),
        "settings_file": os.path.abspath(args.settings), "settings_sha256": rb.sha256_file(args.settings),
        "data_root": data_root, "mode": MODE, "test_datasets": list(TEST_DATASETS), "datasets": [],
    }
    try:
        import aif360
        manifest["packages"]["aif360"] = aif360.__version__
    except Exception:
        raise SystemExit("aif360 is not installed in this venv (pip install -r requirements-dev.txt)")
    env = dict(os.environ)
    env.update(rb.WORKER_ENV)
    for i, d in enumerate(datasets, 1):
        sys.stdout.write("[%d/%d] %-12s ... " % (i, len(datasets), d["id"]))
        sys.stdout.flush()
        entry = {"id": d["id"], "file": d["file"],
                 "sha256": rb.sha256_file(os.path.join(data_root, d["file"]))}
        if not predictors.get(d["id"]):
            entry["status"] = "not measured: no R11 predictors (decision F)"
            manifest["datasets"].append(entry)
            print("skipped (no predictors)")
            continue
        run_dir = os.path.join(out_dir, d["id"])
        os.makedirs(run_dir)
        job = {"id": d["id"], "pipeline": pipeline, "file": os.path.join(data_root, d["file"]),
               "domain": d["domain"], "target": d["target"], "threshold": d["threshold"],
               "svm": d["svm"], "confirm": d.get("confirm", []), "predictors": predictors[d["id"]]}
        job_path = os.path.join(run_dir, "job.json")
        _json_dump(job, job_path)
        t0 = time.time()
        with open(os.path.join(run_dir, "console.txt"), "w", encoding="utf-8") as con:
            subprocess.run([sys.executable, os.path.abspath(__file__), "--_worker", job_path],
                           cwd=run_dir, env=env, stdout=con, stderr=subprocess.STDOUT)
        with open(os.path.join(run_dir, "status.json"), "r", encoding="utf-8") as f:
            st = json.load(f)
        entry["status"] = st["status"] if st["status"] == "ok" else "error: %s" % st["error"]
        manifest["datasets"].append(entry)
        print("%s  %.1fs" % (entry["status"], time.time() - t0))
    manifest["finished"] = datetime.now().isoformat(timespec="seconds")
    _json_dump(manifest, os.path.join(out_dir, "manifest.json"))
    print("Next: the judge stage in the Aequitas venv, on %s" % out_dir)


# ---------------------------------------------------------------------------
# Stage 2: judge (Aequitas venv: this stage imports only pandas and aequitas)
# ---------------------------------------------------------------------------

def _arms_for(meta, feature, columns):
    arms = [("baseline", "pred__baseline"), ("biasclean", "pred__biasclean")]
    if "pred__aif360__" + feature in columns:
        arms.append(("aif360", "pred__aif360__" + feature))
    if "pred__joint" in columns:
        arms.append(("joint", "pred__joint"))
    return arms


def judge(args):
    import pandas as pd
    from aequitas.group import Group
    from aequitas.bias import Bias
    try:
        from importlib.metadata import version
        aequitas_version = version("aequitas")
    except Exception:
        aequitas_version = None
    if aequitas_version != "1.1.0":
        raise SystemExit("the protocol's judge is aequitas 1.1.0; this venv has %s" % aequitas_version)
    out_dir = os.path.abspath(args.run_folder)
    print("BiasClean Phase 3 benchmark %s, stage judge (aequitas %s, Python %s)"
          % (BENCHMARK_VERSION, aequitas_version, sys.version.split()[0]))
    fields = ["dataset", "feature", "arm", "group", "group_size", "pp", "pn", "tp", "fp", "tn", "fn",
              "pprev", "tpr", "fpr", "reference_group", "pprev_ratio", "tpr_ratio", "fpr_ratio"]
    for name in sorted(os.listdir(out_dir)):
        path = os.path.join(out_dir, name, "predictions.csv")
        if not os.path.exists(path):
            continue
        with open(os.path.join(out_dir, name, "predict.json"), "r", encoding="utf-8") as f:
            meta = json.load(f)
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        out_rows = []
        for feature in meta["features"]:
            gcol = "group__" + feature
            for arm, pcol in _arms_for(meta, feature, df.columns):
                d = pd.DataFrame({"score": df[pcol].astype(int), "label_value": df["y"].astype(int),
                                  feature: df[gcol].astype(object)})
                xtab, _ = Group().get_crosstabs(d, attr_cols=[feature])
                known = xtab[xtab["attribute_value"] != MISSING]
                ratios = Bias().get_disparity_major_group(known.copy(), original_df=d[d[feature] != MISSING])
                for _, r in xtab.iterrows():
                    row = {"dataset": meta["dataset"], "feature": feature, "arm": arm,
                           "group": r["attribute_value"]}
                    for c in ("group_size", "pp", "pn", "tp", "fp", "tn", "fn"):
                        row[c] = int(r[c])
                    for c in ("pprev", "tpr", "fpr"):
                        row[c] = None if pd.isna(r[c]) else float(r[c])
                    match = ratios[ratios["attribute_value"] == r["attribute_value"]]
                    if len(match):
                        m = match.iloc[0]
                        row["reference_group"] = m["pprev_ref_group_value"]
                        ref = ratios[ratios["attribute_value"] == m["pprev_ref_group_value"]].iloc[0]
                        for c in ("pprev", "tpr", "fpr"):
                            undefined = pd.isna(ref[c]) or float(ref[c]) == 0.0 or pd.isna(m[c + "_disparity"])
                            row[c + "_ratio"] = None if undefined else float(m[c + "_disparity"])  # decision 8
                    out_rows.append(row)
        with open(os.path.join(out_dir, name, "judge.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            for row in out_rows:
                w.writerow({k: ("" if row.get(k) is None else repr(row[k]) if isinstance(row.get(k), float)
                                else row.get(k)) for k in fields})
        print("  %-12s %d group rows" % (meta["dataset"], len(out_rows)))
    _json_dump({"benchmark_version": BENCHMARK_VERSION, "stage": "judge", "aequitas": aequitas_version,
                "python": sys.version.split()[0], "platform": platform.platform(),
                "finished": datetime.now().isoformat(timespec="seconds")},
               os.path.join(out_dir, "judge_manifest.json"))
    print("Next: the score stage in the pipeline venv, on %s" % out_dir)


# ---------------------------------------------------------------------------
# Stage 3: score
# ---------------------------------------------------------------------------

def _measure(bc, groups, rate):
    """R7's Lum-corrected disparity of one rate from Aequitas's counts:
    unweighted rows (every weight 1), groups of 10 rows or more measured,
    a blank value not measured but counted in the overall rate."""
    import numpy as np
    count_col, size_cols = RATES[rate]
    k = np.array([g[count_col] for g in groups], dtype=float)
    n = np.array([sum(g[c] for c in size_cols) for g in groups], dtype=float)
    floor = bc.config.THRESHOLDS["min_group_calc"]
    measured = np.array([g["group"] != MISSING for g in groups]) & (n >= floor)
    out = {"disparity": 0.0, "corrected_variance": None, "overall_rate": None,
           "n_groups_measured": int(measured.sum())}
    if n.sum() == 0:
        return out
    p = float(k.sum() / n.sum())
    out["overall_rate"] = p
    if measured.sum() < 2 or not p > 0:
        return out
    Q, _, _ = bc._disparity_terms(n, k, k, n, k, n, measured, p)
    out["corrected_variance"] = float(Q)
    out["disparity"] = float(min(math.sqrt(float(Q)) / p, 1.0))
    return out


def score(args):
    import numpy as np
    from scipy.stats import wilcoxon
    rb = _load_run_batch()
    out_dir = os.path.abspath(args.run_folder)
    with open(os.path.join(out_dir, "manifest.json"), "r", encoding="utf-8") as f:
        manifest = json.load(f)
    pipeline = os.path.abspath(args.pipeline)
    if rb.sha256_file(pipeline) != manifest["pipeline"]["sha256"]:
        raise SystemExit("the pipeline file differs from the one the predict stage used")
    bc = _load_pipeline(pipeline)
    floor = bc.config.THRESHOLDS["min_group_calc"]
    results = {"benchmark_version": BENCHMARK_VERSION, "stage": "score", "run_folder": out_dir,
               "pipeline_version": getattr(bc, "__version__", None), "primary_rate": PRIMARY,
               "test_datasets": list(TEST_DATASETS), "datasets": {}, "test": None}
    by_feature, by_dataset = [], []
    for entry in manifest["datasets"]:
        name = entry["id"]
        jpath = os.path.join(out_dir, name, "judge.csv")
        if not os.path.exists(jpath):
            results["datasets"][name] = {"status": entry.get("status") if entry.get("status") != "ok"
                                         else "not judged"}
            continue
        with open(os.path.join(out_dir, name, "predict.json"), "r", encoding="utf-8") as f:
            meta = json.load(f)
        with open(jpath, "r", encoding="utf-8") as f:
            judged = list(csv.DictReader(f))
        for r in judged:
            for c in ("group_size", "pp", "pn", "tp", "fp", "tn", "fn"):
                r[c] = int(r[c])
        ds = {"status": "measured", "biasclean_status": meta["biasclean_status"],
              "in_test": name in TEST_DATASETS, "checks": meta["checks"], "features": {},
              "auc": {"baseline": meta["arms"]["baseline"]["auc"],
                      "biasclean": meta["arms"]["biasclean"].get("auc"),
                      "biasclean_difference": meta["arms"]["biasclean"].get("auc_difference"),
                      "aif360": {f: {"status": a["status"], "auc": a.get("auc"),
                                     "difference": a.get("auc_difference")}
                                 for f, a in meta["arms"]["aif360"].items()},
                      "joint": (meta["arms"].get("joint") or {}).get("auc"),
                      "joint_difference": (meta["arms"].get("joint") or {}).get("auc_difference")}}
        paired = []
        for feature in meta["features"]:
            fe = {}
            for arm in ("baseline", "biasclean", "aif360", "joint"):
                groups = [r for r in judged if r["feature"] == feature and r["arm"] == arm]
                if not groups:
                    continue
                a = {"rates": {}, "groups": {}}
                for rate in RATES:
                    a["rates"][rate] = _measure(bc, groups, rate)
                    ratios = [float(g[rate + "_ratio"]) for g in groups
                              if g["group"] != MISSING and g["group_size"] >= floor and g[rate + "_ratio"] != ""]
                    a["rates"][rate]["ratio_reference_group"] = next(
                        (g["reference_group"] for g in groups if g["reference_group"]), None)
                    a["rates"][rate]["ratio_min"] = min(ratios) if ratios else None
                    a["rates"][rate]["ratio_max"] = max(ratios) if ratios else None
                    a["rates"][rate]["groups_outside_band"] = sum(
                        1 for x in ratios if x < FAIR_BAND[0] or x > FAIR_BAND[1])
                    a["rates"][rate]["groups_ratio_undefined"] = sum(
                        1 for g in groups if g["group"] != MISSING and g["group_size"] >= floor
                        and g[rate + "_ratio"] == "")
                for g in groups:
                    a["groups"][g["group"]] = {
                        "n": g["group_size"],
                        "pprev": bc._wilson_interval(g["pp"], g["group_size"]),
                        "tpr": bc._wilson_interval(g["tp"], g["tp"] + g["fn"]),
                        "fpr": bc._wilson_interval(g["fp"], g["fp"] + g["tn"])}
                fe[arm] = a
                by_feature.append({"dataset": name, "feature": feature, "arm": arm,
                                   **{rate + "_disparity": a["rates"][rate]["disparity"] for rate in RATES},
                                   **{rate + "_groups_outside_band": a["rates"][rate]["groups_outside_band"]
                                      for rate in RATES}})
            ds["features"][feature] = fe
            if all(arm in fe for arm in ("baseline", "biasclean", "aif360", "joint")):
                paired.append(feature)
        ds["features_paired"] = paired
        ds["features_not_paired"] = [f for f in meta["features"] if f not in paired]
        means = {}
        for arm in ("baseline", "biasclean", "aif360", "joint"):
            means[arm] = {rate: (float(np.mean([ds["features"][f][arm]["rates"][rate]["disparity"]
                                                for f in paired])) if paired else None)
                          for rate in RATES}
        ds["mean_over_features"] = means
        results["datasets"][name] = ds
        for arm in ("baseline", "biasclean", "aif360", "joint"):
            auc = (ds["auc"]["baseline"] if arm == "baseline" else ds["auc"]["biasclean"] if arm == "biasclean"
                   else ds["auc"].get("joint") if arm == "joint" else None)
            by_dataset.append({"dataset": name, "in_test": ds["in_test"], "arm": arm,
                               "biasclean_status": meta["biasclean_status"], "features_paired": len(paired),
                               **{"mean_" + rate + "_disparity": means[arm][rate] for rate in RATES},
                               "auc_mean": auc["mean"] if auc else None,
                               "auc_ci_low": auc["ci_low"] if auc else None,
                               "auc_ci_high": auc["ci_high"] if auc else None})

    missing = [d for d in TEST_DATASETS if d not in results["datasets"]
               or results["datasets"][d].get("status") != "measured"
               or results["datasets"][d].get("biasclean_status") != "measured"]
    if missing:
        results["test"] = {"status": "not run: BiasClean's correction is not measured on %s; the protocol "
                                     "fixes the test datasets, so Hamid decides" % ", ".join(missing)}
    else:
        diffs = [results["datasets"][d]["mean_over_features"]["biasclean"][PRIMARY]
                 - results["datasets"][d]["mean_over_features"]["aif360"][PRIMARY] for d in TEST_DATASETS]
        N = len(diffs)
        test = {"rate": PRIMARY, "differences_biasclean_minus_aif360": dict(zip(TEST_DATASETS, diffs)),
                "n": N, "smallest_attainable_p": 2.0 / 2 ** N}
        if any(d == 0.0 for d in diffs):
            test["status"] = "not run: a zero difference; the protocol does not fix its treatment, so Hamid decides"
        else:
            res = wilcoxon(diffs, alternative="two-sided", method="exact")
            test.update(status="run", statistic=float(res.statistic), p_value=float(res.pvalue),
                        note="With N = %d the smallest attainable two-sided p is %.4f (Wilcoxon 1945, p. 82), "
                             "so the test cannot reach 0.05; the per-dataset results are the main evidence."
                             % (N, 2.0 / 2 ** N))
        results["test"] = test
        jd = [results["datasets"][d]["mean_over_features"]["biasclean"][PRIMARY]
              - results["datasets"][d]["mean_over_features"]["joint"][PRIMARY] for d in TEST_DATASETS]
        tj = {"rate": PRIMARY, "differences_biasclean_minus_joint": dict(zip(TEST_DATASETS, jd)),
              "n": len(jd), "smallest_attainable_p": 2.0 / 2 ** len(jd)}
        if any(d == 0.0 for d in jd):
            tj["status"] = "not run: a zero difference"
        else:
            rj = wilcoxon(jd, alternative="two-sided", method="exact")
            tj.update(status="run", statistic=float(rj.statistic), p_value=float(rj.pvalue))
        results["test_joint"] = tj

    _json_dump(results, os.path.join(out_dir, "results.json"))
    for fname, rows in (("results_by_dataset.csv", by_dataset), ("results_by_feature.csv", by_feature)):
        if rows:
            with open(os.path.join(out_dir, fname), "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                for r in rows:
                    w.writerow({k: (repr(v) if isinstance(v, float) else "" if v is None else v)
                                for k, v in r.items()})
    print("BiasClean Phase 3 benchmark %s, stage score" % BENCHMARK_VERSION)
    print("%-12s %-5s %-9s %10s %10s %10s %8s" % ("dataset", "test", "arm", "pprev", "tpr", "fpr", "AUC"))
    for r in by_dataset:
        print("%-12s %-5s %-9s %10s %10s %10s %8s" % (
            r["dataset"], "yes" if r["in_test"] else "no", r["arm"],
            *("%.4f" % r["mean_%s_disparity" % k] if r["mean_%s_disparity" % k] is not None else "-"
              for k in RATES),
            "%.4f" % r["auc_mean"] if r["auc_mean"] is not None else "-"))
    t = results["test"]
    print("Wilcoxon (%s): %s" % (PRIMARY, t["status"] if t.get("status") != "run"
                                 else "W = %.1f, exact two-sided p = %.4f (smallest attainable %.4f, N = %d)"
                                 % (t["statistic"], t["p_value"], t["smallest_attainable_p"], t["n"])))
    print("Results: %s" % os.path.join(out_dir, "results.json"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 2 and argv[0] == "--_worker":
        return worker_main(argv[1])
    ap = argparse.ArgumentParser(description="BiasClean Phase 3 benchmark (protocol of 14 Dec 2026)")
    sub = ap.add_subparsers(dest="stage", required=True)
    p = sub.add_parser("predict", help="stage 1, pipeline venv")
    p.add_argument("--label", required=True)
    p.add_argument("--only", default=None, help="comma-separated dataset ids")
    p.add_argument("--pipeline", default=DEFAULT_PIPELINE)
    p.add_argument("--data-root", default=DEFAULT_DATA_ROOT)
    p.add_argument("--settings", default=DEFAULT_SETTINGS)
    p.add_argument("--out-root", default=DEFAULT_OUT_ROOT)
    j = sub.add_parser("judge", help="stage 2, Aequitas venv")
    j.add_argument("run_folder")
    s = sub.add_parser("score", help="stage 3, pipeline venv")
    s.add_argument("run_folder")
    s.add_argument("--pipeline", default=DEFAULT_PIPELINE)
    args = ap.parse_args(argv)
    {"predict": predict, "judge": judge, "score": score}[args.stage](args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
