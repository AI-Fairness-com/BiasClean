# -*- coding: utf-8 -*-
"""BiasClean v3.11.0 rule tests (behaviour specification, Pathway step 3).

Run from the repo folder, inside the venv:
    python3 -m unittest tests.test_rules -v

Each test checks one rule of the behaviour specification by running the
real pipeline end to end and reading audit_trail.json (and, for R8,
report.pdf). On the baseline (commit 8c92444) every test is EXPECTED TO
FAIL, for the reason its rule states; that failure is the evidence for the
defect. After the fix for a rule, its test must pass.

Fields that do not exist in the baseline and that these tests define:
  features.<F>.groups        one entry per group:
                             {group, n, rate_initial, rate_final,
                              class: correctable | measured_only | too_small,
                              corrected, reason}
  pending_confirmation       domain-tier mappings listed for the user to
                             confirm (decision B): [{column, feature,
                             tier, confidence}]
  features.<F>.small_group_dominated, .disparity_ci [low, high],
  .disparity_reference ("overall_rate"), .reference_rate      (R7)
  utility                    {auc_original, auc_corrected: {mean, ci_low,
                              ci_high}, per_group, classifier, folds, seed}
                                                               (R11)
  svm_enforcement.withdrawn  true when the SVM stage was requested; the
                             stage is withdrawn in v3.11.0      (R9)
  biasclean_results/corrected_dataset.csv  the delivered file  (R12)
  features.<F>.worst_groups_tied_initial / _final, and
  features.<F>.ci_significance_*.worst_groups_tied   tied groups (R13)
  utility.fold_detail[k].convergence                 fits converged (R14)
  utility.fold_detail[k].threshold_*                 in a gap, not on a score (R15)
  (no audit trail)                                   run stops on a one-outcome target (R16)
  (pipeline object, memory)                          unused columns never held whole (R17)
  (delivered file, multi-block read)                 types as a whole-file read (R17d)
  (function _wmean)                                  weighted rate exactly rounded (R18)
  utility.fold_detail[k].iterations_<model>, .solver_message_<model>,
  utility.reason / utility.corrected_status naming the fold and message,
  rebalance_log[k].ranker_solver_message             a fit counts only when converged (R19)
  (absent) svm_gate, stage_bias_scores.svm, reversal_checks.<F>.after_svm;
  svm_enforcement = {withdrawn: true, requested, applied: false}   only what ran is reported (R20)
  weights.corrected_features (features with a corrected group), weights.held_features
                                                     "corrected" means a group was corrected (R21)
  (absent) deployment_decision; "Outcome: corrected | declined | blocked"
  in the run log and report.pdf                      no deployment verdict (R27)
  (run log) one list of the files written, run log included,
  each described as written                          files described as written (R28)
  (run log) "PHASE 9: SAVING RESULTS"                Phase 9 heading (P9)

R5's positive control (a true crossing must raise a reversal) and R6 (the
fuse excludes one feature at a time) need a reversal that joint correction
never produces by itself. Approved exception (13 Dec 2026): R5c calls the
reversal check directly, and R6 runs the pipeline with the check replaced
by a fixed stub, BiasCleanEngine._r5_violations(..., features=[...]) ->
{feature: size of violation}.
"""

import os
import tempfile
import unittest

import numpy as np
import pandas as pd

from tests._helpers import (DATA_ROOT, binary_outcome, bc, exact_rate_rows,
                            os, run_pipeline)

FLOOR = 50          # correctable groups have n >= 50 (R3, decision E)
MEASURE_MIN = 10    # groups of 10-49 are measured only; under 10 too small


def _shuffle(df, seed):
    return df.sample(frac=1, random_state=seed).reset_index(drop=True)


def _groups_df(groups, column, seed):
    """Rows with an exact outcome rate per group: groups = [(name, n, rate)]."""
    df = pd.concat([exact_rate_rows(g, n, r) for g, n, r in groups], ignore_index=True)
    df = df.rename(columns={"g": column, "y": "is_recid"})
    return df


# ---------------------------------------------------------------------------
# R1  Identification never uses the outcome (D1)
# ---------------------------------------------------------------------------

class R1_IdentificationNeverUsesOutcome(unittest.TestCase):

    def test_R1a_legitimate_predictor_is_never_mapped(self):
        """A column named prior_count that predicts the target perfectly is
        not a protected characteristic and must not be mapped."""
        rng = np.random.RandomState(1)
        n = 2000
        prior = rng.randint(0, 5, n)
        df = pd.DataFrame({
            "race": rng.choice(["A", "B", "C"], n),
            "sex": rng.choice(["M", "F"], n),
            "prior_count": prior,
            "is_recid": (prior >= 2).astype(int),
        })
        run = run_pipeline(df, "justice", "is_recid")
        entry = run.mapping_entry("prior_count")
        self.assertIsNone(
            entry,
            "prior_count was mapped to %s at confidence %s (%s): a legitimate "
            "predictor treated as a protected attribute" % (
                entry and entry.get("feature"), entry and entry.get("confidence"),
                entry and entry.get("_status")))

    def _district_run(self, associated, seed):
        rng = np.random.RandomState(seed)
        n = 2000
        d = rng.choice(["d1", "d2", "d3", "d4"], n)
        rates = ({"d1": .3, "d2": .5, "d3": .5, "d4": .7} if associated
                 else {"d1": .5, "d2": .5, "d3": .5, "d4": .5})
        df = pd.DataFrame({
            "race": rng.choice(["A", "B"], n),
            "district": d,
            "is_recid": binary_outcome(rng, [rates[x] for x in d]),
        })
        return run_pipeline(df, "justice", "is_recid")

    def test_R1b_confidence_does_not_depend_on_outcome(self):
        """The same Region column gets the same mapping status and confidence
        whether or not it is associated with the outcome."""
        def state(entry):
            if entry is None:
                return ("not mapped", None)
            return (entry.get("_status"), entry.get("confidence"))
        plain = state(self._district_run(False, 11).mapping_entry("district"))
        linked = state(self._district_run(True, 11).mapping_entry("district"))
        self.assertEqual(
            plain, linked,
            "district's mapping changed with its association with the outcome: "
            "unrelated %s, related %s" % (plain, linked))

    def test_R1c_domain_tier_match_needs_confirmation(self):
        """Decision B: a domain-tier match is listed for the user to confirm,
        never auto-approved, however strongly it relates to the outcome."""
        entry = self._district_run(True, 11).mapping_entry("district")
        self.assertIsNotNone(entry, "district not recorded")
        self.assertEqual(entry.get("_status"), "pending_confirmation",
                         "domain-tier match district was %s at confidence %s" % (
                             entry.get("_status"), entry.get("confidence")))


# ---------------------------------------------------------------------------
# R2  Column choice never uses the outcome (D2)
# ---------------------------------------------------------------------------

class R2_ColumnChoiceNeverUsesOutcome(unittest.TestCase):

    def test_R2_equal_quality_columns_choose_by_file_order(self):
        """Two Age columns of equal quality (no small groups, same groups
        count, same confidence): the first in file order is used, even
        though the second shows the stronger bias."""
        rng = np.random.RandomState(2)
        n = 3000
        latent = rng.choice([0, 1, 2], n)
        rate = {0: .35, 1: .5, 2: .65}
        first = np.array(["young", "mid", "old"])[latent]
        first = np.where(rng.random_sample(n) < 0.40,
                         rng.choice(["young", "mid", "old"], n), first)
        second = np.array(["u30", "30to50", "o50"])[latent]
        second = np.where(rng.random_sample(n) < 0.10,
                          rng.choice(["u30", "30to50", "o50"], n), second)
        df = pd.DataFrame({
            "race": rng.choice(["A", "B"], n),
            "age_group": first,    # first in file order, weaker association
            "age_band": second,    # second, stronger association (lower p)
            "is_recid": binary_outcome(rng, [rate[l] for l in latent]),
        })
        run = run_pipeline(df, "justice", "is_recid")
        self.assertEqual(run.mapped_column("Age"), "age_group",
                         "the column with the lower p-value was chosen")


# ---------------------------------------------------------------------------
# R3  Group eligibility (D6, decision E)
# ---------------------------------------------------------------------------

class R3_GroupEligibility(unittest.TestCase):

    def test_R3_groups_of_9_10_49_50(self):
        groups = [("G9", 9, 0.0), ("G10", 10, 0.1), ("G49", 49, 0.1),
                  ("G50", 50, 0.1), ("Big1", 1000, 0.45), ("Big2", 900, 0.60)]
        df = _groups_df(groups, "race", 3)
        df["sex"] = np.random.RandomState(3).choice(["M", "F"], len(df))
        run = run_pipeline(_shuffle(df, 3), "justice", "is_recid")
        overall = df["is_recid"].mean()

        rates_final = run.feature("Ethnicity").get("group_rates_final") or {}
        with self.subTest("n = 50 is corrected (floor test is n < 50)"):
            self.assertGreater(rates_final.get("G50", 0.1), 0.1 + 0.01,
                               "G50 (n = 50, rate 0.10, overall %.3f) was not "
                               "corrected" % overall)
        expected = {"G9": "too_small", "G10": "measured_only",
                    "G49": "measured_only", "G50": "correctable"}
        for name, cls in sorted(expected.items()):
            with self.subTest("%s is classed %s" % (name, cls)):
                g = run.group("Ethnicity", name)
                self.assertIsNotNone(g, "%s not listed in features.Ethnicity.groups" % name)
                self.assertEqual(g.get("class"), cls)
                self.assertEqual(bool(g.get("corrected")), cls == "correctable")


# ---------------------------------------------------------------------------
# R4  Joint correction (D3, decision A)
# ---------------------------------------------------------------------------

def _linked_race_age(seed):
    """Race A low and B high, C at the overall rate (never corrected);
    Age strongly linked to race and to the outcome, so correcting one
    feature moves the other."""
    rng = np.random.RandomState(seed)
    rows = []
    spec = {"A": (600, 0.80, 0.30), "B": (600, 0.20, 0.70), "C": (800, 0.50, 0.50)}
    for g, (n, share_young, rate) in spec.items():
        young = rng.random_sample(n) < share_young
        for is_young in (True, False):
            m = int(young.sum()) if is_young else int((~young).sum())
            r = rate - 0.15 if is_young else rate + 0.15
            k = int(round(m * r))
            age = "young" if is_young else "old"
            rows += [{"race": g, "age_cat": age, "is_recid": 1}] * k
            rows += [{"race": g, "age_cat": age, "is_recid": 0}] * (m - k)
    df = pd.DataFrame(rows)
    df["sex"] = rng.choice(["M", "F"], len(df))
    return _shuffle(df, seed)


class R4_JointCorrection(unittest.TestCase):

    def test_R4_linked_features_corrected_together(self):
        df = _linked_race_age(4)
        run = run_pipeline(df, "justice", "is_recid")
        overall0 = df["is_recid"].mean()
        before = df.groupby("race")["is_recid"].mean()
        final = run.feature("Ethnicity").get("group_rates_final") or {}
        sizes_before, sizes_after = run.group_sizes("Ethnicity")

        for g in ("A", "B"):
            with self.subTest("disparate group %s moves toward the overall rate" % g):
                gap0 = abs(before[g] - overall0)
                gap1 = abs(final.get(g, before[g]) - overall0)
                self.assertLess(gap1, gap0 - 0.01,
                                "group %s not corrected (gap %.3f -> %.3f)" % (g, gap0, gap1))
            with self.subTest("group %s does not cross the overall rate" % g):
                side = np.sign(before[g] - overall0)
                past = side * (overall0 - final.get(g, before[g]))
                self.assertLessEqual(past, 1e-4,
                                     "group %s ended %.5f past the overall rate" % (g, past))
        with self.subTest("uncorrected group C ends no further from the overall rate"):
            gap0 = abs(before["C"] - overall0)
            gap1 = abs(final.get("C", before["C"]) - overall0)
            self.assertLessEqual(gap1, gap0 + 0.005)
            if sizes_after:
                self.assertLessEqual(abs(sizes_after["C"] - 800), 4)
        with self.subTest("no feature was reverted by the fuse"):
            excluded = [e["feature"] for e in
                        (run.audit.get("rebalance_gate") or {}).get("excluded_features") or []]
            self.assertEqual(excluded, [])


# ---------------------------------------------------------------------------
# R5  Reversal definition (D4)
# ---------------------------------------------------------------------------

class R5_ReversalDefinition(unittest.TestCase):

    def _age_run(self, groups, seed):
        df = _groups_df(groups, "age_cat", seed)
        df["race"] = np.random.RandomState(seed).choice(["A", "B"], len(df))
        return df, run_pipeline(_shuffle(df, seed), "justice", "is_recid")

    def _assert_no_reversal(self, run):
        gate = run.audit.get("rebalance_gate") or {}
        excluded = [e["feature"] for e in gate.get("excluded_features") or []]
        check = ((run.audit.get("reversal_checks") or {}).get("Age") or {}).get("after_rebalancing")
        with self.subTest("Age not reverted by the fuse"):
            self.assertNotIn("Age", excluded)
        with self.subTest("Age not reported as reversed"):
            self.assertFalse(bool(check and check.get("reversed")),
                             "reported reversal: %s" % check)

    def test_R5a_small_group_left_lowest_is_not_a_reversal(self):
        """NC age-103 shape: an uncorrectable group (n = 10) is left lowest
        once the large low group is corrected."""
        df, run = self._age_run([("X", 500, .2), ("S", 10, .3),
                                 ("Y", 500, .5), ("Z", 500, .8)], 5)
        self._assert_no_reversal(run)

    def test_R5b_uncorrected_group_left_lowest_is_not_a_reversal(self):
        """COMPAS Age 31-42 shape: a large group within the threshold, below
        the mean, is left lowest once the low group is corrected."""
        df, run = self._age_run([("X", 500, .2), ("W", 500, .47),
                                 ("Y", 500, .53), ("Z", 500, .8)], 5)
        self._assert_no_reversal(run)

    def _check(self, before, after, **rule_inputs):
        engine = bc.BiasCleanEngine(bc.DOMAIN_CONFIGS["justice"]["weights"])
        try:
            return engine._detect_reversal(before, after, "age_cat", "is_recid", **rule_inputs)
        except TypeError:   # baseline signature: no corrected_groups / threshold
            return engine._detect_reversal(before, after, "age_cat", "is_recid")

    def test_R5c_corrected_group_crossing_is_a_reversal(self):
        """Positive control (called directly; approved exception): Z starts
        above the overall rate (51.7%), is corrected and ends below it, while
        X stays lowest. Checked with resampled rows and with weights."""
        before = _groups_df([("X", 500, .30), ("Y", 500, .50), ("Z", 500, .75)],
                            "age_cat", 6)
        rows_after = _groups_df([("X", 500, .35), ("Y", 500, .50), ("Z", 500, .40)],
                                "age_cat", 6)
        weighted_after = before.copy()
        w = np.ones(len(before))
        for g, rate0, rate1 in (("X", .30, .35), ("Z", .75, .40)):
            m = (before["age_cat"] == g).values
            pos = m & (before["is_recid"] == 1).values
            w[pos] = rate1 / rate0
            w[m & ~pos] = (1 - rate1) / (1 - rate0)
        weighted_after["sample_weight"] = w
        for label, after in (("resampled rows", rows_after), ("weights", weighted_after)):
            with self.subTest(label):
                check = self._check(before, after, corrected_groups=["X", "Z"], threshold=0.05)
                self.assertTrue(bool(check and check.get("reversed")),
                                "crossing of corrected group Z not reported: %s" % check)


# ---------------------------------------------------------------------------
# R6  Fuse excludes one feature at a time (D5)
# ---------------------------------------------------------------------------

class R6_FuseOneAtATime(unittest.TestCase):

    def test_R6_only_the_largest_violation_is_excluded(self):
        """Ethnicity and Age both flagged; excluding Ethnicity (the larger
        violation) clears Age, so only Ethnicity is excluded. The reversal
        check is a fixed stub (approved exception)."""
        from unittest import mock

        def stub(self, *args, **kwargs):
            features = set(kwargs.get("features") or [])
            if {"Ethnicity", "Age"} <= features:
                return {"Ethnicity": 0.10, "Age": 0.05}
            return {}

        with mock.patch.object(bc.BiasCleanEngine, "_r5_violations", stub, create=True):
            run = run_pipeline(_linked_race_age(4), "justice", "is_recid")
        excluded = [e["feature"] for e in
                    (run.audit.get("rebalance_gate") or {}).get("excluded_features") or []]
        self.assertEqual(excluded, ["Ethnicity"])


# ---------------------------------------------------------------------------
# R7  Score and its uncertainty (D7, decision C)
# ---------------------------------------------------------------------------

class R7_ScoreUncertainty(unittest.TestCase):

    def test_R7_small_group_dominated_feature(self):
        """A feature with 30 groups of 12 rows (plus two large groups) is
        flagged as dominated by groups of 10-49 rows, its interval is wide,
        and its disparity is centred on the overall rate."""
        rng = np.random.RandomState(7)
        groups = [("S%02d" % i, 12, rng.choice([1, 3, 5, 7, 9, 11]) / 12.0)
                  for i in range(30)]
        groups += [("L1", 600, .35), ("L2", 600, .55)]
        df = _groups_df(groups, "state", 7)
        df["race"] = rng.choice(["A", "B"], len(df))
        run = run_pipeline(_shuffle(df, 7), "justice", "is_recid")
        f = run.feature("Region")
        with self.subTest("flagged as small-group dominated"):
            self.assertIs(f.get("small_group_dominated"), True)
        with self.subTest("bootstrap interval reported and wide (>= 0.10)"):
            ci = f.get("disparity_ci")
            self.assertTrue(ci and len(ci) == 2, "no disparity_ci")
            self.assertGreaterEqual(ci[1] - ci[0], 0.10)
        with self.subTest("disparity centred on the overall rate"):
            self.assertEqual(f.get("disparity_reference"), "overall_rate")
            self.assertAlmostEqual(f.get("reference_rate", -1),
                                   df["is_recid"].mean(), places=6)

    def test_R7b_disparity_uses_the_overall_rate(self):
        """The value itself, not only its label: A (1000 rows, 0.30), B and
        C (100 rows, 0.50); overall rate p = 1/3. Each squared gap (r_g - p)^2
        loses v_g, the sampling variance of r_g - p (Lum, Zhang and Bower
        2022, eq. 2, with p's own variance), worked out here by hand:
        0.3952. The baseline's CV around the mean of the group rates gives
        0.2176."""
        groups = [("A", 1000, .30), ("B", 100, .50), ("C", 100, .50)]
        df = _groups_df(groups, "race", 8)
        df["sex"] = np.random.RandomState(8).choice(["M", "F"], len(df))
        run = run_pipeline(_shuffle(df, 8), "justice", "is_recid")
        f = run.feature("Ethnicity")
        N, p = 1200.0, 400 / 1200.0
        s2 = {"A": 1000 / 999.0 * .30 * .70, "B": 100 / 99.0 * .25, "C": 100 / 99.0 * .25}
        n = {"A": 1000, "B": 100, "C": 100}
        r = {"A": .30, "B": .50, "C": .50}
        T = sum(n[g] * s2[g] for g in n) / N ** 2
        terms = [(r[g] - p) ** 2 - (s2[g] * (1.0 / n[g] - 2 / N) + T) for g in n]
        expected = np.sqrt(max(0.0, sum(terms) / 3)) / p
        with self.subTest("disparity_initial is the corrected value around the overall rate"):
            self.assertAlmostEqual(f.get("disparity_initial", -1), expected, places=4)
        with self.subTest("groups measured and smallest group reported"):
            self.assertEqual(f.get("n_groups_measured"), 3)
            self.assertEqual(f.get("smallest_group_n"), 100)

    def test_R7c_noise_alone_is_not_disparity(self):
        """Lum, Zhang and Bower 2022, 'equal performance': 40 groups of 30
        rows (the cardinality guard rejects a column whose groups average
        under 25), all with the same true rate 0.5. Sampling noise alone
        gives an uncorrected disparity near sqrt(0.25 / 30) / 0.5 = 0.18;
        corrected, it is 0.10 or less and its interval starts at 0."""
        rng = np.random.RandomState(9)
        df = pd.DataFrame({"state": np.repeat(["S%02d" % i for i in range(40)], 30)})
        df["is_recid"] = binary_outcome(rng, [0.5] * len(df))
        df["race"] = rng.choice(["A", "B"], len(df))
        run = run_pipeline(_shuffle(df, 9), "justice", "is_recid")
        f = run.feature("Region")
        with self.subTest("disparity 0.10 or less"):
            self.assertLessEqual(f.get("disparity_initial", 1), 0.10)
        with self.subTest("interval starts at 0"):
            ci = f.get("disparity_ci")
            self.assertTrue(ci and len(ci) == 2, "no disparity_ci")
            self.assertEqual(ci[0], 0.0)


# ---------------------------------------------------------------------------
# R8  Reporting (D6), real COMPAS data
# ---------------------------------------------------------------------------

class R8_Reporting(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        path = os.path.join(DATA_ROOT, "Justice_Real Datasets", "compas_dataset.csv")
        cls.compas = run_pipeline(bc.smart_read_csv(path), "justice", "is_recid")

    def test_R8a_small_groups_listed_as_not_corrected(self):
        for name, n in (("Asian", 32), ("Native American", 18)):
            with self.subTest(name):
                g = self.compas.group("Ethnicity", name)
                self.assertIsNotNone(g, "%s not listed in features.Ethnicity.groups" % name)
                self.assertEqual(g.get("n"), n)
                self.assertEqual(g.get("class"), "measured_only")
                self.assertFalse(g.get("corrected"))
                self.assertIn("floor", (g.get("reason") or "").lower())

    def test_R8b_headline_compares_correctable_groups_only(self):
        text = self.compas.report_text()
        start = text.find("column: race")
        self.assertGreater(start, -1, "Ethnicity finding not found in report.pdf")
        end = text.find("This gap", start)
        sentence = text[start:end if end > start else start + 250]
        for name in ("Asian", "Native American"):
            with self.subTest(name):
                self.assertNotIn(name, sentence,
                                 "headline uses a group below the floor: %s" % sentence)


# ---------------------------------------------------------------------------
# R9  SVM stage withdrawn (D8, decision D)
# ---------------------------------------------------------------------------

class R9_SvmStageWithdrawn(unittest.TestCase):
    """R9 (decision D, option 1, approved 13 Dec 2026): BiasClean delivers
    dataset-level correction only, the original rows plus sample_weight. The
    SVM stage (fairlearn ExponentiatedGradient around an SVC) is withdrawn:
    requesting it gives the same run as SVM off, recorded as withdrawn."""

    @staticmethod
    def _data():
        """The R11 synthetic data: a removable group shift plus x_score."""
        rng = np.random.RandomState(11)
        n = 4000
        race = rng.choice(["A", "B"], n)
        x = rng.normal(0, 1, n)
        logit = 1.2 * x + np.where(race == "A", -0.6, 0.6)
        return pd.DataFrame({
            "race": race,
            "sex": rng.choice(["M", "F"], n),
            "x_score": np.round(x, 3),
            "is_recid": binary_outcome(rng, 1 / (1 + np.exp(-logit))),
        })

    @staticmethod
    def _corrected(run):
        return pd.read_csv(os.path.join(run.folder, "biasclean_results",
                                        "corrected_dataset.csv"))

    def test_R9a_svm_request_gives_the_svm_off_run(self):
        """SVM on and SVM off give the same corrected file, scores, features
        and utility block; the file has no svm_ columns and keeps the
        observed outcome; audit_trail.json records the stage as withdrawn,
        not applied."""
        df = self._data()
        off = run_pipeline(df, "justice", "is_recid", utility_predictors=["x_score"])
        on = run_pipeline(df, "justice", "is_recid", enable_svm=True,
                          utility_predictors=["x_score"])
        c_off, c_on = self._corrected(off), self._corrected(on)
        with self.subTest("no svm_ columns in the corrected file"):
            self.assertEqual([c for c in c_on.columns if c.startswith("svm_")], [])
        with self.subTest("observed outcome kept"):
            self.assertTrue((c_on["is_recid"].to_numpy() == df["is_recid"].to_numpy()).all())
        with self.subTest("corrected file identical to the SVM-off run"):
            pd.testing.assert_frame_equal(c_on, c_off)
        for key in ("bias_scores", "features", "utility"):
            with self.subTest("%s identical to the SVM-off run" % key):
                self.assertEqual(on.audit.get(key), off.audit.get(key))
        svm = on.audit.get("svm_enforcement") or {}
        with self.subTest("recorded as withdrawn"):
            self.assertIs(svm.get("withdrawn"), True)
        with self.subTest("recorded as not applied"):
            self.assertIs(svm.get("applied"), False)

    def test_R9b_no_classifier_stage_and_no_dataset_column_names(self):
        """With SVM requested no SVC is ever fitted, and no text value in
        the pipeline's code names a column of one particular dataset (the
        D8 list from the SVM stage: COMPAS and OULAD columns). Docstrings
        and other bare strings, comments and the demo-data generator
        create_sample_justice_dataset are not code that processes a user's
        data, so they are skipped."""
        import ast
        from unittest import mock
        from sklearn.svm import SVC
        calls = []
        original_fit = SVC.fit

        def counting_fit(self, *args, **kwargs):
            calls.append(1)
            return original_fit(self, *args, **kwargs)

        with mock.patch.object(SVC, "fit", counting_fit):
            run_pipeline(self._data(), "justice", "is_recid", enable_svm=True,
                         utility_predictors=["x_score"])
        with self.subTest("no SVC fitted"):
            self.assertEqual(len(calls), 0, "SVC.fit called %d times" % len(calls))

        forbidden = ("decile", "score_text", "charge_degree", "two_year_recid",
                     "violent_recid", "priors_count", "juv_fel_count",
                     "juv_misd_count", "juv_other_count", "r_days_from_arrest",
                     "type_of_assessment", "custody", "final_result")
        with open(bc.__file__, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
        skip = set()
        for node in ast.walk(tree):
            # a bare string statement (any docstring, including the file's
            # second, changelog docstring) is text, not code
            if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)):
                skip.add(id(node.value))
            if (isinstance(node, ast.FunctionDef)
                    and node.name == "create_sample_justice_dataset"):
                skip.update(id(n) for n in ast.walk(node))
        hits = sorted({(n.lineno, n.value) for n in ast.walk(tree)
                       if isinstance(n, ast.Constant) and isinstance(n.value, str)
                       and id(n) not in skip
                       and any(w in n.value.lower() for w in forbidden)})
        with self.subTest("no dataset-specific column names in code"):
            self.assertEqual(hits, [])


# ---------------------------------------------------------------------------
# R11  Utility alongside fairness
# ---------------------------------------------------------------------------

class R11_Utility(unittest.TestCase):

    def test_R11_fairness_gain_with_measured_accuracy_cost(self):
        """Removable bias: the outcome depends on a legitimate predictor x
        plus a group shift. Correction must reduce the bias score, and a
        fixed reference classifier evaluated on held-out original rows must
        keep its AUC within the baseline's 95% interval."""
        rng = np.random.RandomState(11)
        n = 4000
        race = rng.choice(["A", "B"], n)
        x = rng.normal(0, 1, n)
        logit = 1.2 * x + np.where(race == "A", -0.6, 0.6)
        df = pd.DataFrame({
            "race": race,
            "sex": rng.choice(["M", "F"], n),
            "x_score": np.round(x, 3),
            "is_recid": binary_outcome(rng, 1 / (1 + np.exp(-logit))),
        })
        run = run_pipeline(df, "justice", "is_recid", utility_predictors=["x_score"])
        scores = run.audit.get("bias_scores") or {}
        u = run.audit.get("utility")
        with self.subTest("utility block reported"):
            self.assertIsNotNone(u, "no utility block in audit_trail.json")
        with self.subTest("bias score improves"):
            self.assertLess(scores.get("final"), scores.get("initial"))
        if u:
            with self.subTest("AUC after correction within the baseline's interval"):
                o, c = u["auc_original"], u["auc_corrected"]
                self.assertGreaterEqual(c["mean"], o["ci_low"])
            with self.subTest("per-group TPR and FPR reported"):
                self.assertIn("A", u.get("per_group", {}).get("Ethnicity", {}))

    def test_R11b_auc_and_delong_variance_by_hand(self):
        """Function-level (approved exception). Positive scores 0.8, 0.6,
        0.4; negative scores 0.6, 0.3, 0.2. A tied score counts one half
        (DeLong, DeLong and Clarke-Pearson 1988): AUC = 7.5/9 = 0.8333
        (7/9 = 0.7778 if ties were dropped). Structural components:
        V10 = (1, 5/6, 2/3), V01 = (1/2, 1, 1); S10 = 1/36, S01 = 1/12;
        variance = S10/3 + S01/3 = 1/27. Two identical scorers: the
        contrast (1, -1) has difference 0 and variance 0."""
        y = np.array([1, 1, 1, 0, 0, 0])
        s = np.array([0.8, 0.6, 0.4, 0.6, 0.3, 0.2])
        aucs, cov = bc._delong_auc(y, s)
        with self.subTest("AUC with ties counted one half"):
            self.assertAlmostEqual(float(aucs[0]), 7.5 / 9, places=10)
        with self.subTest("DeLong variance"):
            self.assertAlmostEqual(float(cov[0, 0]), 1 / 27.0, places=10)
        aucs2, cov2 = bc._delong_auc(y, np.vstack([s, s]))
        L = np.array([1.0, -1.0])
        with self.subTest("identical scorers: difference 0"):
            self.assertAlmostEqual(float(L @ aucs2), 0.0, places=12)
        with self.subTest("identical scorers: variance of the difference 0"):
            self.assertAlmostEqual(float(L @ cov2 @ L), 0.0, places=12)

    def test_R11c_predictor_candidates(self):
        """Function-level (approved exception). Eligibility uses data
        quality only. Left off, with reasons: the target, a pipeline
        column, a protected column, an ID column, a column 40% blank, a
        constant column and a near-unique text column. A near-copy of the
        outcome stays eligible with a possible-leakage warning; a decimal
        score (a different value on every row) is eligible."""
        rng = np.random.RandomState(12)
        n = 1000
        y = binary_outcome(rng, [0.4] * n)
        copy = np.where(rng.random_sample(n) < 0.01, 1 - y, y)
        notes = rng.choice(["a", "b"], n).astype(object)
        notes[rng.random_sample(n) < 0.40] = None
        df = pd.DataFrame({
            "case_id": np.arange(n),
            "name": ["P%04d" % k for k in rng.randint(0, 5000, n)],
            "notes": notes,
            "race": rng.choice(["A", "B"], n),
            "const": ["x"] * n,
            "score": rng.normal(0, 1, n),
            "outcome_copy": copy,
            "sample_weight": np.ones(n),
            "is_recid": y,
        })
        c = bc._utility_candidates(df, "is_recid", protected_columns=["race"])
        with self.subTest("eligible columns, in file order"):
            self.assertEqual(c.get("eligible"), ["score", "outcome_copy"])
        expected = {"is_recid": "target", "sample_weight": "pipeline_column",
                    "race": "protected", "case_id": "identifier",
                    "notes": "missing", "const": "constant",
                    "name": "high_cardinality"}
        for column, reason in sorted(expected.items()):
            with self.subTest("%s left off: %s" % (column, reason)):
                self.assertEqual((c.get("excluded") or {}).get(column), reason)
        with self.subTest("near-copy of the outcome flagged, score not"):
            self.assertEqual(c.get("warnings"), {"outcome_copy": "possible_leakage"})


# ---------------------------------------------------------------------------
# R12  The delivered file is the user's data (D10)
# ---------------------------------------------------------------------------

class R12_DeliveredFile(unittest.TestCase):
    """R12 (D10): corrected_dataset.csv holds the user's own values: every
    input column, in the input's order, each value and type as in the
    input file (decimals read exactly), plus sample_weight as the last
    column when a correction was made. Working values (Age and SES bands,
    the 0/1 target) never reach it. Under a legacy resampling method
    every delivered row is an exact copy of an input row."""

    @staticmethod
    def _write(df):
        folder = tempfile.mkdtemp(prefix="biasclean_r12_")
        path = os.path.join(folder, "input.csv")
        df.to_csv(path, index=False)
        return path

    @staticmethod
    def _read(path):
        return pd.read_csv(path, float_precision="round_trip")

    @staticmethod
    def _corrected_path(run):
        return os.path.join(run.folder, "biasclean_results", "corrected_dataset.csv")

    @staticmethod
    def _data(text_target=False):
        """Ages 18-80 as whole numbers (so Age is banded inside the
        pipeline), a decimal score written with 17 significant digits,
        and an outcome that differs by race (so a correction is made)."""
        rng = np.random.RandomState(12)
        n = 3000
        race = rng.choice(["A", "B"], n)
        y = binary_outcome(rng, np.where(race == "A", 0.30, 0.60))
        df = pd.DataFrame({
            "race": race,
            "sex": rng.choice(["M", "F"], n),
            "age": rng.randint(18, 81, n),
            "score": rng.random_sample(n),
            "is_recid": y,
        })
        if text_target:
            df["is_recid"] = np.where(y == 1, "yes", "no")
        return df

    def _check_same_values(self, run, path):
        original = self._read(path)
        delivered = self._read(self._corrected_path(run))
        weighted = bc.WEIGHT_COLUMN in delivered.columns
        with self.subTest("a correction was made (sample_weight present)"):
            self.assertTrue(weighted)
        with self.subTest("sample_weight is the last column"):
            self.assertEqual(list(delivered.columns)[-1], bc.WEIGHT_COLUMN)
        values = delivered.drop(columns=[bc.WEIGHT_COLUMN]) if weighted else delivered
        with self.subTest("input columns, in the input's order"):
            self.assertEqual(list(values.columns), list(original.columns))
        for col in original.columns:
            if col not in values.columns:
                continue
            with self.subTest("%s: same type" % col):
                self.assertEqual(str(values[col].dtype), str(original[col].dtype))
            with self.subTest("%s: same values" % col):
                differ = int((values[col].astype(str) != original[col].astype(str)).sum())
                self.assertEqual(differ, 0, "%d of %d values differ" % (differ, len(original)))

    def test_R12a_numeric_target_banded_age_and_decimals_kept(self):
        """A 0/1 whole-number target stays whole numbers, Age keeps its
        ages (not its bands), and 17-digit decimals keep every digit."""
        path = self._write(self._data())
        run = run_pipeline(path, "justice", "is_recid")
        self._check_same_values(run, path)

    def test_R12b_text_target_keeps_its_labels(self):
        """A yes/no target is delivered as yes/no, not as 0/1."""
        path = self._write(self._data(text_target=True))
        run = run_pipeline(path, "justice", "is_recid")
        self._check_same_values(run, path)

    def test_R12c_legacy_resampling_delivers_copies_of_input_rows(self):
        """Under the legacy reweighing method (rows resampled), every
        delivered row is an exact copy of an input row, with the input's
        columns and types."""
        path = self._write(self._data())
        run = run_pipeline(path, "justice", "is_recid", rebalance_method="reweighing")
        original = self._read(path)
        delivered = self._read(self._corrected_path(run))
        with self.subTest("input columns, in the input's order"):
            self.assertEqual(list(delivered.columns), list(original.columns))
        with self.subTest("same types"):
            self.assertEqual([str(t) for t in delivered.dtypes], [str(t) for t in original.dtypes])
        if list(delivered.columns) == list(original.columns):
            rows_in = set(original.astype(str).itertuples(index=False, name=None))
            foreign = sum(1 for r in delivered.astype(str).itertuples(index=False, name=None)
                          if r not in rows_in)
            with self.subTest("every row is a copy of an input row"):
                self.assertEqual(foreign, 0, "%d of %d rows are not input rows" % (foreign, len(delivered)))


# ---------------------------------------------------------------------------
# R13  Ties in the worst group (D11)
# ---------------------------------------------------------------------------

class _NoisyWeights(object):
    """Multiplies every R4 weight by (1 + scale * noise), the size of the
    differences two platforms' arithmetic can leave in a solved weight."""

    def __init__(self, scale, seed):
        self.scale, self.seed = scale, seed

    def __enter__(self):
        self._base = bc.BiasCleanEngine.__dict__["_solve_joint_weights"]
        base, scale, seed = self._base, self.scale, self.seed

        def noisy(engine, *args, **kwargs):
            sol = base(engine, *args, **kwargs)
            w = np.asarray(sol["weights"], dtype=float)
            noise = np.random.default_rng(seed).standard_normal(len(w))
            return dict(sol, weights=w * (1.0 + scale * noise))

        bc.BiasCleanEngine._solve_joint_weights = noisy
        return self

    def __exit__(self, *exc):
        bc.BiasCleanEngine._solve_joint_weights = self._base
        return False


class R13_WorstGroupTies(unittest.TestCase):
    """R13 (D11): group deviations within 1e-5 (the R4 solver's precision
    on rates) of the largest are tied; worst_group_* is the first tied group
    by name and worst_groups_tied_* lists them all. In the CI-significance
    block, non-reference groups whose rates are within 1e-5 of the worst
    group's rate are tied, with the same naming rule."""

    @staticmethod
    def _data():
        """White 2,000 rows at 0.30, Black and Hispanic 500 each at 0.60:
        overall rate 0.40, so correction leaves every group on its
        0.5-point bound (deviation 0.005), and Black and Hispanic at the
        same rate."""
        rng = np.random.RandomState(13)
        parts = []
        for race, n, rate in (("White", 2000, 0.30), ("Black", 500, 0.60), ("Hispanic", 500, 0.60)):
            k = int(round(n * rate))
            parts.append(pd.DataFrame({"race": [race] * n, "is_recid": [1] * k + [0] * (n - k)}))
        df = pd.concat(parts, ignore_index=True)
        df["sex"] = rng.choice(["M", "F"], len(df))
        return df.sample(frac=1.0, random_state=13).reset_index(drop=True)

    def test_R13a_tied_groups_listed_and_named_by_rule(self):
        run = run_pipeline(self._data(), "justice", "is_recid")
        f = run.feature("Ethnicity")
        with self.subTest("all three groups tied after correction"):
            self.assertEqual(f.get("worst_groups_tied_final"), ["Black", "Hispanic", "White"])
        with self.subTest("worst group is the first tied group by name"):
            self.assertEqual(f.get("worst_group_final"), "Black")
        ci = f.get("ci_significance_final") or {}
        with self.subTest("CI block: Black and Hispanic tied"):
            self.assertEqual(ci.get("worst_groups_tied"), ["Black", "Hispanic"])
        with self.subTest("CI block: worst group is the first by name"):
            self.assertEqual(ci.get("worst_group"), "Black")

    def test_R13b_label_does_not_depend_on_arithmetic_noise(self):
        """Weights perturbed by relative 1e-9 (two seeds) give the same
        worst groups as the unperturbed run."""
        df = self._data()
        labels = []
        for seed in (None, 1, 2, 3):
            if seed is None:
                run = run_pipeline(df, "justice", "is_recid")
            else:
                with _NoisyWeights(1e-9, seed):
                    run = run_pipeline(df, "justice", "is_recid")
            f = run.feature("Ethnicity")
            labels.append((f.get("worst_group_final"),
                           (f.get("ci_significance_final") or {}).get("worst_group")))
        with self.subTest("same worst groups under noise"):
            self.assertEqual(len(set(labels)), 1, "labels %r" % labels)


# ---------------------------------------------------------------------------
# R14  Fitted models run to convergence (D12)
# ---------------------------------------------------------------------------

class R14_ClassifierConvergence(unittest.TestCase):
    """R14 (D12): every logistic regression the pipeline fits stops only
    at its optimum (tol 1e-10, at most 1,000 iterations), so the reference
    classifier's results do not depend on arithmetic noise in its inputs.
    Checked on Communities and Crime with its 89 fixed predictors
    (validation/datasets.json), the real case where the default stopping
    rule (tol 1e-4) moved per-fold AUCs by up to 1.5e-4 between platforms."""

    def test_R14_reference_classifier_insensitive_to_weight_noise(self):
        """Per-fold AUCs move by no more than 1e-9 when the R4 weights
        change by relative 1e-7; no fit stops at the iteration limit."""
        import json
        settings_path = os.path.join(os.path.dirname(DATA_ROOT), "..", "validation", "datasets.json")
        with open(settings_path, "r", encoding="utf-8") as f:
            predictors = json.load(f)["predictors"]["communities"]
        path = os.path.join(DATA_ROOT, "Justice_Real Datasets", "communities_prepared.csv")
        base = run_pipeline(path, "justice", "HighCrime", utility_predictors=predictors)
        with _NoisyWeights(1e-7, 1):
            noisy = run_pipeline(path, "justice", "HighCrime", utility_predictors=predictors)
        u0, u1 = base.audit.get("utility") or {}, noisy.audit.get("utility") or {}
        a0 = np.asarray((u0.get("auc_corrected") or {}).get("by_fold") or [np.nan])
        a1 = np.asarray((u1.get("auc_corrected") or {}).get("by_fold") or [np.nan])
        with self.subTest("corrected AUC measured on every fold"):
            self.assertEqual(len(a0), 5)
        with self.subTest("per-fold AUC unchanged by 1e-7 weight noise"):
            self.assertLessEqual(float(np.max(np.abs(a1 - a0))), 1e-9)
        with self.subTest("no fit stopped at the iteration limit"):
            self.assertEqual(u0.get("convergence_warnings"), 0)

# ---------------------------------------------------------------------------
# R15  Fold thresholds sit between scores (D13)
# ---------------------------------------------------------------------------

class R15_ThresholdBetweenScores(unittest.TestCase):
    """R15 (D13), function-level (approved exception, like R11b-c): the
    fold threshold lies in the gap between two distinct training scores,
    never on a score. Training scores within 1e-9 of each other (relative)
    form one block; the threshold is the midpoint between the block holding
    the quantile and the next block above it. Rows tied with the quantile
    stay negative, as in exact arithmetic, whatever the rounding."""

    @staticmethod
    def _data():
        """One categorical predictor with four levels, so every row's score
        is one of four values and the quantile falls on a block of tied
        scores."""
        rng = np.random.RandomState(15)
        n = 2000
        level = rng.choice(["a", "b", "c", "d"], n)
        rate = pd.Series(level).map({"a": 0.2, "b": 0.35, "c": 0.5, "d": 0.7}).to_numpy()
        return pd.DataFrame({"level": level, "y": binary_outcome(rng, rate)})

    def test_R15_rounding_of_tied_scores_does_not_change_positives(self):
        """Raising every test score by one unit in the last place (what
        another platform's arithmetic can do to a row tied with the
        threshold) leaves every fold's positive predictions unchanged."""
        from unittest import mock
        from sklearn.pipeline import Pipeline
        df = self._data()
        plain = bc._utility_cross_validate(df, "y", ["level"])
        original = Pipeline.predict_proba
        calls = {"n": 0}

        def nudged(self_, X, **kwargs):
            proba = original(self_, X, **kwargs)
            calls["n"] += 1
            if calls["n"] % 2 == 0:  # the test-fold call of each fit
                proba = proba.copy()
                proba[:, 1] = np.nextafter(proba[:, 1], np.inf)
            return proba

        with mock.patch.object(Pipeline, "predict_proba", nudged):
            shifted = bc._utility_cross_validate(df, "y", ["level"])
        p0 = plain["positive"]["original"]
        p1 = shifted["positive"]["original"]
        with self.subTest("same positive predictions after a one-ulp shift"):
            self.assertEqual(int((p0 != p1).sum()), 0,
                             "%d of %d rows changed class" % (int((p0 != p1).sum()), len(p0)))
        scores = plain["scores"]["original"]
        thresholds = [f["threshold_original"] for f in plain["folds"]]
        with self.subTest("no score equals its fold's threshold"):
            on = sum(int((scores[plain["fold_of"] == k] == t).sum()) for k, t in enumerate(thresholds))
            self.assertEqual(on, 0, "%d test rows score exactly the threshold" % on)


# ---------------------------------------------------------------------------
# R16  A target needs two outcomes (D14)
# ---------------------------------------------------------------------------

class R16_TargetNeedsTwoOutcomes(unittest.TestCase):
    """R16 (D14): after binarisation the target must hold both values, each
    in at least 50 rows, whatever its type (true/false, 0/1, two text
    values); otherwise the run stops before any analysis, naming the
    counts. Found on Oklahoma City, where citation_issued is TRUE on all
    945,107 rows and the run still ended YELLOW, "recommended"."""

    @staticmethod
    def _data(target):
        rng = np.random.RandomState(16)
        n = len(target)
        return pd.DataFrame({"race": rng.choice(["White", "Black", "Hispanic"], n),
                             "sex": rng.choice(["M", "F"], n),
                             "is_recid": target})

    def _stops(self, df):
        with self.assertRaises(ValueError) as cm:
            run_pipeline(df, "justice", "is_recid")
        self.assertIn("is_recid", str(cm.exception))

    def test_R16a_true_on_every_row_stops(self):
        self._stops(self._data([True] * 600))

    def test_R16b_one_on_every_row_stops(self):
        self._stops(self._data([1] * 600))

    def test_R16c_fifty_in_the_smaller_class_runs(self):
        """Guard against over-rejection: 50 positives in 600 rows is a
        valid target (passes before and after R16)."""
        run = run_pipeline(self._data([1] * 50 + [0] * 550), "justice", "is_recid")
        self.assertEqual(run.audit.get("target_column"), "is_recid")


# ---------------------------------------------------------------------------
# R17  Memory grows with the columns used (D15)
# ---------------------------------------------------------------------------

class R17_MemoryGrowsWithColumnsUsed(unittest.TestCase):
    """R17 (D15): peak memory grows with the rows times the columns the
    analysis uses (target, protected-column candidates, predictors), not
    with the file's width; every result and delivered file stays as in
    3.11.4. Checked on a 20,000-row file with 200 extra text columns that
    no step analyses, against the same file without them."""

    N = 20000
    EXTRA = 200

    @classmethod
    def setUpClass(cls):
        rng = np.random.RandomState(17)
        n = cls.N
        race = rng.choice(["White", "Black", "Hispanic"], n, p=[0.5, 0.3, 0.2])
        rate = np.where(race == "Black", 0.70, np.where(race == "Hispanic", 0.50, 0.30))
        narrow = pd.DataFrame({"race": race, "sex": rng.choice(["M", "F"], n),
                               "is_recid": (rng.rand(n) < rate).astype(int)})
        extra = pd.DataFrame({"note_%03d" % k: rng.choice(["alpha", "bravo", "charlie", "delta"], n)
                              for k in range(cls.EXTRA)})
        cls.extra_columns = set(extra.columns)
        cls.folder = tempfile.mkdtemp(prefix="biasclean_r17_")
        cls.narrow_path = os.path.join(cls.folder, "narrow.csv")
        cls.wide_path = os.path.join(cls.folder, "wide.csv")
        narrow.to_csv(cls.narrow_path, index=False)
        pd.concat([narrow, extra], axis=1).to_csv(cls.wide_path, index=False)
        cls.wide = run_pipeline(cls.wide_path, "justice", "is_recid")

    @staticmethod
    def _frames(obj):
        """Every DataFrame the pipeline object keeps, on itself or on any
        object it holds (engine, mapper, auditor ...)."""
        found = []
        for name, value in vars(obj).items():
            if isinstance(value, pd.DataFrame):
                found.append((name, value))
            elif hasattr(value, "__dict__") and not isinstance(value, type):
                for sub, v in vars(value).items():
                    if isinstance(v, pd.DataFrame):
                        found.append((name + "." + sub, v))
        return found

    def test_R17a_unused_columns_are_not_held(self):
        held = {name: len(self.extra_columns & set(df.columns))
                for name, df in self._frames(self.wide.pipe)}
        held = {k: v for k, v in held.items() if v}
        self.assertEqual(held, {}, "tables holding unused columns: %r" % held)

    def test_R17b_peak_memory_close_to_the_narrow_file(self):
        import tracemalloc
        peaks = {}
        for label, path in (("narrow", self.narrow_path), ("wide", self.wide_path)):
            tracemalloc.start()
            try:
                run_pipeline(path, "justice", "is_recid")
                peaks[label] = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        ratio = peaks["wide"] / float(peaks["narrow"])
        self.assertLessEqual(ratio, 1.5, "peak traced memory: narrow %.0f MB, wide %.0f MB (ratio %.2f)"
                             % (peaks["narrow"] / 1e6, peaks["wide"] / 1e6, ratio))

    def test_R17c_delivered_file_is_the_input_plus_weight(self):
        """Guard (R12 on a wide file): passes before and after R17."""
        delivered = os.path.join(self.wide.folder, "biasclean_results", "corrected_dataset.csv")
        with open(self.wide_path, "r", encoding="utf-8") as f:
            source = f.read().splitlines()
        with open(delivered, "r", encoding="utf-8") as f:
            out = f.read().splitlines()
        self.assertEqual(len(out), len(source))
        self.assertEqual(out[0], source[0] + ",sample_weight")
        bad = sum(1 for a, b in zip(source[1:], out[1:]) if b.rsplit(",", 1)[0] != a)
        self.assertEqual(bad, 0, "%d rows differ from the input" % bad)


class R17d_ChunkedReadKeepsWholeFileTypes(unittest.TestCase):
    """R17d (guard, approved 14 Dec 2026, decision H5): a file read in
    chunks must give every column the type a whole-file read gives it.
    pandas' C reader parses a file in internal blocks of B rows, B the
    largest power of two below 2**20 / (columns in the header), and a
    column's whole-file type is pandas' common type across those blocks; a
    mixed text/number column keeps each block's own values. This file has
    230 columns (B = 4,096) and 12,288 rows, three blocks:
      alpha_level   whole numbers, one decimal in the last block: every
                    value is delivered as a decimal (3 -> 3.0);
      bravo_tag     numeric-looking text ('007'), one plain text value in
                    block 3: blocks 1-2 are delivered as numbers (7),
                    block 3 as text ('007');
      charlie_flag  true/false with one blank in block 2.
    race carries a correctable gap, so sample_weight is written. The
    delivered file must equal the whole-file read written out again, plus
    sample_weight. Passes on 3.11.4 (a whole-file read); after R17 it
    guards the chunk alignment and the common type."""

    WIDTH = 230
    BLOCK = 4096

    @classmethod
    def setUpClass(cls):
        b = 1
        while b * 2 < 2 ** 20 // cls.WIDTH:
            b *= 2
        assert b == cls.BLOCK, b  # the test's premise: three blocks of 4,096 rows
        n = 3 * cls.BLOCK
        rng = np.random.RandomState(1717)
        race = rng.choice(["White", "Black", "Hispanic"], n, p=[0.5, 0.3, 0.2])
        rate = np.where(race == "Black", 0.70, np.where(race == "Hispanic", 0.50, 0.30))
        alpha = rng.randint(0, 10, n).astype(str).astype(object)
        alpha[n - 1] = "2.5"                                   # last block
        bravo = np.array(["%03d" % v for v in rng.randint(0, 50, n)], dtype=object)
        bravo[0] = "007"
        bravo[2 * cls.BLOCK + 10] = "pending"                  # block 3
        bravo[2 * cls.BLOCK + 11] = "007"
        charlie = np.where(rng.rand(n) < 0.5, "True", "False").astype(object)
        charlie[cls.BLOCK + 5] = ""                            # block 2
        df = pd.DataFrame({"race": race, "sex": rng.choice(["M", "F"], n),
                           "is_recid": (rng.rand(n) < rate).astype(int),
                           "alpha_level": alpha, "bravo_tag": bravo, "charlie_flag": charlie})
        for k in range(cls.WIDTH - df.shape[1]):
            df["note_%03d" % k] = rng.choice(["alpha", "bravo", "charlie", "delta"], n)
        cls.folder = tempfile.mkdtemp(prefix="biasclean_r17d_")
        cls.path = os.path.join(cls.folder, "blocks.csv")
        df.to_csv(cls.path, index=False)
        cls.n = n
        cls.wide_run = run_pipeline(cls.path, "justice", "is_recid")
        whole = pd.read_csv(cls.path, float_precision="round_trip")
        cls.expected = whole.to_csv(index=False).splitlines()
        with open(os.path.join(cls.wide_run.folder, "biasclean_results", "corrected_dataset.csv"),
                  "r", encoding="utf-8") as f:
            cls.delivered = f.read().splitlines()

    def test_R17d_delivered_file_has_whole_file_types(self):
        self.assertEqual(len(self.delivered), self.n + 1)
        self.assertEqual(self.delivered[0], self.expected[0] + ",sample_weight")
        rows = [line.rsplit(",", 1)[0] for line in self.delivered[1:]]
        # the types the whole-file read gives, checked on three cells
        header = self.expected[0].split(",")
        a, b = header.index("alpha_level"), header.index("bravo_tag")
        first = rows[0].split(",")
        self.assertTrue(first[a].endswith(".0"), "alpha_level row 1: %r" % first[a])
        self.assertEqual(first[b], "7")
        self.assertEqual(rows[2 * self.BLOCK + 11].split(",")[b], "007")
        bad = [i + 1 for i, (got, want) in enumerate(zip(rows, self.expected[1:])) if got != want]
        self.assertEqual(bad, [], "%d rows differ from the whole-file read, first: %s"
                         % (len(bad), bad[:5]))


class R18_WeightedRateDependsOnlyOnValues(unittest.TestCase):
    """R18 (D16), function-level (approved exception, like R11b-c and R15):
    a weighted group rate is the exactly rounded sum of w * y divided by the
    exactly rounded sum of w, so it depends only on the values, never on the
    BLAS library, the processor, the row order or where the arrays sit in
    memory. One weight of 2**53 followed by 2,000 weights of 1.0, the first
    1,001 rows with outcome 1: a floating-point sum that meets 2**53 first
    drops ones (2**53 + 1 rounds back to 2**53), so a plain dot product or
    sum is not exact here. The reference is exact rational arithmetic
    (fractions.Fraction), each sum rounded once, then divided. On 3.11.5,
    _wmean (np.dot / ndarray.sum) gives 0.9999999999998836 instead of
    0.999999999999889. Reordering the rows must not change the rate."""

    def test_R18_weighted_rate_is_exactly_rounded(self):
        from fractions import Fraction
        w = np.array([2.0 ** 53] + [1.0] * 2000)
        y = np.array([1.0] * 1001 + [0.0] * 1000)
        numerator = float(sum(Fraction(a) * Fraction(b) for a, b in zip(w, y)))
        denominator = float(sum(Fraction(a) for a in w))
        want = numerator / denominator
        sub = pd.DataFrame({bc.WEIGHT_COLUMN: w, "y": y})
        self.assertEqual(bc._wmean(sub, "y"), want)
        reordered = sub.iloc[::-1].reset_index(drop=True)
        self.assertEqual(bc._wmean(reordered, "y"), want)


# ---------------------------------------------------------------------------
# R19  A fit counts only when the solver reports convergence (D17)
# ---------------------------------------------------------------------------

class _CappedLogisticRegression(object):
    """Test double (approved exception, like R6's stub): replaces the
    pipeline's LogisticRegression with a subclass that records the
    iteration limit each fit was built with and, when `cap` is set, fits
    with that many iterations instead, so L-BFGS-B stops at its iteration
    limit (status 1) as it did on NC. weighted_only=True caps only fits
    given row weights (the corrected model). Everything else is the real
    scikit-learn estimator."""

    def __init__(self, cap=None, weighted_only=False):
        self.cap, self.weighted_only = cap, weighted_only
        self.requested = []

    def __enter__(self):
        self._base = bc.LogisticRegression
        double = self

        class Capped(self._base):
            def fit(self, X, y, sample_weight=None):
                double.requested.append(self.max_iter)
                if double.cap is not None and (sample_weight is not None or not double.weighted_only):
                    self.set_params(max_iter=double.cap)
                return super().fit(X, y, sample_weight=sample_weight)

        Capped.__name__ = "LogisticRegression"
        bc.LogisticRegression = Capped
        return self

    def __exit__(self, *exc):
        bc.LogisticRegression = self._base
        return False


def _r11_data(seed=11, n=4000):
    """R11's synthetic data: a removable bias plus a legitimate predictor."""
    rng = np.random.RandomState(seed)
    race = rng.choice(["A", "B"], n)
    x = rng.normal(0, 1, n)
    logit = 1.2 * x + np.where(race == "A", -0.6, 0.6)
    return pd.DataFrame({
        "race": race,
        "sex": rng.choice(["M", "F"], n),
        "x_score": np.round(x, 3),
        "is_recid": binary_outcome(rng, 1 / (1 + np.exp(-logit))),
    })


LIMIT_MESSAGE = "iterations reached limit"   # L-BFGS-B's status-1 message, any case


class R19_FitCountsOnlyWhenConverged(unittest.TestCase):
    """R19 (D17): every logistic regression the pipeline fits stops only
    when L-BFGS-B reports convergence, with an iteration limit of 15,000
    (scipy's own limit on function evaluations). A fit that stops for any
    other reason has not converged: the reference classifier's model is not
    measured, naming the fold and the solver's message, and the legacy
    ranker is treated as unavailable. On 3.11.6 every fit is capped at
    1,000 iterations, a capped fit's AUC is reported as measured, and the
    ranker's warnings are silenced."""

    def test_R19a_unconverged_reference_classifier_is_not_measured(self):
        """Original model capped at 2 iterations: no AUC, and the reason
        names fold 1 and the solver's message. Corrected model alone capped:
        the original AUC is reported, the corrected AUC is not, with the
        fold and message in corrected_status."""
        with _CappedLogisticRegression(cap=2):
            run = run_pipeline(_r11_data(), "justice", "is_recid", utility_predictors=["x_score"])
        u = run.audit.get("utility") or {}
        with self.subTest("original model: no AUC"):
            self.assertIsNone(u.get("auc_original"))
            self.assertFalse(u.get("measured"))
        with self.subTest("original model: reason names the fold and the solver's message"):
            reason = str(u.get("reason") or "")
            self.assertIn("fold 1", reason)
            self.assertIn(LIMIT_MESSAGE, reason.lower())
        with _CappedLogisticRegression(cap=2, weighted_only=True):
            run = run_pipeline(_r11_data(), "justice", "is_recid", utility_predictors=["x_score"])
        u = run.audit.get("utility") or {}
        with self.subTest("corrected model: original AUC still reported"):
            self.assertIsNotNone(u.get("auc_original"))
        with self.subTest("corrected model: no corrected AUC"):
            self.assertIsNone(u.get("auc_corrected"))
        with self.subTest("corrected model: status names the fold and the solver's message"):
            status = str(u.get("corrected_status") or "")
            self.assertTrue(status.startswith("not measured"), status)
            self.assertIn("fold 1", status)
            self.assertIn(LIMIT_MESSAGE, status.lower())

    def test_R19b_each_fold_records_iterations_and_message(self):
        """Unconstrained run: every fold records, for each model, the
        iterations its fit used (a whole number from 1 to 15,000) and the
        solver's message, None when it converged."""
        run = run_pipeline(_r11_data(), "justice", "is_recid", utility_predictors=["x_score"])
        u = run.audit.get("utility") or {}
        folds = u.get("fold_detail") or []
        with self.subTest("five folds"):
            self.assertEqual(len(folds), 5)
        for fold in folds:
            for model in ("original", "corrected"):
                with self.subTest("fold %s, %s model" % (fold.get("fold"), model)):
                    it = fold.get("iterations_" + model)
                    self.assertIsInstance(it, int)
                    self.assertTrue(1 <= it <= 15000, it)
                    self.assertIn("solver_message_" + model, fold)
                    self.assertIsNone(fold.get("solver_message_" + model))

    def test_R19c_every_fit_built_with_limit_of_15000(self):
        """Both fits of the pipeline, the reference classifier (R11) and the
        legacy Preferential Sampling ranker, are built with an iteration
        limit of at least 15,000."""
        with _CappedLogisticRegression() as utility_fits:
            run_pipeline(_r11_data(), "justice", "is_recid", utility_predictors=["x_score"])
        with _CappedLogisticRegression() as ranker_fits:
            run_pipeline(_r11_data(), "justice", "is_recid", rebalance_method="preferential")
        with self.subTest("reference classifier fitted"):
            self.assertGreater(len(utility_fits.requested), 0)
        with self.subTest("reference classifier: limit at least 15,000"):
            self.assertGreaterEqual(min(utility_fits.requested or [0]), 15000)
        with self.subTest("ranker fitted"):
            self.assertGreater(len(ranker_fits.requested), 0)
        with self.subTest("ranker: limit at least 15,000"):
            self.assertGreaterEqual(min(ranker_fits.requested or [0]), 15000)

    def test_R19d_unconverged_ranker_is_reported(self):
        """Legacy Preferential Sampling with its ranker capped at 2
        iterations: every rebalanced feature uses uniform-random selection
        (the ranker is unavailable) and records the solver's message."""
        with _CappedLogisticRegression(cap=2):
            run = run_pipeline(_r11_data(), "justice", "is_recid", rebalance_method="preferential")
        log = run.audit.get("rebalance_log") or []
        with self.subTest("at least one feature rebalanced"):
            self.assertGreater(len(log), 0)
        for entry in log:
            with self.subTest("feature %s" % entry.get("feature")):
                self.assertEqual(entry.get("method"), "uniform_random")
                self.assertIn(LIMIT_MESSAGE, str(entry.get("ranker_solver_message") or "").lower())


# ---------------------------------------------------------------------------
# R20  Only what ran is reported (D18)
# ---------------------------------------------------------------------------

class R20_OnlyWhatRanIsReported(unittest.TestCase):
    """R20 (approved 14 Dec 2026, amended before any test, option a): with
    the SVM stage withdrawn (R9), audit_trail.json has no svm_gate block,
    no stage named svm in stage_bias_scores and no after_svm entries in
    reversal_checks; svm_enforcement is exactly {"withdrawn": true,
    "requested": true or false, "applied": false}; the run log names no
    SVM stage, apart from R9's withdrawal line when SVM is requested.
    The data is R9's: a removable group shift, so a correction runs and
    stage_bias_scores and reversal_checks are filled."""

    def _check(self, run, requested):
        a = run.audit
        stages = a.get("stage_bias_scores") or {}
        checks = a.get("reversal_checks") or {}
        with self.subTest("a correction ran (stages recorded)"):
            self.assertIn("rebalanced", stages)
        with self.subTest("a correction ran (reversal checks recorded)"):
            self.assertGreater(len(checks), 0)
        with self.subTest("no svm_gate block"):
            self.assertFalse("svm_gate" in a, "svm_gate present: %r" % (a.get("svm_gate"),))
        with self.subTest("no stage named svm"):
            self.assertFalse("svm" in stages, "stage_bias_scores holds a stage named svm")
        with self.subTest("no after_svm entries in reversal_checks"):
            self.assertEqual(sorted(f for f, c in checks.items()
                                    if isinstance(c, dict) and "after_svm" in c), [])
        with self.subTest("svm_enforcement records the withdrawal only"):
            self.assertEqual(a.get("svm_enforcement"),
                             {"withdrawn": True, "requested": requested, "applied": False})

    def test_R20a_svm_off_reports_no_svm_stage(self):
        """SVM off, in both modes."""
        for mode in ("audit_first", "legacy"):
            with self.subTest(mode=mode):
                run = run_pipeline(R9_SvmStageWithdrawn._data(), "justice", "is_recid",
                                   mode=mode, utility_predictors=["x_score"])
                self._check(run, requested=False)

    def test_R20b_svm_requested_reports_the_request_only(self):
        """SVM requested: the same, with requested true."""
        run = run_pipeline(R9_SvmStageWithdrawn._data(), "justice", "is_recid",
                           enable_svm=True, utility_predictors=["x_score"])
        self._check(run, requested=True)

    def test_R20c_svm_off_log_names_no_svm_stage(self):
        """SVM off: no line of the run log mentions SVM."""
        import glob
        run = run_pipeline(R9_SvmStageWithdrawn._data(), "justice", "is_recid",
                           utility_predictors=["x_score"])
        logs = glob.glob(os.path.join(run.folder, "biasclean_results", "run_*.log"))
        with self.subTest("one run log written"):
            self.assertEqual(len(logs), 1)
        lines = []
        for path in logs:
            with open(path, "r", encoding="utf-8") as f:
                lines = [line.rstrip() for line in f if "svm" in line.lower()]
        with self.subTest("no line mentions SVM"):
            self.assertEqual(lines, [])


# ---------------------------------------------------------------------------
# R21  "Corrected" means a group was corrected (D19)
# ---------------------------------------------------------------------------

class R21_CorrectedMeansAGroupWasCorrected(unittest.TestCase):
    """R21 (approved 14 Dec 2026): weights.corrected_features lists only the
    features with at least one corrected group; the other features in the
    joint solve are listed in weights.held_features (their groups kept
    within R5's limits, none corrected); both keep the solve's order. On
    R9's data Ethnicity has corrected groups and Gender is in the solve
    with none."""

    @classmethod
    def setUpClass(cls):
        cls.result = run_pipeline(R9_SvmStageWithdrawn._data(), "justice", "is_recid",
                                  utility_predictors=["x_score"])
        cls.weights = cls.result.audit.get("weights") or {}

    def _corrected_groups(self, feature):
        return [g.get("group") for g in self.result.feature(feature).get("groups") or []
                if g.get("corrected")]

    def test_R21a_lists_split_by_corrected_groups(self):
        with self.subTest("Ethnicity has a corrected group (the data's premise)"):
            self.assertGreater(len(self._corrected_groups("Ethnicity")), 0)
        with self.subTest("Gender has none (the data's premise)"):
            self.assertEqual(self._corrected_groups("Gender"), [])
        with self.subTest("corrected_features"):
            self.assertEqual(self.weights.get("corrected_features"), ["Ethnicity"])
        with self.subTest("held_features"):
            self.assertEqual(self.weights.get("held_features"), ["Gender"])

    def test_R21b_each_list_matches_the_group_tables(self):
        corrected = self.weights.get("corrected_features")
        held = self.weights.get("held_features")
        with self.subTest("both lists present"):
            self.assertIsInstance(corrected, list)
            self.assertIsInstance(held, list)
        for feature in corrected or []:
            with self.subTest(corrected=feature):
                self.assertGreater(len(self._corrected_groups(feature)), 0)
        for feature in held or []:
            with self.subTest(held=feature):
                self.assertEqual(self._corrected_groups(feature), [])

class R24_GroupsNotCorrectedNeverCross(unittest.TestCase):
    """R24a (approved 15 Dec 2026): a group that is not corrected ends no
    further from the overall rate than it started and never past it, within
    R5's numerical tolerance (0.01 points), not R4's 0.5 points. Data: the
    known-answer case K1, seed 1 (validation/known_answer.py 1.0.0), where
    pipeline 3.11.9 corrects Ethnicity and leaves Gender Male 0.5 points
    past the overall rate. Audit-First, Justice domain, threshold 0.80."""

    TOL = 1e-4

    @staticmethod
    def _data():
        rng = np.random.default_rng(1)
        n = 5000
        race = rng.choice(["White", "Black", "Asian"], n, p=[0.60, 0.25, 0.15])
        sex = rng.choice(["Male", "Female"], n, p=[0.50, 0.50])
        age = rng.choice(["18-25", "26-45", "46+"], n, p=[0.30, 0.45, 0.25])
        priors = rng.poisson(2.0, n)
        p = np.where(race == "Asian", 0.20, 0.40)
        outcome = (rng.random(n) < p).astype(int)
        return pd.DataFrame({"race": race, "sex": sex, "age_cat": age,
                             "priors_count": priors, "outcome": outcome})

    @classmethod
    def setUpClass(cls):
        cls.result = run_pipeline(cls._data(), "justice", "outcome", mode="audit_first",
                                  utility_predictors=["priors_count"])
        cls.overall = (cls.result.audit.get("bias_scores") or {}).get("reference_rate")

    def test_R24a_premise_ethnicity_corrected(self):
        weights = self.result.audit.get("weights") or {}
        self.assertEqual(weights.get("corrected_features"), ["Ethnicity"])

    def test_R24a_groups_not_corrected_never_cross(self):
        self.assertIsNotNone(self.overall)
        for feature in ("Ethnicity", "Gender", "Age"):
            for g in self.result.feature(feature).get("groups") or []:
                if g.get("corrected") or g.get("class") != "correctable":
                    continue
                r0, r1 = float(g["rate_initial"]), float(g["rate_final"])
                with self.subTest(feature=feature, group=g.get("group"), side="not past"):
                    past = (1 if r0 > self.overall else -1) * (self.overall - r1)
                    self.assertLessEqual(past, self.TOL)
                with self.subTest(feature=feature, group=g.get("group"), side="no further"):
                    self.assertLessEqual(abs(r1 - self.overall),
                                         abs(r0 - self.overall) + self.TOL)


class R25_DeliveryCheck(unittest.TestCase):
    """R25a (approved 16 Dec 2026): whatever the solver reports, the weights
    delivered leave no group of a mapped feature past the overall rate, nor
    (if not corrected) further from it than it started, within 0.01 points.
    A fault is injected into the solver (a test double, as in R6): in the
    first solve, the largest group that is not corrected is pushed 2.0 points
    further from the overall rate, and the solver still reports success.
    Data: the known-answer case K1, seed 1. Audit-First, Justice domain."""

    TOL = 1e-4
    SHIFT = 0.02

    @classmethod
    def setUpClass(cls):
        from unittest import mock
        original = bc.BiasCleanEngine._solve_joint_weights
        state = {"calls": 0, "group": None}

        def faulty(self, df, target, features, corrected, overall):
            sol = original(self, df, target, features, corrected, overall)
            state["calls"] += 1
            if state["calls"] > 1:
                return sol
            feat = next((f for f in features if corrected.get(f)), None)
            if feat is None:
                return sol
            col = features[feat]
            lab = df[col].astype(object).where(df[col].notna(), "__missing__").astype(str)
            known = df[target].notna()
            y = df[target].astype(float).to_numpy()
            names = [g for g in lab[known].value_counts().index
                     if g not in set(corrected[feat])]
            mask = ((lab == names[0]) & known).to_numpy()
            w = np.array(sol["weights"], dtype=float)
            total = w[mask].sum()
            r0 = (w[mask] * y[mask]).sum() / total
            goal = r0 + (1.0 if r0 > overall else -1.0) * cls.SHIFT
            pos, neg = mask & (y == 1), mask & (y == 0)
            w[pos] *= goal * total / w[pos].sum()
            w[neg] *= (1.0 - goal) * total / w[neg].sum()
            state["group"] = (col, names[0])
            sol = dict(sol)
            sol["weights"] = w
            return sol

        with mock.patch.object(bc.BiasCleanEngine, "_solve_joint_weights", faulty):
            cls.result = run_pipeline(R24_GroupsNotCorrectedNeverCross._data(), "justice",
                                      "outcome", mode="audit_first",
                                      utility_predictors=["priors_count"])
        cls.state = state
        cls.delivered = pd.read_csv(os.path.join(cls.result.folder, "biasclean_results",
                                                 "corrected_dataset.csv"))

    def test_R25a_premise_fault_was_injected(self):
        self.assertIsNotNone(self.state["group"])

    def test_R25a_delivered_weights_leave_no_group_past_the_overall_rate(self):
        d = self.delivered
        w = d[bc.WEIGHT_COLUMN].to_numpy(dtype=float)
        y = d["outcome"].astype(float).to_numpy()
        overall = float((w * y).sum() / w.sum())
        for col in ("race", "sex", "age_cat"):
            lab = d[col].astype(object).where(d[col].notna(), "__missing__").astype(str)
            for g in lab.unique():
                m = (lab == g).to_numpy()
                r1 = float((w[m] * y[m]).sum() / w[m].sum())
                r0 = float(y[m].mean())
                with self.subTest(column=col, group=g, side="not past"):
                    past = (1 if r0 > overall else -1) * (overall - r1)
                    self.assertLessEqual(past, self.TOL)

    def test_R25a_the_trail_records_the_violation_and_the_action(self):
        check = self.result.audit.get("delivery_check") or {}
        self.assertEqual(check.get("rule"), "R25")
        self.assertTrue(check.get("violations"))
        self.assertIn(check.get("action"), ("feature_withdrawn", "correction_withdrawn"))
        if check.get("action") == "correction_withdrawn":
            w = self.delivered[bc.WEIGHT_COLUMN].to_numpy(dtype=float)
            self.assertTrue(np.allclose(w, 1.0))


# ---------------------------------------------------------------------------
# R26  Tied lowest groups after correction are named by rule (D20)
# ---------------------------------------------------------------------------

class R26_TiedLowestGroups(unittest.TestCase):
    """R26 (D20): groups whose final rate is within 1e-5 (the R4 solver's
    precision on rates) of the lowest are tied, as in R13. The reversal
    check names the first tied group by name as disadvantaged_after, lists
    all of them in disadvantaged_after_tied, and applies rule (a) if any
    tied group started at or above the overall rate. The result then
    cannot depend on which tied group the arithmetic puts lowest.
    Called directly (approved exception, as R5c): a tie that straddles the
    overall rate needs a final state that joint correction does not make
    on demand. Communities and Crime in Legacy mode showed the label
    changing between the Mac ('42') and Docker ('55')."""

    @staticmethod
    def _case(a_final, b_final):
        """A (n 500) starts at 0.60, above the overall rate 0.45; B (n 500)
        starts at 0.30, below it; C (n 1000) is at 0.45. After correction
        the rows carry weights that give A and B the final rates given;
        C keeps 0.45."""
        before = _groups_df([("A", 500, .60), ("B", 500, .30), ("C", 1000, .45)],
                            "age_cat", 26)
        after = before.copy()
        w = np.ones(len(before))
        for g, r1 in (("A", a_final), ("B", b_final)):
            m = (before["age_cat"] == g).values
            pos = m & (before["is_recid"] == 1).values
            k, n = int(pos.sum()), int(m.sum())
            w[pos] = r1 * (n - k) / (k * (1 - r1))
        after["sample_weight"] = w
        return before, after

    def _check(self, a_final, b_final):
        before, after = self._case(a_final, b_final)
        engine = bc.BiasCleanEngine(bc.DOMAIN_CONFIGS["justice"]["weights"])
        return engine._detect_reversal(before, after, "age_cat", "is_recid",
                                       corrected_groups=[], threshold=0.004)

    def test_R26a_decision_does_not_depend_on_which_tied_group_is_lowest(self):
        low = 0.445
        for label, a, b in (("A lowest by 1e-9", low, low + 1e-9),
                            ("B lowest by 1e-9", low + 1e-9, low)):
            with self.subTest(label):
                check = self._check(a, b)
                self.assertTrue(bool(check and check.get("reversed")),
                                "A started above the overall rate and ends tied for "
                                "lowest, 0.005 below it: %s" % check)

    def test_R26b_label_is_first_tied_group_by_name_and_all_are_listed(self):
        low = 0.445
        for label, a, b in (("A lowest by 1e-9", low, low + 1e-9),
                            ("B lowest by 1e-9", low + 1e-9, low)):
            with self.subTest(label):
                check = self._check(a, b) or {}
                self.assertEqual(check.get("disadvantaged_after"), "A")
                self.assertEqual(check.get("disadvantaged_after_tied"), ["A", "B"])

    def test_R26c_a_group_outside_the_tie_is_not_listed(self):
        check = self._check(0.445, 0.445 + 1e-3) or {}
        with self.subTest("A alone is lowest"):
            self.assertEqual(check.get("disadvantaged_after"), "A")
        with self.subTest("tie list holds A only"):
            self.assertEqual(check.get("disadvantaged_after_tied"), ["A"])


# ---------------------------------------------------------------------------
# R27  No deployment verdict; the outcome is stated (D21)
# R28  Files are described as written (D21)
# P9   Phase 9 prints its heading
# ---------------------------------------------------------------------------

def _r27_declined():
    """No group gap: the run declines."""
    rng = np.random.RandomState(27)
    n = 4000
    x = rng.normal(0, 1, n)
    return pd.DataFrame({"race": rng.choice(["A", "B"], n), "sex": rng.choice(["M", "F"], n),
                         "x_score": np.round(x, 3),
                         "is_recid": binary_outcome(rng, 1 / (1 + np.exp(-1.2 * x)))})


def _r27_runs():
    """Three Audit-First runs: corrected (R9's data), declined (no group gap)
    and blocked (R9's data cut to 400 rows: fewer than 500, so Red). Run once
    and shared by R27, R28 and P9."""
    if not _R27_RUNS:
        for name, df in (("corrected", R9_SvmStageWithdrawn._data()),
                         ("declined", _r27_declined()),
                         ("blocked", R9_SvmStageWithdrawn._data().head(400))):
            _R27_RUNS[name] = run_pipeline(df, "justice", "is_recid", mode="audit_first",
                                           utility_predictors=["x_score"])
    return _R27_RUNS


_R27_RUNS = {}


def _run_log(run):
    import glob
    paths = glob.glob(os.path.join(run.folder, "biasclean_results", "run_*.log"))
    with open(paths[0], "r", encoding="utf-8") as f:
        return f.read()


class R27_NoDeploymentVerdict(unittest.TestCase):
    """R27 (approved 21 Dec 2026): the console log and report.pdf give no
    deployment verdict (no DEPLOY, Recommended, Score .../100, Confidence or
    Risk level) and audit_trail.json has no deployment_decision; both state
    the outcome, corrected, declined or blocked, by the rule the validation
    scripts use (Red: blocked; a correction stage recorded: corrected)."""

    BANNED = ("DEPLOY", "Recommended:", "/100", "Confidence:", "Risk level")

    def test_R27a_no_verdict_in_log_report_or_audit_trail(self):
        for name, run in _r27_runs().items():
            for where, text in (("log", _run_log(run)), ("report", run.report_text())):
                for word in self.BANNED:
                    with self.subTest(run=name, where=where, word=word):
                        self.assertNotIn(word, text)
            with self.subTest(run=name, where="audit_trail"):
                self.assertNotIn("deployment_decision", run.audit)

    def test_R27b_outcome_stated(self):
        for name, run in _r27_runs().items():
            for where, text in (("log", _run_log(run)), ("report", run.report_text())):
                with self.subTest(run=name, where=where):
                    self.assertIn("Outcome: " + name, text)

    def test_R27c_runs_give_the_outcomes_named(self):
        """Control: the three runs come out corrected, declined and blocked by
        the validation scripts' rule, so R27a-b and R28 test what they claim."""
        for name, run in _r27_runs().items():
            red = "RED" in str((run.audit.get("audit") or {}).get("traffic_light", ""))
            stage = "rebalanced" in (run.audit.get("stage_bias_scores") or {})
            with self.subTest(run=name):
                self.assertEqual("blocked" if red else ("corrected" if stage else "declined"), name)


class R28_FilesDescribedAsWritten(unittest.TestCase):
    """R28 (approved 21 Dec 2026): one list of the files the run wrote, the
    run log included, each described as written; no SVM-era wording."""

    def test_R28a_no_svm_era_wording(self):
        for name, run in _r27_runs().items():
            log = _run_log(run)
            for phrase in ("rebalanced predictions", "Rebalanced dataset", "rebalanced data",
                           "BiasClean-only mitigation"):
                with self.subTest(run=name, phrase=phrase):
                    self.assertNotIn(phrase, log)

    def test_R28b_file_list_matches_files_written(self):
        import re
        expected = {"corrected": "original rows plus sample_weight",
                    "declined": "unchanged copy of the input"}
        for name, run in _r27_runs().items():
            log = _run_log(run)
            with self.subTest(run=name, check="one list"):
                self.assertEqual(log.count("OUTPUT FILES"), 1)
            written = sorted(os.listdir(os.path.join(run.folder, "biasclean_results")))
            listed = re.findall(r"• (\S+)\s+- ", log.split("OUTPUT FILES")[-1])
            with self.subTest(run=name, check="listed = written"):
                self.assertEqual(sorted(listed), written)
            if name in expected:
                with self.subTest(run=name, check=expected[name]):
                    self.assertRegex(log, r"corrected_dataset\.csv\s+- " + expected[name])


class P9_Phase9Heading(unittest.TestCase):
    """Phase 9 (saving results) prints its heading, as every other phase does."""

    def test_P9a_heading_printed(self):
        for name in ("corrected", "declined"):
            with self.subTest(run=name):
                self.assertIn("PHASE 9: SAVING RESULTS", _run_log(_r27_runs()[name]))


# ---------------------------------------------------------------------------
# Agreement rule 3  A percentage is compared as the rate it stands for
# ---------------------------------------------------------------------------

class AgreementRule3_PercentagesAreRates(unittest.TestCase):
    """Agreement rule 3 (validation/run_batch.py 1.3.0): a value whose name
    ends in _pct is a percentage and is compared as the rate it stands for
    (divided by 100), so the tolerance means the same for 5.41 per cent as
    for 0.0541. Found by the native-vs-Docker check of 3.11.11: COMPAS
    worst_group_improvement_pct 5.40979 against 5.41040 is 6e-6 as a rate,
    inside the solver's 1e-5, and was reported beyond 1e-4."""

    @staticmethod
    def _diff(a, b, tol=1e-4):
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "validation", "run_batch.py")
        spec = importlib.util.spec_from_file_location("run_batch_under_test", path)
        rb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rb)
        out = []
        rb._diff(a, b, "audit_trail", out, 50, tol, {})
        return out

    @staticmethod
    def _pct(v):
        return {"features": {"Ethnicity": {"worst_group_improvement_pct": v}}}

    def test_a_percentage_within_the_rate_tolerance_agrees(self):
        self.assertEqual(self._diff(self._pct(5.40979230330837),
                                    self._pct(5.410403884842886)), [])

    def test_b_percentage_beyond_the_rate_tolerance_is_reported(self):
        """0.02 points is 2e-4 as a rate, beyond 1e-4."""
        out = self._diff(self._pct(5.40), self._pct(5.42))
        self.assertEqual(len(out), 1)
        self.assertIn("beyond tolerance", out[0])

    def test_c_a_rate_is_still_compared_at_the_tolerance(self):
        rate = lambda v: {"features": {"Ethnicity": {"worst_group_rate": v}}}
        with self.subTest("2e-4 apart is reported"):
            self.assertEqual(len(self._diff(rate(0.0541), rate(0.0543))), 1)
        with self.subTest("5e-5 apart agrees"):
            self.assertEqual(self._diff(rate(0.05410), rate(0.05415)), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
