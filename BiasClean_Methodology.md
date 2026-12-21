# BiasClean™ Methodology: Safety, Security, and Evidence Base

**AI Fairness CIO — Hamid Tavakoli**
**Version documented: 3.11.13 · December 2026**

---

## Purpose

This document explains how BiasClean™ is designed to protect the people whose lives, jobs, income, liberty, and access to services may be shaped by decisions a dataset audited or de-biased with BiasClean goes on to inform. It is written for anyone who needs to trust that judgment before relying on it — deployers, auditors, affected communities, and regulators — not just engineers.

Version 3.11 was rebuilt against a written behaviour specification: 28 rules (R1–R28), each removing a diagnosed defect, each with a test that failed on the version before its fix (R10, which sets the validation mode, needs none), and each checked on 12 real datasets in Audit-First and Legacy modes, natively and in Docker (R22 and R23, which concern the web page and the server, are tested there instead). Every mechanism below is described as v3.11.13 runs it. Examples from the earlier Phase 1 and Phase 2 reports are kept where they explain why a safeguard exists. Where a limitation exists, it is stated plainly rather than omitted — a safety document that only lists what works is not one a careful reader should trust.

**What BiasClean corrects, and what it does not.** BiasClean equalises groups' outcome rates in the weighted data, not in a classifier's predictions. A model trained on the weighted data can still give groups unequal predicted rates, and can reverse their order: on the NIJ recidivism data the true rate falls from 0.720 (age 18–22) to 0.419 (48 or older), yet after reweighing a reference classifier predicted the older group's rate as the higher one. Any model trained on BiasClean's output must have its own predictions checked.

---

## The Two-Layer Safety Design: Thermostats and Fuses

BiasClean's mitigation safeguards follow one deliberate design principle, introduced in v3.4.0 and used as the organizing frame for this whole document:

> A **thermostat** is proactive — it continuously regulates a correction *before* it can go wrong, the same way a thermostat cuts the heat the instant a room reaches its setpoint rather than overshooting into overheating.
>
> A **fuse** is reactive — a last-resort check that trips and halts when something the thermostat couldn't see gets through anyway, flagging it for human review rather than either hiding it or guessing at a fix.

Neither layer cares which group ends up disadvantaged. Both trigger on the problem itself — bias is bias regardless of who it currently favors — and both are designed to fail toward caution: when in doubt, BiasClean flags for manual review rather than silently deciding on the user's behalf.

---

## The Thermostats (Proactive Safeguards)

### Joint correction that cannot overshoot (R4)
All features are corrected in one step. BiasClean finds one weight per row, as close to 1 as possible (entropy balancing: the weights with the smallest Kullback–Leibler divergence from equal weights), such that, for every feature at once, every group keeps its size; each correctable group whose rate lies beyond its feature's threshold moves towards the overall rate, to within 0.5 percentage points of its target and never past it; and no other group ends further from the overall rate than it started, or past it (R24; within 0.01 points, the tolerance of R5). Every original row is kept and a `sample_weight` column is added; no row is added or deleted. If no such weights exist, the blocking feature is reported and left uncorrected. **Why:** the earlier methods resampled rows one feature after another. A single correction could overshoot (on real COMPAS data it flipped the Age feature's disadvantaged group from the oldest bracket to the youngest), and correcting one feature moved the groups of features already corrected. Rounding weights into whole rows also broke the guarantees, so the correction is delivered as weights. Under R4 alone the solver used the 0.5-point allowance for other groups: in the known-answer experiment 99 of 100 seeds had an uncorrected group cross the overall rate (run ka_3119), and R24 closed it. **Result on v3.11.12:** in all 10 runs that correct (6 datasets across the two modes), no corrected group ended past the overall rate and no other group ended past it or further from it than it started; the delivery check (R25) passed in all 24 runs. As a share of rows, the effective sample size was lowest on Communities and Crime in Legacy mode (888 of 1,994 rows) and highest on studentInfo (31,958 of 32,593).

### Group eligibility and reporting (R3, R8)
Groups of 50 rows or more are correctable. Groups of 10 to 49 rows are measured and reported but never corrected, and groups under 10 rows are named as too small to measure. A rate computed on a handful of rows is not reliable evidence, and BiasClean does not correct on it. Every group that is not corrected is listed in `report.pdf` and `audit_trail.json` with its reason (below the floor, too small to measure, within its feature's threshold, or excluded by the fuse), and the plain-language headline compares correctable groups only. **Why:** before v3.11, groups under 10 rows were dropped from the score without being named, groups of exactly 50 rows were excluded, `report.pdf` never listed excluded groups, and the COMPAS headline compared two groups that were both below the floor (Native American, 18 rows, with Asian, 32). **Result on v3.11.12:** the COMPAS report names Asian (32 rows) and Native American (18 rows) as not corrected, below the floor; on Communities and Crime in Legacy mode, 31 state groups are listed as below the floor.

### Choosing protected columns without the outcome (R1, R2)
A column is mapped to a protected feature only by its name and values. No p-value, effect size or association with the outcome may raise its confidence, and domain keyword lists hold only terms that fit the Methodology Appendix's definitions (SocioeconomicStatus means deprivation; Region means postcode-linked inequality). Domain-specific matches are not accepted automatically: they are listed for the user to confirm. When several columns map to one feature, the choice uses data quality only (no small-group warning, then fewer groups below the floor, then higher confidence, then file order), and the runners-up are reported. **Why:** predicting the outcome is not evidence that a column is a protected characteristic. Before v3.11, mapping confidence rose with a column's association with the outcome, and the column with the lowest p-value won; on COMPAS this mapped `priors_count` as SocioeconomicStatus and `c_charge_degree` as Region, and the "corrected" SocioeconomicStatus gap fell from 35.6 points to 0.0. **Result on v3.11.12:** COMPAS maps only `sex`, `age` and `race`; on German Credit, four domain-specific matches (`SavingsAccountBonds`, `PresentEmploymentSince`, `Property`, `Job`) are listed for confirmation instead of being used.

### Cardinality guard on protected-feature selection
A column with as many distinct values as it has rows — a free-text location field, a raw identifier — is not a real category, and cannot be treated as one no matter how confidently its name matches a keyword pattern. BiasClean now rejects such columns before they can be selected as a protected feature. **Real example:** found in Phase 2 when a `location` field with 204,447 near-unique values across 945,107 real traffic-stop records was initially selected over a genuinely categorical column, corrupting the result and causing a multi-hour computation on statistically meaningless groups.

### Target-coverage guard (R16)
A column is not accepted as the outcome unless, after it is coded 0/1, it holds both values, each in at least 50 rows, whatever its type (true/false, 0/1 or two text values). Otherwise the run stops before any analysis and names the counts. The target must always be named by the user; it is never guessed. **Real example:** found in Phase 2 on an undocumented dataset where a column with only 2 real values out of 66,662 rows had been accepted as a target, producing a report that looked complete while measuring nothing. **Why R16 was needed:** the earlier check tested only the smallest class present, so a target with a single outcome passed it. Oklahoma City's `citation_issued` is TRUE on all 945,107 rows; it was accepted, every group rate was 1.0, the score was 0.0, and the audit was YELLOW with a recommendation to proceed. Such a target now stops the run (test R16a).

### Statistical, name-independent leakage detection
Rather than relying only on a list of known-risky column names, BiasClean directly checks whether any remaining column predicts the outcome with near-perfect purity (98%+) using its value alone — a strong signal that the column is a hidden encoding of the target itself, not a genuine predictor. **Real example:** this is what caught a North Carolina traffic-stop dataset where three columns turned out to be alternate encodings of the same decision as the target, none of which matched any name-based rule tuned on prior datasets.

---

## The Fuses (Reactive Safeguards)

### The reversal check and the fuse (R5, R6)
A reversal is actionable only among correctable groups: (a) a group that started at or above the overall rate ends as the lowest, with a gap at or above its feature's threshold, or (b) a corrected group's rate crosses the overall rate. Groups below the floor or left uncorrected cannot trigger it. If a reversal is found, the fuse excludes one feature (the one with the largest violation), solves again and repeats; every exclusion, and any drift of an excluded feature's rates, is reported. Under R4 the fuse is a final check, not the main mechanism, since the joint correction does not by itself produce a crossing. **Why:** a "reversal" used to mean any change in the name of the lowest group, so a group that was never corrected (below the floor, or already below the mean) became "lowest" once the others moved to the mean, and tripped the gate; North Carolina's age group 103 (10 rows) did so in Phase 2. The old fuse also excluded every flagged feature in the same round: on COMPAS (12 December 2026) it excluded both Ethnicity and Age, and the score stayed at 0.0906, with no correction. When several groups end within 1e-5 of the lowest rate (the solver's precision, as in R13), they are tied: the audit trail names the first by name as `disadvantaged_after`, lists all of them in `disadvantaged_after_tied`, and rule (a) applies if any of them started at or above the overall rate (R26), so arithmetic noise cannot change the answer. **Why:** on Communities and Crime in Legacy mode three Region groups ended within 2e-8 of each other, and the label read '42' on the Mac and '55' in Docker. **Result on v3.11.12:** the gate accepted the correction in all 10 runs that correct, with no feature excluded.

### The delivery check (R25)
The fuse above looked only at the features in the solve and at groups of 50 rows or more, ignored every group that was not corrected and the missing-value group, and stopped looking once it had excluded every feature, so a defect in the solver could reach the delivered weights unseen. Once the weights are final, the delivery check recomputes every group of every mapped feature, the missing-value group and groups under 50 rows included, from the table with plain grouping, independent of the solver. A corrected group may not end past the overall rate; an uncorrected group may not end past it, or further from it than it started (tolerance 0.01 points). If every violation traces to an included feature, that feature is withdrawn and the problem is solved again; if any violation cannot be traced to an included feature, the whole correction is withdrawn (weights = 1). Weights that fail the check are never delivered, and `audit_trail.json` records what was found and what was done (`delivery_check`). **Why:** in the fault-injection test (`validation/test_r25.py`, faults b to e), 100 of 100 seeds delivered a violation under the old fuse. **Result on v3.11.12:** the check passed in all 24 runs, with no violation and no feature withdrawn.

### The SVM stage, withdrawn (R9, R20)
Versions up to 3.10.10 could pass the corrected data to a fairness-constrained SVM (the reductions approach of Agarwal et al. 2018, through Fairlearn, around a support vector classifier), with its own validation gate and degenerate-classifier check. v3.11.0 withdrew it: its feature exclusion hard-coded COMPAS column names, on COMPAS it trained on one feature at about 52% accuracy, and it could not use the R4 weights. A request for it gives the same run as SVM off, and `audit_trail.json` records `svm_enforcement.withdrawn: true`; since v3.11.8 no other SVM field or stage name appears in the output (R20). The classifier evidence is now the reference classifier (R11, below). Earlier SVM results, including the gate's two rejections on COMPAS, can be reproduced from commit `8c92444`.

---

## The Evidence-Based Weighting Framework

BiasClean assigns different weight to different protected characteristics within each domain, reflecting that not every form of disadvantage carries equal structural weight in every context. This is not an arbitrary or purely statistical choice — it follows a documented, three-part evaluative framework:

- **Structural Inequality Weight (SIW)** — the degree of systemic impact a characteristic has within a domain
- **Evidence Strength Weight (ESW)** — the consistency and robustness of the national data supporting that impact
- **Policy & Legal Relevance Weight (PLW)** — alignment with equality legislation and regulatory priorities

Each of the seven fairness features below was scored against all three criteria and normalized so every domain's weights sum to 1.00:

| Feature | What it captures |
|---|---|
| Region | Postcode-linked opportunity and service inequality |
| Ethnicity | The strongest structural disparity across multiple domains |
| Age | Behavioural gradients affecting outcomes |
| Gender | Documented bias across hiring, health, and leadership |
| DisabilityStatus | A protected characteristic with consistent disadvantage |
| SocioeconomicStatus (SES) | A key driver of multi-domain deprivation |
| MigrationStatus | Affects service access, representation, and civic participation |

**Justice domain weights** (the domain validated in Phase 2): Ethnicity 0.25, SocioeconomicStatus 0.20, Region 0.15, Age 0.15, MigrationStatus 0.10, DisabilityStatus 0.10, Gender 0.05.

### ⚠️ This weighting is UK-specific — read this before applying it elsewhere

The evidence base behind these weights — ONS Census and labour market statistics, Ministry of Justice race and criminal justice system reports, NHS/MHRA/Public Health England disparity data, FCA and Bank of England lending fairness studies, Department for Education and Sutton Trust analyses, BEIS and British Business Bank inequality reports, Electoral Commission civic engagement data, and EHRC statutory guidance — reflects **United Kingdom** structural inequality patterns, and the Policy & Legal Relevance criterion is scored against the **Equality Act 2010** specifically.

This matters concretely: nine of the 12 batch datasets used to validate v3.11 are from the United States (one, OULAD studentInfo, is from the UK; German Credit and Bank Marketing are from Germany and Portugal), and so is North Carolina. Applying UK-derived weights to them means the *relative prioritization* across features — Ethnicity weighted more than four times as heavily as Gender for Justice, for instance — reflects UK evidence, not necessarily the evidence base or legal framework of the jurisdiction the data was actually drawn from.

**What this does and does not affect:** every safeguard described above — the caps, the floors, the gates, the leakage detection — operates on the *statistical relationship* between a protected feature and an outcome, independent of that feature's assigned weight. None of them are weakened by using UK-derived weights on non-UK data. What *is* affected is the **composite bias score** and any claim about which feature matters most in a given domain — those should be read as a considered UK default, not an evidence-matched assessment for every jurisdiction. Organizations deploying BiasClean outside the UK should treat the weighting as a reasonable, transparent starting point, and are encouraged to commission an equivalent evidence review for their own jurisdiction rather than assume the UK ordering transfers directly.

---

## Methodological Foundations

BiasClean's methods are not new inventions: v3.11 applies established, peer-reviewed methods, as stated below. Full references are at the end of this document.

### Measuring disparity (R7)
Each feature's disparity is measured around the overall outcome rate p, the same centre the correction targets, and corrected for sampling noise (Lum, Zhang and Bower 2022, equation 2, after Cochran 1954): Q = max(0, mean over groups of 10 or more rows of [(r_g − p)² − v_g]), and the disparity is √Q / p, capped at 1. Here r_g is group g's rate and v_g the estimated sampling variance of r_g − p, including p's own. On corrected data each row's weight is used, and the weights are treated as fixed. The 95% interval is the percentile bootstrap of Lum et al.'s double-corrected estimator (2022, section 5.3), with rows resampled within each group. The audit flags a feature when groups of 10 to 49 rows supply more than half of its corrected sum. The domain's weights combine the features into a composite score that keeps weights over all seven features, so a feature not found counts as zero: the composite compares results only within one dataset, never across datasets. **Why:** the earlier score was an unweighted coefficient of variation around the mean of the group rates, not around the overall rate the correction targets, and many small groups inflated it, the bias Lum et al. describe. **Result:** 40 groups of 30 rows with the same true rate give a disparity of 0.10 or less, with an interval starting at 0 (test R7c).

### Measuring the cost in accuracy (R11)
A fixed reference classifier (logistic regression, L2 penalty, C = 1; categorical predictors one-hot encoded, numeric ones median-filled and standardised) is trained on five stratified folds with a fixed seed, once on the original rows and once with `sample_weight`. The weights are solved again on each training fold, so they are learned on training data only (Kamiran and Calders 2012). Both models are scored on the same held-out original rows, unweighted. The cross-validated AUC is the mean of the fold AUCs, with a tied score counted as one half; its variance is the within-fold DeLong variance summed over the folds and divided by 25 (DeLong, DeLong and Clarke-Pearson 1988; LeDell, Petersen and van der Laan 2015), and the paired difference, corrected minus original, has its own interval from DeLong's contrast. For every correctable group, the true- and false-positive rates (Hardt, Price and Srebro 2016) carry Wilson 95% intervals (Brown, Cai and DasGupta 2001), at one threshold per fold, set so that the training fold's share of positive predictions equals its outcome rate (Kamiran and Calders 2012, assumption A3). Protected columns are never predictors. The user chooses the predictors from a list of eligible columns, judged by data quality only; a column that predicts the outcome almost perfectly stays on the list with a leakage warning, because leakage can be judged only with knowledge of the data (Kaufman, Rosset, Perlich and Stitelman 2012). Stated caveats: the interval covers the five fitted models, not the method in general (Bates, Hastie and Tibshirani 2024); datasets under 5,000 rows are flagged, because the interval may then be too narrow (LeDell et al. 2015, Table 1). **Why:** before v3.11 no run measured what a correction cost in accuracy, and the withdrawn SVM stage was the only classifier evidence. **Result:** see "Validated Track Record" below.

### Exact, reproducible results (R12–R15, R17–R21)
Each of these rules removes a defect found when the same run gave different results on the Mac and in Docker, or when a very large dataset was run.

- **The delivered file is the user's data (R12).** `corrected_dataset.csv` holds every input column, in the input's order, with each value and type as in the input file, plus `sample_weight` as the last column; working values (age and SES bands, the 0/1 target) never reach it, and every CSV is read with exact decimal parsing. **Why:** COMPAS's age 69 was delivered as "42-96" and `is_recid` 1 as 1.0, and 43,824 of HMDA's 180,056 probabilities were one unit off in the last digit.
- **Ties for the worst group are named by rule (R13).** Group deviations within 1e-5 of the largest are tied; the first by name is named, and all tied groups are listed. **Why:** R4 leaves corrected groups on the same bound, so the worst group was chosen by floating-point noise (Heart, Legacy, Gender: group 1.0 on the Mac, 0.0 in Docker).
- **Fits run to convergence (R14, R19).** Every logistic regression has tolerance 1e-10 and an iteration limit of 15,000, and counts only when L-BFGS-B reports convergence through its own tests (Zhu, Byrd, Lu and Nocedal 1997, section 3); a fit that does not converge is not measured, and the fold and the solver's message are named. **Why:** at scikit-learn's default tolerance, Communities and Crime's per-fold AUCs differed by 1.5e-4 between Mac and Docker, and on North Carolina every fold stopped at the earlier limit of 1,000 iterations. **Result:** all 150 fits on the 12 batch datasets converge on both platforms (at most 381 iterations), and North Carolina's five folds converge in 5,262 to 5,700 iterations.
- **A fold threshold never sits on a training score (R15).** When the fold's quantile falls on a block of tied scores, the threshold moves to the midpoint between that block and the next one above it, so rounding cannot decide how a test row is classed. **Why:** on ACS, up to 15 test rows per fold scored exactly the threshold, and a group's true-positive rate differed by up to 0.0045 between Mac and Docker.
- **Memory grows with the columns used, not with the file (R17).** Only the target, the protected columns and the chosen predictors are held in memory, and the delivered file is written chunk by chunk from the input. **Why:** North Carolina (20.3 million rows) needed about 80 GB at peak, against 36 GB of RAM. **Result:** it now runs, reference classifier included, with a peak of 12.4 GB.
- **Weighted rates are exactly rounded (R18).** A group's weighted rate is the exactly rounded sum of w·y over the exactly rounded sum of w (`math.fsum`; Shewchuk 1997), so it no longer depends on the processor, the BLAS library or the memory layout. **Why:** on Apple's Accelerate library the same dot product gave two different results over eight memory alignments.
- **Only what ran is reported (R20, R21).** No SVM field remains in the output, and `weights.corrected_features` lists only the features with at least one corrected group; the other features in the joint solve are listed in `weights.held_features`. **Why:** the list named features none of whose groups was corrected (Gender in ACS, COMPAS and studentInfo; Ethnicity and DisabilityStatus in NIJ).

**Result across platforms:** on the 12 batch datasets, in both modes, the Mac and Docker give the same mappings, groups and decisions and agree within 1e-4 on every number, apart from the solvers' iteration counts (a value above 1 is compared relative to its size, and a percentage as the rate it stands for: the runner's agreement rules 2 and 3).

### Reporting the outcome (R27, R28)
The console and `report.pdf` state the run's outcome (corrected, declined or blocked) beside the traffic light and its reasons, and give no deployment verdict: the decision to use the data, or a model trained on it, rests with a person. Every file the run wrote is listed and described as written, the run log included. **Why:** a Yellow run that requires review was shown as "DEPLOY" and "Recommended: Yes", with a score, confidence and risk level set by the traffic-light colour, not measured, and a blocked run listed a corrected file it never wrote.

### Legal grounding of the weights
The domain weighting framework's legal grounding is the Equality Act 2010 (c. 15), United Kingdom. https://www.legislation.gov.uk/ukpga/2010/15/contents

---

## Validated Track Record

BiasClean's mechanisms are not asserted correct: they are tested against real data and revised when real data finds a gap.

**How v3.11 was validated (R10).** Audit-First is the reference mode, and Legacy results are reported second. A batch runner with fixed settings per dataset (target, domain, modes and predictors, in `validation/datasets.json`) replaced hand-typed interactive runs. Before v3.11 every real-data run had used Legacy mode, and there was no test suite. Now 61 rule tests run on every change, and every difference in the batch output is explained in writing before a change is accepted.

**Results on v3.11.12 (Audit-First; v3.11.13 gives the same).** Of the 12 batch datasets, four are corrected: COMPAS (composite score 0.0797 to 0.0303), NIJ (0.0550 to 0.0223), studentInfo (0.0895 to 0.0119) and ACS (0.2766 to 0.0737). The accuracy cost is within noise on COMPAS (AUC difference −0.0022 to 0.0021) and studentInfo (−0.0007 to 0.0003), and measurable on NIJ (AUC 0.7015 to 0.6907; difference −0.0130 to −0.0085) and ACS (0.6638 to 0.6601; −0.0063 to −0.0012). Two are blocked RED: Communities and Crime (score 0.316, above 0.30) and Heart Disease (303 rows, below the 500-row minimum). The other six are not corrected, because their composite score is 0.05 or below. North Carolina (20.3 million rows) is YELLOW with a score of 0.0499, not corrected; its reference classifier's AUC is 0.8154 (95% interval 0.8152 to 0.8156). Its predictors are limited to what is known when the stop begins (officer, department and reason for the stop): search columns are decided after the stop has begun (Pierson et al. 2020) and can follow the outcome (Kaufman et al. 2012, section 7). Oklahoma City is used only as a memory test, because its outcome is recorded on only 218,604 of its 945,107 rows.

**Comparison with AIF360 (Phase 3 benchmark, protocol fixed before the run).** On the four datasets BiasClean corrects, the reference classifier was trained with BiasClean's weights and, separately, with AIF360's Reweighing (aif360 0.6.1; Lee and Singh 2021), and Aequitas 1.1.0 (Jesus et al. 2024) judged the same unweighted held-out rows in every arm. The primary measure is R7's disparity of the predicted positive rate; Aequitas's disparity ratio against the largest group (Feldman et al. 2015, threshold 0.8) is also reported. BiasClean was fairer than AIF360 only on COMPAS (0.1671 against 0.1774); it was less fair on NIJ (0.0754 against 0.0577), studentInfo (0.1141 against 0.1125) and ACS (0.3496 against 0.3078), where it was also less fair than training without weights (0.3376). A Wilcoxon signed-ranks test over the four datasets (Wilcoxon 1945; Demšar 2006) gave W = 2, p = 0.375; with four datasets the smallest attainable p is 0.125, so reaching 0.05 needs at least six. A post-hoc diagnosis found no defect in BiasClean's weights, but three mechanisms: BiasClean corrects only the groups beyond their feature's threshold, while AIF360 corrects every group; each AIF360 model reweighs one feature and was judged on that feature only, while BiasClean's single model was judged on every feature; and, with the protected column left out of the predictors, reweighing moves the classifier through correlated predictors and can reverse the groups' order, for both tools. This is why the Purpose section states that BiasClean equalises outcome rates in the weighted data, not in predictions.

**Earlier reports.** The Phase 1 to 5 reports were produced with v3.10.10 or earlier, in Legacy mode, with row resampling and the SVM stage; they do not describe v3.11. The Phase 3 report's Oklahoma City findings (section 4.4 and its summary counts) are withdrawn, because the outcome is not recorded on 77% of that dataset's rows.

---

## Known Limitations

A confidence document that omits its own limitations is not trustworthy. These are current, open, and not hidden:

- **Outcome rates in the data, not in predictions.** BiasClean equalises groups' outcome rates in the weighted data. A classifier trained on that data can still treat groups unequally, and can reverse their order (Purpose section; Phase 3 benchmark). Its predictions must be checked separately.
- **Only groups beyond their feature's threshold are corrected.** Other groups are only kept from ending further from the overall rate than they started, or past it (R24). A feature with no corrected group is not balanced further, and in a classifier's predictions it can become less balanced through the other features' corrections (ACS Gender, Phase 3 diagnosis).
- **The policy limits are fixed choices, not fitted values.** The traffic-light limits (0.15 and 0.30), the correction threshold (0.05) and the group floor (50 rows) are declared policy. In Audit-First the 0.30 limit blocks the correction of Communities and Crime.
- **The weighting framework is UK-specific**, as detailed above, and the Methodology Appendix gives no per-feature SIW, ESW and PLW scores, so the weights cannot be recomputed from it. The weights affect only the composite score.
- **One slot per feature.** Several columns for one characteristic (three disability sub-types; race and Hispanic origin) share one slot, and when candidates are equal on every data-quality test, file order decides (R2's last step).
- **Keyword limits.** The generic keyword "condition" maps NIJ's `Condition_MH_SA` as DisabilityStatus.
- **Small effective samples.** Weighting can shrink the effective sample size: on Communities and Crime in Legacy mode it falls to 888 of 1,994 rows, which also gives the largest accuracy cost (AUC difference −0.0721 to −0.0502).
- **The worst-group deviation is not corrected for sampling noise**, unlike the feature disparity (R7).
- **Limits of predictor eligibility.** The identifier check misses names that start with `id_`, and the leakage warning cannot detect a continuous source of the outcome; the user's choice of predictors is the safeguard.
- **The accuracy interval** covers the five fitted models, not the method in general, and may be too narrow on datasets under 5,000 rows (R11).
- **BiasClean cannot validate a dataset it cannot understand.** When a dataset arrives with undocumented, cryptic column encodings and no data dictionary, BiasClean's honest behavior is to fail loudly or map almost nothing — but this is a limit on what any tool can responsibly claim about data whose meaning is unknown, not something more automation can solve.
- **Depth of validation differs by domain.** Justice has three batch datasets plus North Carolina; each other domain has one or two.

---

## References

***Peer-reviewed sources cited above***, each read in full in its published version (Bates et al.: the authors' accepted manuscript; Lee and Singh: the authors' copy of the published version). Cochran (1954) is cited only as Lum et al. (2022) attribute their equation 2 to it.

- Agarwal, A., Beygelzimer, A., Dudík, M., Langford, J. and Wallach, H. (2018). A reductions approach to fair classification. *Proceedings of the 35th International Conference on Machine Learning*, PMLR 80, 60–69.
- Bates, S., Hastie, T. and Tibshirani, R. (2024). Cross-validation: what does it estimate and how well does it do it? *Journal of the American Statistical Association*, 119(546), 1434–1445. https://doi.org/10.1080/01621459.2023.2197686
- Brown, L. D., Cai, T. T. and DasGupta, A. (2001). Interval estimation for a binomial proportion. *Statistical Science*, 16(2), 101–133. https://doi.org/10.1214/ss/1009213286
- DeLong, E. R., DeLong, D. M. and Clarke-Pearson, D. L. (1988). Comparing the areas under two or more correlated receiver operating characteristic curves: a nonparametric approach. *Biometrics*, 44(3), 837–845. https://doi.org/10.2307/2531595
- Demšar, J. (2006). Statistical comparisons of classifiers over multiple data sets. *Journal of Machine Learning Research*, 7, 1–30.
- Feldman, M., Friedler, S. A., Moeller, J., Scheidegger, C. and Venkatasubramanian, S. (2015). Certifying and removing disparate impact. *Proceedings of the 21st ACM SIGKDD International Conference on Knowledge Discovery and Data Mining*, 259–268. https://doi.org/10.1145/2783258.2783311
- Hardt, M., Price, E. and Srebro, N. (2016). Equality of opportunity in supervised learning. *Advances in Neural Information Processing Systems*, 29, 3315–3323.
- Jesus, S., Saleiro, P., Oliveira e Silva, I., Jorge, B. M., Ribeiro, R. P., Gama, J., Bizarro, P. and Ghani, R. (2024). Aequitas Flow: streamlining fair ML experimentation. *Journal of Machine Learning Research*, 25(354), 1–7.
- Kamiran, F. and Calders, T. (2012). Data preprocessing techniques for classification without discrimination. *Knowledge and Information Systems*, 33(1), 1–33. https://doi.org/10.1007/s10115-011-0463-8
- Kaufman, S., Rosset, S., Perlich, C. and Stitelman, O. (2012). Leakage in data mining: formulation, detection, and avoidance. *ACM Transactions on Knowledge Discovery from Data*, 6(4), Article 15. https://doi.org/10.1145/2382577.2382579
- LeDell, E., Petersen, M. and van der Laan, M. (2015). Computationally efficient confidence intervals for cross-validated area under the ROC curve estimates. *Electronic Journal of Statistics*, 9(1), 1583–1607. https://doi.org/10.1214/15-EJS1035
- Lee, M. S. A. and Singh, J. (2021). The landscape and gaps in open source fairness toolkits. *Proceedings of the 2021 CHI Conference on Human Factors in Computing Systems*. https://doi.org/10.1145/3411764.3445261
- Lum, K., Zhang, Y. and Bower, A. (2022). De-biasing "bias" measurement. *Proceedings of the 2022 ACM Conference on Fairness, Accountability, and Transparency (FAccT '22)*. https://doi.org/10.1145/3531146.3533105
- Pierson, E., Simoiu, C., Overgoor, J., Corbett-Davies, S., Jenson, D., Shoemaker, A., Ramachandran, V., Barghouty, P., Phillips, C., Shroff, R. and Goel, S. (2020). A large-scale analysis of racial disparities in police stops across the United States. *Nature Human Behaviour*, 4, 736–745. https://doi.org/10.1038/s41562-020-0858-1
- Shewchuk, J. R. (1997). Adaptive precision floating-point arithmetic and fast robust geometric predicates. *Discrete & Computational Geometry*, 18(3), 305–363. https://doi.org/10.1007/PL00009321
- Wilcoxon, F. (1945). Individual comparisons by ranking methods. *Biometrics Bulletin*, 1(6), 80–83. https://doi.org/10.2307/3001968
- Zhu, C., Byrd, R. H., Lu, P. and Nocedal, J. (1997). Algorithm 778: L-BFGS-B: Fortran subroutines for large-scale bound-constrained optimization. *ACM Transactions on Mathematical Software*, 23(4), 550–560. https://doi.org/10.1145/279232.279236

Legislation:

- Equality Act 2010 (c. 15), United Kingdom. https://www.legislation.gov.uk/ukpga/2010/15/contents

Evidence base of the domain weights, as listed in the Methodology Appendix (government and agency sources, not peer-reviewed; not re-checked for v3.11):

- Office for National Statistics — Census, Index of Multiple Deprivation, and labour market statistics. https://www.ons.gov.uk
- Ministry of Justice — Race and the Criminal Justice System reports; Sentencing Council analyses. https://www.gov.uk/government/organisations/ministry-of-justice
- NHS England, Medicines and Healthcare products Regulatory Agency (MHRA), and Public Health England — health disparity datasets. https://www.england.nhs.uk
- Financial Conduct Authority and Bank of England — lending fairness studies. https://www.fca.org.uk
- Department for Education, Sutton Trust, and Education Policy Institute analyses. https://www.gov.uk/government/organisations/department-for-education
- Department for Business, Energy & Industrial Strategy (BEIS) and British Business Bank — business and investment inequality reports.
- Electoral Commission and House of Commons Library — civic engagement data. https://www.electoralcommission.org.uk
- Equality and Human Rights Commission (EHRC) — statutory guidance and systemic inequality reviews. https://www.equalityhumanrights.com
- *BiasClean v2.0 — Evidence Base & Methodology Appendix (UK Edition)* (Tavakoli, internal, 2026) — primary source for the weighting framework.

Related work by the author:

- Tavakoli, H. (2026). *The AI Fairness Diagnostic Kit: From Principle to Practice in No-Code AI Fairness Auditing.* Apress/Springer Nature. https://doi.org/10.1007/979-8-8688-2885-0
