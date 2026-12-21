# BiasClean — Limitations Note (Education Domain)

**One-page scope statement, to be read alongside `DISCLAIMER.md`.**

## What BiasClean's Education-domain pipeline is

A screening tool. It flags statistically measurable disparities in outcome rates between
groups in an education dataset, and offers one specific, transparent, auditable way of
narrowing them: a weight on each row, with every row kept, applied only when the evidence
warrants it and the correction can stay within its bounds; otherwise it declines or blocks
the run and says why. Every number it produces is reproducible and inspectable in
`audit_trail.json`.

BiasClean recognizes the same seven protected attributes in every domain. In the Education domain they count
toward the overall score with these weights (v2.0 Methodology Appendix): Socioeconomic status 0.25, Ethnicity 0.20, Region 0.15, Disability status 0.15, Age 0.10, Gender 0.10, Migration status 0.05.
Some further column names for Disability status, Migration status, Region, and Socioeconomic status are recognized in this domain only, after the user confirms them.

## What it is not

- **Not a legal compliance certification.** A "GREEN" traffic light, a positive bias-score
  improvement, or a clean report does not mean a dataset or a model trained on it complies with
  the Equality Act 2010, US anti-discrimination law, GDPR, the EU AI Act, or any other
  regulation. BiasClean does not adjudicate discrimination claims.
- **Not a substitute for domain expertise.** Every reversal, near-parity finding, or flagged
  concern in a report is a statistical observation, not a verdict. This project's own working
  principle applies here as much as anywhere: *"Is the disparity real and meaningful? Does it
  reflect a legitimate pattern or bias? Can you explain the change to affected communities? Have
  you documented your reasoning?"* — BiasClean surfaces the first question's evidence; it cannot
  answer the other three.
- **Not validated beyond what's been tested.** The Education-domain pipeline has been
  validated against real, publicly sourced data:
  - **Bar Pass Prediction (LSAC)** — target column `pass_bar`, 22,407 rows; v3.11.12 Audit-First: declined
  - **studentInfo (OULAD)** — target column `completed (binarized from final_result via Pass/Distinction)`, 32,593 rows; v3.11.12 Audit-First: corrected
  Results on a dataset with materially different characteristics — a different outcome type, a
  different set of protected attributes, extreme class imbalance beyond what's been seen, or
  data quality issues not resembling either validation dataset — have not been specifically
  tested and should be reviewed with proportionally more scrutiny.
- **Not a claim about causation.** A statistical association between a protected attribute and
  an outcome, however significant, is not itself evidence of *why* that association exists.
  BiasClean measures the gap; it does not explain its origin.

## What a "no significant bias found" or fully-corrected result means, specifically

It means: given the protected attributes BiasClean was able to map with sufficient confidence
and sample size, the measured statistical gap in outcome rate either did not clear this domain's
significance threshold, or was narrowed by the correction to within that threshold. A decline is not such a result:
the measured gap is still reported, and the decision passes to a person. It does not
mean the dataset or downstream model is fair in any broader sense, nor that no disparity exists
on a dimension the pipeline didn't measure (an unmapped column, an intersectional effect across
two protected attributes at once, or a protected attribute not present in the dataset at all).

## Known operating constraints (Education domain, as of v3.11.12)

- It cannot tell a legitimate pattern from a bias: a gap that another attribute legitimately
  explains is corrected like any other.
- Its bound on group rates holds in the weighted data. It does not carry over to a model's
  predictions, so check any model trained on the corrected data separately.
- Which outcome is recorded as 1 can change whether it corrects at all. State which outcome is
  favorable before running.
- The domain weights are a UK default (v2.0 Methodology Appendix). On data from elsewhere, read
  the overall score, and through it the decision to correct, as a considered default, not a finding.
- Each feature's disparity is capped at 1 before weighting, so Migration status, weighted 0.05 in this
  domain, cannot pass the 0.05 gate on its own, however large its gap.
- It takes a binary outcome. Groups of 10 to 49 rows are measured but not corrected; groups under
  10 rows are only named.
- Only two datasets have been validated for this domain (bar exam outcomes and university course completion). Other Education use cases — school admissions, financial aid allocation, standardized test scoring — have not been specifically tested.

For the underlying legal and ethical framing this note sits inside, see `DISCLAIMER.md`.
