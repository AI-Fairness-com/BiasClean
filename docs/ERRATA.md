# BiasClean errata

*Last updated: 15 December 2026 (pipeline v3.11.9)*

This file corrects the validation reports in `docs/` and `Validations/`. The reports themselves are kept unchanged, as issued.

## 1. All reports before v3.11

Every report listed below was produced with v3.10.10 or earlier. Those versions ran every real-data validation in Legacy mode, corrected one feature after another by resampling rows and included the SVM stage; from 3.10.4 they also used the outcome to choose protected columns. Version 3.11 replaced all of these (rules R1–R21; see [BiasClean_Methodology.md](../BiasClean_Methodology.md)). The reports' numbers describe those earlier versions and are not reproduced by v3.11. Current results are in [README.md](../README.md) ("Validation status") and in the Methodology ("Validated Track Record").

| Report | Version | Status |
|---|---|---|
| `docs/BiasClean_Justice_Phase1_Consolidation_Regression_Testing.pdf` | 3.0.0 to 3.6.1 | Historical record of fixes; superseded by v3.11 |
| `Validations/BiasClean_External_Validation_Justice_Domain.pdf` (Phase 2) | 3.6.9 | Superseded; Oklahoma City findings withdrawn (section 3) |
| `docs/BiasClean_vs_AIF360_Phase3_Report.pdf` | before 3.10.1 | Superseded; Oklahoma City findings withdrawn (section 2) |
| `docs/BiasClean_Phase4_Report.pdf` | 3.10.4 | Engineering record; its Oklahoma City row is withdrawn (section 3) |
| `Validations/BiasClean_Phase5_Six_Domain_Validation_Report.pdf` | 3.10.10 | Superseded |

## 2. Phase 3 report (BiasClean vs. AIF360)

**Oklahoma City findings withdrawn.** The dataset's outcome is recorded on only 218,604 of its 945,107 rows (2018-01-01 to 2020-11-19). On the other 726,503 rows `arrest_made` is blank, and the Stanford Open Policing Project's processing script codes a blank as a citation (`lib/states/ok/oklahoma_city.R`, lines 110–119). The report's "99.8% positive rate" therefore reflects the coding of the 77% of rows whose outcome is not recorded, not the outcome itself, so no bias or accuracy result can be drawn from this dataset. Withdrawn:

- Section 4.4 in full (Oklahoma City, Ethnicity and Gender).
- Section 3.4, which uses section 4.4 as evidence for BiasClean's action threshold, and the matching sentence in the Executive Summary.
- Oklahoma City's two judgments in the summary counts. Without them, the count in the Executive Summary and section 5.1 is 13 dataset–feature judgments, of which BiasClean won 9, AIF360 won 3, and 1 was split (North Carolina, Ethnicity).
- Section 5.2, Gender/Sex: AIF360 won 2 of the 3 remaining datasets (COMPAS, NIJ) and lost on North Carolina.
- Sections 5.3, 7.1 and 7.2, wherever they cite Oklahoma City's Ethnicity result as a regression by AIF360.

**Superseded by the v3.11 benchmark.** The report judged the corrected datasets themselves and used AIF360's binary Reweighing one feature at a time. The v3.11 benchmark (protocol fixed before the run, 14 December 2026) trains one reference classifier with each tool's weights and has Aequitas 1.1.0 judge its predictions on the same held-out rows. On the four datasets BiasClean corrects, BiasClean was fairer than AIF360 only on COMPAS (Wilcoxon W = 2, p = 0.375). See the Methodology, "Validated Track Record".

**Cross-references.** The Executive Summary refers to "Section 6.3" for the Gender/Sex discussion, which is section 5.3, and to "Section 7" for the two pipeline defects, which are in section 6.

## 3. Phase 2 and Phase 4 reports: Oklahoma City

The Phase 2 report's section 3.4 calls `outcome` "the genuinely best available target" and its near-null score "an accurate characteristic of this jurisdiction's data". Both statements are withdrawn, for the reason given in section 2: the outcome is not recorded on 77% of rows. The same applies to the Oklahoma City statements in that report's section 6 and to the Oklahoma City row of the Phase 4 report's validation table. In v3.11, Oklahoma City is used only as a memory test (rule R17), and no bias or accuracy result is reported for it.

The Phase 2 report's finding on the cardinality guard (section 5.3, the `location` column) stands: it concerns column selection, not the outcome.
