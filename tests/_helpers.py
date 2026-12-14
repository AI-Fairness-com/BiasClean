# -*- coding: utf-8 -*-
"""Shared helpers for the BiasClean rule tests (behaviour spec, Pathway step 3).

Every test runs the real pipeline end to end (process_dataset, SVM off unless
R9 requests it) on a small synthetic or real dataset, inside its own temporary
folder, then reads the audit_trail.json the pipeline wrote. No test calls an
internal function, so the tests keep working while the correction step is
redesigned.
"""

import json
import logging
import os
import sys
import tempfile

import numpy as np
import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_ROOT = os.path.join(REPO_ROOT, "data", "real_datasets")

os.environ.setdefault("MPLBACKEND", "Agg")
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import biasclean_v3_5_1_terminal as bc  # noqa: E402

# Keep the console quiet: the pipeline logs every phase at INFO.
for _h in logging.getLogger("biasclean").handlers:
    if isinstance(_h, logging.StreamHandler) and not isinstance(_h, logging.FileHandler):
        _h.setLevel(logging.CRITICAL)


class Run(object):
    """The outputs of one pipeline run."""

    def __init__(self, audit, results, folder, pipe=None):
        self.audit = audit
        self.results = results
        self.folder = folder
        self.pipe = pipe  # the UniversalBiasClean object, for R17's structure check

    def feature(self, name):
        return (self.audit.get("features") or {}).get(name) or {}

    def mapped_column(self, feature):
        return self.feature(feature).get("column")

    def mapping_entry(self, column):
        """The pipeline's record for one column: approved mappings first,
        then mappings listed for user confirmation (decision B)."""
        approved = self.audit.get("column_mappings") or {}
        if column in approved:
            return dict(approved[column], _status="auto_approved")
        for item in self.audit.get("pending_confirmation") or []:
            if item.get("column") == column:
                return dict(item, _status="pending_confirmation")
        return None

    def group(self, feature, group):
        for g in self.feature(feature).get("groups") or []:
            if str(g.get("group")) == str(group):
                return g
        return None

    def group_sizes(self, feature):
        """(before, after) group sizes from the sampling attribution log."""
        column = self.mapped_column(feature)
        for op in (self.audit.get("sampling_attribution") or {}).get("operations") or []:
            if op.get("operation") != "rebalancing_summary":
                continue
            for f in op.get("details", {}).get("features_rebalanced") or []:
                if f.get("feature") == column:
                    ch = f.get("group_changes") or {}
                    return ({k: v["before"] for k, v in ch.items()},
                            {k: v["after"] for k, v in ch.items()})
        return None, None

    def report_text(self):
        path = os.path.join(self.folder, "biasclean_results", "report.pdf")
        from pypdf import PdfReader
        text = " ".join((p.extract_text() or "") for p in PdfReader(path).pages)
        return " ".join(text.split())


def run_pipeline(df, domain, target, mode="legacy", threshold=0.80, enable_svm=False,
                 rebalance_method="entropy_balancing", **kwargs):
    """Run the pipeline on df in a fresh temporary folder; return a Run.
    df is a DataFrame, or the path of a CSV file that the pipeline reads
    itself (R12). enable_svm and rebalance_method are passed to
    UniversalBiasClean (R9 requests the withdrawn SVM stage; R12 checks
    a legacy resampling method). Extra keyword arguments go to
    process_dataset (e.g. utility_predictors)."""
    folder = tempfile.mkdtemp(prefix="biasclean_test_")
    source = {"file_path": os.path.abspath(df)} if isinstance(df, str) else {"df": df}
    old = os.getcwd()
    os.chdir(folder)
    try:
        pipe = bc.UniversalBiasClean(domain=domain, mode=mode, enable_svm=enable_svm,
                                     rebalance_method=rebalance_method)
        results = pipe.process_dataset(target_column=target,
                                       auto_approve_threshold=threshold, **source, **kwargs)
        with open(os.path.join("biasclean_results", "audit_trail.json"), "r") as f:
            audit = json.load(f)
    finally:
        os.chdir(old)
    return Run(audit, results, folder, pipe=pipe)


def binary_outcome(rng, probs):
    """Draw a 0/1 outcome per row from per-row probabilities."""
    return (rng.random_sample(len(probs)) < np.asarray(probs)).astype(int)


def exact_rate_rows(group, n, rate):
    """n rows of one group with exactly round(n*rate) positives."""
    k = int(round(n * rate))
    return pd.DataFrame({"g": [group] * n, "y": [1] * k + [0] * (n - k)})
