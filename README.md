#  🧹  BiasClean Toolkit v3.11.13

[![GitHub Repository](https://img.shields.io/badge/GitHub-AI--Fairness--com%2FBiasClean-blue)](https://github.com/AI-Fairness-com/BiasClean)
![Python](https://img.shields.io/badge/python-3.9-green)
![Version](https://img.shields.io/badge/Version-3.11.13-blue)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

BiasClean audits a tabular dataset with a two-valued outcome for differences in outcome rates between groups of up to seven protected features, gives a traffic-light recommendation, and, where the audit allows it, adds one weight per row so that the groups' outcome rates move towards the overall rate in the weighted data. Every original row is kept. Each run also measures what the correction costs in predictive accuracy.

**What BiasClean does not do.** BiasClean equalises groups' outcome rates in the weighted data, not in a classifier's predictions. A model trained on the weighted data can still give groups unequal predicted rates, and can even reverse their order. On the NIJ recidivism data, for example, the true rate falls from 0.720 (age 18–22) to 0.419 (48 or older); after reweighing, a reference classifier predicted the older group's rate as the higher one. Check the predictions of any model you train; do not assume they are fair because the data were corrected.

BiasClean is a research and educational tool, not a legal compliance tool (see [DISCLAIMER.md](DISCLAIMER.md)).

---

## How a run works

1. **Load.** The CSV is read with exact decimal parsing. The target column must be named; it is never guessed. After coding to 0/1 it must hold both outcomes, each in at least 50 rows, or the run stops.
2. **Map protected features.** Columns are matched to the seven features (Region, Ethnicity, Age, Gender, DisabilityStatus, SocioeconomicStatus, MigrationStatus) by their names and values only. The outcome is never used to choose or rank them. Domain-specific matches are not accepted automatically; they are listed for you to confirm.
3. **Audit.** For each feature, groups of 50 rows or more are correctable, groups of 10 to 49 rows are measured but never corrected, and groups under 10 rows are named as too small to measure. Each feature's disparity is measured around the overall outcome rate and corrected for sampling noise (Lum, Zhang and Bower 2022, equation 2), with a bootstrap 95% interval. The domain's weights combine the features into a composite score, which compares results only within one dataset.
4. **Traffic light.** See the next section.
5. **Correct.** A correction runs only when at least one feature shows significant bias and the composite score is above 0.05. All features are corrected in one step: one weight per row, as close to 1 as possible, such that every group keeps its size, each correctable group beyond its feature's threshold moves towards the overall rate without passing it, and no other group moves further away by more than 0.5 percentage points. If no such weights exist, the blocking feature is reported and left uncorrected.
6. **Measure the accuracy cost.** A fixed reference classifier (logistic regression) is trained on five stratified folds, once without and once with the weights (solved again on each training fold), and both are scored on the same held-out original rows. You choose its predictors from a list of eligible columns; protected columns are never predictors. The report gives each model's AUC with a DeLong 95% interval, the difference with its own interval, and each group's true- and false-positive rates with Wilson intervals. A fit counts only when its solver reports convergence.
7. **Report.** Every group that was not corrected is listed with its reason.

## Modes

| Mode | Traffic-light gate | Correction | Use |
|---|---|---|---|
| `audit_first` (default) | Yes | Yes, when the gate and step 5 allow it | Reference mode for validation |
| `audit_only` | Yes | No | Diagnosis only |
| `legacy` | No | Yes, when step 5 allows it | Reproducing earlier results |

The default correction is the joint weighting above (`rebalance_method="entropy_balancing"`). The earlier one-feature-at-a-time resampling methods, `"reweighing"` and `"preferential"`, remain available as options so that results from v3.10.10 and earlier can be reproduced.

The SVM fairness-enforcement stage was withdrawn in v3.11.0. `enable_svm=True` is still accepted but gives the same run as SVM off, and `audit_trail.json` records `svm_enforcement.withdrawn: true`. Earlier SVM results can be reproduced from commit `8c92444`.

## Traffic light

| Light | When | Effect in `audit_first` |
|---|---|---|
| RED | A data-quality issue blocks the audit (for example fewer than 500 rows), or the composite score is above 0.30 | No correction |
| YELLOW | Composite score above 0.15, or a group is small or disadvantaged (rate below 0.8 of the overall rate), or every feature shows near-zero disparity (a sign of a wrong target column) | Correction may run; review required |
| GREEN | None of the above | Correction may run |

These limits are fixed policy choices, not values fitted to data.

## Outputs

A run writes to `biasclean_results/`:

| File | Contents |
|---|---|
| `corrected_dataset.csv` | Your own columns, in your order, with your values and types, plus `sample_weight` as the last column when a correction was made |
| `audit_trail.json` | Every result in machine-readable form: mappings, groups and their classes, disparities and intervals, weights, the accuracy block, the traffic light |
| `report.pdf` | A plain-language summary followed by technical detail |
| `run_<timestamp>.log` | The run's full log |

To use the correction, pass `sample_weight` to your model's training (for example `fit(X, y, sample_weight=w)` in scikit-learn).

## Installation

Tested on Python 3.9.6 with the exact versions pinned in `requirements.txt`.

```bash
git clone https://github.com/AI-Fairness-com/BiasClean.git
cd BiasClean
python3 -m venv venv
source venv/bin/activate
python3 -m pip install -r requirements.txt
```

`requirements-dev.txt` adds aif360 0.6.1, used only by the Phase 3 benchmark.

## Usage

**Interactive (no code).** Run the pipeline file and answer its prompts (file, domain, target, confirmations, predictors):

```bash
python3 biasclean_v3_5_1_terminal.py
```

**Python.**

```python
from biasclean_v3_5_1_terminal import UniversalBiasClean

pipeline = UniversalBiasClean(domain="justice", mode="audit_first")
results = pipeline.process_dataset(
    file_path="your_data.csv",
    target_column="outcome",
    confirmed_mappings=["postcode_area"],      # domain-specific matches you confirm as protected
    utility_predictors=["prior_count", "charge_degree"],  # reference-classifier predictors
)
```

Column names above are examples. Without `utility_predictors`, the accuracy cost is not measured and `audit_trail.json` says why.

**Quick audit (no correction).**

```python
from biasclean_v3_5_1_terminal import quick_audit
results = quick_audit("your_data.csv", domain="justice", target="outcome")
```

**Docker.** The image runs the interactive pipeline. Mount your data and the output folder:

```bash
docker build -t biasclean:3.11.13 .
docker run -it --rm \
  -v "/path/to/your/data:/app/data" \
  -v "/path/to/output/biasclean_results:/app/biasclean_results" \
  biasclean:3.11.13
```

The web interface (`biasclean_server.py`, `templates/`) is not deployed; all validation runs locally.

## Domains and weights

The weights come from the BiasClean v2.0 Methodology Appendix (UK edition, internal). They reflect UK evidence and the Equality Act 2010; they affect only the composite score, not the correction or any safeguard. See [BiasClean_Methodology.md](BiasClean_Methodology.md).

| Domain | Ethnicity | SES | Region | Age | Migration | Disability | Gender |
|---|---|---|---|---|---|---|---|
| Justice | 0.25 | 0.20 | 0.15 | 0.15 | 0.10 | 0.10 | 0.05 |
| Health | 0.25 | 0.20 | 0.10 | 0.10 | 0.05 | 0.15 | 0.15 |
| Finance | 0.20 | 0.30 | 0.20 | 0.10 | 0.05 | 0.05 | 0.10 |
| Hiring | 0.25 | 0.15 | 0.10 | 0.10 | 0.05 | 0.15 | 0.20 |
| Education | 0.20 | 0.25 | 0.15 | 0.10 | 0.05 | 0.15 | 0.10 |
| Business | 0.25 | 0.15 | 0.15 | 0.10 | 0.05 | 0.10 | 0.20 |
| Governance | 0.25 | 0.15 | 0.15 | 0.05 | 0.10 | 0.10 | 0.20 |

## Validation status (v3.11.12)

Twelve real datasets, run with the batch runner in `audit_first` mode on macOS (Python 3.9.6) and in Docker. The two platforms give the same mappings, groups and decisions, and agree within 1e-4 (relative to the value's size above 1, and a percentage as the rate it stands for) on every number apart from the solvers' iteration counts. Scores are composite disparity before and after correction; AUC is the reference classifier's, original to corrected, with the 95% interval of the difference.

| Dataset | Domain | Rows | Light | Score before → after | AUC original → corrected (difference interval) |
|---|---|---|---|---|---|
| COMPAS | Justice | 7,214 | YELLOW | 0.0797 → 0.0303 | 0.7048 → 0.7047 (−0.0022 to 0.0021) |
| NIJ Recidivism | Justice | 25,835 | YELLOW | 0.0550 → 0.0223 | 0.7015 → 0.6907 (−0.0130 to −0.0085) |
| Communities and Crime | Justice | 1,994 | RED | 0.3161, not corrected | 0.9154, original only |
| HMDA (WA) | Finance | 180,056 | GREEN | 0.0244, not corrected | not measured (no eligible predictors) |
| German Credit | Finance | 1,000 | GREEN | 0.0463, not corrected | 0.7845, original only |
| OpenIntro résumés | Hiring | 4,870 | GREEN | 0.0483, not corrected | 0.6483, original only |
| Diabetes 130-US | Health | 99,492 | GREEN | 0.0137, not corrected | not measured (no eligible predictors) |
| Heart Disease | Health | 303 | RED | 0.0798, not corrected | 0.8966, original only |
| Bar Pass | Education | 22,407 | GREEN | 0.0226, not corrected | 0.8764, original only |
| OULAD studentInfo | Education | 32,593 | YELLOW | 0.0895 → 0.0119 | 0.6501 → 0.6499 (−0.0007 to 0.0003) |
| Bank Marketing | Business | 45,211 | YELLOW | 0.0166, not corrected | 0.7655, original only |
| ACS Public Coverage (WA) | Governance | 24,312 | YELLOW | 0.2766 → 0.0737 | 0.6638 → 0.6601 (−0.0063 to −0.0012) |

North Carolina traffic stops (Stanford Open Policing Project; 20,286,645 rows used, not in this repository): YELLOW, score 0.0499, not corrected; reference-classifier AUC 0.8154 (95% interval 0.8152 to 0.8156). Oklahoma City is used only as a memory test: its outcome is recorded on 218,604 of 945,107 rows, so no bias or accuracy result is reported for it.

**Comparison with AIF360 (Phase 3 benchmark, protocol fixed before the run).** On the four datasets BiasClean corrects in `audit_first` (COMPAS, NIJ, studentInfo, ACS), the same reference classifier was trained with BiasClean's weights and with AIF360's Reweighing, and Aequitas 1.1.0 judged the held-out predictions. BiasClean gave the fairer predicted rates only on COMPAS; on ACS its predictions were less fair than training without weights. The Wilcoxon test over the four datasets gave W = 2, p = 0.375 (with four datasets the smallest attainable p is 0.125). This is why the statement at the top of this page matters.

**Earlier reports.** The reports in `Validations/` and `docs/` (Phases 1 to 5) were produced with v3.10.10 or earlier, in Legacy mode, with row resampling and the SVM stage. They do not describe v3.11 behaviour. The Phase 3 report's Oklahoma City findings (section 4.4 and its summary counts) are withdrawn, because the outcome is not recorded on 77% of that dataset's rows.

## Tests and reproducing the validation

```bash
python3 -m unittest tests.test_rules -v      # 61 rule tests
python3 validation/run_batch.py --label mybatch --keep-csv
python3 validation/run_batch.py --compare FOLDER_A FOLDER_B --tolerance 1e-4
```

Each test checks one written rule of the behaviour specification and was shown to fail on the version before its fix. The batch runner reads `validation/datasets.json` (fixed target, domain, modes and predictors per dataset) and writes each run's outputs and a `summary.csv` to a dated folder. Its comparison lists at most 50 differences per run and uses an absolute tolerance. `validation/datasets_large.json` holds the settings for North Carolina and Oklahoma City, whose files are too large for this repository. `validation/phase3_benchmark.py` reproduces the AIF360 comparison.

## Known limitations

- The weights are UK-specific; most validation datasets are from the US.
- The traffic-light limits (0.15, 0.30) and the correction threshold (0.05) are fixed policy choices. In `audit_first`, the 0.30 limit blocks correction of Communities and Crime.
- Communities and Crime has an effective sample size of 888 of 1,994 rows after weighting in Legacy mode, which also gives the largest accuracy cost.
- The worst-group deviation is not yet corrected for sampling noise.
- The generic keyword "condition" maps NIJ's `Condition_MH_SA` as DisabilityStatus.
- The predictor-eligibility check misses identifier names that start with `id_`, and its leakage warning cannot detect a continuous source of the outcome. You make the final choice of predictors.
- The accuracy interval covers the five fitted models, not the method in general, and may be too narrow on datasets under 5,000 rows.
- Features share one slot each: for example, several disability columns, or race and Hispanic origin, map to one feature.

## Documentation

| Document | Contents |
|---|---|
| [BiasClean_Methodology.md](BiasClean_Methodology.md) | Method, safeguards, weighting framework and references |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Version history |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | How a change is made, tested and released |
| [DISCLAIMER.md](DISCLAIMER.md) | Legal and ethical disclaimer |
| `docs/USER_GUIDE_*.md`, `docs/LIMITATIONS_*.md` | Per-domain guides and limitations |

## Before you use a correction

BiasClean does not decide whether a disparity is unfair. Before acting on a result, ask:

1. Is the disparity real and meaningful, given its interval?
2. Does it reflect a legitimate pattern or bias?
3. Can you explain the change to the people affected?
4. Have you documented your reasoning?

## Licence

Software: Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

## Citation

Tavakoli, H. (2026). BiasClean Toolkit (v3.11.13). AI Fairness CIO. https://github.com/AI-Fairness-com/BiasClean

```bibtex
@software{BiasClean2026,
  author  = {Hamid Tavakoli},
  title   = {BiasClean Toolkit},
  year    = {2026},
  url     = {https://github.com/AI-Fairness-com/BiasClean},
  version = {3.11.13}
}
```

Correspondence: h.tavakoli@ai-fairness.com
