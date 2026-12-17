#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BiasClean batch runner (behaviour specification, Pathway step 2).

Runs the BiasClean pipeline non-interactively on a fixed list of datasets
(validation/datasets.json), in each requested mode, and saves every run's
log, audit_trail.json and report.pdf to one dated folder. It never edits
the pipeline file; it calls UniversalBiasClean.process_dataset() exactly as
the interactive menu does, with the prompt answers fixed in datasets.json.

Usage (from the repo folder, inside the venv):
    python3 validation/run_batch.py --label baseline
    python3 validation/run_batch.py --label baseline --only compas
    python3 validation/run_batch.py --list
    python3 validation/run_batch.py --compare RUN_FOLDER_A RUN_FOLDER_B
    python3 validation/run_batch.py --compare NATIVE_FOLDER DOCKER_FOLDER --tolerance 1e-4

--tolerance applies the native-vs-Docker agreement rule (behaviour
specification, Pathway step 6): text, whole-number and true/false values
must be equal; decimals may differ by at most the tolerance (absolute, or
relative to the value's size above 1; a name ending in _pct is a percentage,
compared as the rate it stands for); a delivered file must be identical
except its sample_weight column, whose values may differ by at most the
tolerance (both batches run with --keep-csv). Without --tolerance every
value must be equal, as before.

Each dataset/mode pair runs in its own fresh Python process, inside its own
folder, because the pipeline writes to a fixed 'biasclean_results/' folder
and keeps logger state between runs.

Python 3.9 compatible; the parent process uses the standard library only.
"""

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime

RUNNER_VERSION = "1.3.0"  # 1.3.0: a _pct value is compared as a rate; 1.2.0: --tolerance, column-wise file compare; 1.1.0: R11 predictors and AUC columns

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
DEFAULT_PIPELINE = os.path.join(REPO_ROOT, "biasclean_v3_5_1_terminal.py")
DEFAULT_DATA_ROOT = os.path.join(REPO_ROOT, "data", "real_datasets")
DEFAULT_SETTINGS = os.path.join(HERE, "datasets.json")
DEFAULT_OUT_ROOT = os.path.join(os.path.expanduser("~"), "BiasClean_runs")

# Fixed for every worker: no hash-order effects, no GUI backend, single-
# threaded maths libraries (removes one source of run-to-run float noise).
WORKER_ENV = {
    "PYTHONHASHSEED": "0",
    "MPLBACKEND": "Agg",
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}

# 1.2.0: fairlearn dropped (the pipeline no longer imports it, R9).
PACKAGES = ["pandas", "numpy", "scipy", "scikit-learn",
            "matplotlib", "seaborn", "xhtml2pdf", "reportlab"]

# The pipeline's weight column (biasclean_v3_5_1_terminal.WEIGHT_COLUMN),
# named here so the parent process stays standard-library only.
WEIGHT_COLUMN = "sample_weight"

# audit_trail.json fields that hold wall-clock times, so they differ on
# every run by design. --compare ignores exactly these and nothing else.
VOLATILE_KEYS = {"generated_at", "timestamp"}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def load_settings(path):
    with open(path, "r", encoding="utf-8") as f:
        settings = json.load(f)
    ids = [d["id"] for d in settings["datasets"]]
    if len(ids) != len(set(ids)):
        raise SystemExit("datasets.json: dataset ids must be unique")
    for d in settings["datasets"]:
        for key in ("id", "domain", "file", "target", "threshold", "svm"):
            if key not in d:
                raise SystemExit("datasets.json: entry %r lacks %r" % (d.get("id"), key))
    unknown = sorted(set(settings.get("predictors") or {}) - set(ids))  # v3.11.0 R11
    if unknown:
        raise SystemExit("datasets.json: predictors given for unknown dataset ids %r" % unknown)
    return settings


def package_versions(python_exe):
    code = (
        "import json\n"
        "try:\n"
        "    from importlib.metadata import version\n"
        "except ImportError:\n"
        "    version = None\n"
        "out = {}\n"
        "for p in %r:\n"
        "    try:\n"
        "        out[p] = version(p)\n"
        "    except Exception:\n"
        "        out[p] = None\n"
        "print(json.dumps(out))\n" % (PACKAGES,)
    )
    try:
        res = subprocess.run([python_exe, "-c", code], capture_output=True, text=True, timeout=120)
        return json.loads(res.stdout.strip().splitlines()[-1])
    except Exception:
        return {p: None for p in PACKAGES}


def git_commit(path):
    try:
        res = subprocess.run(["git", "-C", os.path.dirname(path), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=10)
        return res.stdout.strip() or None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Worker: runs ONE dataset/mode inside its own folder (current directory)
# ---------------------------------------------------------------------------

def worker_main(job_path):
    with open(job_path, "r", encoding="utf-8") as f:
        job = json.load(f)
    status = {"status": "error", "error": None, "traceback": None,
              "pipeline_version": None, "seconds": None}
    t0 = time.time()
    try:
        import importlib.util
        pipeline_dir = os.path.dirname(job["pipeline"])
        if pipeline_dir not in sys.path:
            sys.path.insert(0, pipeline_dir)
        spec = importlib.util.spec_from_file_location("biasclean_pipeline", job["pipeline"])
        bc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bc)
        status["pipeline_version"] = getattr(bc, "__version__", None)

        pipeline = bc.UniversalBiasClean(
            domain=job["domain"],
            mode=job["mode"],
            enable_svm=bool(job["svm"]),
        )
        kwargs = {}
        if job.get("confirm"):  # v3.11.0 R1: fixed answers to the Y/N confirmations
            kwargs["confirmed_mappings"] = list(job["confirm"])
        if job.get("predictors"):  # v3.11.0 R11: the fixed predictors of the reference classifier
            kwargs["utility_predictors"] = list(job["predictors"])
        pipeline.process_dataset(
            file_path=job["file"],
            target_column=job["target"],
            auto_approve_threshold=float(job["threshold"]),
            **kwargs
        )
        status["status"] = "ok"
    except BaseException as e:  # record everything, including SystemExit
        status["error"] = "%s: %s" % (type(e).__name__, e)
        status["traceback"] = traceback.format_exc()
    status["seconds"] = round(time.time() - t0, 2)
    with open("status.json", "w", encoding="utf-8") as f:
        json.dump(status, f, indent=2)
    return 0 if status["status"] == "ok" else 1


# ---------------------------------------------------------------------------
# Summary extraction from one run folder
# ---------------------------------------------------------------------------

def summarise_run(run_dir):
    row = {}
    status_path = os.path.join(run_dir, "status.json")
    if os.path.exists(status_path):
        with open(status_path, "r", encoding="utf-8") as f:
            st = json.load(f)
        row["status"] = st.get("status")
        row["seconds"] = st.get("seconds")
        row["error"] = st.get("error") or ""
    else:
        row["status"] = "missing"
        row["seconds"] = ""
        row["error"] = "no status.json"

    audit_path = os.path.join(run_dir, "biasclean_results", "audit_trail.json")
    if not os.path.exists(audit_path):
        return row
    with open(audit_path, "r", encoding="utf-8") as f:
        a = json.load(f)

    feats = a.get("features") or {}
    stages = a.get("stage_bias_scores") or {}
    gate = a.get("rebalance_gate") or {}
    audit = a.get("audit") or {}
    small = []
    for entry in a.get("rebalance_log") or []:
        for g in entry.get("excluded_small_groups") or []:
            small.append("%s:%s(n=%s)" % (g.get("feature"), g.get("group"), g.get("size")))

    row.update({
        "pipeline_version": a.get("pipeline_version"),
        "traffic_light": (audit.get("traffic_light") or "").encode("ascii", "ignore").decode().strip(),
        "features": "; ".join("%s=%s" % (k, v.get("column")) for k, v in feats.items()),
        "significant": sum(1 for v in feats.values() if v.get("significant_bias")),
        "initial_score": (a.get("bias_scores") or {}).get("initial"),
        "final_score": (a.get("bias_scores") or {}).get("final"),
        "mitigated": "rebalanced" in stages,
        "records_before": (a.get("dataset") or {}).get("original_records"),
        "records_after": (a.get("dataset") or {}).get("corrected_records"),
        "rebalance_gate_accepted": gate.get("accepted", ""),
        "fuse_excluded": "; ".join(e.get("feature", "") for e in gate.get("excluded_features") or []),
        "small_groups_excluded": "; ".join(small),
        "pending_confirmation": "; ".join(
            p.get("column", "") for p in a.get("pending_confirmation") or []),
    })
    # v3.11.0 R11: what the correction cost in accuracy
    u = a.get("utility") or {}
    uo, uc, ud = u.get("auc_original") or {}, u.get("auc_corrected") or {}, u.get("auc_difference") or {}
    row.update({
        "auc_original": uo.get("mean", ""),
        "auc_corrected": uc.get("mean", ""),
        "auc_difference": ud.get("mean", ""),
        "auc_difference_ci": ("%.4f to %.4f" % (ud["ci_low"], ud["ci_high"])) if ud else "",
        "utility_verdict": u.get("verdict") or u.get("corrected_status") or u.get("reason") or "",
    })
    return row


SUMMARY_FIELDS = ["dataset", "mode", "status", "seconds", "pipeline_version",
                  "traffic_light", "features", "significant", "initial_score",
                  "final_score", "mitigated", "records_before", "records_after",
                  "rebalance_gate_accepted", "fuse_excluded",
                  "small_groups_excluded", "pending_confirmation",
                  "auc_original", "auc_corrected", "auc_difference",
                  "auc_difference_ci", "utility_verdict",
                  "corrected_csv_sha256", "error"]

# ---------------------------------------------------------------------------
# Batch
# ---------------------------------------------------------------------------

def run_batch(args):
    settings = load_settings(args.settings)
    modes = args.modes.split(",") if args.modes else settings["modes"]
    datasets = settings["datasets"]
    if args.only:
        wanted = [s.strip() for s in args.only.split(",") if s.strip()]
        unknown = [w for w in wanted if w not in {d["id"] for d in datasets}]
        if unknown:
            raise SystemExit("--only: unknown dataset id(s): %s" % ", ".join(unknown))
        datasets = [d for d in datasets if d["id"] in wanted]

    pipeline = os.path.abspath(args.pipeline)
    data_root = os.path.abspath(args.data_root)
    if not os.path.exists(pipeline):
        raise SystemExit("Pipeline file not found: %s" % pipeline)

    # Check every input exists BEFORE starting, so a typo can't waste an hour.
    missing = [d["file"] for d in datasets if not os.path.exists(os.path.join(data_root, d["file"]))]
    if missing:
        raise SystemExit("Dataset file(s) not found under %s:\n  %s" % (data_root, "\n  ".join(missing)))

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.abspath(os.path.join(args.out_root, "%s_%s" % (stamp, args.label)))
    os.makedirs(out_dir, exist_ok=False)

    print("BiasClean batch runner %s" % RUNNER_VERSION)
    print("Output folder: %s" % out_dir)
    print("Hashing pipeline and datasets ...")

    manifest = {
        "runner_version": RUNNER_VERSION,
        "label": args.label,
        "started": datetime.now().isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "packages": package_versions(sys.executable),
        "worker_env": WORKER_ENV,
        "pipeline": {"path": pipeline, "sha256": sha256_file(pipeline), "git_commit": git_commit(pipeline)},
        "data_root": data_root,
        "settings_file": os.path.abspath(args.settings),
        "settings_sha256": sha256_file(args.settings),
        "modes": modes,
        "datasets": [],
        "runs": [],
    }
    for d in datasets:
        p = os.path.join(data_root, d["file"])
        manifest["datasets"].append(dict(d, sha256=sha256_file(p), bytes=os.path.getsize(p)))

    env = dict(os.environ)
    env.update(WORKER_ENV)

    jobs = [(d, m) for d in datasets for m in modes]
    rows = []
    for i, (d, mode) in enumerate(jobs, 1):
        run_name = "%s__%s" % (d["id"], mode)
        run_dir = os.path.join(out_dir, run_name)
        os.makedirs(run_dir)
        job = {
            "pipeline": pipeline,
            "file": os.path.join(data_root, d["file"]),
            "domain": d["domain"],
            "target": d["target"],
            "threshold": d["threshold"],
            "svm": d["svm"],
            "confirm": d.get("confirm", []),
            "predictors": (settings.get("predictors") or {}).get(d["id"], []),
            "mode": mode,
        }
        job_path = os.path.join(run_dir, "job.json")
        with open(job_path, "w", encoding="utf-8") as f:
            json.dump(job, f, indent=2)

        sys.stdout.write("[%d/%d] %-12s %-11s ... " % (i, len(jobs), d["id"], mode))
        sys.stdout.flush()
        t0 = time.time()
        with open(os.path.join(run_dir, "console.txt"), "w", encoding="utf-8") as con:
            try:
                subprocess.run(
                    [sys.executable, os.path.abspath(__file__), "--_worker", job_path],
                    cwd=run_dir, env=env, stdout=con, stderr=subprocess.STDOUT,
                    timeout=args.timeout,
                )
            except subprocess.TimeoutExpired:
                with open(os.path.join(run_dir, "status.json"), "w", encoding="utf-8") as f:
                    json.dump({"status": "timeout", "error": "exceeded %ss" % args.timeout,
                               "seconds": args.timeout}, f, indent=2)

        csv_path = os.path.join(run_dir, "biasclean_results", "corrected_dataset.csv")
        csv_sha = ""
        if os.path.exists(csv_path):
            csv_sha = sha256_file(csv_path)
            if not args.keep_csv:
                os.remove(csv_path)

        row = {"dataset": d["id"], "mode": mode}
        row.update(summarise_run(run_dir))
        row["corrected_csv_sha256"] = csv_sha
        rows.append(row)
        manifest["runs"].append({"run": run_name, "status": row.get("status"),
                                 "seconds": row.get("seconds"),
                                 "corrected_csv_sha256": csv_sha})

        print("%s %5.1fs  score %s -> %s" % (
            row.get("status"), time.time() - t0,
            _fmt(row.get("initial_score")), _fmt(row.get("final_score"))))

    manifest["finished"] = datetime.now().isoformat(timespec="seconds")
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    with open(os.path.join(out_dir, "summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)

    failed = [r for r in rows if r.get("status") != "ok"]
    print("\nDone: %d run(s), %d failed." % (len(rows), len(failed)))
    print("Summary: %s" % os.path.join(out_dir, "summary.csv"))
    return 1 if failed else 0


def _fmt(x):
    return "%.4f" % x if isinstance(x, (int, float)) else "-"


# ---------------------------------------------------------------------------
# Compare two batch folders
# ---------------------------------------------------------------------------

def _strip_volatile(obj):
    if isinstance(obj, dict):
        return {k: _strip_volatile(v) for k, v in obj.items() if k not in VOLATILE_KEYS}
    if isinstance(obj, list):
        return [_strip_volatile(v) for v in obj]
    return obj


def _same(a, b):
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return a == b


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _within(a, b, tol):
    """Agreement rule 2: |a - b| <= tol * max(1, |a|, |b|). Returns
    (ok, |a - b|); NaN or infinity on one side only never agrees."""
    d = abs(float(a) - float(b))
    if math.isnan(d):
        return False, d
    return d <= tol * max(1.0, abs(float(a)), abs(float(b))), d


def _is_percentage(path):
    """True when a segment of the audit-trail path ends in _pct."""
    return any(seg.endswith("_pct") for seg in path.replace("[", ".").split("."))


def _note_max(stats, where, d):
    if stats is not None and d > stats.get("max_diff", 0.0):
        stats["max_diff"], stats["max_where"] = d, where


def _diff(a, b, path, out, limit, tol=0.0, stats=None):
    if len(out) >= limit:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a:
                out.append("%s.%s: only in B" % (path, k))
            elif k not in b:
                out.append("%s.%s: only in A" % (path, k))
            else:
                _diff(a[k], b[k], "%s.%s" % (path, k), out, limit, tol, stats)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append("%s: list length %d vs %d" % (path, len(a), len(b)))
        for i, (x, y) in enumerate(zip(a, b)):
            _diff(x, y, "%s[%d]" % (path, i), out, limit, tol, stats)
    elif _same(a, b):
        return
    elif (tol and _is_number(a) and _is_number(b)
          and (isinstance(a, float) or isinstance(b, float))):
        if _is_percentage(path):
            # Agreement rule 3 (runner 1.3.0): a percentage is compared as
            # the rate it stands for, so the tolerance means the same for
            # 5.41 per cent as for 0.0541; the difference is reported in
            # the field's own units.
            ok, d = _within(float(a) / 100.0, float(b) / 100.0, tol)
            d *= 100.0
        else:
            ok, d = _within(a, b, tol)
        if ok:
            _note_max(stats, path, d)
        else:
            out.append("%s: %r vs %r (difference %.3g, beyond tolerance)" % (path, a, b, d))
    else:
        out.append("%s: %r vs %r" % (path, a, b))


def _compare_csv(path_a, path_b, tol, stats, limit=10):
    """Agreement rule 3, column by column: every field identical except
    sample_weight, whose values may differ by at most the tolerance."""
    import csv
    out = []
    with open(path_a, "r", encoding="utf-8", newline="") as fa, \
            open(path_b, "r", encoding="utf-8", newline="") as fb:
        ra, rb = csv.reader(fa), csv.reader(fb)
        head_a, head_b = next(ra, None), next(rb, None)
        if head_a != head_b:
            return ["corrected_dataset.csv: columns differ: %r vs %r" % (head_a, head_b)]
        w = head_a.index(WEIGHT_COLUMN) if WEIGHT_COLUMN in (head_a or []) else None
        n_rows, other, beyond = 0, {}, 0
        for row_a in ra:
            row_b = next(rb, None)
            n_rows += 1
            if row_b is None:
                return out + ["corrected_dataset.csv: B has fewer rows than A (%d+)" % n_rows]
            for j, (x, y) in enumerate(zip(row_a, row_b)):
                if x == y:
                    continue
                if j == w:
                    try:
                        ok, d = _within(float(x), float(y), tol)
                    except ValueError:
                        ok, d = False, float("nan")
                    if ok:
                        _note_max(stats, "corrected_dataset.csv " + WEIGHT_COLUMN, d)
                    else:
                        beyond += 1
                        if beyond <= limit:
                            out.append("corrected_dataset.csv row %d %s: %s vs %s (beyond tolerance)"
                                       % (n_rows, WEIGHT_COLUMN, x, y))
                else:
                    col = head_a[j]
                    other[col] = other.get(col, 0) + 1
                    if other[col] == 1:
                        out.append("corrected_dataset.csv row %d %s: %r vs %r" % (n_rows, col, x, y))
        if next(rb, None) is not None:
            out.append("corrected_dataset.csv: B has more rows than A (%d)" % n_rows)
    if beyond > limit:
        out.append("corrected_dataset.csv: %d %s values beyond tolerance in all" % (beyond, WEIGHT_COLUMN))
    for col, n in sorted(other.items()):
        if n > 1:
            out.append("corrected_dataset.csv: %s differs on %d rows in all" % (col, n))
    return out


def compare(dir_a, dir_b, limit=50, tol=0.0):
    dir_a, dir_b = os.path.abspath(dir_a), os.path.abspath(dir_b)
    man = {}
    for label, d in (("A", dir_a), ("B", dir_b)):
        p = os.path.join(d, "manifest.json")
        if not os.path.exists(p):
            raise SystemExit("No manifest.json in %s" % d)
        with open(p, "r", encoding="utf-8") as f:
            man[label] = json.load(f)

    lines = ["BiasClean batch comparison",
             "A: %s" % dir_a, "B: %s" % dir_b]
    if tol:
        lines.append("Tolerance: %g (agreement rule: text, whole numbers and true/false equal; "
                     "decimals and sample_weight within the tolerance)" % tol)
    lines.append("")
    for key in ("sha256",):
        pa, pb = man["A"]["pipeline"][key], man["B"]["pipeline"][key]
        lines.append("Pipeline %s: %s" % (key, "same" if pa == pb else "DIFFERENT (%s vs %s)" % (pa, pb)))
    if man["A"]["packages"] != man["B"]["packages"]:
        lines.append("Packages: DIFFERENT %r vs %r" % (man["A"]["packages"], man["B"]["packages"]))
    ds_a = {d["id"]: d["sha256"] for d in man["A"]["datasets"]}
    ds_b = {d["id"]: d["sha256"] for d in man["B"]["datasets"]}
    for k in sorted(set(ds_a) & set(ds_b)):
        if ds_a[k] != ds_b[k]:
            lines.append("Dataset %s: input file DIFFERENT" % k)
    lines.append("")

    runs_a = {r["run"]: r for r in man["A"]["runs"]}
    runs_b = {r["run"]: r for r in man["B"]["runs"]}
    n_diff_runs, n_within = 0, 0
    for run in sorted(set(runs_a) | set(runs_b)):
        if run not in runs_a or run not in runs_b:
            lines.append("%-30s only in %s" % (run, "B" if run not in runs_a else "A"))
            n_diff_runs += 1
            continue
        diffs, stats = [], {}
        ra, rb = runs_a[run], runs_b[run]
        if ra.get("status") != "ok" or rb.get("status") != "ok":
            diffs.append("run not ok: A=%s, B=%s (a failed run never counts as identical)"
                         % (ra.get("status"), rb.get("status")))
        if ra.get("corrected_csv_sha256") != rb.get("corrected_csv_sha256"):
            ca = os.path.join(dir_a, run, "biasclean_results", "corrected_dataset.csv")
            cb = os.path.join(dir_b, run, "biasclean_results", "corrected_dataset.csv")
            if not tol:
                diffs.append("corrected_dataset.csv: DIFFERENT")
            elif os.path.exists(ca) and os.path.exists(cb):
                diffs.extend(_compare_csv(ca, cb, tol, stats))
            else:
                diffs.append("corrected_dataset.csv: DIFFERENT (not kept; run both batches "
                             "with --keep-csv to compare it column by column)")
        ja = os.path.join(dir_a, run, "biasclean_results", "audit_trail.json")
        jb = os.path.join(dir_b, run, "biasclean_results", "audit_trail.json")
        if os.path.exists(ja) and os.path.exists(jb):
            with open(ja, "r", encoding="utf-8") as f:
                aa = _strip_volatile(json.load(f))
            with open(jb, "r", encoding="utf-8") as f:
                bb = _strip_volatile(json.load(f))
            _diff(aa, bb, "audit_trail", diffs, limit, tol, stats)
        elif os.path.exists(ja) != os.path.exists(jb):
            diffs.append("audit_trail.json present in only one folder")
        if diffs:
            n_diff_runs += 1
            lines.append("%-30s DIFFERENT (%d)" % (run, len(diffs)))
            lines.extend("    " + x for x in diffs)
        elif stats.get("max_diff"):
            n_within += 1
            lines.append("%-30s agrees within tolerance (largest difference %.3g, %s)"
                         % (run, stats["max_diff"], stats["max_where"]))
        else:
            lines.append("%-30s identical" % run)

    lines.append("")
    if n_diff_runs:
        result = "%d run(s) differ" % n_diff_runs
    elif n_within:
        result = "AGREE (%d run(s) identical, %d within tolerance %g)" % (
            len(set(runs_a) | set(runs_b)) - n_within, n_within, tol)
    else:
        result = "IDENTICAL"
    lines.append("RESULT: %s" % result)
    text = "\n".join(lines)
    print(text)
    with open(os.path.join(dir_b, "compare_vs_%s.txt" % os.path.basename(dir_a)), "w",
              encoding="utf-8") as f:
        f.write(text + "\n")
    return 0 if n_diff_runs == 0 else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None):
    p = argparse.ArgumentParser(description="BiasClean non-interactive batch runner")
    p.add_argument("--label", default="run", help="name added to the output folder, e.g. baseline")
    p.add_argument("--only", help="comma-separated dataset ids, e.g. compas,nij")
    p.add_argument("--modes", help="comma-separated modes (default: from datasets.json)")
    p.add_argument("--pipeline", default=DEFAULT_PIPELINE)
    p.add_argument("--data-root", default=DEFAULT_DATA_ROOT)
    p.add_argument("--settings", default=DEFAULT_SETTINGS)
    p.add_argument("--out-root", default=DEFAULT_OUT_ROOT)
    p.add_argument("--keep-csv", action="store_true", help="keep corrected_dataset.csv files")
    p.add_argument("--timeout", type=int, default=None, help="seconds per run (default: none)")
    p.add_argument("--list", action="store_true", help="list datasets and exit")
    p.add_argument("--compare", nargs=2, metavar=("FOLDER_A", "FOLDER_B"))
    p.add_argument("--tolerance", type=float, default=0.0,
                   help="with --compare: the agreement rule's tolerance, e.g. 1e-4 (default: 0, every value equal)")
    p.add_argument("--_worker", help=argparse.SUPPRESS)
    args = p.parse_args(argv)

    if args._worker:
        return worker_main(args._worker)
    if args.compare:
        if args.tolerance < 0:
            raise SystemExit("--tolerance must be 0 or more")
        return compare(*args.compare, tol=args.tolerance)
    if args.list:
        s = load_settings(args.settings)
        for d in s["datasets"]:
            print("%-12s %-11s %-25s %s" % (d["id"], d["domain"], d["target"], d["file"]))
        return 0
    return run_batch(args)


if __name__ == "__main__":
    sys.exit(main())
