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


class R23_DataDoesNotOutliveItsUse(unittest.TestCase):
    """R23 (approved 15 Dec 2026): the upload is deleted once read, nothing
    of a run stays in the shared folder, each result file is deleted once
    sent, and results never downloaded are deleted after 60 minutes."""

    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        sys.path.insert(0, REPO)
        import biasclean_server
        self.server = biasclean_server
        os.makedirs("uploads", exist_ok=True)
        os.makedirs("biasclean_results", exist_ok=True)
        self.client = biasclean_server.app.test_client()

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def _post(self, payload, target="outcome", mode="legacy"):
        r = self.client.post("/analyze", content_type="multipart/form-data",
                             data={"file": (io.BytesIO(payload), "data.csv"), "domain": "justice",
                                   "target_column": target, "mode": mode})
        return r.status_code, r.get_json()

    def test_R23a_upload_deleted_after_success_and_failure(self):
        cases = {"success": (_csv(), "outcome"),
                 "binary file": (b"\x00\x01\x02", "outcome"),
                 "missing target": (_csv(), "no_such_column")}
        for name, (payload, target) in cases.items():
            with self.subTest(case=name):
                self._post(payload, target)
                self.assertEqual(os.listdir("uploads"), [])

    def test_R23b_shared_folder_holds_nothing_of_the_run(self):
        self._post(_csv())
        files = [f for f in os.listdir("biasclean_results")
                 if os.path.isfile(os.path.join("biasclean_results", f))]
        self.assertEqual(files, [])

    def test_R23c_each_file_deleted_once_sent(self):
        status, body = self._post(_csv())
        self.assertEqual(status, 200, body)
        run_dir = os.path.join("biasclean_results", body["run_id"])
        names = list(body["files"].values())
        for i, name in enumerate(names):
            r = self.client.get("/download/%s/%s" % (body["run_id"], name))
            self.assertEqual(r.status_code, 200)
            r.get_data()
            r.close()
            with self.subTest(file=name):
                self.assertFalse(os.path.exists(os.path.join(run_dir, name)))
            if i < len(names) - 1:
                self.assertTrue(os.path.isdir(run_dir))
        self.assertFalse(os.path.exists(run_dir))

    def test_R23d_results_older_than_60_minutes_deleted(self):
        old = os.path.join("biasclean_results", "20200101_000000_deadbeef")
        new = os.path.join("biasclean_results",
                           self.server.datetime.now().strftime("%Y%m%d_%H%M%S") + "_cafef00d")
        for folder in (old, new):
            os.makedirs(folder)
            with open(os.path.join(folder, "report.pdf"), "w") as f:
                f.write("x")
        self.client.get("/")
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(new))


if __name__ == "__main__":
    unittest.main()
