"""Test D: post-hoc checks (added after the results; reported as such).

1. Outcome coding. `flip` writes a copy of every dataset in datasets.json
   with the two target values swapped (blank stays blank). Run
   validation/run_batch.py once on the original data root and once on the
   flipped root, then `compare` lists, per dataset, the composite and the
   decision (corrected / declined / blocked) under each coding.
2. Aequitas-only measure. `aequitas` reads judge.csv of a Phase 3 benchmark
   folder and gives, per dataset and arm, the mean over features of the mean
   |predicted-positive-rate ratio - 1| over groups of 10 or more records with
   a defined ratio (Aequitas 1.1.0 ratio to the largest group). No estimator
   of the implementation is used.

Usage (repo folder, pipeline venv):
    python3 validation/outcome_coding.py flip --out FLIPPED_ROOT
    python3 validation/run_batch.py --label orig --modes audit_first
    python3 validation/run_batch.py --label flip --modes audit_first --data-root FLIPPED_ROOT
    python3 validation/outcome_coding.py compare ORIG_BATCH_FOLDER FLIP_BATCH_FOLDER
    python3 validation/outcome_coding.py aequitas BENCHMARK_FOLDER
"""
import argparse, csv, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
D_VERSION = "1.0.0"
MISSING = "__missing__"


def flip(a):
    import pandas as pd
    s = json.load(open(a.settings))
    for d in s["datasets"]:
        src = os.path.join(a.data_root, d["file"])
        sep = ";" if d["id"] == "bank" else ","
        df = pd.read_csv(src, dtype=str, keep_default_na=False, sep=sep)
        t = d["target"]
        u = sorted(set(df[t]) - {""})
        if len(u) != 2:
            raise SystemExit("%s: target %s has values %s, not two" % (d["id"], t, u))
        df[t] = df[t].map({u[0]: u[1], u[1]: u[0], "": ""})
        out = os.path.join(a.out, d["file"])
        os.makedirs(os.path.dirname(out), exist_ok=True)
        df.to_csv(out, index=False, sep=sep)
        print("%-12s %s: %s <-> %s" % (d["id"], t, u[0], u[1]))


def _decisions(folder):
    path = glob.glob(os.path.join(folder, "*.csv"))
    rows = {}
    for p in path:
        for r in csv.DictReader(open(p)):
            if "dataset" not in r:
                continue
            blocked = r.get("traffic_light") == "RED"
            dec = "blocked" if blocked else ("corrected" if r.get("mitigated") == "True" else "declined")
            rows[r["dataset"]] = (float(r["initial_score"]) if r.get("initial_score") else None, dec)
    return rows


def compare(a):
    o, f = _decisions(a.orig), _decisions(a.flipped)
    print("%-12s %10s %-10s %10s %-10s %s" % ("dataset", "orig", "decision", "flipped", "decision", "changed"))
    out = []
    for k in sorted(o):
        (s0, d0), (s1, d1) = o[k], f.get(k, (None, "missing"))
        out.append({"dataset": k, "composite_orig": s0, "decision_orig": d0,
                    "composite_flipped": s1, "decision_flipped": d1, "changed": d0 != d1})
        print("%-12s %10.4f %-10s %10s %-10s %s" % (k, s0, d0, "%.4f" % s1 if s1 is not None else "-", d1,
                                                  "YES" if d0 != d1 else ""))
    json.dump({"d_version": D_VERSION, "rows": out}, open(os.path.join(a.flipped, "coding_compare.json"), "w"), indent=2)


def aequitas(a):
    res = {}
    for jp in sorted(glob.glob(os.path.join(a.folder, "*", "judge.csv"))):
        name = os.path.basename(os.path.dirname(jp))
        by = {}
        for r in csv.DictReader(open(jp)):
            if r["group"] == MISSING or int(r["group_size"]) < 10 or r["pprev_ratio"] == "":
                continue
            by.setdefault((r["arm"], r["feature"]), []).append(abs(float(r["pprev_ratio"]) - 1.0))
        arms = sorted({k[0] for k in by})
        feats = sorted({k[1] for k in by if all((arm, k[1]) in by for arm in ("baseline", "biasclean"))})
        res[name] = {}
        for arm in arms:
            vals = [sum(by[(arm, f)]) / len(by[(arm, f)]) for f in feats if (arm, f) in by]
            res[name][arm] = sum(vals) / len(vals) if vals else None
        print(name, {k: round(v, 4) for k, v in res[name].items() if v is not None})
    json.dump({"d_version": D_VERSION, "measure": "mean |pprev ratio - 1|, groups >= 10", "datasets": res},
              open(os.path.join(a.folder, "aequitas_only.json"), "w"), indent=2)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("flip"); p.add_argument("--out", required=True)
    p.add_argument("--settings", default=os.path.join(HERE, "datasets.json"))
    p.add_argument("--data-root", default=os.path.join(REPO, "data", "real_datasets"))
    c = sub.add_parser("compare"); c.add_argument("orig"); c.add_argument("flipped")
    q = sub.add_parser("aequitas"); q.add_argument("folder")
    a = ap.parse_args()
    {"flip": flip, "compare": compare, "aequitas": aequitas}[a.cmd](a)


if __name__ == "__main__":
    main()
