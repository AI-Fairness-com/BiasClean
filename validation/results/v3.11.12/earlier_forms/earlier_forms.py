#!/usr/bin/env python3
"""Recount the earlier-form crossings reported in Supplementary Table S7.

Known-answer cases (3.11.9): reads known_answer/runs.csv and counts, per case,
the seeds with a crossing, the crossings, and those exactly 0.5 points past the
overall rate, from the crossing_breaches column.

Public datasets (3.11.9, Audit-First): reads each audit_trail.json and counts
groups whose rate is on the other side of the overall rate after weighting
than before (a crossing), with the largest distance past the rate.

Usage: python3 earlier_forms.py <results/v3.11.9 folder>
Standard library only.
"""
import csv, json, re, sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")

print("Known-answer cases, 3.11.9")
rows = list(csv.DictReader(open(root / "known_answer" / "runs.csv")))
for case in ("K1", "K2", "K3"):
    r = [x for x in rows if x["case"] == case]
    hits = [re.findall(r"by ([0-9.]+)", x["crossing_breaches"] or "") for x in r]
    n = sum(len(h) for h in hits)
    seeds = sum(1 for h in hits if h)
    half = sum(1 for h in hits for v in h if abs(float(v) - 0.005) < 1e-9)
    corr = sum(1 for x in r if x["corrected_features"])
    print(f"  {case}: {len(r)} seeds, {corr} corrected, crossings in {seeds} seeds, "
          f"{n} crossings, {half} at exactly 0.5 points")

print("Public datasets, 3.11.9, Audit-First")
total = 0
for f in sorted(root.glob("public/*/audit_trail.json")):
    d = json.load(open(f))
    n, mx = 0, 0.0
    for v in d["features"].values():
        r = v.get("reference_rate")
        for g in v.get("groups") or []:
            if r is None or g.get("rate_final") is None:
                continue
            s0, s1 = g["rate_initial"] - r, g["rate_final"] - r
            if s0 * s1 < 0:
                n += 1
                mx = max(mx, abs(s1))
    total += n
    print(f"  {f.parent.name}: {n} crossings, largest {mx * 100:.2f} points")
print(f"  all: {total}")
