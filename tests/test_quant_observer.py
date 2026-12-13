"""Offline regression tests: no live Harness, BRAIN or user credentials."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from alpha_harness_bridge import BridgeError
from quant_observer import observe, snapshot


def client():
    mock = Mock()
    mock.status.return_value = {
        "signedIn": True, "catalogSynced": True, "exact": True,
        "remaining": 4990, "unspoken": 4980,
    }
    mock.progress.return_value = {"tasks": [
        {"id": 3, "status": "RUNNING", "simulated": 10, "failed": 1},
        {"id": 2, "status": "COMPLETE", "simulated": 100, "failed": 0},
    ]}
    return mock


class ObserverTests(unittest.TestCase):
    def test_reports_processed_not_success(self):
        h = client()
        report = snapshot(h)
        self.assertEqual(report["processed"], 110)
        self.assertEqual(report["errors"], 1)
        self.assertAlmostEqual(report["errorRate"], 1 / 110)
        self.assertEqual(report["activeTaskIds"], [3])
        self.assertTrue(report["alerts"])
        h.run.assert_not_called()

    def test_empty_tasks_have_unknown_rate(self):
        h = client()
        h.progress.return_value = {"tasks": []}
        self.assertIsNone(snapshot(h)["errorRate"])

    def test_denied_never_connects(self):
        factory = Mock()
        with self.assertRaises(BridgeError):
            observe(lambda _: (False, "denied"), factory)
        factory.assert_not_called()

    def test_persists_without_profile_data(self):
        h = client()
        h.status.return_value["email"] = "not-stored"
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "obs.sqlite3"
            result = observe(lambda _: (True, ""), lambda: h, db)
            with sqlite3.connect(db) as c:
                row = c.execute("SELECT report_json FROM observations").fetchone()
            self.assertEqual(json.loads(row[0]), result)
            self.assertNotIn("not-stored", row[0])
            h.run.assert_not_called()

    def test_estimated_quota_and_signed_out(self):
        h = client()
        h.status.return_value.update(signedIn=False, exact=False)
        self.assertEqual(len(snapshot(h)["alerts"]), 3)


if __name__ == "__main__":
    unittest.main()
