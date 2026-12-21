# BiasClean — User Guide (Justice Domain)

This guide covers running BiasClean v3.11.12 on a criminal-justice dataset (arrests, recidivism, sentencing, and similar) and reading the results. It assumes no coding background. The worked example throughout is a real run on the COMPAS dataset included in the repository.

## What this tool does

BiasClean checks whether an outcome (for example, reoffending) occurs at different rates across groups defined by protected attributes: Ethnicity, Socioeconomic status, Region, Age, Migration status, Disability status, and Gender. It then does one of three things:

- **Corrects** the gap, when the evidence warrants it and a correction can stay within its limits. Every row is kept; the correction is a weight on each row, stored in a `sample_weight` column.
- **Declines** to correct, when the gap is too small to be distinguished from chance or no correction can stay within its limits. Your data are left unchanged, and the report says why.
- **Blocks** the run (Red), when the data fail a quality check (for example, fewer than 500 rows) or the gap is so large that a person should judge it first.

A decline or a block is not a verdict of "no bias". It means the decision passes to you or to someone responsible for the data.

BiasClean does **not** decide whether a gap is discrimination, does **not** certify legal compliance, and does **not** replace a human reviewer. See `LIMITATIONS_JUSTICE.md` for its scope.

## Running it

### Option A — Docker (no local Python setup needed)

```bash
docker build -t biasclean:3.11.12 .
docker run -it --rm \
  -v "/path/to/your/data:/app/data" \
  -v "/path/to/output/biasclean_results:/app/biasclean_results" \
  biasclean:3.11.12
```

Inside the container, your file's path starts with `data/`, for example `data/my_file.csv`.

### Option B — Native Python

From the repository folder, with the project's virtual environment active:

```bash
python3 biasclean_v3_5_1_terminal.py
```

Results are written to a `biasclean_results/` folder inside the folder you run from.

## Answering the questions

The program asks the questions below, in this order. The COMPAS answers are shown in brackets.

1. **Data source** — type `1` (upload your own CSV file), then the path to the file (`data/real_datasets/Justice_Real Datasets/compas_dataset.csv`). Options 2 to 8 generate small sample datasets for practice.
2. **Target column** — required. BiasClean lists every column with a number and does not guess which one is the outcome: only you know what your data record. Type the number or the exact name of the outcome column (`25`, which is `is_recid`).
3. **Auto-approval threshold** — press Enter to keep 0.80. A column is used as a protected attribute automatically only if BiasClean is at least this confident that it is one.
4. **Domain** — type `1` for Justice. The domain sets how much each protected attribute counts in the overall score.
5. **Confirm domain-specific matches** — asked only if some column matches a Justice keyword but no general one. Answer `y` only if the column really records that protected attribute; otherwise press Enter (no). (COMPAS: not asked.)
6. **Mode** — type `1` for Audit-First, the recommended mode. Audit-Only (`3`) measures without correcting. Legacy (`2`) is the older behavior and is kept for comparison only.
7. **Predictors for the accuracy check** — BiasClean measures what the correction costs in accuracy with a simple reference model. Type the numbers, separated by commas, of columns that were known **before** the outcome happened (`1,3,4,5,6,7,8`: prior counts, charge degree, and days between arrest and screening). Never choose another outcome column or anything recorded afterwards: in COMPAS, `is_violent_recid` and `two_year_recid` are offered but are outcomes themselves, and would make the accuracy look better than it is. Press Enter to skip the accuracy check.

The program then runs without further questions.

## What happens during the run

- **Mapping.** BiasClean matches columns to protected attributes (COMPAS: `race` → Ethnicity, `age` → Age, `sex` → Gender) and lists every column it skipped.
- **Audit.** It measures each attribute's gap, tests whether the gap is larger than chance, combines the gaps into an overall bias score, and shows a traffic light: Green (proceed), Yellow (review required, correction allowed), or Red (blocked). COMPAS: Yellow, score 0.080, six groups flagged for individual review.
- **Decision and correction.** If at least one attribute has a significant gap and the score exceeds 0.05, BiasClean corrects all selected attributes together, without moving any group it was not asked to help past the overall rate. Otherwise it declines. COMPAS: corrected, score 0.0797 → 0.0303, all 7,214 rows kept.

## Reading the results

Four files are written to `biasclean_results/`:

- **`report.pdf`** — start here.
- **`corrected_dataset.csv`** — your data with every row, plus a `sample_weight` column when a correction was made. Use that column as the sample weight when training a model. If BiasClean declined, this file is your data unchanged, with no weight column. If the run was blocked (Red) or Audit-Only, it is not written.
- **`audit_trail.json`** — every number behind the report, for reproducibility or further analysis.
- **`run_<date>_<time>.log`** — a timestamped record of the run, for troubleshooting.

### The report, page by page

1. **Summary** — the verdict in one line (COMPAS: "Review Needed") and the headline figures: overall bias score before and after (0 = no gap; it compares results within this dataset only), records before and after, and the accuracy (AUC) of the reference model before and after, with the interval of the difference. COMPAS: AUC 0.705 → 0.705, difference −0.002 to +0.002, no measurable accuracy cost.
2. **What we found, in plain terms** — for each attribute, the highest and lowest group rates before and after. COMPAS: Ethnicity's gap narrowed from 17.2 to 1.0 percentage points, Age's from 23.5 to 8.1; Gender's barely moved (12.5 to 12.3), because both Gender groups already lay within Gender's threshold of the overall rate, which is the widest of the three because Gender carries the lowest weight in the Justice domain.
3. **Groups not corrected, and why** — groups already within their threshold, and groups too small to correct (10 to 49 rows are measured but never corrected; under 10 rows are only named). COMPAS: Asian (32 rows) and Native American (18 rows).
4. **How each disparity was measured** — each attribute's disparity before and after, with 95% intervals.
5. **What the correction cost in accuracy** — the reference model's AUC and, for each group of 50 or more rows, its true-positive and false-positive rates before and after.
6. **Charts** — outcome rates by group, improvement by attribute, and record counts.
7. **Mapping ties detected** — shown when more than one column matched the same attribute or the outcome. COMPAS: `age` and `age_cat` both matched Age (`age` was used), and `is_recid`, `is_violent_recid`, and `two_year_recid` all matched the outcome (only the one you chose was used). Check that the right columns were used.
8. **Next steps** and **Technical Detail** — mappings, weights, statistical tests, and data integrity, for an expert reviewer.

## When to take extra care

- **Yellow or Red.** Yellow means a person should review the result before the data or a model built on it is used. Red means nothing was corrected; read the reason in the report.
- **A decline.** The gap may still matter. The report gives the measured disparity and the reason; the decision is yours.
- **Groups not corrected.** Small groups are reported, not dropped. Look at them individually.
- **Mapping ties and outcome choice.** Which column is the outcome, and which value counts as 1, can change whether BiasClean corrects at all. State which outcome is favorable before you run.
- **The weights are a UK default.** The domain weights come from UK evidence; on data from elsewhere, treat the overall score as a considered default, not a finding.

## Getting help

`report.pdf` and `audit_trail.json` together hold the full record of the run. `README.md` gives the current installation steps, and `docs/CHANGELOG.md` documents each version's behavior.
