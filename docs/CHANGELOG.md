# 📋 BiasClean Toolkit - Changelog

All notable changes to the BiasClean Toolkit will be documented in this file. The project adheres to [Semantic Versioning](https://semver.org).

> **Note on this update:** versions 3.1.0 through 3.6.9 below were consolidated from the pipeline's own internal changelog (embedded in `biasclean_v3_5_1_terminal.py`) and from two internal validation reports — *Phase 1: Consolidation & Regression Testing* and *BiasClean External Validation in Justice Domain (Phase 2)* — both dated 2026-07-30. Exact release dates for the individual 3.1.x–3.5.x versions were not available at the time of that update; only year is shown. Versions 3.7.1 through 3.10.0 below were similarly consolidated from Phase 3 (independent benchmark vs. AIF360/Aequitas) and Phase 3.5 (fairness-hardening workstreams A/B/C) validation records. Version 3.10.1 documents Phase 4's first completed workstream (dependency pinning), 3.10.2 documents the second (Dockerfile/reproducible environment), 3.10.3 documents the third (structured logging), and 3.10.4 documents the fourth and final (malformed-input handling). If you have the original dates, they should be added here. Versions 3.10.1 to 3.10.4 were issued twice: the entries below describe Phase 4's workstreams, while the pipeline's own header uses the same four numbers for Phase 5 fixes (3.10.1 removed target-column auto-detection; 3.10.2 matched camelCase and PascalCase column names; 3.10.3 added Finance-only SocioeconomicStatus keywords; 3.10.4 used the p-value to rank candidate columns). Both histories are kept as issued; nothing is renumbered.

## [Unreleased]

### 📝 Documentation
- Defect labels corrected (labels only; the pipeline's behaviour is unchanged): R26 is D22, not D20, and R27 and R28 are D23, not D21. The behaviour specification already gives D20 to R22 and D21 to R23. The v3.11.12 and v3.11.13 archives keep the old labels.

## [3.11.13] - 2026-12-21 (behaviour specification, step 6)

### 🔧 Fixed
- R27 (D23): no deployment verdict. The console and `report.pdf` showed "DEPLOY" and "Recommended: Yes" beside a Yellow "REVIEW REQUIRED", with a score (90/60/20), confidence and risk level set by the traffic-light colour, not measured: the audit's `proceed` flag, which only lets the run go on to the correction step, was copied into `deployment_decision.recommended`. Both now state the outcome (corrected, declined or blocked; audit only in Audit-Only mode) beside the traffic light and its reasons, and say that the decision to use the data rests with a person. `audit_trail.json` no longer has `deployment_decision`; `audit` holds the decision. The unused `generate_governance_report` ("APPROVED FOR DEPLOYMENT") is removed. Tests R27a–c.
- R28 (D23): files are described as written. One list at the end of the run names the files the run wrote, `run_<timestamp>.log` included, and describes `corrected_dataset.csv` as written: the original rows plus `sample_weight`, resampled rows under a legacy method, or an unchanged copy of the input. A blocked run had listed "corrected_dataset.csv - Rebalanced dataset" although none was written. The SVM-era lines "BiasClean-only mitigation" and "Reason: Using rebalanced predictions directly" give way to one line naming the data delivered. Tests R28a–b.
- Phase 9 (saving results) prints its heading; the console went from Phase 8 to Phase 10. Test P9a.

### ✅ Validation
- On the 12 batch datasets, both modes, 3.11.13 gives the same scores, decisions and corrected files as 3.11.12 on each platform: the only differences are the version and the removed `deployment_decision` (24 runs, Mac and Docker). The Mac and Docker differ only in the solvers' iteration counts. 61 rule tests pass on the Mac.

## [3.11.12+validation.2] - 2026-12-19 (paper release; pipeline unchanged)

### ✨ Added
- `validation/results/v3.11.12/earlier_forms/`: the outputs behind the earlier-form numbers in the TTS paper and its Supplementary Table S7 (3.11.9 known-answer runs, 3.11.9 Audit-First audit trails of the four corrected datasets, and the benchmark on 3.11.7, 3.11.9 and 3.11.10), copied unchanged, with a README and `earlier_forms.py`, which recounts the crossings (K1: 99 seeds, 204 crossings, 121 at 0.5 points; public datasets: 20).

## [3.11.12+validation.1] - 2026-12-18 (paper release; pipeline unchanged)

### ✨ Added
- `validation/bias_curve.py` (test A: bias-size curve), `validation/decline_removal.py` (test B: decline on evidence removed in the test only), `validation/phase3_joint.py` and `validation/control_joint.py` (test C: joint Kamiran-Calders reweighing), `validation/outcome_coding.py` (test D: outcome-coding swap and an Aequitas-only measure). First uploaded in commit fd5c111.
- `validation/results/v3.11.12/`: every result behind the TTS paper and its supplementary tables S1-S6, re-run on 3.11.12 on macOS, with a README.

### ✅ Validation
- The pipeline file is unchanged (SHA-256 610ba52f...). On 3.11.12 the known-answer, fault-injection, control, benchmark and batch runs reproduce the values first obtained on 3.11.10 and 3.11.11. Tests A to C give the same decisions on macOS and Linux.

## [3.11.12] - 2026-12-17 (behaviour specification, step 6)

### 🔧 Fixed
- R26 (D22): tied lowest groups are named by rule. The reversal check named the lowest group after correction with `min()`, so groups within the solver's precision of each other were separated by arithmetic noise. On Communities and Crime in Legacy mode three Region groups ended within 2e-8 of each other, and `disadvantaged_after` read '42' on the Mac and '55' in Docker. The same noise could change the decision: rule (a) asks whether the lowest group started at or above the overall rate, so a tie that mixes groups that started above and below it gave a different answer for each order (test R26a failed on 3.11.11). Groups within 1e-5 (the R4 solver's precision on rates, as in R13) of the lowest rate are now tied; `disadvantaged_after` is the first tied group by name, `disadvantaged_after_tied` lists them, and rule (a) applies if any tied group started at or above the overall rate. Tests R26a–c.

### 🔧 Changed
- `validation/run_batch.py` 1.3.0: agreement rule 3. A value whose name ends in `_pct` is a percentage and is compared as the rate it stands for (divided by 100), so the tolerance means the same for 5.41 per cent as for 0.0541. The 3.11.11 native-vs-Docker check had reported COMPAS `worst_group_improvement_pct` (5.40979 against 5.41040) beyond 1e-4; as a rate it is 6e-6, inside the solver's precision. Tests in `tests/test_rules.py`.

### ✅ Validation
- On the 12 batch datasets, both modes, 3.11.12 gives the same scores, decisions and corrected files as 3.11.11 (the same SHA-256 on each platform). `audit_trail.json` gains `disadvantaged_after_tied`, and the label changes where groups tie (Communities Legacy Region, COMPAS Ethnicity). The Mac and Docker agree within 1e-4 on every number apart from the solvers' iteration counts. The delivery check passed in all 24 runs. 55 rule tests pass on the Mac.

## [3.11.11] - 2026-12-16 (behaviour specification, step 6)

### 🔧 Fixed
- R25: the delivery check (the rebuilt fuse). The R5 fuse looked only at the features in the solve and at groups of 50 rows or more, ignored every group that was not corrected and the missing-value group, and stopped looking once it had excluded every feature, so a defect in the solver could reach the delivered weights unseen (`validation/test_r25.py`, faults b to e: 100 of 100 seeds delivered a violation). Once the weights are final, every group of every mapped feature, the missing-value group and groups under 50 rows included, is now recomputed from the table with plain grouping, independent of the solver. A corrected group may not end past the overall rate; an uncorrected group may not end past it, or further from it than it started (tolerance 0.01 points). If every violation traces to an included feature, that feature is withdrawn and the problem is solved again; if any violation cannot be traced to an included feature, the whole correction is withdrawn (weights = 1). Weights that fail the check are never delivered.

### ✨ Added
- `audit_trail.json` gains `delivery_check`.
- `validation/test_r25.py` (T1 fault injection, T2 retrospective, T3 no false alarms) and rule test R25a.

### ✅ Validation
- On the 12 batch datasets, both modes, 3.11.11 gives the same scores, intervals and verdicts as 3.11.10, and the corrected files are identical (same SHA-256).

## [3.11.10] - 2026-12-15 (behaviour specification, step 6)

### 🔧 Fixed
- R24: groups not corrected never cross. R4 let a group that was not corrected end up to 0.5 points on the other side of the overall rate, or 0.5 points further from it, and the minimum-change solver used that room: in the known-answer experiment (`validation/known_answer.py`, run ka_3119) 99 of 100 K1 seeds had such a crossing, 122 of 204 at exactly 0.5 points. A group that is not corrected now ends no further from the overall rate than it started and never past it; only the solver's residual remains. Corrected groups keep R4's rule. Test R24a.
- On the 12 batch datasets the fuse excluded nothing; final scores, corrected AUCs and corrected files change in the ten corrected runs only (COMPAS, NIJ, studentInfo, ACS; Communities and Heart in Legacy).

## [3.11.9] - 2026-12-15 (behaviour specification, step 6)

### 🔧 Fixed
- R21 (D19): "corrected" means a group was corrected. `weights.corrected_features` listed every feature in the joint solve, including features none of whose groups was corrected (Gender in ACS, COMPAS and studentInfo; Ethnicity and DisabilityStatus in NIJ). It now lists only the features with at least one corrected group; the other features in the solve are listed in a new field, `weights.held_features` (their groups kept within R5's limits, none corrected). Both keep the solve's order. The reference classifier re-solves with both lists, so no number changes. Tests R21a–b. On the 12 batch datasets, both modes, native and Docker, every field and delivered file equals 3.11.8 apart from the version and these two lists.

## [3.11.8] - 2026-12-14 (behaviour specification, step 6)

### 🔧 Fixed
- R20 (D18): only what ran is reported. The SVM stage withdrawn by R9 still left traces in every run: a stage named `svm` in `stage_bias_scores` that copied the rebalanced score, an `svm_gate` block, `after_svm` entries in `reversal_checks`, and SVM stage names in the console. These are removed; `svm_enforcement` is now exactly `{"withdrawn": true, "requested": true or false, "applied": false}`, and the console names no SVM stage apart from R9's withdrawal line when SVM is requested. Tests R20a–c. Every delivered file, score, AUC and decision on the 12 batch datasets is unchanged.

### 🔧 Changed
- `templates/biasclean_v3_render.html` and `biasclean_server.py`: the web form no longer offers SVM (no option, text or setting); the page's version labels read v3.11.8.

## [3.11.7] - 2026-12-14 (behaviour specification, step 6)

### 🔧 Fixed
- R19 (D17): a fit counts only when its solver reports convergence. On North Carolina (20.3 million rows) each fold's reference classifier stopped at R14's limit of 1,000 iterations, and its AUC was still reported. Every logistic regression (the reference classifier and the legacy Preferential Sampling ranker) now has an iteration limit of 15,000, scipy's own limit on function evaluations, and counts only when L-BFGS-B reports convergence. A reference model that does not converge is not measured, naming the fold and the solver's message; a ranker that does not converge falls back to uniform-random selection, with the message in the rebalance log. Each fold records each model's iterations and solver message. Tests R19a–d. No fit on the 12 batch datasets raised a warning at 1,000 iterations, so their results are unchanged apart from the new fields.

### 🔧 Changed
- `requirements-dev.txt`: the `aequitas==0.42.0` pin is withdrawn. Aequitas 1.1.0, the Phase 3 judge, needs Python 3.10–3.13 and runs in its own venv. `aif360==0.6.1` stays and installs beside `requirements.txt` without changing any pin.

### ✨ Added
- `validation/phase3_benchmark.py` 1.0.0: the Phase 3 benchmark protocol approved on 14 Dec 2026. BiasClean and AIF360 deliver training weights, the R11 reference classifier is trained with each, and Aequitas 1.1.0 judges the same unweighted held-out rows in every arm.

## [3.11.6] - 2026-12-14 (behaviour specification, step 6)

### 🔧 Fixed
- R18 (D16): a group's weighted rate is the exactly rounded sum of w·y over the exactly rounded sum of w (`math.fsum`; Shewchuk 1997), so it no longer depends on the BLAS library, the processor, the row order or the memory layout. Found when three fields (ACS, NIJ) moved by up to 1.1e-16 between 3.11.4 and 3.11.5 on the Mac. Test R18. Delivered files, weights, decisions and traffic lights unchanged.

## [3.11.5] - 2026-12-14 (behaviour specification, step 6)

### 🔧 Fixed
- R17 (D15): peak memory grows with the rows times the columns the analysis uses, not with the file's width. North Carolina (20.3 million rows, 29 columns) needed an estimated 80 GB against the Mac's 36 GB. The file is now read one parser block at a time, in four passes, and the delivered file is written chunk by chunk; every column takes the type a whole-file read gives it. Legacy reweighing and Preferential Sampling keep their results but are not bound by R17. Tests R17a–d. Batch results identical to 3.11.4 apart from the version.

## [3.11.4] - 2026-12-14 (behaviour specification, step 6)

### 🔧 Fixed
- R16 (D14): the target must hold both outcomes, each in at least 50 rows, or the run stops before any analysis, naming the counts. Found when Oklahoma City's `citation_issued`, TRUE on all 945,107 rows, ended YELLOW with a score of 0.0. Tests R16a–c. Batch results unchanged apart from the version.

## [3.11.3] - 2026-12-14 (behaviour specification, step 6)

### 🔧 Fixed
- R15 (D13): a fold's threshold never sits on a block of tied training scores. When the quantile lies within 1e-9 (relative) of such a block, the threshold is the midpoint between it and the next block above. Found by the native-vs-Docker check (ACS per-group TPR up to 0.0045 apart). Test R15. Thresholds move in ACS, COMPAS, OpenIntro and studentInfo, and ACS per-group original TPRs by at most 0.008; AUCs, scores, weights, delivered files and decisions unchanged.

## [3.11.2] - 2026-12-14 (behaviour specification, step 6)

### 🔧 Fixed
- R13 (D11): deviations within the R4 solver's precision (1e-5) of the largest are tied; the worst group is the first tied group by name, and every tied group is listed. Found when floating-point noise chose the worst group differently on the Mac and in Docker (Heart Gender, Communities Ethnicity). Tests R13a–b.
- R14 (D12): every logistic regression runs to tol 1e-10. scikit-learn's default (1e-4) stopped Communities' reference classifier early, so 1e-7 noise in the weights moved fold AUCs by 1.5e-4. Test R14. AUCs move by at most 4.3e-4 (Heart Legacy); no verdict changes. 3.11.7 (R19) later found that this tolerance practically never decides.

## [3.11.1] - 2026-12-14 (behaviour specification, step 6)

### 🔧 Fixed
- R12 (D10): `corrected_dataset.csv` is the user's own data. It is built from the input itself, taking only row positions and `sample_weight` from the correction, so continuous Age and SES are no longer replaced by their bands, yes/no targets keep their labels, and decimals keep their last digit (every CSV is read with `float_precision="round_trip"`). Tests R12a–c. Only the delivered file changes.

## [3.11.0] - 2026-12-14 (behaviour specification release)

Each change is a written rule with a test in `tests/test_rules.py` that failed on the 3.10.10 baseline (commit 8c92444) for the reason the rule states; every difference in the batch output is explained in the specification's records.

### 🔧 Changed
- R1, R2: protected columns are mapped by name and values only, never by their link to the outcome. Legitimate predictors (criminal history, clinical factors, qualifications, firm size, campaign resources) are no longer mapped; among several candidates the choice is by data quality, and the runners-up are reported.
- R3, R8: groups of 50 rows or more are corrected, groups of 10–49 measured and reported, and groups under 10 named as too small to measure; every group not corrected is listed with its reason in `report.pdf` and `audit_trail.json`.
- R4, R5, R6: all features are corrected in one step by row weights closest to 1 (entropy balancing); the output keeps every original row and adds a `sample_weight` column. A reversal is a crossing of the overall rate, never a change of the lowest group's name; the fuse excludes one feature at a time and reports any drift.
- R7: each disparity is measured around the overall rate, corrected for sampling noise (Lum, Zhang and Bower 2022), with a bootstrap 95% interval.
- R9: the SVM stage is withdrawn; `enable_svm=True` gives the SVM-off run and is recorded as withdrawn. 3.10.10's SVM results are reproducible from commit 8c92444.
- R10: Audit-First is the reference mode for validation.

### ✨ Added
- R11: each run reports the cross-validated AUC of a fixed reference classifier before and after correction, with per-group TPR and FPR.
- `tests/test_rules.py` (one test per rule) and `validation/run_batch.py` (12 datasets, Audit-First and Legacy).

## [3.10.10] - 2026 (Phase 5)

### 🔧 Fixed
- Report-narrative rounding bug: "Why this recommendation" always displayed an SVM-stage-rejected score as unchanged ("from X to X") regardless of its true magnitude, because the field it read is deliberately overwritten back to the pre-SVM value on rejection (existing, correct v3.6.2 behavior for the delivered result, but wrong for describing what SVM actually produced before being rejected). Fixed via a new, never-overwritten `raw_svm_bias_score` key that preserves the true value for narrative purposes alone. Confirmed via Heart Disease (Docker): `post_svm_bias_score` mirroring pre-SVM on rejection is the correct by-design behavior, not a second bug.

## [3.10.9] - 2026 (Phase 5)

### 🔧 Fixed
- Hiring's SocioeconomicStatus keyword list incorrectly matched `years_experience` — a job-relevant qualification, not a genuine socioeconomic-status proxy. Removed; Hiring's SES mapping reverts cleanly to its correct 2-feature baseline.

## [3.10.8] - 2026 (Phase 5)

### 🔧 Fixed
- `self.results` never included a `features` key at either construction site, so `report.pdf`'s mapping-conflict/winner-naming logic (added in 3.10.4) and the p-value transparency addition (added in 3.10.6) both silently received an empty dict and never actually fired in any delivered report.pdf for any Phase 5 dataset — `audit_trail.json` was unaffected, since it builds its own separate features dict. Found during HMDA re-validation. Fixed by populating `features` at both sites from the same `feature_map` data already used elsewhere. Verified against HMDA's real mapping data: winner now correctly names `derived_race`, and the p-value line correctly surfaces `derived_ethnicity`'s own significance (p=6.215e-94).

## [3.10.6] - [3.10.7] - 2026 (Phase 5)
*(Eight post-Phase-5 open items, shipped together across these two versions; individual item numbers below refer to that shared list.)*

### 🔧 Fixed
- Item 9: the "Why this recommendation" reversal-reporting loop listed every SVM-stage reversal as actionable regardless of whether the SVM validation gate had rejected the result — Governance showed 6 "(after SVM)" bullets even though the delivered result used the rebalanced stage. Fixed to skip SVM-stage reversal entries once the gate has rejected them.
- Item 10: features excluded/reverted by the rebalance-stage fuse dropped out of reversal-checking entirely, even though the dataset's row composition still shifts from other features' resampling — Governance's excluded Age drifted -9.6% as an uncaught side effect. Fixed via a post-hoc diagnostic pass that re-checks every excluded feature for drift after rebalancing settles (visibility only — never re-excludes or re-reverts).
- Item 5: Tier 2's flat 0.75 confidence cap now scales upward with statistical strength once a p-value is known (p<0.001: +0.06, p<0.01: +0.04, p<0.05: +0.02), capped at 0.81 — below Tier 1's 0.85 floor, so a strong Tier-2 match can now clear the default 80% auto-approval threshold without a manual override.

### 🔧 Changed
- Item 6: `validate_protected_attribute()`'s exclusion list now includes `"__outcome__"`, closing a dead-but-misleading code path that ran a nonsensical validation call against non-target outcome-pattern matches.
- Item 4: two keyword gaps closed — Finance/German Credit's `ForeignWorker` now recognized by MigrationStatus (Finance-scoped); Education/studentInfo's `imd_band` (UK deprivation index) now recognized by SocioeconomicStatus (Education-scoped).
- Item 8: Census/ACS PUMS variable codes (AGEP, RAC1P, PINCP, POVPIP, PUMA, CIT, NATIVITY, DIS) added at the universal Tier-1 level; ST and HISP deliberately excluded (real collision risk / would recreate Item 3 under a new name).
- Item 3: mapping-tie reporting now surfaces the losing candidate's own individually-tested p-value alongside the winner, for transparency (Ethnicity/Hispanic-origin remain one slot, per Hamid's no-new-feature policy).

## [3.10.5] - 2026 (Phase 5)

### 🔧 Fixed
- Rebalance-stage fuse: any feature whose rebalancing reverses the disadvantaged group is now excluded and reverted, with remaining features redone from scratch — replacing the previous flag-only behavior that disclosed a reversal without preventing it.
- Continuous protected-attribute bucketing: raw/near-continuous Age or SocioeconomicStatus columns are now quantile-bucketed (max 4 bins, min bin size 50) before validation. An initial silent failure was root-caused to an average-density heuristic that looked healthy on skewed real income data despite hundreds of near-empty groups; fixed by checking the real minimum observed group size directly. Confirmed on Governance (income cleanly bucketed into 4 ranges, fuse exclusions reduced from 3 to 2, composite improved 0.2036→0.1310, +35.7%) and, as a bonus cross-domain confirmation, on German Credit's AgeInYears.

## [3.10.4] - 2026 (Phase 4)

### 🔧 Fixed
- Graceful malformed-input handling (Workstream G), following an audit pass across the pipeline's dtype/data-shape assumptions rather than a fix for a single reported incident. Two real gaps found and fixed:
  - A protected attribute column that's entirely missing (no non-missing values overlapping with the target) previously passed validation with only a generic warning — `value_counts().min()` on the resulting empty Series silently returns `NaN`, and `NaN < 50` evaluates `False`, so the small-group-size check never fired, and auto-approval only blocks on validation errors, never warnings. A column with zero usable data could therefore be silently auto-approved and produce a silent no-op during rebalancing. Now raises a specific, blocking error naming the column and target instead.
  - **A user-specified `target_column` that doesn't exist in the dataset was silently falling through to auto-detection and picking a *different* column instead** — directly contradicting this exact code path's own comment ("no silent substitution when someone has told us exactly what they want"). A typo'd or missing column name would previously produce a complete-looking report auditing bias against a column the user never asked for, with nothing indicating anything had gone differently than requested. Now fails immediately with a clear error naming the missing column and previewing the dataset's actual columns.
- Validated against four synthetic test cases (a fully-null protected column, a nonexistent target column, a 3+-class target column, and normal well-formed data) confirming each fails clearly and specifically — or, for the well-formed case, doesn't fail at all — with no regressions. Further validated on real data: COMPAS and Communities & Crime both reproduced their exact on-record `bias_scores` in Docker, confirming both fixes are correctly inert on well-formed input.
- This completes Phase 4 in full: all four workstreams (D: dependency pinning, E: Dockerfile, F: structured logging, G: malformed-input handling) shipped, cross-verified against the established datasets, native and containerized.

## [3.10.3] - 2026 (Phase 4)

### 🔧 Changed
- Structured logging (Workstream F): every `print()` call inside the pipeline's own diagnostic output (feature mapping, constraint validation, rebalancing, SVM enforcement, safeguards, gates, reporting — 261 calls total) replaced with Python's `logging` module, mapped to severity by content rather than mechanically: phase progress banners → `INFO`, safeguard/gate/reversal/mapping-tie warnings → `WARNING`, the pipeline's own top-level failure handler → `ERROR`. No message's wording changed anywhere — only how and where each is emitted. The interactive CLI's menus and prompts, and the sample-dataset generators, are left as plain `print()`/`input()` since they're direct user-interface text, not diagnostic output.
- Console output is unchanged in appearance and destination (explicitly targets stdout, matching `print()`'s original behavior — Python's default log handler targets stderr, which would otherwise have silently broken anyone piping console output). A fresh timestamped file (`biasclean_results/run_<timestamp>.log`) is now attached automatically at the start of every run, capturing every level with a timestamp, alongside `audit_trail.json` and `report.pdf` — satisfying the SOP's requirement for a permanent, filterable record without shell redirection.
- Validated: COMPAS and Communities & Crime both re-run in native venv and in the rebuilt Docker image (`biasclean:3.10.2`) — 4 runs total, all reproducing their exact on-record `bias_scores`, with log files correctly capturing WARNING-level entries (tied-outcome-candidate ambiguity, validation-gate rejections, mapping ties) alongside routine INFO progress.

## [3.10.2] - 2026 (Phase 4)

### 🔧 Changed
- Dockerfile (Workstream E): reproducible environment pinned to `python:3.9.6-slim`, with `requirements.txt` copied in as an early cacheable layer so code-only changes don't force a dependency re-resolve. Real datasets are not baked into the image — they're mounted as Docker volumes at runtime instead, since the North Carolina dataset alone is 4.87GB. The pipeline's existing interactive terminal prompt is preserved as the entrypoint (`docker run -it`); no non-interactive CLI mode was added, per a deliberate scope decision for this workstream. A `.dockerignore` keeps the build context lean.
- Validated: all 5 established datasets re-run inside the built container (`biasclean:3.10.1`) reproduced their on-record `bias_scores` exactly — Communities & Crime (0.0734→0.0268), COMPAS (0.0949→0.0521, correctly rejecting the SVM stage on an Ethnicity reversal), Oklahoma City (0.0003, unchanged, near-null signal), NIJ (0.0468, unchanged, correctly below threshold), and North Carolina (0.0670→0.0314, all three documented reversals — Ethnicity, Region, Age — and the Gender worst-group regression reproduced exactly).
- North Carolina's scale (20,286,645 rows) required Docker Desktop's memory allocation to be raised well above its default (from 8GB up to ~30GB on a 36GB-RAM machine) before the container could hold the loaded DataFrame without being OOM-killed; SVM fairness enforcement must stay disabled for this dataset in any environment, consistent with its existing memory-exhaustion constraint documented since Phase 1/2.

## [3.10.1] - 2026 (Phase 4)

### 🔧 Changed
- Dependency pinning (Workstream D): `requirements.txt` converted from `>=` version bounds to exact `==` pins for all 17 pipeline runtime dependencies, using the versions confirmed working in the project's own venv. `aequitas==0.42.0` and `aif360==0.6.1` — used only for this project's own benchmarking/validation work, never a pipeline runtime dependency — moved to a new `requirements-dev.txt`, along with the documented `aequitas`/`xhtml2pdf` version tension (aequitas 1.0.0 pulls in `fairgbm`, which crashes on Apple Silicon; aequitas 0.42.0's own declared `xhtml2pdf==0.2.2` dependency conflicts with the pipeline's required `xhtml2pdf==0.2.17` — accepted, not a bug).
- Validated: a fresh install into a clean venv from the pinned `requirements.txt` resolved every package to its exact intended version with no resolver errors — catching, in the process, that the *previous* unpinned bounds would have silently resolved `reportlab` to an untested `5.0.0` (vs. the confirmed-working `4.5.1`) and `svglib` to an untested `2.1.0` (vs. `2.0.2`), exactly the kind of drift this workstream exists to prevent. A subsequent Communities & Crime re-run in the clean venv reproduced the on-record `bias_scores` exactly (0.0734 → 0.0268, 1,994/1,994 records retained).

## [3.10.0] - 2026 (Phase 3.5)

### 🔄 Changed
- Phase 3.5 integration: `dual_criteria_significant` (Workstream B) wired in as an additional signal alongside the worst-group safeguard (Workstream A) — every `worst_group_regressions` entry now also carries `dual_criteria_significant_final`. Console warning states inline which case applies. Does not replace or alter `requires_mitigation`'s existing composite pre-check. Verified at real NC Gender scale; no regressions across all 5 datasets. This completes Phase 3.5 (Workstreams A, B, and C, all cross-verified together).

## [3.9.2] - 2026 (Phase 3.5)

### ✨ Added
- `effect_size_floor` (default 0.8, four-fifths rule — Feldman et al. 2015) added to Workstream B's statistical-significance check, producing `practically_significant` and `dual_criteria_significant` fields alongside v3.9.1's CI-based significance. Corrects the large-sample false-positive Workstream B's first half surfaced on Oklahoma City (near-null Ethnicity/Gender gaps no longer misflagged as significant purely due to n=945,107). Real disclosed finding: NIJ's Ethnicity and DisabilityStatus are CI-significant but fail the practical floor despite being treated as mitigation-eligible today — a genuine policy question, not a neutral tightening.

## [3.9.1] - 2026 (Phase 3.5)

### ✨ Added
- Sample-size-aware statistical significance (Workstream B, part 1): log relative-risk confidence interval (Katz method), grounded in Besse et al. 2018 (arXiv:1807.06362). Every feature gains `ci_significance_initial`/`final` (reference_group, worst_group, ratio, ci_lower, ci_upper, ci_excludes_parity). Reporting-only — does not change any mitigation decision. Verified on real NIJ and Oklahoma City data; surfaced a known large-sample limitation later addressed by v3.9.2's effect-size floor.

## [3.9.0] - 2026 (Phase 3.5)

### ✨ Added
- Worst-group safeguard (Workstream A), warn-only. Fires when a feature's worst-group deviation worsens >10% relatively, or starts under the 0.05 near-null floor and widens at all. Runs once after the full pipeline sequence completes; new `worst_group_regressions` audit_trail field (empty when nothing triggers). Motivated by North Carolina's Gender finding, where mean improvement masked a real worst-group regression invisible until Phase 3's independent Aequitas benchmark surfaced it. Verified across all 5 datasets: correctly empty on COMPAS/C&C/NIJ/OK City, correctly fires on NC Gender and Age, correctly does not fire on NC Region despite a group-identity reversal (confirms this check answers a magnitude question distinct from the existing reversal check).

## [3.8.0] - 2026 (Phase 3.5)

### ✨ Added
- Dual worst-group + mean reporting (Workstream C). New `worst_group_initial`/`final`, `worst_group_deviation_initial`/`final`, and `worst_group_improvement_pct` audit_trail fields, computed alongside (never replacing) the existing CV-based disparity fields. Extends bug #6's post-SVM recompute fix to the new fields. Verified on synthetic NC-shaped data and a real Communities & Crime run; no regressions.

## [3.7.4] - 2026 (Phase 3)

### 🔧 Fixed
- **Bug #8:** when multiple outcome-pattern columns tied at the same top confidence for target auto-detection, one was silently selected (stable sort, column order) with no visibility a tie existed. Visibility fix only — selection logic unchanged: console now prints all tied candidates before announcing the winner, and audit_trail.json gains a `tied_outcome_candidates` field. Verified `is_recid` still selected on COMPAS; composite score matches the 0.0948 baseline exactly.

## [3.7.3] - 2026 (Phase 3)

### 🔧 Fixed
- **Bug #7:** `corrected_dataset.csv`'s exported target column remained frozen at its pre-SVM value — a third manifestation of bug #6's root cause. Fixed in `_save_results` by copying `svm_fair_target` into the named target column before export. Test: `test_csv_export_v3_7_3.py`, both cases pass.

## [3.7.2] - 2026 (Phase 3)

### 🔧 Fixed
- **Bug #6:** `report.pdf` and `audit_trail.json`'s per-feature numbers froze at their pre-SVM snapshot whenever SVM ran and changed the result — only the composite `bias_scores.final` tracked SVM's real effect. Root cause: SVM's true output lives in `svm_fair_target`, never merged into `final_target`. Found on Communities & Crime. Fixed via `effective_final_target` logic that recomputes validation post-SVM. Test: `test_svm_final_disparities_v3_7_2.py`, 2 cases pass.

## [3.6.9] - 2026 (Phase 2)

### 🔧 Fixed
- Cardinality guard on protected-feature auto-approval. A near-unique-per-row column (e.g. a free-text location field with hundreds of thousands of distinct values) could be auto-approved as a protected feature and win a mapping tie against a genuinely categorical column, causing both a wrong result and, at large scale, a multi-hour runtime stall computing statistics across hundreds of thousands of near-singleton groups. `auto_approve_high_confidence` now rejects any candidate whose group count exceeds `total_records / 50` (derived from the pipeline's existing 50-sample group-size floor) before that computation ever runs.
- Found on, and verified against, Oklahoma City traffic stops (945,107 rows) during Phase 2 external validation.

## [3.6.8] - 2026 (Phase 2)

### 🔧 Fixed
- Target-column coverage guard. A column could satisfy "exactly two distinct values" while having almost no actual data behind them (observed: 2 non-null rows out of 66,662) and still be accepted as a valid binary target, producing a NaN-scored report that otherwise looked complete. `coerce_binary_target` now requires the smaller class to have at least 50 samples, enforced uniformly across all three of its code paths (boolean, already-clean 0/1, and generic two-value mapping).

## [3.6.7] - 2026 (Phase 2)

### 🔧 Fixed
- Protected-feature mapping tie-break. When multiple columns mapped to the same protected feature, selection was a blind "last approved column wins" overwrite that ignored both mapping confidence and each candidate's own validation statistics. Added `_select_best_column_per_feature`, which prefers a candidate with no small-group-size warning, then higher confidence, then first-encountered for genuine ties.
- Found on UCI Communities & Crime (county incorrectly beating state for Region) and, per the 3.6.5→3.6.6 entry below, previously observed on Oklahoma City.

## [3.6.6] - 2026 (Phase 2, pre-dates this validation round)

### 🔧 Fixed
- `report.pdf` compared a group to itself when every group's outcome rate was exactly tied (a "no variation" case), instead of reporting that there was no gap to compare.

## [3.6.5] - 2026 (Phase 2, pre-dates this validation round)

### 🔧 Fixed
- `report.pdf`'s plain-language summary described a narrowing disparity using "widened" wording in some cases; corrected to match the actual direction of change.

## [3.6.4] - 2026 (Phase 2, pre-dates this validation round)

### 🔧 Fixed
- `bias_scores.final` could report as 0 instead of `initial_bias_score` when mitigation was correctly skipped (composite score under threshold), rather than correctly carrying the initial score forward unchanged.

## [3.6.3] - 2026 (Phase 2, pre-dates this validation round)

### 🔧 Fixed
- Target auto-detection picked a supervision-violation flag over the actual recidivism label on real NIJ Recidivism Challenge data. Fixed via pattern-specificity confidence decay so a specific pattern (`recid`) outranks a more generic one (`violat`) when multiple outcome-like columns are candidates.
- Known residual limitation, not fixed: when multiple columns match the identical pattern (e.g. four different `Recidivism_*` columns), selection still falls back to file order — confirmed still open during Phase 2's NIJ re-validation.

## [3.6.2] - 2026 (Phase 2, pre-dates this validation round)

### 🔧 Fixed
- `svm_enforcement.post_svm_bias_score` kept showing a rejected classifier's own score after the validation gate had already discarded it and fallen back to the rebalanced-stage result, so this one field disagreed with everything else in the same report. Found by a regression check that had never actually been able to run before this validation round (it imported from a module name that no longer existed).

## [3.6.1] - 2026 (Phase 1)

### 🔧 Fixed
- `report.pdf` displayed a fake "Score: 0/100" deployment verdict for runs (e.g. Legacy mode) that never computed a deployment score at all — the console renderer correctly guarded against this, but the HTML/PDF template didn't, and defaulted `.get(key, 0)` calls rendered as if they were real results.

## [3.6.0] - 2026 (Phase 1)

### 🔧 Fixed
- Target leakage through sibling outcome-encoding columns. SVM enforcement reported implausible 100.0% validation accuracy on a real 20.3-million-row dataset; root cause was multiple columns encoding the same underlying decision as the target, none of which matched any existing name-based leakage pattern. Added a statistical, name-independent leakage check: any low-cardinality column whose majority class alone predicts the target with ≥98% purity is now excluded as a near-perfect proxy, regardless of its name.

## [3.5.1] - 2026 (Phase 1)

### 🔧 Fixed
- `report.pdf`'s "Why this recommendation" section used the same alarming "overcorrection" wording for a reversal the fairness regulator had already classified as near-parity noise (below that feature's own disparity threshold), contradicting the machine-readable verdict one section above it. Report text now reflects the regulator's own materiality judgment.

## [3.5.0] - 2026 (Phase 1) — Production hardening

### ✨ Added
- Explicit degenerate-classifier detection: the validation gate now rejects outright if a classifier collapses to predicting a single class for every row, rather than relying on this being caught by accident via reversal tie-breaking.
- A pre-flight check skips SVM training with a clear reason if zero usable predictor columns remain after exclusions, instead of crashing or training on nothing meaningful.

### 🔧 Fixed
- A column named exactly `id` (no underscore) was never excluded from SVM training features due to a substring-only exclusion rule.
- When several raw columns mapped to the same protected feature (e.g. `dob`, `age`, and `age_cat` all → Age), only one was ever excluded from the classifier's feature set — every other alias reached the model as an ordinary predictor. All approved-mapped raw columns are now excluded, not just one per feature.

## [3.4.0] - 2026 (Phase 1) — The Fairness Regulator

### ✨ Added
- Proactive overcorrection prevention ("the thermostat"). `_max_correction_without_crossing()` caps any rebalancing correction at the population mean, so it can no longer overshoot past parity into reversing which group is disadvantaged — the way a thermostat cuts the heat at its setpoint rather than overshooting into overheating. Every time it engages, it's logged in `rebalance_log`'s `regulator_capped` list.
- Reactive reversal gate ("the fuse"). A `rebalance_gate` block flags, rather than silently accepts or auto-reverts, any reversal that gets through despite the proactive cap.
- Automated reversal detection distinct from magnitude tracking: `reversal_checks` now records the disadvantaged group before and after mitigation, so a gap narrowing toward zero and a gap overshooting past zero are no longer indistinguishable.
- Found on real COMPAS data: rebalancing alone flipped the Age feature's disadvantaged group from the oldest to the youngest bracket.

## [3.3.1] - 2026 (Phase 1)

### 🔄 Changed
- Default `rebalance_method` changed from Preferential Sampling to Reweighing, based on a direct comparison on real COMPAS data (61.7% disparity reduction vs. 29.8% for Preferential Sampling from the same starting point). Preferential Sampling remains available as an explicit opt-in.

## [3.3.0] - 2026 (Phase 1) — "Smart SVM"

### ✨ Added
- SVM fairness enforcement rebuilt on fairlearn's `ExponentiatedGradient` (Agarwal, Beygelzimer, Dudík, Langford & Wallach, *A Reductions Approach to Fair Classification*, ICML 2018), trained subject to an explicit `equalized_odds` fairness constraint (Hardt, Price & Srebro, NeurIPS 2016) by default — rather than optimizing for accuracy alone and hoping the result happened to be fair.
- A mandatory validation gate rejects any classifier-stage result that makes the composite score worse than the pre-classifier baseline, or introduces a new group reversal, and falls back to the rebalanced result instead.

## [3.2.2] - 2026 (Phase 1)

### 🔧 Fixed
- Major: `bias_scores.final` was computed on a different, non-comparable scale than `bias_scores.initial` whenever SVM enforcement ran, inflating the reported magnitude by roughly 2.2x on real COMPAS data. The direction of every SVM finding from this period remained correct (independently confirmed via raw group-rate comparisons); only the specific numbers shown were wrong.

## [3.2.1] - 2026 (Phase 1)

### 🔧 Fixed
- Five user-facing console banners were hardcoded version strings never wired to `__version__`, so terminal output could show a stale version number regardless of the pipeline's actual version.

## [3.2.0] - 2026 (Phase 1)

### 🔄 Changed
- Rebalancing changed from uniform-random resampling to Preferential Sampling (Kamiran & Calders, *Data preprocessing techniques for classification without discrimination*, Knowledge and Information Systems, 2012): rows nearest the decision boundary are corrected first, rather than a uniform-random pick.

### ✨ Added
- A hard minimum-group-size floor (50 samples) before any group is eligible for automatic rebalancing, reusing the same threshold already used for the pipeline's own "small group size" warnings.

## [3.1.3] - 2026 (Phase 1)

### 🔧 Fixed
- SVM enforcement's worsened-fairness finding was correctly captured in the machine-readable audit trail but never surfaced in `report.pdf`'s plain-language "Why this recommendation" section.

## [3.1.2] - 2026 (Phase 1)

### 🔧 Fixed
- When SVM fairness enforcement made bias measurably worse than the rebalancing stage, the top-level `bias_scores.final` kept showing the better-looking pre-SVM number, hiding the regression. Found on real COMPAS data: true final bias score was 0.464 (worse than the original unmitigated 0.095) while the report showed "+31% improvement."
- Added an explicit `svm_enforcement` block (`pre_svm_bias_score`, `post_svm_bias_score`, `worsened_fairness`) to the machine-readable output.

## [3.1.1] - 2026 (Phase 1)

### 🔧 Fixed
- Target auto-detection could silently pick a meaningless bookkeeping column (e.g. a train/test split flag) as the target instead of the real outcome column, when the real column's name only matched an outcome pattern as a word-stem. Found on the NIJ Recidivism Challenge dataset, where this had produced a false "no bias found" result from auditing train/test split assignment rather than recidivism.

## [3.1.0] - 2026 (Phase 1) — Reporting consolidation

### 🔄 Changed
- Output consolidated from 14 scattered files down to three: `report.pdf`, `corrected_dataset.csv`, and one merged `audit_trail.json`.
- PDF engine switched from WeasyPrint to xhtml2pdf (pure Python — no native OS-level rendering dependencies).

### ✨ Added
- `_detect_mapping_conflicts` surfaces when multiple columns tie for the same protected feature or outcome variable, since resolution (by column position, not confidence) is otherwise silent.

## [3.0] - 2026-01-30

### 🚀 Production-Ready Audit-First Fairness Pipeline

Governance-Aware Architecture with Traffic Light System - This release introduces a revolutionary audit-first architecture with traffic light governance, providing clear deployment recommendations (🟢🟡🔴) before any bias mitigation is applied.

### ✨ Major Innovations

**Audit-First Architecture**
- 🚦 Traffic light governance system: Pre-mitigation safety checks with clear recommendations
- 🔍 Pre-mitigation audit: Comprehensive data quality and baseline fairness assessment
- ⚠️ Vulnerable subgroup detection: Identifies at-risk groups before intervention
- 🛡️ Conditional mitigation: Only proceeds if audit approves (GREEN/YELLOW lights)
- 📊 Governance-aware workflow: Decision support for responsible deployment

**Multi-Domain Production Support**
- 🏛️ 7 supported domains: Justice, Healthcare, Finance, Hiring, Education, Business, Governance
- ⚖️ Domain-specific weights: UK regulatory priorities (Equality Act 2010) baked in
- 🎯 Jurisdiction-ready configurations: Adaptable weights for different legal contexts
- 📈 Empirically validated thresholds: v2.7 thresholds applied across all domains

**User-Centric Design**
- 🎨 Interactive interface for non-technical users with guided CSV upload
- 📝 No-code operation: Full functionality without programming expertise
- 🚀 Quick audit mode: Instant fairness diagnosis without mitigation
- 🔧 Three operating modes: Audit-first (recommended), Audit-only, Legacy (v2.7 behavior)

### 📊 System Enhancements

**Production Readiness**
- ✅ 100% production code: No test code, no Colab dependencies
- 📦 Single-file distribution: 181KB, 4,420 lines, 11 classes, 80 functions
- 🔧 Standard dependencies only: pandas, numpy, scipy, scikit-learn, matplotlib, seaborn
- 🧪 Comprehensive validation: Tested across 5 real-world datasets
- 🎯 Backward compatibility: Legacy mode provides exact v2.7 behavior

**Enhanced Reporting**
- 📄 Multi-format outputs: CSV, JSON, HTML reports, PNG visualizations
- 🎨 Professional dashboards: Visual reports with traffic light recommendations
- 📊 Executive summaries: Key metrics for decision-makers
- 🔍 Detailed analytics: Per-feature fairness, stage-wise tracking, trade-off detection

**Safety & Governance**
- 🛡️ Harm prevention: Blocks mitigation if critical issues detected (RED light)
- 👁️ Transparency: Clear rationale for all traffic light decisions
- 📋 Audit trails: Complete documentation of audit findings
- 🤝 Human-in-the-loop: Expert review required for YELLOW light scenarios

### 📈 Validation Results

**Cross-Domain Empirical Testing**
- ⚖️ COMPAS (Justice): 7,214 records - Traffic lights accurate, thresholds correct
- 🏥 MIMIC-IV (Healthcare): Clinical data - All features functional
- 💰 German Credit (Finance): 1,000 records - No regressions from v2.7
- 🎓 OULAD (Education): 32,593 records - Harm detection working
- 👔 Resume Callback (Hiring): Real job applications - All weights validated

**Performance Metrics**
- ✅ 100% accurate traffic light assignment: No false positives/negatives
- 🔄 All v2.7 thresholds correctly applied: Maintains empirical rigor
- 🚫 0 functional regressions: All v2.7 capabilities preserved
- 🎯 Complete backward compatibility: Legacy mode for comparison studies

### 🛠️ Technical Improvements

**Core Pipeline Enhancements**
- 🔄 SVM control: Opt-in SVM fairness enforcement (default: OFF for safety)
- ⚙️ Configurable thresholds: Adjustable governance parameters
- 🎯 Auto-approve threshold: 80% confidence for feature mapping
- 📊 Enhanced monitoring: Stage-wise attribution tracking preserved

**Documentation & Support**
- 📚 Complete documentation: 11KB README with ethical considerations
- 🚀 Quick start guide: 30-second start for all user types
- 🎯 Production checklist: Deployment guidance for organizations
- 📞 Support structure: Email support, future GitHub issues

## [2.7] - 2026-01-22

### 🚀 Enhanced Monitoring & Attribution System

Feature-Level Bias Tracking with Statistical Confidence - This release introduces comprehensive feature-level bias tracking across deployment stages with statistical confidence intervals and deployment decision scoring.

### ✨ New Features

**Enhanced Monitoring & Attribution**
- 🔍 Feature-level bias tracking across A/B/C deployment stages
- 📊 Group outcome rates per protected group per stage
- 📈 Bootstrap statistical confidence intervals for all metrics
- 🎯 Sampling attribution tracking with sample origin tracing
- ⚖️ Deployment decision engine with multi-criteria scoring
- 💾 6 enhanced export files in `/v27_exports/` directory

**Technical Improvements**
- 🔧 Fixed weight-prioritized rebalancing implementation
- 🧹 Deduplicated class definitions for cleaner architecture
- 📐 Fixed statistical confidence calculator execution order
- ✅ Added missing helper methods for enhanced functionality
- 🔄 Updated all version references to v2.7

### 📊 System Enhancements

**Stage-Aware Monitoring**
- 📈 Three-stage progression tracking: A (baseline) → B (intervention) → C (deployment)
- 🔍 Group-specific outcome analysis for each protected attribute
- 📊 Statistical significance validation with confidence bounds
- 🎯 Sample provenance tracking from origin through transformations

**Deployment Decision Support**
- ⚖️ Multi-criteria scoring engine for go/no-go decisions
- 📈 Threshold-based evaluation across fairness, performance, and compliance
- 🔄 Dynamic weight adjustment based on domain requirements
- 📋 Audit-ready decision documentation with rationale tracking

**Export & Reporting**
- 💾 Enhanced export system with 6 comprehensive file types
- 📄 Stage-comparison reports showing progression across A/B/C
- 📊 Statistical confidence visualizations with interval displays
- 🔍 Attribution analysis showing source of improvements/deteriorations

## [2.6] - 2026-01-20

### 🚀 Enhanced Monitoring & Trade-off Analysis Breakthrough

Hiring Domain Validation with Compensatory Pattern Detection - This release introduces an advanced monitoring system with trade-off analysis and weight-adjusted attribution, achieving 36.7% fairness improvement on Hiring dataset (4,870 records) with detailed compensation pattern analysis.

### ✨ Major Innovations

**Enhanced Monitoring System**
- 📊 StageScoreTracker with progression monitoring tracking bias score through pipeline stages
- ⚖️ Trade-off analysis revealing feature interaction relationships (e.g., Ethnicity ↔ Gender correlation: -1.000)
- 🎯 Weight-adjusted attribution calculations showing stage-specific contributions
- 🔍 Compensatory pattern detection identifying net vs. gross improvement dynamics
- 📈 Enhanced reporting with detailed breakdown of improvements and deteriorations

**Hiring Domain Validation Excellence**
- 🏆 36.7% overall bias reduction (0.2128 → 0.1348) on real Hiring dataset
- ✅ 100.0% data retention (4,870 records preserved)
- 📊 Ethnicity improvement: 93.8% (0.1990 → 0.0124) - critical for hiring fairness
- 🔍 SVM stage contributes 100% of weighted improvement with 74.5% validation accuracy
- ⚠️ Compensatory pattern detected (ratio: 1.53) with Gender deterioration (-220.2%) offset by Ethnicity gains

**Technical Advancements**
- 🔄 Backward compatibility maintained with v2.5 pipeline architecture
- 🧪 All modifications tested and working across 10-phase pipeline
- 📋 Enhanced reporting with executive summaries and detailed analytics
- 🎯 Weight-proportional analysis respecting domain importance hierarchies

### 🔧 Technical Implementation

**Monitoring System Architecture**
- ✅ EnhancedStageScoreTracker with stage progression tracking
- 📈 Three-stage bias score monitoring: Initial → Rebalancing → SVM
- 🔄 Feature-level progression tracking for each protected attribute
- 📊 Contribution analysis separating rebalancing vs. SVM effects

**Trade-off & Compensation Analysis**
- ⚖️ Feature interaction detection with correlation analysis
- 📉 Compensatory pattern metrics: Net improvement, Gross improvement, Gross deterioration
- 🎯 Weight-adjusted stage attribution showing proportional contributions
- 🔍 Deterioration flagging for features showing negative movement

**Hiring Domain Validation**
- 📊 OpenIntro resume dataset (4,870 records, 30 columns)
- 🎯 Target: `received_callback` (8.0% positive rate)
- 🔍 Features analyzed: Ethnicity (weight: 0.25), Gender (weight: 0.20)
- 📈 Statistical significance: Ethnicity p=0.000048 (significant), Gender p=0.381562 (not significant)

### 📊 Validation Results (Hiring Domain)

**Overall Fairness Improvement**
- Composite Bias Score: 36.7% reduction (0.2128 → 0.1348)
- Data Retention: 100.0% (4,870 → 4,870 records)
- SVM Validation Accuracy: 74.5%
- Full Dataset Accuracy: 79.5%
- Positive Prediction Rate: 24.9%
- Group Disparity: 0.012

**Stage-Specific Contributions**
- Rebalancing Stage: 0.0% of total improvement
- SVM Stage: 100.0% of total improvement
- Weight-Adjusted Attribution: SVM contributes 100.0% of weighted improvement

**Feature-Level Analysis**
- 🎯 Ethnicity (weight: 0.25): 93.8% improvement (0.1990 → 0.0124)
- ⚠️ Gender (weight: 0.20): 220.2% deterioration (0.0553 → 0.1770)
- 📊 Compensation Ratio: 1.53 (Net: 0.0648, Gross Improvement: 0.1866, Gross Deterioration: 0.1217)

**Trade-off Analysis**
- 🔄 Ethnicity ↔ Gender: Strong trade-off detected (correlation: -1.000)
- ⚖️ Compensatory Pattern: Ethnicity gains offset Gender deterioration
- 📈 Net Positive Outcome: Overall improvement despite feature-level trade-offs

### 🎯 Key Findings

**Hiring Domain Insights**
- 🎯 Ethnicity is primary fairness concern in hiring (93.8% improvement possible)
- ⚖️ Trade-offs are inevitable between protected attributes
- 📊 SVM enforcement crucial for hiring fairness (100% of weighted improvement)
- 🔍 Compensatory patterns reveal complex fairness dynamics

**Monitoring System Value**
- 📈 Stage-level tracking essential for understanding improvement sources
- ⚖️ Trade-off analysis prevents misleading single-metric optimization
- 🎯 Weight-adjusted attribution respects domain importance hierarchies
- 🔍 Compensation detection identifies when gains mask deteriorations

## [2.5] - 2025-12-30

### 🚀 SVM-Integrated Fairness Optimization Breakthrough

Integrated Pipeline with Leakage Prevention - This release introduces a groundbreaking integrated fairness pipeline combining hierarchical bias mitigation with leakage-aware SVM training, achieving 42.1% validated fairness improvement on COMPAS with independent FDK audit.

### ✨ Major Innovations

**SVM-Integrated Fairness Pipeline**
- 🔗 Integrated bias mitigation and fairness enforcement in a single governance-aware pipeline
- 🛡️ Leakage-proof SVM training based on margin optimization with strict feature exclusion
- 🎯 Feature governance enforcement preventing protected-attribute leakage and outcome proxies
- 📊 Independent FDK validation across 34 fairness metrics (group, error, robustness, causal)

**Performance Excellence**
- 🏆 42.1% composite fairness improvement (0.10934 → 0.06333) on COMPAS
- ✅ 100% error rate difference reduction (0.19819 → 0.00000)
- 📈 71.5% worst group accuracy improvement (0.58306 → 1.00000)
- 🔍 Leakage-safe accuracy normalization (56–65% ethical range)
- ⚖️ Outperforms sequential pipeline (42.1% vs 41.4% improvement)

**Governance & Auditability**
- 📋 Governance-aware optimization flow with constrained model access
- 🔍 Strict feature exclusion rules for temporal artefacts and post-decision proxies
- 📄 Audit-ready methodology preserving methodological integrity
- 👁️ Human oversight design surfacing disparate impact for review

### 🔧 Technical Implementation

**Pipeline Architecture**
- ✅ BiasClean v2.5 integrated pipeline with hierarchical feature mapping
- 🎯 Weight-prioritized mitigation (justice domain: ethnicity weight = 0.25)
- 🔗 Leakage-aware SVM integration preventing accuracy inflation
- 📊 Fairness Diagnostic Kit (FDK) for independent multi-metric validation

**Validation Framework**
- 📈 34 fairness metrics across group fairness, error parity, robustness, causal dimensions
- 🧪 COMPAS dataset validation under standard justice-domain assumptions
- ✅ Decision threshold T=7 consistent with prior COMPAS analyses
- 🔍 Statistical parity trade-off analysis documented and explained

### 📊 Validation Results (FDK Audited)

**COMPAS Fairness Improvement (v2.5 vs Baseline)**
- Composite Bias Score: 42.1% reduction (0.10934 → 0.06333)
- Statistical Parity Difference: -57.2% (0.13431 → 0.21111) trade-off noted
- Disparate Impact Ratio: 65.4% improvement (0.39560 → 0.65455)
- Worst Group Accuracy: 71.5% improvement (0.58306 → 1.00000)
- Error Rate Difference: 100% reduction (0.19819 → 0.00000)
- Equalized Odds Difference: 100% reduction (0.07353 → 0.00000)

**Key Findings**
- 🎯 Leakage prevention critical for credible fairness evaluation
- ⚖️ Accuracy-fairness trade-off properly bounded (56–65% ethical range)
- 🔍 Feature governance essential to prevent proxy exploitation
- 📊 Statistical parity degradation persists (known metric trade-off)

## [2.4.1] - 2025-12-17

### 📊 Enhanced Visualization & Reporting

Professional Report Generation - Flask-based pipeline producing publication-ready HTML and PDF reports with comprehensive statistical visualizations and evidence-based validation metrics.

### ✨ New Features

**Advanced Reporting System**
- 📄 Dual-format output: Professional HTML and PDF report generation
- 📊 Statistical dashboards: Executive summary with key metrics (bias reduction %, data retention, significant biases)
- 📈 Visual analytics: Disparity comparison charts, fairness improvement graphs, data integrity visualizations
- 🎨 Professional styling: Clean, branded interface with BiasClean v2.4 identity
- 📋 Comprehensive logging: 218-line execution pipeline with phase-by-phase tracking
- ⚡ Session management: Unique session IDs with timestamped report generation

**Technical Implementation**
- 🌐 Flask web pipeline with automated report compilation
- 📊 Weight-prioritized tables: Feature-level breakdown with domain weights and p-values
- 🔍 Detailed bias mitigation logs: SMOTE synthesis tracking, sample removal/addition counts
- 📈 Interactive visualizations: PNG exports for disparity_comparison, fairness_improvements, data_integrity
- 💾 Artifact management: Organized output directory (`biasclean_results/`) with all deliverables

### 📊 Report Features Validated

**COMPAS Justice Domain Demonstration**
- ✅ Executive Summary: 28.1% bias reduction, 101.4% retention, 3 significant biases
- ✅ Statistical Analysis: P-value validation tables with significance indicators
- ✅ Mitigation Actions: Feature-specific rebalancing with SMOTE synthesis details
- ✅ Pipeline Execution: Complete 10-phase workflow documentation

*[Previous versions remain unchanged...]*

---

## 🔜 Upcoming Releases

### [Unreleased]
- No further Phase 4 items pending — all four workstreams (D/E/F/G) are complete as of 3.10.4.

### [3.1.0] Advanced Traffic Light Optimization
- 🎯 Dynamic threshold adaptation based on deployment context
- 📊 Multi-jurisdiction support with auto-detection of regulatory frameworks
- 🔄 Real-time monitoring integration for continuous fairness assessment
- 🤖 Automated compliance reporting for audit trail generation
- 🏢 Enterprise deployment packages with support SLAs

### [3.2.0] Explainable Fairness & Causal Analysis
- 🔍 Causal fairness attribution distinguishing correlation from causation
- 📈 Counterfactual fairness analysis what-if scenarios for protected attributes
- 🎯 Interpretable trade-off explanations in plain language
- 📊 Longitudinal fairness tracking across multiple deployment cycles
- 🤝 Stakeholder communication tools for affected community engagement

---

**BiasClean Toolkit** - Professional Grade Bias Mitigation
Production Release: v3.0 with Audit-First Architecture & Traffic Light Governance
