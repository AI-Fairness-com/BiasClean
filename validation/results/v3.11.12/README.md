# Validation results for BiasClean 3.11.12 (paper release)

Pipeline file `biasclean_v3_5_1_terminal.py`, SHA-256 `610ba52fe14be000c1c4aabb5f1eb427bda524a3095721a63ab0f1ca9fe90cc8`, unchanged since 3.11.12. All runs on macOS (arm64), Python 3.9.6, pandas 2.3.3, numpy 2.0.2, scikit-learn 1.6.1, aif360 0.6.1; judge stage aequitas 1.1.0. Each folder keeps the script's own `results.json` with its hashes.

| Folder | Script (validation/) | Supplementary table |
|---|---|---|
| known_answer_seeds_1-100, known_answer_seeds_101-200 | known_answer.py | S1 |
| fault_injection | test_r25.py t1 | S2 |
| fault_injection_earlier_form | test_r25.py t1 on the earlier check (3.11.10) | S2 |
| testA_bias_curve | bias_curve.py | S3 |
| testB_decline_removed, control_reweighing_k4, testC_k4_joint_control | decline_removal.py, control_arm.py, control_joint.py | S4 |
| benchmark, testC_benchmark_joint | phase3_benchmark.py, phase3_joint.py (+ outcome_coding.py aequitas) | S5 |
| testD_outcome_coding | outcome_coding.py flip/compare with run_batch.py | S6 |

Tests A to C were fixed before they ran; test D was added after the main results. Tests A to C were repeated on Linux with the same decisions, flags and counts; AUC values differed in the fifth decimal place.
