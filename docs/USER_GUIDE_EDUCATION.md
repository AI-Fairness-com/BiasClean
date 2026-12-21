# BiasClean — User Guide (Education Domain)

This guide covers running BiasClean's Education-domain pipeline (v3.11.12) as a
non-technical user, on your own dataset, and reading the resulting report. It assumes no
coding background.

## What this tool does

BiasClean audits an education dataset for disparities in outcome rates across groups
defined by protected attributes, and then does one of three things: it corrects the gap with a weight on each row, keeping
every row, when the evidence warrants it; it declines, leaving your data unchanged, when the
gap cannot be told apart from chance or no correction can stay within its limits; or it blocks
the run (Red) when the data fail a quality check or the gap is too large to correct without a
person's judgment. A decline or a block is not a verdict of "no bias": the decision passes to
you. A full record of what was decided and why is always written.

BiasClean recognizes the same seven protected attributes in every domain, from common
column names such as `race`, `sex`, `age`, or `income`. In the Education domain they count
toward the overall score with these weights: Socioeconomic status 0.25, Ethnicity 0.20, Region 0.15, Disability status 0.15, Age 0.10, Gender 0.10, Migration status 0.05.
Some further column names for Disability status, Migration status, Region, and Socioeconomic status are recognized in this domain only;
you are asked to confirm those (step 5).

It does **not** decide whether a disparity is discrimination, does **not** certify legal
compliance, and does **not** replace a human reviewer's judgment. See
`LIMITATIONS_EDUCATION.md` for the full scope of what this tool is (and isn't) for.

## Running it

Two ways to run BiasClean, both equivalent:

### Option A — Docker (recommended, no local Python setup needed)

```bash
docker build -t biasclean:3.11.12 .
docker run -it --rm \
  -v "/path/to/your/data:/app/data" \
  -v "/path/to/output/biasclean_results:/app/biasclean_results" \
  biasclean:3.11.12
```

Inside the container, your file's path starts with `data/`, for example `data/my_file.csv`.

### Option B — Native Python (venv)

```bash
source venv/bin/activate
python3 biasclean_v3_5_1_terminal.py
```

Both produce identical results — Docker is recommended because it avoids any local dependency
setup entirely.

## Walking through a run

The program asks these questions, in this order:

1. **Data source** — choose "Upload your own CSV file" and give the path.
2. **Target column** — required. BiasClean lists every column with a number and does not guess
   which one is the outcome: only you know what your data record. Type the number or the exact
   name of your outcome column (e.g. pass_bar, completed, graduation_outcome). The outcome must have two values. Which
   value is recorded as 1 can change whether BiasClean corrects at all, so decide which outcome
   is favorable before you run.
3. **Auto-approval threshold** — press Enter for the default (80%). This controls how
   confident the pipeline must be before automatically using a column as a protected attribute.
4. **Domain** — type `5` for Education. The domain sets how much each protected attribute
   counts in the overall score.
5. **Confirm domain-specific matches** — asked only if some column matches a Education keyword
   but no general one. Answer `y` only if the column really records that protected attribute;
   otherwise press Enter (no).
6. **Mode** — type `1` for Audit-First, the recommended mode. Audit-Only (`3`) measures without
   correcting. Legacy (`2`) is the older behavior and is kept for comparison only.
7. **Predictors for the accuracy check** — BiasClean measures what the correction costs in
   accuracy with a simple reference model. Type the numbers, separated by commas, of columns
   that were known **before** the outcome happened. Never choose another outcome column or
   anything recorded afterwards: it would make the accuracy look better than it is. Press Enter
   to skip the accuracy check.

For a worked example with real answers and results, see `USER_GUIDE_Justice.md`.

## Reading the results

Each run writes these files to `biasclean_results/`, inside the folder you run from:

- **`report.pdf`** — start here. A plain-language summary (bias score, what changed, why)
  followed by a technical detail section for anyone who wants the full statistics.
- **`corrected_dataset.csv`** — your data with every row, plus a `sample_weight` column when a
  correction was made; use that column as the sample weight when training a model. If
  BiasClean declined, this file is your data unchanged. If the run was blocked (Red) or
  Audit-Only, it is not written.
- **`audit_trail.json`** — every number behind the report, in machine-readable form, for
  reproducibility or further analysis.
- **`run_<timestamp>.log`** — a full timestamped log of everything the pipeline did during that
  run, for troubleshooting.

The report's headline number is the **bias score** (0 = no gap, lower is better) shown before
and after correction. A "Mapping ties detected" box, if present, is not an error — it's the
pipeline telling you two columns matched the same category and one was chosen over the other;
worth a quick sanity check that the chosen column is the one you intended. Read these boxes;
they exist specifically so you don't have to dig through the technical detail to know when
extra care is warranted.

## Getting help

For anything this guide doesn't cover, the technical detail section of `report.pdf` and
`audit_trail.json` together contain the full picture of what the pipeline did.
`docs/CHANGELOG.md` documents every version's behavior in detail.
