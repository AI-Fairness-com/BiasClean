# How BiasClean is developed

This page sets out how a change to the pipeline is made, tested and released. The method itself is described in [`BiasClean_Methodology.md`](../BiasClean_Methodology.md), and every change, with its evidence, is recorded in [`CHANGELOG.md`](CHANGELOG.md).

## Principles

- **The code is the behaviour.** Documents describe what the code does; when the two differ, the code is read and the document is corrected.
- **The outcome never chooses the protected columns.** A column is identified as a protected attribute by its name and values only, never by how strongly it predicts the outcome.
- **Rules are fixed before results are seen.** A rule, its test and its pass criterion are written before any run, and are not adjusted after it. If a run and a criterion disagree, the disagreement is reported, not tuned away.
- **Fairness is reported with its cost.** Every correction is accompanied by the accuracy of a fixed reference classifier, measured on held-out original rows.
- **A person decides.** The pipeline measures, corrects within stated bounds, declines or blocks, and says why; it gives no deployment verdict.

## Making a change

Every change follows the same five steps.

1. **Diagnose to the root.** Read the code line by line and find the mechanism behind the defect, with evidence: the lines involved and a real run that shows it. Ask whether the defect is a symptom of something deeper.
2. **Write the rule.** Each change is a numbered rule (R1, R2, …) that removes a numbered defect (D1, D2, …). A new rule or defect takes the next free number.
3. **Write a failing test.** Each rule has a test in `tests/test_rules.py` that fails on the current version for the reason the rule states. A rule with a method from the literature cites the peer-reviewed source, read in full.
4. **Implement.** The change is applied, the pipeline compiles, and the new test passes with every earlier test.
5. **Validate on real data.** The batch below is run and every difference from the previous version is explained in writing.

## Tests

```bash
python3 -m unittest tests.test_rules          # one test per rule (61 at v3.11.13)
python3 -m unittest tests.test_web            # web server rules (needs requirements-web.txt)
node tests/test_web_page.js                   # web page rule
```

Real data cannot show whether a disparity is bias; synthetic data whose answer is fixed in advance can. `validation/known_answer.py` runs three cases, 100 seeds each, with pass criteria fixed before any run: K1 (bias injected into one feature), K2 (no bias) and K3 (a legitimate pattern carried by a predictor).

```bash
python3 validation/known_answer.py --label ka
```

## Validation batch

`validation/run_batch.py` runs the pipeline on 12 public datasets in Audit-First and Legacy modes, with the target, domain and predictors fixed per dataset in `validation/datasets.json`. Each release is run natively and in Docker:

```bash
python3 validation/run_batch.py --label <version>_native --keep-csv

docker build -t biasclean:<version> .
docker run --rm -v "$PWD":/repo -v ~/BiasClean_runs:/runs -w /repo \
  --entrypoint python3 biasclean:<version> \
  validation/run_batch.py --label <version>_docker --keep-csv --out-root /runs
```

Two comparisons are required:

- **Native against Docker**, with `--compare NATIVE DOCKER --tolerance 1e-4`. Text, whole numbers and true/false values must be equal; decimals may differ by at most the tolerance (relative to the value's size above 1; a percentage is compared as the rate it stands for). Only the solvers' iteration counts and timings may differ beyond that.
- **The new version against the previous release's batch on the same platform**, with no tolerance. Every difference is listed and explained in the CHANGELOG entry.

## Releasing a version

1. Update the version everywhere it appears: the pipeline header and `__version__`, `CITATION.cff` (version and date), `README.md` (title, badge, both Docker tags, citation and BibTeX, test count), `BiasClean_Methodology.md` (version, rule count, test count), `DISCLAIMER.md`, `docs/CHANGELOG.md` and the seven `docs/USER_GUIDE_*.md` (version and Docker tag). A result that was not re-run on the new version keeps the version it was obtained on.
2. Add a CHANGELOG entry: what was fixed (rule, defect, cause and evidence), what was added, and how it was validated.
3. Run the tests and both batches as above.
4. Publish a GitHub release whose tag equals the version (for example `v3.11.13`). Zenodo archives it as a new version under the concept DOI [10.5281/zenodo.25337501](https://doi.org/10.5281/zenodo.25337501); check the record's version, licence, author and link to the tag.
5. A number quoted in a paper from an earlier version must sit in an archived release, with a script that recounts it.

## Sources

Methods are cited only from peer-reviewed sources read in full, in their published version or the authors' accepted manuscript. Preprints are not cited. The references are listed in `BiasClean_Methodology.md`.
