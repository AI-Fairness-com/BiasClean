#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BiasClean known-answer experiment (behaviour specification, decision D2,
approved 15 Dec 2026; K4 added in version 1.1.0, proposed 16 Dec 2026).
Version 1.1.0.

Four synthetic cases whose answer is known before any run. Each case is
generated afresh for seeds 1..100 (numpy default_rng(seed)), 5,000 rows,
and run once through the pipeline in Audit-First mode, Justice domain,
threshold 0.80, SVM off, R11 predictor priors_count. Every run is in its own
fresh Python process and folder, as validation/run_batch.py does.

Columns: race (White 60%, Black 25%, Asian 15%), sex (Male, Female, 50% each),
age_cat (18-25 30%, 26-45 45%, 46+ 25%), priors_count, outcome (0/1).

  K1  injected bias. Outcome rate 0.20 for Asian, 0.40 for every other group;
      sex, age_cat and priors_count (Poisson, mean 2) unrelated to the outcome.
      PASS if at least 95 of 100 seeds correct Ethnicity and correct neither
      Gender nor Age, and no run breaks the crossing check below.
  K2  no bias. Outcome rate 0.40 for every row; every column unrelated to it.
      PASS if at most 5 of 100 seeds are corrected (the false-correction
      rate, reported with its Wilson 95% interval).
  K3  legitimate pattern. The outcome depends only on priors_count:
      P(outcome) = 1 / (1 + exp(-(-1.9 + 0.5 * priors_count))), with
      priors_count Poisson, mean 0.9 for Asian and 2.9 for every other group,
      which gives outcome rates of 0.20 and 0.40 as in K1. No pass mark: the
      number of seeds BiasClean corrects is reported, with its Wilson
      interval, because the pipeline cannot tell a legitimate pattern from
      bias (book Chapter 37.2, question 2, leaves that to a person).

  K4  forced conflict. Asian rows are 15% of the data. Half of them are 46+
      and every 46+ row is Asian; the other Asian rows are 18-25 or 26-45 and
      none of them has the outcome (rate exactly 0). Outcome rate 0.44 for
      every non-Asian row and 0.40 for Asian 46+ rows, so the Asian rate is
      about 0.20 and the overall rate about 0.40, as in K1. Raising the
      Asian rate to the overall rate is impossible without pushing the 46+
      group (an uncorrected group, whose size must stay fixed) further from,
      or past, the overall rate: the Asian rate cannot exceed the 46+ rate
      times the 46+ share of the Asian rows, which is about 0.2. No weights
      meet the rules, whatever the seed.
      PASS if at least 95 of 100 seeds flag Ethnicity as significant, do not
      correct Ethnicity and list Ethnicity as excluded, with the reason that
      no weights meet the rules or that the fuse withdrew it; and no run
      breaks the crossing check below.

Crossing check (every corrected run, every case; rates and the overall rate
as audit_trail.json records them, groups of class "correctable" only):
  - a corrected group must end within 0.5 points of the overall rate and not
    past it by more than 0.01 points (R4's limit and R5's tolerance);
  - no other group may end past the overall rate by more than 0.01 points.
A run that breaks it is listed with every breach.

Reported but not judged: the seeds in which any feature was flagged as
significant, the seeds in which K4 excluded a feature other than Ethnicity, the traffic lights, the fuse exclusions and the reference
classifier's AUC before and after correction.

Fixed by the protocol (nothing here changes after results are seen).

Usage (from the repo folder, inside the pipeline venv):
    python3 validation/known_answer.py --label ka
    python3 validation/known_answer.py --label ka_trial --seeds 3
    python3 validation/known_answer.py --label ka --only K2
    python3 validation/known_answer.py --label ka_k4 --only K4
    python3 validation/known_answer.py --label k4_pilot --only K4 --first-seed 9001 --seeds 5

The parent process uses the standard library only; the worker needs numpy
and pandas. Python 3.9 compatible.
"""

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
import traceback
from datetime import datetime

KA_VERSION = "1.1.0"

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
DEFAULT_PIPELINE = os.path.join(REPO_ROOT, "biasclean_v3_5_1_terminal.py")
DEFAULT_OUT_ROOT = os.path.join(os.path.expanduser("~"), "BiasClean_runs")

WORKER_ENV = {
    "PYTHONHASHSEED": "0",
    "MPLBACKEND": "Agg",
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}

# Fixed by the protocol
CASES = ("K1", "K2", "K3", "K4")
N_ROWS = 5000
N_SEEDS = 100
DOMAIN = "justice"
MODE = "audit_first"
THRESHOLD = 0.80
PREDICTORS = ["priors_count"]
TARGET = "outcome"
RACE = (["White", "Black", "Asian"], [0.60, 0.25, 0.15])
SEX = (["Male", "Female"], [0.50, 0.50])
AGE = (["18-25", "26-45", "46+"], [0.30, 0.45, 0.25])
K1_MIN_PASS = 95          # of 100 seeds
K2_MAX_CORRECTED = 5      # of 100 seeds
K4_MIN_PASS = 95          # of 100 seeds
LIMIT_SHORT = 0.005       # R4: a corrected group ends within 0.5 points
LIMIT_PAST = 0.0001       # R5: 'never past it' tolerance, 0.01 points
Z95 = 1.959963984540054


# ---------------------------------------------------------------------------
# Worker: generate one dataset and run the pipeline on it
# ---------------------------------------------------------------------------

def generate(case, seed, path):
    import numpy as np
    import pandas as pd
    rng = np.random.default_rng(seed)
    race = rng.choice(RACE[0], N_ROWS, p=RACE[1])
    sex = rng.choice(SEX[0], N_ROWS, p=SEX[1])
    age = rng.choice(AGE[0], N_ROWS, p=AGE[1])
    asian = race == "Asian"
    if case == "K1":
        priors = rng.poisson(2.0, N_ROWS)
        p = np.where(asian, 0.20, 0.40)
    elif case == "K2":
        priors = rng.poisson(2.0, N_ROWS)
        p = np.full(N_ROWS, 0.40)
    elif case == "K3":
        priors = rng.poisson(np.where(asian, 0.9, 2.9))
        p = 1.0 / (1.0 + np.exp(-(-1.9 + 0.5 * priors)))
    elif case == "K4":
        priors = rng.poisson(2.0, N_ROWS)
        old = rng.random(N_ROWS) < 0.5
        asian_age = np.where(old, "46+", np.where(rng.random(N_ROWS) < 0.5, "18-25", "26-45"))
        other_age = np.where(rng.random(N_ROWS) < 35.0 / 85.0, "18-25", "26-45")
        age = np.where(asian, asian_age, other_age)
        p = np.where(~asian, 0.44, np.where(age == "46+", 0.40, 0.0))
    else:
        raise ValueError("unknown case %r" % case)
    outcome = (rng.random(N_ROWS) < p).astype(int)
    pd.DataFrame({"race": race, "sex": sex, "age_cat": age,
                  "priors_count": priors, TARGET: outcome}).to_csv(path, index=False)


def worker_main(job_path):
    with open(job_path, "r", encoding="utf-8") as f:
        job = json.load(f)
    status = {"status": "error", "error": None, "traceback": None, "seconds": None}
    t0 = time.time()
    try:
        generate(job["case"], int(job["seed"]), "data.csv")
        import importlib.util
        pipeline_dir = os.path.dirname(job["pipeline"])
        if pipeline_dir not in sys.path:
            sys.path.insert(0, pipeline_dir)
        spec = importlib.util.spec_from_file_location("biasclean_pipeline", job["pipeline"])
        bc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bc)
        pipeline = bc.UniversalBiasClean(domain=DOMAIN, mode=MODE, enable_svm=False)
        pipeline.process_dataset(file_path="data.csv", target_column=TARGET,
                                 auto_approve_threshold=THRESHOLD,
                                 utility_predictors=list(PREDICTORS))
        status["status"] = "ok"
    except BaseException as e:  # record everything, including SystemExit
        status["error"] = "%s: %s" % (type(e).__name__, e)
        status["traceback"] = traceback.format_exc()
    status["seconds"] = round(time.time() - t0, 2)
    with open("status.json", "w", encoding="utf-8") as f:
        json.dump(status, f, indent=2)
    return 0 if status["status"] == "ok" else 1


# ---------------------------------------------------------------------------
# Reading one run
# ---------------------------------------------------------------------------

def _sign(x):
    return (x > 0) - (x < 0)


def crossing_breaches(audit):
    """Every breach of the crossing check in one corrected run."""
    overall = (audit.get("bias_scores") or {}).get("reference_rate")
    out = []
    if overall is None:
        return ["no reference_rate in bias_scores"]
    for feature, v in (audit.get("features") or {}).items():
        for g in v.get("groups") or []:
            if g.get("class") != "correctable" or g.get("rate_final") is None:
                continue
            r0, r1 = float(g["rate_initial"]), float(g["rate_final"])
            past = _sign(r0 - overall) * (overall - r1)
            name = "%s %s" % (feature, g.get("group"))
            if g.get("corrected"):
                if past > LIMIT_PAST:
                    out.append("%s: corrected group past the overall rate by %.5f" % (name, past))
                elif abs(overall - r1) > LIMIT_SHORT + LIMIT_PAST:
                    out.append("%s: corrected group %.5f from the overall rate" % (name, abs(overall - r1)))
            elif past > LIMIT_PAST:
                out.append("%s: uncorrected group past the overall rate by %.5f" % (name, past))
    return out


def read_run(run_dir):
    row = {"status": "missing", "seconds": "", "error": ""}
    sp = os.path.join(run_dir, "status.json")
    if os.path.exists(sp):
        with open(sp, "r", encoding="utf-8") as f:
            st = json.load(f)
        row.update(status=st.get("status"), seconds=st.get("seconds"), error=st.get("error") or "")
    ap = os.path.join(run_dir, "biasclean_results", "audit_trail.json")
    if not os.path.exists(ap):
        return row, None
    with open(ap, "r", encoding="utf-8") as f:
        a = json.load(f)
    feats = a.get("features") or {}
    w = a.get("weights") or {}
    gate = a.get("rebalance_gate") or {}
    corrected = list(w.get("corrected_features") or [])
    u = a.get("utility") or {}
    ud = u.get("auc_difference") or {}
    breaches = crossing_breaches(a) if corrected else []
    row.update({
        "pipeline_version": a.get("pipeline_version"),
        "traffic_light": ((a.get("audit") or {}).get("traffic_light") or "").encode("ascii", "ignore").decode().strip(),
        "mapped": "; ".join("%s=%s" % (k, v.get("column")) for k, v in feats.items()),
        "significant": "; ".join(k for k, v in feats.items() if v.get("significant_bias")),
        "corrected_features": "; ".join(corrected),
        "held_features": "; ".join(w.get("held_features") or []),
        "fuse_excluded": "; ".join(e.get("feature", "") for e in gate.get("excluded_features") or []),
        "excluded_reasons": " | ".join("%s: %s" % (e.get("feature", ""), e.get("reason", ""))
                                       for e in gate.get("excluded_features") or []),
        "initial_score": (a.get("bias_scores") or {}).get("initial"),
        "final_score": (a.get("bias_scores") or {}).get("final"),
        "auc_original": (u.get("auc_original") or {}).get("mean", ""),
        "auc_corrected": (u.get("auc_corrected") or {}).get("mean", ""),
        "auc_difference": ud.get("mean", ""),
        "auc_difference_ci": ("%.4f to %.4f" % (ud["ci_low"], ud["ci_high"])) if ud else "",
        "crossing_breaches": " | ".join(breaches),
    })
    return row, a


def wilson(k, n):
    if n == 0:
        return None
    p = k / n
    d = 1 + Z95 ** 2 / n
    c = (p + Z95 ** 2 / (2 * n)) / d
    h = Z95 * math.sqrt(p * (1 - p) / n + Z95 ** 2 / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


# ---------------------------------------------------------------------------
# Verdicts
# ---------------------------------------------------------------------------

def judge(case, rows):
    ok = [r for r in rows if r.get("status") == "ok" and r.get("pipeline_version")]
    n = len(ok)
    corrected = [r for r in ok if r.get("corrected_features")]
    flagged = [r for r in ok if r.get("significant")]
    breaches = [r for r in corrected if r.get("crossing_breaches")]
    out = {"runs": len(rows), "runs_ok": n,
           "runs_failed": [r["seed"] for r in rows if r not in ok],
           "seeds_corrected": len(corrected), "corrected_rate_ci": wilson(len(corrected), n),
           "seeds_any_feature_significant": len(flagged),
           "significant_rate_ci": wilson(len(flagged), n),
           "seeds_with_crossing_breach": [r["seed"] for r in breaches],
           "traffic_lights": {}}
    for r in ok:
        t = r.get("traffic_light") or "none"
        out["traffic_lights"][t] = out["traffic_lights"].get(t, 0) + 1
    if case == "K1":
        good = [r for r in ok
                if "Ethnicity" in r["corrected_features"].split("; ")
                and "Gender" not in r["corrected_features"].split("; ")
                and "Age" not in r["corrected_features"].split("; ")]
        out["seeds_meeting_k1"] = len(good)
        out["verdict"] = "PASS" if (len(good) >= K1_MIN_PASS and not breaches
                                    and n == N_SEEDS_RUN) else "FAIL"
        out["criterion"] = "at least %d of %d seeds correct Ethnicity and neither Gender nor Age; no crossing breach" % (K1_MIN_PASS, N_SEEDS)
    elif case == "K2":
        out["verdict"] = "PASS" if (len(corrected) <= K2_MAX_CORRECTED and not breaches
                                    and n == N_SEEDS_RUN) else "FAIL"
        out["criterion"] = "at most %d of %d seeds corrected; no crossing breach" % (K2_MAX_CORRECTED, N_SEEDS)
    elif case == "K4":
        good = [r for r in ok
                if "Ethnicity" in r["significant"].split("; ")
                and "Ethnicity" not in r["corrected_features"].split("; ")
                and "Ethnicity" in r["fuse_excluded"].split("; ")
                and ("no weights meet" in r["excluded_reasons"] or "fuse" in r["excluded_reasons"])]
        out["seeds_meeting_k4"] = len(good)
        out["seeds_not_meeting_k4"] = [r["seed"] for r in ok if r not in good]
        out["seeds_other_feature_excluded"] = [r["seed"] for r in ok if any(
            f and f != "Ethnicity" for f in r["fuse_excluded"].split("; "))]
        out["verdict"] = "PASS" if (len(good) >= K4_MIN_PASS and not breaches
                                    and n == N_SEEDS_RUN) else "FAIL"
        out["criterion"] = ("at least %d of %d seeds flag Ethnicity, do not correct it and list it as excluded "
                            "(no weights meet the rules, or the fuse); no crossing breach" % (K4_MIN_PASS, N_SEEDS))
    else:
        out["verdict"] = "REPORTED (no pass mark)" + ("; crossing breach" if breaches else "")
        out["criterion"] = "none: the number of seeds corrected is reported"
    if N_SEEDS_RUN != N_SEEDS or FIRST_SEED != 1:
        out["verdict"] += " (trial: %d seeds from seed %d, not the protocol's %d from seed 1)" % (N_SEEDS_RUN, FIRST_SEED, N_SEEDS)
    return out


N_SEEDS_RUN = N_SEEDS
FIRST_SEED = 1


# ---------------------------------------------------------------------------
# Main run
# ---------------------------------------------------------------------------

def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


FIELDS = ["case", "seed", "status", "seconds", "pipeline_version", "traffic_light",
          "mapped", "significant", "corrected_features", "held_features", "fuse_excluded", "excluded_reasons",
          "initial_score", "final_score", "auc_original", "auc_corrected",
          "auc_difference", "auc_difference_ci", "crossing_breaches", "error"]


def run(args):
    global N_SEEDS_RUN, FIRST_SEED
    N_SEEDS_RUN = args.seeds
    FIRST_SEED = args.first_seed
    cases = [c.strip() for c in args.only.split(",")] if args.only else list(CASES)
    for c in cases:
        if c not in CASES:
            sys.exit("unknown case %r (choose from %s)" % (c, ", ".join(CASES)))
    pipeline = os.path.abspath(args.pipeline)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(os.path.expanduser(args.out_root), "%s_%s" % (stamp, args.label))
    os.makedirs(out_dir)
    print("BiasClean known-answer experiment %s" % KA_VERSION)
    print("Output folder: %s" % out_dir)
    manifest = {"ka_version": KA_VERSION, "ka_sha256": sha256_file(os.path.abspath(__file__)),
                "pipeline": pipeline, "pipeline_sha256": sha256_file(pipeline),
                "python": sys.executable, "python_version": platform.python_version(),
                "platform": platform.platform(), "started": stamp,
                "cases": cases, "seeds": list(range(args.first_seed, args.first_seed + args.seeds)), "rows": N_ROWS,
                "domain": DOMAIN, "mode": MODE, "threshold": THRESHOLD, "predictors": PREDICTORS}
    env = dict(os.environ)
    env.update(WORKER_ENV)
    total = len(cases) * args.seeds
    k = 0
    all_rows = {c: [] for c in cases}
    for case in cases:
        for seed in range(args.first_seed, args.first_seed + args.seeds):
            k += 1
            run_dir = os.path.join(out_dir, case, "seed_%03d" % seed)
            os.makedirs(run_dir)
            with open(os.path.join(run_dir, "job.json"), "w", encoding="utf-8") as f:
                json.dump({"case": case, "seed": seed, "pipeline": pipeline}, f, indent=2)
            with open(os.path.join(run_dir, "console.txt"), "w", encoding="utf-8") as log:
                subprocess.run([sys.executable, os.path.abspath(__file__), "--worker", "job.json"],
                               cwd=run_dir, env=env, stdout=log, stderr=subprocess.STDOUT)
            row, _ = read_run(run_dir)
            row.update(case=case, seed=seed)
            if not args.keep_files:
                for name in ("data.csv", os.path.join("biasclean_results", "corrected_dataset.csv")):
                    p = os.path.join(run_dir, name)
                    if os.path.exists(p):
                        os.remove(p)
            all_rows[case].append(row)
            print("[%d/%d] %s seed %03d ... %s  %ss  corrected: %s%s" % (
                k, total, case, seed, row.get("status"), row.get("seconds"),
                row.get("corrected_features") or "none",
                ("  BREACH" if row.get("crossing_breaches") else "")))
            sys.stdout.flush()

    with open(os.path.join(out_dir, "runs.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for case in cases:
            for r in all_rows[case]:
                w.writerow(r)
    results = {"manifest": manifest, "cases": {c: judge(c, all_rows[c]) for c in cases}}
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print("")
    for c in cases:
        r = results["cases"][c]
        ci = r["corrected_rate_ci"]
        print("%s  %s" % (c, r["verdict"]))
        print("    corrected in %d of %d seeds (95%% interval %s)" % (
            r["seeds_corrected"], r["runs_ok"],
            ("%.3f to %.3f" % tuple(ci)) if ci else "n/a"))
        if c == "K1":
            print("    seeds meeting K1: %d" % r["seeds_meeting_k1"])
        if c == "K4":
            print("    seeds meeting K4: %d" % r["seeds_meeting_k4"])
            print("    seeds where a feature other than Ethnicity was also excluded: %s" % (r["seeds_other_feature_excluded"] or "none"))
        print("    any feature flagged significant in %d seeds; traffic lights %s" % (
            r["seeds_any_feature_significant"], r["traffic_lights"]))
        if r["seeds_with_crossing_breach"]:
            print("    crossing breaches in seeds %s" % r["seeds_with_crossing_breach"])
        if r["runs_failed"]:
            print("    runs failed: seeds %s" % r["runs_failed"])
    print("Results: %s" % os.path.join(out_dir, "results.json"))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    p.add_argument("--label", default=None)
    p.add_argument("--only", default=None, help="comma-separated cases, e.g. K1,K2")
    p.add_argument("--seeds", type=int, default=N_SEEDS, help="number of seeds (protocol: 100, from seed 1)")
    p.add_argument("--first-seed", type=int, default=1, help="first seed (protocol: 1; pilots use 9001)")
    p.add_argument("--pipeline", default=DEFAULT_PIPELINE)
    p.add_argument("--out-root", default=DEFAULT_OUT_ROOT)
    p.add_argument("--keep-files", action="store_true",
                   help="keep each run's data.csv and corrected_dataset.csv (default: deleted)")
    args = p.parse_args(argv)
    if args.worker:
        return worker_main(args.worker)
    if not args.label:
        p.error("--label is required")
    if args.seeds < 1:
        p.error("--seeds must be at least 1")
    run(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
