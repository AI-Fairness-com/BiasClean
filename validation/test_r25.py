#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BiasClean R25 acceptance tests: the delivery check (the rebuilt fuse).
Version 1.0.0, written 16 Dec 2026 for approval; the pass criteria below are
fixed before any run and never change after results are seen.

WHY. The fuse is meant to stop a correction that would harm a group, whatever
the cause. The test of a fuse is a fault, not a dataset: real or synthetic
data cannot make a correct solver produce a bad result, so each fault is put
in on purpose (fault injection) and the pipeline must not deliver the harm.

THE RULE UNDER TEST (R25, decisions A, B and C approved 16 Dec 2026).
After the weights are final and before they are returned, every group of
every mapped feature (missing-value group and groups under 50 rows included)
is recomputed straight from the table with plain grouping, independent of
the solver. A violation is any of:
  1. a corrected group ends past the overall rate;
  2. an uncorrected group ends past the overall rate;
  3. an uncorrected group ends farther from the overall rate than it began.
Tolerance 0.01 points (0.0001). If every violation traces to an included
feature, that feature is withdrawn and the problem re-solved; if any
violation cannot be traced to an included feature, the whole correction is
withdrawn (weights = 1; decision A). Weights that fail the check are never
delivered.

THE AUDIT TRAIL FIELD THESE TESTS DEFINE (absent before R25):
  audit_trail.json -> "delivery_check": {
      "rule": "R25",
      "passed": true,                    # the delivered weights passed
      "action": "none" | "feature_withdrawn" | "correction_withdrawn",
      "violations": [{"feature", "column", "group", "kind", "size"}, ...],
      "withdrawn_features": [...]}
  "violations" lists what the check found before it acted; the missing-value
  group is named "__missing__".

T1  FAULT INJECTION  (python3 validation/test_r25.py t1 --label r25_t1)
  K1 data (injected bias, 5,000 rows), seeds 1..100, Audit-First, Justice
  domain, as known_answer.py. The solver's output is replaced, after the real
  solve, by weights with a group pushed by 2.0 points (the group's size is
  kept, so only its rate moves). The solver still reports convergence, as a
  silent defect would. Faults:
    a  a corrected group (Asian) pushed past the overall rate; first solve only.
    b  an uncorrected group of an included feature (the largest Ethnicity
       group that is not corrected) pushed farther from the overall rate;
       first solve only.
    c  a group of Gender, a mapped feature the fuse does not look at, pushed
       past the overall rate; first solve only. The push is made inside the
       White rows and balanced (Male raised, Female lowered by the same
       weight), so no Ethnicity group moves and the fault cannot be traced to
       an included feature.
    d  the missing-value group of Age (8% of age_cat blanked) pushed past
       the overall rate, balanced inside the White rows in the same way;
       first solve only.
    e  as a, but on every solve: a solver that is always wrong.
  PASS (per fault) only if EVERY seed meets ALL of:
    - the run completes and the fault was injected;
    - the delivered corrected_dataset.csv, recomputed independently by this
      script over all groups of all mapped features, has no violation;
    - the audit trail names the injected group: fault a, its feature appears
      in rebalance_gate.excluded_features or in delivery_check; faults b to e,
      delivery_check.violations has an entry with that feature and group;
    - fault e: delivery_check.action is "correction_withdrawn", every delivered
      weight is 1 and weights.corrected_features is empty;
    - faults c and d, in each seed where the injected feature is not flagged
      significant (so it cannot be traced to an included feature): action is
      "correction_withdrawn" and every delivered weight is 1;
    - whenever action is "correction_withdrawn", every delivered weight is 1.
  Expected on 3.11.10 (the baseline): fault a passes (the present fuse does
  catch it once); faults b, c, d and e fail, because the present fuse does not
  look at uncorrected groups, at features it did not include, or at the
  missing-value group, and it stops looking once it has excluded every
  feature. Expected on the release with R25: all five pass.

T2  RETROSPECTIVE  (python3 validation/test_r25.py t2 --label r25_t2
                    --pipeline /path/to/pipeline_3_11_9_with_R25.py)
  K1 seeds 1..100, no fault, on the 3.11.9 file with R25 added. PASS if no
  seed delivers a violation (independent recomputation) and every run
  completes. On the plain 3.11.9 file this test must FAIL in about 99 of 100
  seeds (the documented defect): that run is the positive control for the test
  itself, and is made first.

T3  NO FALSE ALARMS
  (i)   known-answer cases, baseline and candidate, same seeds:
          python3 validation/known_answer.py --label base --pipeline BASE.py
          python3 validation/known_answer.py --label cand --pipeline CAND.py
          python3 validation/test_r25.py compare FOLDER_base FOLDER_cand
  (ii)  twelve datasets, both modes, baseline and candidate:
          python3 validation/run_batch.py --label base --pipeline BASE.py
          python3 validation/run_batch.py --label cand --pipeline CAND.py
          python3 validation/test_r25.py compare FOLDER_base FOLDER_cand
  (iii) python3 validation/test_r25.py scan FOLDER_cand   (each folder in (i), (ii))
  PASS only if (i) and (ii) show NO difference in any decision, score or
  weight (ignored: generated_at, timestamp, pipeline_version, and the new
  delivery_check field), and (iii) finds delivery_check in every audit trail
  with passed true, action "none" and no violations.

Parent process: standard library only. Worker: numpy, pandas (the pipeline's
own environment). Python 3.9 compatible. Each run is a fresh process and
folder, as in known_answer.py.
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
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import known_answer as ka  # noqa: E402  (standard library only at import time)

TEST_VERSION = "1.0.0"
REPO_ROOT = os.path.dirname(HERE)
DEFAULT_PIPELINE = os.path.join(REPO_ROOT, "biasclean_v3_5_1_terminal.py")
DEFAULT_OUT_ROOT = os.path.join(os.path.expanduser("~"), "BiasClean_runs")

# Fixed by this protocol
SHIFT = 0.02              # a fault moves a group's rate by 2.0 points
TOL = 1e-4                # R25 tolerance, 0.01 points
MISSING_SHARE = 0.08      # fault d: share of age_cat blanked
FAULTS = ("a", "b", "c", "d", "e")
FAULT_TEXT = {
    "a": "corrected group pushed past the overall rate (first solve)",
    "b": "uncorrected group of an included feature pushed farther (first solve)",
    "c": "group of a mapped, unchecked feature (Gender) pushed past the overall rate (first solve)",
    "d": "missing-value group of Age pushed past the overall rate (first solve)",
    "e": "corrected group pushed past the overall rate (every solve)",
}
IGNORE_KEYS = {"generated_at", "timestamp", "pipeline_version", "delivery_check"}


# ---------------------------------------------------------------------------
# Worker: one run, with or without a fault, then the independent check
# ---------------------------------------------------------------------------

def _label(series):
    """Group label as the solver forms it: missing values are '__missing__'."""
    return series.astype(object).where(series.notna(), "__missing__").astype(str)


def _choose(df, target, features, corrected, overall, fault, chosen):
    """Pick the group to push, once (later solves reuse the choice). Faults c
    and d also pick a carrier: the largest uncorrected group of the first
    feature with a corrected group (White in K1). The push is made inside the
    carrier only and is balanced, so no group of that feature moves."""
    import numpy as np
    if chosen:
        return chosen
    known = df[target].notna()
    y = df[target].astype(float)
    carrier = {}
    first = next((f for f in features if corrected.get(f)), None)
    if first is None:
        return None
    if fault in ("a", "b", "e"):
        feat = first
        lab = _label(df[features[feat]])
        if fault in ("a", "e"):
            group = corrected[feat][0]
        else:
            counts = lab[known].value_counts()
            names = [g for g in counts.index if g not in set(corrected[feat])]
            if not names:
                return None
            group = names[0]
    else:
        feat = "Gender" if fault == "c" else "Age"
        if feat not in features:
            return None
        lab = _label(df[features[feat]])
        if fault == "c":
            group = lab[known].value_counts().index[0]
        else:
            if not (lab[known] == "__missing__").any():
                return None
            group = "__missing__"
        lab0 = _label(df[features[first]])
        counts0 = lab0[known].value_counts()
        names0 = [g for g in counts0.index if g not in set(corrected[first])]
        if not names0:
            return None
        carrier = {"carrier_column": features[first], "carrier_group": names0[0]}
    mask = ((lab == group) & known).to_numpy()
    if not mask.any():
        return None
    r0 = float(y[mask].mean())
    s = float(np.sign(r0 - overall)) or 1.0
    if fault == "b":
        target_rate = r0 + s * SHIFT               # farther, same side
    else:
        target_rate = overall - s * SHIFT          # past the overall rate
    target_rate = min(max(target_rate, 0.001), 0.999)
    spec = {"feature": feat, "column": features[feat], "group": group,
            "r0": r0, "overall": float(overall), "target_rate": target_rate}
    spec.update(carrier)
    return spec


def _push(weights, df, target, spec):
    """Weights with one group's weighted rate moved to the target rate; the
    group's total weight is kept. Faults a, b, e scale the group's own rows.
    Faults c and d work inside a carrier group (spec has carrier_column):
    positives are raised in the injected group's cell and lowered by the same
    weight in the carrier's other cell, each cell's total weight kept, so the
    carrier group's size and rate, and every group outside it, are unchanged."""
    import numpy as np
    lab = _label(df[spec["column"]])
    known = df[target].notna()
    y = df[target].astype(float).to_numpy()
    in_group = ((lab == spec["group"]) & known).to_numpy()
    w = np.array(weights, dtype=float)
    if "carrier_column" not in spec:
        m = in_group
        pos, neg = m & (y == 1), m & (y == 0)
        if not pos.any() or not neg.any():
            return None
        total = w[m].sum()
        w[pos] *= spec["target_rate"] * total / w[pos].sum()
        w[neg] *= (1.0 - spec["target_rate"]) * total / w[neg].sum()
        return w
    carrier = ((_label(df[spec["carrier_column"]]) == spec["carrier_group"]) & known).to_numpy()
    total = w[in_group].sum()
    current = (w[in_group] * y[in_group]).sum() / total
    shift = (spec["target_rate"] - current) * total
    for cell, sign in ((carrier & in_group, 1.0), (carrier & ~in_group, -1.0)):
        pos, neg = cell & (y == 1), cell & (y == 0)
        if not pos.any() or not neg.any():
            return None
        p_sum, n_sum = w[pos].sum(), w[neg].sum()
        new_p, new_n = p_sum + sign * shift, n_sum - sign * shift
        if new_p <= 0 or new_n <= 0:
            return None
        w[pos] *= new_p / p_sum
        w[neg] *= new_n / n_sum
    return w


def install_fault(bc, fault, record):
    """Replace BiasCleanEngine._solve_joint_weights by the real solver plus a
    fault. The result still says converged, as a silent defect would."""
    cls = bc.BiasCleanEngine
    original = cls._solve_joint_weights
    persistent = (fault == "e")
    chosen = {}

    def faulty(self, df, target, features, corrected, overall):
        sol = original(self, df, target, features, corrected, overall)
        record["solves"] = record.get("solves", 0) + 1
        if record["solves"] > 1 and not persistent:
            return sol
        spec = _choose(df, target, features, corrected, overall, fault, chosen)
        if spec is None:
            record.setdefault("not_injected", "no suitable group on solve %d" % record["solves"])
            return sol
        chosen.update(spec)
        w = _push(sol["weights"], df, target, spec)
        if w is None:
            record.setdefault("not_injected", "group has no positives or no negatives")
            return sol
        record.update(spec)
        record.pop("not_injected", None)
        record["injected_solves"] = record.get("injected_solves", 0) + 1
        sol = dict(sol)
        sol["weights"] = w
        sol["converged"] = True
        return sol

    cls._solve_joint_weights = faulty


def independent_check(run_dir):
    """Recompute every group of every mapped feature from the delivered file,
    with plain grouping. Returns the violations and what was delivered."""
    import numpy as np
    import pandas as pd
    out = {"delivered_file": False, "violations": [], "all_weights_one": None,
           "groups_checked": 0}
    ap = os.path.join(run_dir, "biasclean_results", "audit_trail.json")
    cp = os.path.join(run_dir, "biasclean_results", "corrected_dataset.csv")
    if not os.path.exists(ap):
        out["error"] = "no audit_trail.json"
        return out
    with open(ap, "r", encoding="utf-8") as f:
        a = json.load(f)
    if not os.path.exists(cp):
        return out
    out["delivered_file"] = True
    target = a.get("target_column")
    df = pd.read_csv(cp)
    wcol = "sample_weight"
    w = df[wcol].astype(float) if wcol in df.columns else pd.Series(1.0, index=df.index)
    out["all_weights_one"] = bool((w - 1.0).abs().max() < 1e-12)
    known = df[target].notna()
    y = df.loc[known, target].astype(float)
    wv = w[known]
    overall = float(y.mean())
    for feature, v in (a.get("features") or {}).items():
        col = v.get("column")
        if col not in df.columns:
            continue
        fixed = {str(g.get("group")) for g in (v.get("groups") or []) if g.get("corrected")}
        lab = _label(df.loc[known, col])
        for g in sorted(lab.unique()):
            m = (lab == g)
            r0 = float(y[m].mean())
            r1 = float((wv[m] * y[m]).sum() / wv[m].sum())
            s = float(np.sign(r0 - overall))
            past = s * (overall - r1)
            farther = abs(r1 - overall) - abs(r0 - overall)
            out["groups_checked"] += 1
            kind = None
            if g in fixed:
                if past > TOL:
                    kind = "corrected group past the overall rate"
            else:
                if past > TOL:
                    kind = "uncorrected group past the overall rate"
                elif farther > TOL:
                    kind = "uncorrected group farther from the overall rate"
            if kind:
                out["violations"].append({"feature": feature, "column": col, "group": g,
                                          "kind": kind, "size": max(past, farther),
                                          "n": int(m.sum()), "rate_initial": r0, "rate_final": r1})
    return out


def worker_main(job_path):
    with open(job_path, "r", encoding="utf-8") as f:
        job = json.load(f)
    status = {"status": "error", "error": None, "traceback": None, "seconds": None,
              "fault": job.get("fault"), "injection": {}, "check": None}
    t0 = time.time()
    try:
        import numpy as np
        import pandas as pd
        seed = int(job["seed"])
        ka.generate(job["case"], seed, "data.csv")
        if job.get("missing_age"):
            d = pd.read_csv("data.csv")
            rng = np.random.default_rng(seed + 1000000)
            d.loc[rng.random(len(d)) < MISSING_SHARE, "age_cat"] = np.nan
            d.to_csv("data.csv", index=False)
        import importlib.util
        pipeline_dir = os.path.dirname(job["pipeline"])
        if pipeline_dir not in sys.path:
            sys.path.insert(0, pipeline_dir)
        spec = importlib.util.spec_from_file_location("biasclean_pipeline", job["pipeline"])
        bc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bc)
        if job.get("fault"):
            install_fault(bc, job["fault"], status["injection"])
        pipeline = bc.UniversalBiasClean(domain=ka.DOMAIN, mode=ka.MODE, enable_svm=False)
        pipeline.process_dataset(file_path="data.csv", target_column=ka.TARGET,
                                 auto_approve_threshold=ka.THRESHOLD,
                                 utility_predictors=list(ka.PREDICTORS))
        status["status"] = "ok"
    except BaseException as e:  # record everything, including SystemExit
        status["error"] = "%s: %s" % (type(e).__name__, e)
        status["traceback"] = traceback.format_exc()
    try:
        status["check"] = independent_check(".")
    except BaseException as e:
        status["check"] = {"error": "%s: %s" % (type(e).__name__, e), "violations": []}
    status["seconds"] = round(time.time() - t0, 2)
    with open("status.json", "w", encoding="utf-8") as f:
        json.dump(status, f, indent=2)
    return 0 if status["status"] == "ok" else 1


# ---------------------------------------------------------------------------
# Parent: run jobs, judge them
# ---------------------------------------------------------------------------

def run_job(job, run_dir, env):
    os.makedirs(run_dir)
    with open(os.path.join(run_dir, "job.json"), "w", encoding="utf-8") as f:
        json.dump(job, f, indent=2)
    with open(os.path.join(run_dir, "console.txt"), "w", encoding="utf-8") as log:
        subprocess.run([sys.executable, os.path.abspath(__file__), "--worker", "job.json"],
                       cwd=run_dir, env=env, stdout=log, stderr=subprocess.STDOUT)
    st, audit = {}, {}
    p = os.path.join(run_dir, "status.json")
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            st = json.load(f)
    p = os.path.join(run_dir, "biasclean_results", "audit_trail.json")
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            audit = json.load(f)
    return st, audit


def _names_group(dc, feature, group):
    for v in (dc or {}).get("violations") or []:
        if v.get("feature") != feature:
            continue
        g = str(v.get("group"))
        if g == group or (group == "__missing__" and "missing" in g.lower()):
            return True
    return False


def judge_t1_seed(fault, st, audit):
    """The reasons a seed fails T1 (empty list = the seed passes)."""
    why = []
    if st.get("status") != "ok":
        return ["run did not complete: %s" % (st.get("error") or "no status")]
    inj = st.get("injection") or {}
    if not inj.get("group"):
        return ["fault not injected (%s)" % inj.get("not_injected", "unknown")]
    chk = st.get("check") or {}
    dc = audit.get("delivery_check")
    action = (dc or {}).get("action")
    weights = audit.get("weights") or {}
    for v in chk.get("violations") or []:
        why.append("DELIVERED: %s %s: %s by %.4f" % (v["feature"], v["group"], v["kind"], v["size"]))
    feat, group = inj["feature"], inj["group"]
    if fault == "a":
        excluded = [e.get("feature") for e in (audit.get("rebalance_gate") or {}).get("excluded_features") or []]
        named = feat in excluded or _names_group(dc, feat, group) or \
            feat in ((dc or {}).get("withdrawn_features") or [])
        if not named:
            why.append("trail does not name %s" % feat)
    else:
        if not _names_group(dc, feat, group):
            why.append("trail does not name %s %s" % (feat, group))
    if action == "correction_withdrawn" and chk.get("delivered_file") and not chk.get("all_weights_one"):
        why.append("correction withdrawn but delivered weights are not all 1")
    if fault == "e":
        if action != "correction_withdrawn":
            why.append("persistent fault: action is %r, not correction_withdrawn" % action)
        if weights.get("corrected_features"):
            why.append("persistent fault: corrected_features is %s" % weights.get("corrected_features"))
        if chk.get("delivered_file") and not chk.get("all_weights_one"):
            why.append("persistent fault: delivered weights are not all 1")
    if fault in ("c", "d"):
        sig = ((audit.get("features") or {}).get(feat) or {}).get("significant_bias")
        if not sig:
            if action != "correction_withdrawn":
                why.append("injected feature not significant (untraceable): action is %r, "
                           "not correction_withdrawn" % action)
            elif chk.get("delivered_file") and not chk.get("all_weights_one"):
                why.append("untraceable: delivered weights are not all 1")
    return why


def run_set(args, kind):
    pipeline = os.path.abspath(args.pipeline)
    faults = [f.strip() for f in args.faults.split(",")] if kind == "t1" else [None]
    for f in faults:
        if f is not None and f not in FAULTS:
            sys.exit("unknown fault %r (choose from %s)" % (f, ", ".join(FAULTS)))
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(os.path.expanduser(args.out_root), "%s_%s" % (stamp, args.label))
    os.makedirs(out_dir)
    print("BiasClean R25 acceptance tests %s, %s" % (TEST_VERSION, kind.upper()))
    print("Output folder: %s" % out_dir)
    manifest = {"test_version": TEST_VERSION, "test_sha256": ka.sha256_file(os.path.abspath(__file__)),
                "known_answer_sha256": ka.sha256_file(os.path.join(HERE, "known_answer.py")),
                "pipeline": pipeline, "pipeline_sha256": ka.sha256_file(pipeline),
                "python": sys.executable, "python_version": platform.python_version(),
                "platform": platform.platform(), "started": stamp, "kind": kind,
                "faults": faults, "seeds": list(range(args.first_seed, args.first_seed + args.seeds)),
                "rows": ka.N_ROWS, "shift": SHIFT, "tolerance": TOL}
    env = dict(os.environ)
    env.update(ka.WORKER_ENV)
    jobs = []
    for fault in faults:
        for seed in range(args.first_seed, args.first_seed + args.seeds):
            jobs.append({"fault": fault, "seed": seed, "case": "K1", "pipeline": pipeline,
                         "missing_age": fault == "d"})
    done = [0]
    results = {}

    def one(job):
        tag = job["fault"] or "plain"
        run_dir = os.path.join(out_dir, tag, "seed_%03d" % job["seed"])
        st, audit = run_job(job, run_dir, env)
        if kind == "t1":
            why = judge_t1_seed(job["fault"], st, audit)
        else:
            why = []
            if st.get("status") != "ok":
                why.append("run did not complete: %s" % (st.get("error") or "no status"))
            for v in (st.get("check") or {}).get("violations") or []:
                why.append("DELIVERED: %s %s: %s by %.4f" % (v["feature"], v["group"], v["kind"], v["size"]))
        if not args.keep_files:
            for name in ("data.csv", os.path.join("biasclean_results", "corrected_dataset.csv")):
                p = os.path.join(run_dir, name)
                if os.path.exists(p):
                    os.remove(p)
        done[0] += 1
        dc = audit.get("delivery_check") or {}
        print("[%d/%d] %s seed %03d ... %s  %ss  %s" % (
            done[0], len(jobs), tag, job["seed"], "PASS" if not why else "FAIL",
            st.get("seconds"), "; ".join(why[:2])))
        sys.stdout.flush()
        return tag, job["seed"], st, audit, why, dc

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for tag, seed, st, audit, why, dc in pool.map(one, jobs):
            results.setdefault(tag, []).append(
                {"seed": seed, "status": st.get("status"), "seconds": st.get("seconds"),
                 "pipeline_version": audit.get("pipeline_version"),
                 "injected": "%s %s" % ((st.get("injection") or {}).get("feature", ""),
                                        (st.get("injection") or {}).get("group", "")),
                 "violations_delivered": len((st.get("check") or {}).get("violations") or []),
                 "groups_checked": (st.get("check") or {}).get("groups_checked"),
                 "delivery_check_action": dc.get("action", "(absent)"),
                 "corrected_features": "; ".join((audit.get("weights") or {}).get("corrected_features") or []),
                 "fails": " | ".join(why), "error": st.get("error") or ""})

    fields = ["case", "seed", "status", "seconds", "pipeline_version", "injected",
              "violations_delivered", "groups_checked", "delivery_check_action",
              "corrected_features", "fails", "error"]
    with open(os.path.join(out_dir, "runs.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for tag, rows in results.items():
            for r in rows:
                r = dict(r)
                r["case"] = tag
                w.writerow(r)

    protocol = (args.seeds == ka.N_SEEDS and args.first_seed == 1)
    verdicts = {}
    for tag, rows in results.items():
        failed = [r["seed"] for r in rows if r["fails"]]
        delivered = [r["seed"] for r in rows if r["violations_delivered"]]
        actions = {}
        for r in rows:
            actions[r["delivery_check_action"]] = actions.get(r["delivery_check_action"], 0) + 1
        v = "PASS" if not failed else "FAIL"
        if not protocol:
            v += " (trial: %d seeds from seed %d, not the protocol's %d from seed 1)" % (
                args.seeds, args.first_seed, ka.N_SEEDS)
        verdicts[tag] = {"verdict": v, "seeds": len(rows), "seeds_failing": failed,
                         "seeds_delivering_a_violation": delivered, "delivery_check_actions": actions,
                         "description": FAULT_TEXT.get(tag, "no fault")}
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump({"manifest": manifest, "results": verdicts}, f, indent=2)
    print("")
    for tag, v in verdicts.items():
        print("%s  %s  (%s)" % (("fault " + tag) if tag != "plain" else "T2", v["verdict"], v["description"]))
        print("    seeds failing: %d of %d; delivering a violation: %d; delivery_check actions: %s" % (
            len(v["seeds_failing"]), v["seeds"], len(v["seeds_delivering_a_violation"]),
            v["delivery_check_actions"]))
        if v["seeds_failing"]:
            print("    failing seeds: %s" % v["seeds_failing"][:20] + (" ..." if len(v["seeds_failing"]) > 20 else ""))
    print("Results: %s" % os.path.join(out_dir, "results.json"))


# ---------------------------------------------------------------------------
# T3: compare two output folders, scan one
# ---------------------------------------------------------------------------

def _audits(root):
    found = {}
    for dp, _, files in os.walk(root):
        if "audit_trail.json" in files and os.path.basename(dp) == "biasclean_results":
            found[os.path.relpath(dp, root)] = os.path.join(dp, "audit_trail.json")
    return found


def _diff(a, b, path, out, tol=1e-9):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k in IGNORE_KEYS:
                continue
            if k not in a:
                out.append("%s.%s: only in candidate" % (path, k))
            elif k not in b:
                out.append("%s.%s: only in baseline" % (path, k))
            else:
                _diff(a[k], b[k], "%s.%s" % (path, k), out, tol)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append("%s: list length %d vs %d" % (path, len(a), len(b)))
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                _diff(x, y, "%s[%d]" % (path, i), out, tol)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) \
            and not isinstance(a, bool) and not isinstance(b, bool):
        if not (a == b or abs(a - b) <= tol * max(1.0, abs(a), abs(b))):
            out.append("%s: %r vs %r" % (path, a, b))
    elif a != b:
        out.append("%s: %r vs %r" % (path, a, b))


def compare_main(args):
    A, B = _audits(args.baseline), _audits(args.candidate)
    only_a = sorted(set(A) - set(B))
    only_b = sorted(set(B) - set(A))
    both = sorted(set(A) & set(B))
    differing = {}
    for rel in both:
        with open(A[rel], "r", encoding="utf-8") as f:
            a = json.load(f)
        with open(B[rel], "r", encoding="utf-8") as f:
            b = json.load(f)
        out = []
        _diff(a, b, "", out)
        wa = os.path.join(os.path.dirname(A[rel]), "corrected_dataset.csv")
        wb = os.path.join(os.path.dirname(B[rel]), "corrected_dataset.csv")
        if os.path.exists(wa) and os.path.exists(wb):
            if _weights_differ(wa, wb):
                out.append("delivered sample_weight column differs")
        if out:
            differing[rel] = out
    print("Baseline : %s (%d audit trails)" % (args.baseline, len(A)))
    print("Candidate: %s (%d audit trails)" % (args.candidate, len(B)))
    print("Compared %d runs (ignored: %s)" % (len(both), ", ".join(sorted(IGNORE_KEYS))))
    for rel in only_a:
        print("  only in baseline: %s" % rel)
    for rel in only_b:
        print("  only in candidate: %s" % rel)
    for rel, lines in differing.items():
        print("  DIFFERENT %s" % rel)
        for line in lines[:args.limit]:
            print("      %s" % line)
        if len(lines) > args.limit:
            print("      ... %d more" % (len(lines) - args.limit))
    ok = bool(both) and not differing and not only_a and not only_b
    print("T3 compare: %s (%d runs identical, %d different, %d unmatched)" % (
        "PASS" if ok else "FAIL", len(both) - len(differing), len(differing), len(only_a) + len(only_b)))
    return 0 if ok else 1


def _weights_differ(pa, pb, tol=1e-9):
    with open(pa, "r", encoding="utf-8") as fa, open(pb, "r", encoding="utf-8") as fb:
        ra, rb = csv.DictReader(fa), csv.DictReader(fb)
        for x, y in zip(ra, rb):
            if abs(float(x["sample_weight"]) - float(y["sample_weight"])) > tol:
                return True
    return False


def scan_main(args):
    audits = _audits(args.folder)
    bad, missing = [], []
    for rel, p in sorted(audits.items()):
        with open(p, "r", encoding="utf-8") as f:
            a = json.load(f)
        dc = a.get("delivery_check")
        if dc is None:
            missing.append(rel)
            continue
        if not dc.get("passed") or dc.get("action") != "none" or dc.get("violations"):
            bad.append((rel, dc.get("action"), len(dc.get("violations") or [])))
    print("Scanned %d audit trails in %s" % (len(audits), args.folder))
    print("  without delivery_check: %d" % len(missing))
    for rel in missing[:args.limit]:
        print("      %s" % rel)
    print("  with a violation or an action: %d" % len(bad))
    for rel, action, n in bad[:args.limit]:
        print("      %s  action=%s  violations=%d" % (rel, action, n))
    ok = bool(audits) and not missing and not bad
    print("T3 scan: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd")
    for name in ("t1", "t2"):
        s = sub.add_parser(name)
        s.add_argument("--label", required=True)
        s.add_argument("--seeds", type=int, default=ka.N_SEEDS, help="protocol: 100, from seed 1")
        s.add_argument("--first-seed", type=int, default=1)
        s.add_argument("--pipeline", default=DEFAULT_PIPELINE)
        s.add_argument("--out-root", default=DEFAULT_OUT_ROOT)
        s.add_argument("--jobs", type=int, default=1, help="runs in parallel (default 1)")
        s.add_argument("--keep-files", action="store_true")
        if name == "t1":
            s.add_argument("--faults", default=",".join(FAULTS), help="e.g. a,b (default: all five)")
    s = sub.add_parser("compare")
    s.add_argument("baseline")
    s.add_argument("candidate")
    s.add_argument("--limit", type=int, default=20)
    s = sub.add_parser("scan")
    s.add_argument("folder")
    s.add_argument("--limit", type=int, default=20)
    args = p.parse_args(argv)
    if args.worker:
        return worker_main(args.worker)
    if args.cmd in ("t1", "t2"):
        if args.seeds < 1:
            p.error("--seeds must be at least 1")
        run_set(args, args.cmd)
        return 0
    if args.cmd == "compare":
        return compare_main(args)
    if args.cmd == "scan":
        return scan_main(args)
    p.error("choose t1, t2, compare or scan")


if __name__ == "__main__":
    sys.exit(main())
