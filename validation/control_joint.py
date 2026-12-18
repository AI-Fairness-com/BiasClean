"""Test C, K4 control: joint Kamiran-Calders reweighing over the combination
of all three mapped features (race x sex x age_cat), seeds 1-100. Descriptive:
seeds with any group crossing the overall rate; the Asian group's weighted
rate; the largest movement of any group; cells with no positive outcome
(which reweighing cannot raise)."""
import json, os, sys, tempfile, statistics
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import control_arm as ca  # noqa
import numpy as np

def main(out):
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        for seed in range(1, 101):
            df, digest = ca.make_k4(seed, tmp)
            cells = (df["race"].astype(str) + "|" + df["sex"].astype(str) + "|" + df["age_cat"].astype(str)).values
            w = ca.reweighing_weights(cells, df[ca.TARGET].values)
            ca.CORRECTED_COLUMN = None
            r = ca.read_run(df, w)
            y = df[ca.TARGET].values
            zero_cells = sorted({c for c in set(cells) if y[cells == c].sum() == 0})
            asian = [g for g in r["groups"] if g["feature"] == "Ethnicity" and g["group"] == "Asian"][0]
            runs.append({"seed": seed, "crossings": len(r["crossings"]),
                         "crossing_groups": [f'{c["feature"]}={c["group"]} {c["rate_initial"]:.4f}->{c["rate_final"]:.4f}' for c in r["crossings"]],
                         "asian_initial": asian["rate_initial"], "asian_final": asian["rate_final"],
                         "max_movement": max(g["movement"] for g in r["groups"]),
                         "zero_positive_cells": len(zero_cells)})
    k = sum(1 for x in runs if x["crossings"])
    s = {"seeds_with_crossing": k, "wilson95": ca.wilson(k, 100),
         "asian_final_median": statistics.median(x["asian_final"] for x in runs),
         "asian_initial_median": statistics.median(x["asian_initial"] for x in runs),
         "max_movement_median": statistics.median(x["max_movement"] for x in runs),
         "zero_positive_cells_median": statistics.median(x["zero_positive_cells"] for x in runs),
         "script_sha256": ca.sha256_file(os.path.abspath(__file__))}
    json.dump({"summary": s, "runs": runs}, open(os.path.join(out, "results.json"), "w"), indent=2)
    print(json.dumps(s, indent=2)); print(runs[0])

if __name__ == "__main__":
    main(sys.argv[1])
