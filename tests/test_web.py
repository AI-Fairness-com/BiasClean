# -*- coding: utf-8 -*-
"""BiasClean R22a (D20): the web server sends only what the run produced.

Run from the repo folder, inside the venv with requirements-web.txt installed:
    python3 -m unittest tests.test_web -v

Posts a small synthetic CSV to /analyze through Flask's test client, in
Legacy, Audit-First and Audit-Only modes, and reads the JSON response.
The server's folders (uploads/, biasclean_results/) are created in a
temporary folder, never in the repo. The page itself is tested by
tests/test_web_page.js (R22b, node).
"""
import io
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIT_FIELDS = ("audit_status", "audit_score", "bias_score", "recommendation", "vulnerable_groups")
CORRECTION_FIELDS = ("bias_reduction", "data_retention", "significant_biases")


def _csv():
    rng = np.random.default_rng(0)
    n = 2000
    df = pd.DataFrame({"race": rng.choice(["A", "B", "C"], n),
                       "sex": rng.choice(["M", "F"], n),
                       "x_score": rng.normal(size=n)})
    df["outcome"] = (rng.random(n) < np.where(df["race"] == "A", 0.6, 0.3)).astype(int)
    return df.to_csv(index=False).encode()


class R22a_ServerSendsOnlyWhatRan(unittest.TestCase):
    """R22 (approved 15 Dec 2026): no field the run did not produce, no
    default value, and the pipeline's version in every response."""

    @classmethod
    def setUpClass(cls):
        cls._cwd = os.getcwd()
        cls._tmp = tempfile.TemporaryDirectory()
        os.chdir(cls._tmp.name)
        sys.path.insert(0, REPO)
        import biasclean_server
        import biasclean_v3_5_1_terminal as bc
        cls.version = bc.__version__
        client = biasclean_server.app.test_client()
        cls.responses = {}
        for mode in ("legacy", "audit_first", "audit_only"):
            r = client.post("/analyze", content_type="multipart/form-data",
                            data={"file": (io.BytesIO(_csv()), "data.csv"), "domain": "justice",
                                  "target_column": "outcome", "mode": mode})
            cls.responses[mode] = (r.status_code, r.get_json())

    @classmethod
    def tearDownClass(cls):
        os.chdir(cls._cwd)
        cls._tmp.cleanup()

    def test_R22a_runs_succeed(self):
        for mode, (status, body) in self.responses.items():
            with self.subTest(mode=mode):
                self.assertEqual(status, 200, body)
                self.assertTrue(body.get("success"), body)

    def test_R22a_version_from_the_pipeline(self):
        for mode, (_, body) in self.responses.items():
            with self.subTest(mode=mode):
                self.assertEqual(body.get("pipeline_version"), self.version)

    def test_R22a_legacy_has_no_audit_fields(self):
        body = self.responses["legacy"][1]
        for field in AUDIT_FIELDS:
            with self.subTest(field=field):
                self.assertNotIn(field, body)

    def test_R22a_audit_only_has_no_correction_fields(self):
        body = self.responses["audit_only"][1]
        for field in CORRECTION_FIELDS:
            with self.subTest(field=field):
                self.assertNotIn(field, body)


if __name__ == "__main__":
    unittest.main()
