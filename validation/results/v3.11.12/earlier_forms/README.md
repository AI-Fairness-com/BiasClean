# Earlier forms of the implementation (Supplementary Table S7)

These are the outputs behind the earlier-form numbers in the paper and in
Supplementary Table S7. They were produced on macOS (Python 3.9.6, numpy 2.0.2,
pandas 2.3.3, aif360 0.6.1) before the released version 3.11.12. The files are
copied unchanged from the run folders; only summary outputs are included, and
weighted datasets, reports and logs are left out.

| Folder | Version | Run | Contents |
|---|---|---|---|
| v3.11.9/known_answer | 3.11.9 | 20261215_174359_ka_3119 | K1 to K3, seeds 1 to 100: runs.csv, results.json |
| v3.11.9/public | 3.11.9 | 20261215_095230_r21_native | Audit-First audit trails of the four corrected datasets; batch summary and manifest |
| benchmark/v3.11.7 | 3.11.7 | 20261214_225903_p3_3117 | Benchmark results |
| benchmark/v3.11.9 | 3.11.9 | 20261215_172127_p3_3119 | Benchmark results |
| benchmark/v3.11.10 | 3.11.10 | 20261215_183454_p3_31110 | Benchmark results |

Recount the crossings (standard library only):

    python3 earlier_forms.py v3.11.9

Expected output: K1 crossings in 99 seeds, 204 crossings, 121 at exactly 0.5
points; K2 none; K3 crossings in 98 seeds, 203 crossings, 126 at 0.5 points;
public datasets ACS 16, NIJ 3, studentInfo 1 (largest 0.24 points), COMPAS 0,
20 in all. The benchmark test (W = 2, p = 0.375) is in each results.json under
"test".

A crossing is a group whose outcome rate lies on the other side of the overall
rate after weighting than before.
