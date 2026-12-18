"""Test B: removal test for declining on evidence (K2, no bias).

The decline on evidence is the requires_mitigation flag: correct only if at
least one feature is significant and the composite exceeds 0.05. This script
removes it in the test only, by wrapping _run_statistical_diagnosis_v27 so
that every tested feature is marked significant and the flag is forced on.
Group thresholds, the solver bounds, the delivery check and the Red block are
unchanged. The tool's file is not modified.

Primary measure (fixed before the run): over seeds 1-100 of K2, the mean of
each seed's paired AUC difference (corrected minus original, 0 where no
weights were delivered), with a 95% bootstrap interval over seeds (10,000
resamples, generator seed 0). Removal counts as shown harmful if the
interval lies wholly below zero.
Secondary (reported): seeds with a correction delivered (all unwarranted in
K2); the largest movement of any uncorrected group; crossing breaches.

Usage (repo folder, pipeline venv):
    python3 validation/decline_removal.py --label declineB [--jobs 2]
"""
import argparse, csv, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import known_answer as ka  # noqa: E402

B_VERSION = "1.0.0"
CASE = "K2"


def worker_main(job_path):
    import importlib.util
    with open(job_path) as f:
        job = json.load(f)
    pipeline_dir = os.path.dirname(job["pipeline"])
    if pipeline_dir not in sys.path:
        sys.path.insert(0, pipeline_dir)
    spec = importlib.util.spec_from_file_location("biasclean_pipeline", job["pipeline"])
    bc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bc)
    orig = bc.UniversalBiasClean._run_statistical_diagnosis_v27

    def no_decline(self, feature_map, target_column):
        d = orig(self, feature_map, target_column)
        d["decline_removed_by_test"] = {"significant_before": d.get("significant_bias_count"),
                                        "requires_mitigation_before": d.get("requires_mitigation")}
        n = 0
        for t in (d.get("feature_tests") or {}).values():
            if "error" not in t:
                t["significant_bias"] = True
                n += 1
        d["significant_bias_count"] = n
        d["requires_mitigation"] = True
        return d

    bc.UniversalBiasClean._run_statistical_diagnosis_v27 = no_decline
    # hand the patched module to known_answer's worker
    real_spec = importlib.util.spec_from_file_location

    class _Loader:
        def create_module(self, spec):
            return bc

        def exec_module(self, module):
            pass

    def fake_spec(name, location, *a, **k):
        if name == "biasclean_pipeline":
            return importlib.util.spec_from_loader(name, _Loader())
        return real_spec(name, location, *a, **k)

    importlib.util.spec_from_file_location = fake_spec
    return ka.worker_main(job_path)


def uncorrected_movement(audit):
    best = 0.0
    for feat, v in (audit.get("features") or {}).items():
        for g in v.get("groups") or []:
            if g.get("corrected") or g.get("rate_final") is None or g.get("rate_initial") is None:
                continue
            best = max(best, abs(float(g["rate_final"]) - float(g["rate_initial"])))
    return best


def one(t):
    out_dir, pipeline, seed, keep = t
    run_dir = os.path.join(out_dir, CASE, "seed_%03d" % seed)
    os.makedirs(run_dir)
    with open(os.path.join(run_dir, "job.json"), "w") as f:
        json.dump({"case": CASE, "seed": seed, "pipeline": pipeline}, f)
    env = dict(os.environ); env.update(ka.WORKER_ENV)
    with open(os.path.join(run_dir, "console.txt"), "w") as log:
        subprocess.run([sys.executable, os.path.abspath(__file__), "--worker", "job.json"],
                       cwd=run_dir, env=env, stdout=log, stderr=subprocess.STDOUT)
    row, audit = ka.read_run(run_dir)
    row["seed"] = seed
    row["uncorrected_max_move"] = uncorrected_movement(audit) if (audit and row.get("corrected_features")) else 0.0
    if not keep:
        for n in ("data.csv", os.path.join("biasclean_results", "corrected_dataset.csv")):
            p = os.path.join(run_dir, n)
            if os.path.exists(p):
                os.remove(p)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker"); ap.add_argument("--label", default="declineB")
    ap.add_argument("--seeds", type=int, default=100); ap.add_argument("--first-seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--pipeline", default=ka.DEFAULT_PIPELINE)
    ap.add_argument("--out-root", default=ka.DEFAULT_OUT_ROOT)
    ap.add_argument("--keep-files", action="store_true")
    a = ap.parse_args()
    if a.worker:
        sys.exit(worker_main(a.worker))
    import numpy as np
    pipeline = os.path.abspath(a.pipeline)
    out_dir = os.path.join(os.path.expanduser(a.out_root),
                           "%s_%s" % (datetime.now().strftime("%Y%m%d_%H%M%S"), a.label))
    os.makedirs(out_dir)
    seeds = range(a.first_seed, a.first_seed + a.seeds)
    with ThreadPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(one, [(out_dir, pipeline, s, a.keep_files) for s in seeds]))
    fields = [f for f in ka.FIELDS if f != "case"] + ["uncorrected_max_move"]
    with open(os.path.join(out_dir, "runs.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader()
        for r in rows:
            w.writerow(r)
    ok = [r for r in rows if r.get("status") == "ok" and r.get("pipeline_version")]
    corrected = [r for r in ok if r.get("corrected_features")]
    diffs = np.array([float(r["auc_difference"]) if (r.get("corrected_features") and r.get("auc_difference") not in ("", None))
                      else 0.0 for r in ok])
    rng = np.random.default_rng(0)
    boots = np.array([rng.choice(diffs, len(diffs)).mean() for _ in range(10000)])
    lo, hi = np.percentile(boots, [2.5, 97.5])
    res = {"b_version": B_VERSION, "ka_version": ka.KA_VERSION,
           "pipeline_sha256": ka.sha256_file(pipeline), "script_sha256": ka.sha256_file(os.path.abspath(__file__)),
           "runs_ok": len(ok), "runs_failed": [r["seed"] for r in rows if r not in ok],
           "seeds_corrected": len(corrected), "corrected_ci": ka.wilson(len(corrected), len(ok)),
           "corrected_features_count": {},
           "auc_difference_mean": float(diffs.mean()), "auc_difference_ci95_bootstrap": [float(lo), float(hi)],
           "verdict": "removal shown harmful" if hi < 0 else "not shown",
           "uncorrected_max_move_max": max(float(r["uncorrected_max_move"]) for r in ok),
           "crossing_breach_seeds": [r["seed"] for r in corrected if r.get("crossing_breaches")]}
    for r in corrected:
        for f in r["corrected_features"].split("; "):
            res["corrected_features_count"][f] = res["corrected_features_count"].get(f, 0) + 1
    with open(os.path.join(out_dir, "results.json"), "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
