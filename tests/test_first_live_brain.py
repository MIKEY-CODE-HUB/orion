import importlib.util
import io
import email.message
import json
import os
import tempfile
import time
import urllib.response
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from brain_research import first_candidate_preview, first_candidate_verdicts
from brain_simulation_engine import DurableSimulationQueue, SimulationStatus, WorldQuantBrainClient


spec = importlib.util.spec_from_file_location("check_brain_auth", ROOT / "scripts/check_brain_auth.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


def evidence():
    preview = first_candidate_preview()
    settings = preview["payload"]["settings"]
    specs = {}
    for name, value in settings.items():
        if type(value) is bool:
            specs[name] = {"type": "boolean"}
        elif name in {"decay", "truncation"}:
            specs[name] = {"type": "integer" if name == "decay" else "float", "minValue": 0}
        elif name == "region":
            specs[name] = {"choices": {"instrumentType": {"EQUITY": [{"value": value}]}}}
        elif name in {"universe", "delay", "neutralization"}:
            specs[name] = {"choices": {"instrumentType": {"EQUITY": {"region": {
                "USA": [{"value": value}], "EUR": [{"value": "OTHER"}],
            }}}}}
        else:
            specs[name] = {"choices": [{"value": value}]}
    post = {"type": {"choices": [{"value": "REGULAR"}]}, "regular": {"type": "string"},
            "settings": {"children": specs}}
    preflight = {
        "status": "READ_ONLY_METADATA", "authentication_http_status": 200,
        "simulation_options_http_status": 200, "simulation_post_advertised": True,
        "post_schema": WorldQuantBrainClient._simulation_schema_summary({"actions": {"POST": post}}),
    }
    catalog = {
        "operators_http_status": 200, "operator_catalog_complete": True,
        "operators": [{"name": "rank", "regular_scope": True}, {"name": "ts_sum", "regular_scope": True}],
        "fields_http_status": 200, "field_matches": [{"id": "returns", "type": "MATRIX", "dataset_id": "fixture"}],
        "field_scope": {key: settings[key] for key in ("instrumentType", "region", "universe", "delay")},
    }
    return preview, preflight, catalog


class TestFirstLiveBrain(unittest.TestCase):
    def test_contextual_evidence_and_omitted_required_setting(self):
        preview, preflight, catalog = evidence()
        verdicts, issues = first_candidate_verdicts(preview, preflight, catalog)
        self.assertEqual(set(verdicts.values()), {"VERIFIED"})
        self.assertEqual(issues, [])
        specs = preflight["post_schema"]["settings"]["children"]
        specs["universe"]["choices"]["instrumentType"]["EQUITY"]["region"] = {
            "USA": [{"value": "OTHER"}], "EUR": [{"value": "TOP3000"}],
        }
        specs["futureRequiredSetting"] = {"required": True}
        verdicts, issues = first_candidate_verdicts(preview, preflight, catalog)
        self.assertEqual(verdicts["Universe TOP3000"], "UNSUPPORTED")
        self.assertEqual(verdicts["Simulation settings"], "UNSUPPORTED")
        self.assertIn("required futureRequiredSetting UNSUPPORTED", issues)

    def test_catalog_denial_and_missing_field(self):
        preview, preflight, catalog = evidence()
        catalog["field_matches"] = []
        catalog["operators_http_status"] = 403
        verdicts, _ = first_candidate_verdicts(preview, preflight, catalog)
        self.assertEqual(verdicts["Field returns"], "UNKNOWN")
        self.assertEqual(verdicts["Operator rank"], "UNSUPPORTED")

    def test_no_post_without_evidence_permission_and_exact_yes(self):
        preview, preflight, catalog = evidence()
        for evidence_ok, answers, expected in (
            (False, [], False), (True, [""], False),
            (True, ["VERIFIED", "NO"], False), (True, ["VERIFIED", "YES"], True),
        ):
            with self.subTest(evidence_ok=evidence_ok, answers=answers), \
                    patch.object(cli, "WorldQuantBrainClient") as client_type, \
                    patch.object(cli.BrainCredentialsProvider, "_get_from_keychain", return_value={"source": "fixture"}), \
                    patch.object(cli, "DurableSimulationQueue") as ledger_type, \
                    patch.object(cli, "BrainSimulationWorker") as worker_type, \
                    patch("builtins.input", side_effect=answers), redirect_stdout(io.StringIO()) as output:
                client = client_type.return_value
                client.read_simulation_preflight.return_value = preflight
                client.read_candidate_catalog.return_value = catalog if evidence_ok else {}
                payload = preview["payload"]
                ledger = ledger_type.return_value
                record = ledger.enqueue_alpha.return_value
                record.expression, record.settings, record.alpha_id = payload["regular"], payload["settings"], "local"
                ledger.enqueue_alpha.return_value = (record, False)
                result = worker_type.return_value.process_one.return_value
                result.status, result.alpha_id = SimulationStatus.RUNNING.value, "local"
                result.platform_simulation_id, result.error_message = "fixture-id", None
                cli.first_live_simulation()
                if expected:
                    client.approve_single_simulation.assert_called_once_with(
                        payload["regular"], payload["settings"], account_permission_verified=True,
                    )
                    worker_type.assert_called_once_with(ledger, client, poll_interval_sec=5.0)
                    worker_type.return_value.process_one.assert_called_once_with(
                        alpha_id="local", require_active_session=True,
                    )
                    self.assertIn("Platform simulation ID: fixture-id", output.getvalue())
                else:
                    client.approve_single_simulation.assert_not_called()
                    worker_type.assert_not_called()
                self.assertNotIn('"field_matches"', output.getvalue())


    def test_approved_payload_is_posted_once_and_platform_result_is_persisted(self):
        preview, preflight, catalog = evidence()
        calls = []

        def respond(request, **_kwargs):
            method, path = request.get_method(), urllib.parse.urlsplit(request.full_url).path
            calls.append((method, path))
            self.assertEqual(request.get_header("Cookie"), "brain_session=fixture")
            headers = email.message.Message()
            data = {}
            code = 200
            if (method, path) == ("OPTIONS", "/simulations"):
                headers["Allow"] = "POST, OPTIONS"
            elif (method, path) == ("POST", "/simulations"):
                self.assertEqual(json.loads(request.data), preview["payload"])
                headers["Location"] = "/simulations/fixture-sim"
                code = 201
            elif path == "/simulations/fixture-sim":
                data = {"id": "fixture-sim", "status": "COMPLETE", "alpha": "fixture-alpha"}
            elif path == "/alphas/fixture-alpha":
                data = {"id": "fixture-alpha", "is": {
                    "sharpe": 1.4, "checks": [{"name": "LOW_SHARPE", "result": "PASS"}],
                }}
            else:
                self.fail(f"Unexpected request {method} {path}")
            return urllib.response.addinfourl(
                io.BytesIO(json.dumps(data).encode()), headers, request.full_url, code,
            )

        with tempfile.TemporaryDirectory() as folder:
            ledger = DurableSimulationQueue(Path(folder) / "queue.db")
            for expected_exit in (0, 1):
                client = WorldQuantBrainClient()
                client._session_cookies = {"brain_session": "fixture"}
                client._session_expires_at = time.time() + 60
                with patch.dict(os.environ, {"ORION_TEST_MODE": "0"}), \
                        patch.object(cli, "WorldQuantBrainClient", return_value=client), \
                        patch.object(cli, "DurableSimulationQueue", return_value=ledger), \
                        patch.object(cli.BrainCredentialsProvider, "_get_from_keychain", return_value={"source": "fixture"}), \
                        patch.object(client, "authenticate"), \
                        patch.object(client, "read_simulation_preflight", return_value=preflight), \
                        patch.object(client, "read_candidate_catalog", return_value=catalog), \
                        patch.object(client, "_get_opener") as opener, \
                        patch("builtins.input", side_effect=["VERIFIED", "YES"]), redirect_stdout(io.StringIO()) as output:
                    opener.return_value.open.side_effect = respond
                    self.assertEqual(cli.first_live_simulation(), expected_exit)
                    self.assertNotIn("brain_session", output.getvalue())
            record, = ledger.list_simulations()
            self.assertEqual(record.platform_simulation_id, "fixture-sim")
            self.assertEqual(record.status, SimulationStatus.COMPLETED.value)
            self.assertEqual(record.sharpe, 1.4)
            self.assertEqual(record.checks, [{"name": "LOW_SHARPE", "result": "PASS"}])
            self.assertEqual(calls, [
                ("OPTIONS", "/simulations"), ("POST", "/simulations"), ("GET", "/simulations/fixture-sim"),
                ("GET", "/alphas/fixture-alpha"), ("OPTIONS", "/simulations"),
            ])
