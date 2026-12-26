"""Standard-library offline synthetic regression; requires pinned source checkout."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fingerprint import evaluate, reference
from make_synthetic_fixtures import create

SOURCE = Path(os.environ["CLASSPI_REVIEWED_SOURCE"])


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="classpi-fingerprint-test-")
        self.addCleanup(self.tmp.cleanup)
        self.capture = Path(self.tmp.name) / "capture"
        create(SOURCE, self.capture)

    def compare(self, capture=None, source=SOURCE):
        return evaluate(source, capture or self.capture)

    def change_metadata(self, action):
        p = self.capture / "capture.json"
        value = json.loads(p.read_text())
        action(value)
        p.write_text(json.dumps(value))

    def test_exact_matching_bytes_all_nine(self):
        report = self.compare()
        self.assertEqual(report["result"], "MATCH_REVIEWED_FRONTEND")
        self.assertEqual(report["counts"]["MATCH"], 9)
        self.assertEqual(report["target_provenance"], "NOT VERIFIED")
        self.assertEqual(report["physical_acceptance"], "NOT VERIFIED")
        self.assertFalse(report["live_target_tested"])

    def test_mixed_frontend_same_index_and_asset_size_wrong_js(self):
        mismatch = Path(self.tmp.name) / "mismatch"
        create(SOURCE, mismatch, mismatch=True)
        report = self.compare(mismatch)
        self.assertEqual(report["result"], "MISMATCH_REVIEWED_FRONTEND")
        self.assertEqual(report["counts"]["MATCH"], 8)
        rows = {r["path"]: r for r in report["responses"]}
        self.assertEqual(rows["/"]["result"], "MATCH")
        self.assertEqual(rows["/assets/dashboard.js"]["result"], "BODY_MISMATCH")
        self.assertEqual(
            rows["/assets/dashboard.js"]["actual_bytes"],
            rows["/assets/dashboard.js"]["expected_bytes"],
        )
        self.assertNotEqual(
            rows["/assets/dashboard.js"]["actual_sha256"],
            rows["/assets/dashboard.js"]["expected_sha256"],
        )

    def test_html_mismatch_not_normalized(self):
        p = self.capture / "bodies/index.html"
        p.write_bytes(p.read_bytes() + b"\n")
        report = self.compare()
        self.assertEqual(report["result"], "MISMATCH_REVIEWED_FRONTEND")
        self.assertEqual(report["counts"]["BODY_MISMATCH"], 1)

    def test_missing_body_not_success(self):
        (self.capture / "bodies/assets/locale.js").unlink()
        report = self.compare()
        self.assertEqual(report["result"], "INCOMPLETE_CAPTURE")
        self.assertEqual(report["counts"]["MISSING_BODY"], 1)

    def test_non_200_status_even_if_saved_bytes_match(self):
        self.change_metadata(lambda m: m["responses"][0].update(status=304))
        report = self.compare()
        self.assertEqual(report["result"], "INCOMPLETE_CAPTURE")
        self.assertEqual(report["counts"]["NON_200_RESPONSE"], 1)

    def test_missing_response_metadata_not_success(self):
        self.change_metadata(lambda m: m["responses"].pop())
        report = self.compare()
        self.assertEqual(report["result"], "INCOMPLETE_CAPTURE")
        self.assertEqual(report["counts"]["MISSING_RESPONSE"], 1)

    def test_duplicate_response_metadata_refused(self):
        self.change_metadata(lambda m: m["responses"].append(m["responses"][0]))
        self.assertEqual(self.compare()["result"], "INVALID_CAPTURE")

    def test_unknown_encoding_refused(self):
        self.change_metadata(
            lambda m: m.update(body_representation="compressed_or_unknown")
        )
        self.assertEqual(self.compare()["result"], "INVALID_CAPTURE")

    def test_changed_source_check_precedes_capture_identity(self):
        other = Path(self.tmp.name) / "other-source"
        for row in reference()["entries"]:
            target = other / row["source_path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((SOURCE / row["source_path"]).read_bytes())
        bad = other / "web/assets/dashboard.css"
        bad.write_bytes(bad.read_bytes() + b"\n")
        report = self.compare(source=other)
        self.assertEqual(report["result"], "INVALID_REFERENCE_SOURCE")
        self.assertFalse(report["reviewed_frontend_source_verified"])
        self.assertNotIn("responses", report)

    def test_mismatch_and_incomplete_both_reported(self):
        (self.capture / "bodies/assets/locale.js").unlink()
        p = self.capture / "bodies/index.html"
        p.write_bytes(p.read_bytes() + b"\n")
        r = self.compare()
        self.assertEqual(r["result"], "MISMATCH_REVIEWED_FRONTEND")
        self.assertFalse(r["capture_complete"])
        self.assertEqual(r["counts"]["BODY_MISMATCH"], 1)
        self.assertEqual(r["counts"]["MISSING_BODY"], 1)

    def test_changed_manifest_refused(self):
        manifest_path = Path(self.tmp.name) / "changed-reference.json"
        data = reference()
        data["entries"] = []
        manifest_path.write_text(json.dumps(data))
        with patch("fingerprint.REFERENCE", manifest_path):
            report = self.compare()
        self.assertEqual(report["result"], "INVALID_REFERENCE_MANIFEST")
        self.assertFalse(report["reviewed_frontend_source_verified"])

    def test_capture_kind_cannot_claim_provenance(self):
        self.change_metadata(
            lambda m: m.update(capture_kind="saved_response_unverified_origin")
        )
        report = self.compare()
        self.assertEqual(report["result"], "MATCH_REVIEWED_FRONTEND")
        self.assertEqual(report["target_provenance"], "NOT VERIFIED")
        self.assertFalse(report["live_target_tested"])

    def test_invalid_response_list_type(self):
        self.change_metadata(lambda m: m.update(responses={}))
        self.assertEqual(self.compare()["result"], "INVALID_CAPTURE")

    def test_cli_exit_codes_and_no_live_label(self):
        command = [
            sys.executable,
            "-B",
            str(Path(__file__).with_name("fingerprint.py")),
            "--source-root",
            str(SOURCE),
            "--capture",
            str(self.capture),
        ]
        match = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(match.returncode, 0)
        self.assertFalse(json.loads(match.stdout)["live_target_tested"])
        p = self.capture / "bodies/index.html"
        p.write_bytes(p.read_bytes() + b"\n")
        mismatch = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(mismatch.returncode, 1)
        self.assertEqual(
            json.loads(mismatch.stdout)["result"], "MISMATCH_REVIEWED_FRONTEND"
        )


if __name__ == "__main__":
    unittest.main()
