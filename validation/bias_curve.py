"""Test A: bias-size curve (descriptive).

The K1 data with the injected gap set to Delta: the 15% group has outcome
rate 0.40 - Delta, every other record 0.40; sex, age and priors unrelated.
Delta = 0 reproduces K2 and Delta = 0.20 reproduces K1 draw for draw, which
is the validity check: their decisions must equal those of known_answer.py.

Reported per Delta (no pass mark): seeds in which Ethnicity is corrected,
with a Wilson 95% interval; seeds corrected at all; seeds with a crossing
breach; the composite before correction (median, range).

Usage (repo folder, pipeline venv):
    python3 validation/bias_curve.py --label curve [--jobs 2]
"""
import argparse, csv, json, os, subprocess, sys, statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import known_answer as ka  # noqa: E402

CURVE_VERSION = "1.0.0"
DELTAS = (0.0, 0.02, 0.04, 0.06, 0.08, 0.10, 0.15, 0.20)


def generate(delta, seed, path):
    import numpy as np
    import pandas as pd
    rng = np.random.default_rng(seed)
    race = rng.choice(ka.RACE[0], ka.N_ROWS, p=ka.RACE[1])
    sex = rng.choice(ka.SEX[0], ka.N_ROWS, p=ka.SEX[1])
    age = rng.choice(ka.AGE[0], ka.N_ROWS, p=ka.AGE[1])
    asian = race == "Asian"
    priors = rng.poisson(2.0, ka.N_ROWS)
    p = np.where(asian, 0.40 - delta, 0.40)
    outcome = (rng.random(ka.N_ROWS) < p).astype(int)
    pd.DataFrame({"race": race, "sex": sex, "age_cat": age,
                  "priors_count": priors, ka.TARGET: outcome}).to_csv(path, index=False)


def worker_main(job_path):
    with open(job_path) as f:
        job = json.load(f)
    ka.generate = lambda case, seed, path: generate(float(job["delta"]), seed, path)
    return ka.worker_main(job_path)


def one(args_tuple):
    out_dir, pipeline, delta, seed, keep = args_tuple
    run_dir = os.path.join(out_dir, "d%.2f" % delta, "seed_%03d" % seed)
    os.makedirs(run_dir)
    with open(os.path.join(run_dir, "job.json"), "w") as f:
        json.dump({"case": "K1", "delta": delta, "seed": seed, "pipeline": pipeline}, f)
    env = dict(os.environ); env.update(ka.WORKER_ENV)
    with open(os.path.join(run_dir, "console.txt"), "w") as log:
        subprocess.run([sys.executable, os.path.abspath(__file__), "--worker", "job.json"],
                       cwd=run_dir, env=env, stdout=log, stderr=subprocess.STDOUT)
    row, _ = ka.read_run(run_dir)
    if not keep:
        for n in ("data.csv", os.path.join("biasclean_results", "corrected_dataset.csv")):
            p = os.path.join(run_dir, n)
            if os.path.exists(p):
                os.remove(p)
    row.update(delta=delta, seed=seed)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker"); ap.add_argument("--label", default="curve")
    ap.add_argument("--seeds", type=int, default=100); ap.add_argument("--first-seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--pipeline", default=ka.DEFAULT_PIPELINE)
    ap.add_argument("--out-root", default=ka.DEFAULT_OUT_ROOT)
    ap.add_argument("--keep-files", action="store_true")
    a = ap.parse_args()
    if a.worker:
        sys.exit(worker_main(a.worker))
    pipeline = os.path.abspath(a.pipeline)
    out_dir = os.path.join(os.path.expanduser(a.out_root),
                           "%s_%s" % (datetime.now().strftime("%Y%m%d_%H%M%S"), a.label))
    os.makedirs(out_dir)
    jobs = [(out_dir, pipeline, d, s, a.keep_files) for d in DELTAS
            for s in range(a.first_seed, a.first_seed + a.seeds)]
    with ThreadPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(one, jobs))
    fields = ["delta", "seed"] + [f for f in ka.FIELDS if f not in ("case", "seed")]
    with open(os.path.join(out_dir, "runs.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader()
        for r in rows:
            w.writerow(r)
    summary = {"curve_version": CURVE_VERSION, "ka_version": ka.KA_VERSION,
               "pipeline_sha256": ka.sha256_file(pipeline),
               "script_sha256": ka.sha256_file(os.path.abspath(__file__)), "deltas": {}}
    print("Delta  EthCorrected  95%CI          AnyCorrected  Breaches  Composite median [min, max]")
    for d in DELTAS:
        rr = [r for r in rows if r["delta"] == d and r.get("status") == "ok" and r.get("pipeline_version")]
        eth = [r for r in rr if "Ethnicity" in (r.get("corrected_features") or "").split("; ")]
        anyc = [r for r in rr if r.get("corrected_features")]
        br = [r["seed"] for r in anyc if r.get("crossing_breaches")]
        comp = [float(r["initial_score"]) for r in rr if r.get("initial_score") not in (None, "")]
        ci = ka.wilson(len(eth), len(rr))
        summary["deltas"]["%.2f" % d] = {"runs_ok": len(rr), "ethnicity_corrected": len(eth),
            "ci": ci, "any_corrected": len(anyc), "breach_seeds": br,
            "composite_median": statistics.median(comp) if comp else None,
            "composite_min": min(comp) if comp else None, "composite_max": max(comp) if comp else None}
        print("%.2f   %3d/%d       %.3f-%.3f    %3d           %3d       %.4f [%.4f, %.4f]" % (
            d, len(eth), len(rr), ci[0], ci[1], len(anyc), len(br),
            statistics.median(comp), min(comp), max(comp)))
    with open(os.path.join(out_dir, "results.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print("Results:", out_dir)


if __name__ == "__main__":
    main()
