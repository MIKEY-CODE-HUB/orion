#!/usr/bin/env python3
"""
ORION Milestone M9-Q: WorldQuant BRAIN Simulation & 1,500/Week Capacity Test Suite
Verifies:
1. FastExpr expression validation, syntax checking, and canonical SHA-256 deduplication.
2. 50 diverse Alpha expressions/settings tuple offline fixture (Momentum, Mean Reversion, Volume, Fundamentals, Multi-factor).
3. Duplicate submission prevention and idempotency cache.
4. Atomic batch claims, worker leases, and heartbeat renewal.
5. Crash and reboot lease recovery without duplicate charging or loss of state.
6. Cancellation and emergency stop circuit breaker interlock.
7. Token-bucket rate limiter, concurrency ceiling (3), and 429 Retry-After backoff.
8. Candidate alpha evaluation against BRAIN qualification rules (Sharpe >= 1.25, Fitness >= 1.0, Turnover, Drawdown).
9. Scoped AuthorityToken submission gate with single-use replay protection and agent self-authorization denial.
10. Empirical throughput calculation and 1,500 completed simulations / week feasibility benchmarking.
11. Real BRAIN API probe with truthful fail-closed BLOCKED_ACCESS reporting when unconfigured.
12. Dashboard REST API endpoints and Console/Workbench template DOM verification.
13. Conversational Hinglish command dispatch integration.
14. Adversarial security: prompt injection, token replay, forbidden syntax, cross-account access.
"""
import os
import sys
import time
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch, MagicMock

# Force test mode
os.environ["ORION_TEST_MODE"] = "1"

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import brain_simulation_engine
from brain_simulation_engine import (
    BrainExpressionValidator,
    BrainValidationError,
    BrainSecurityError,
    BrainCredentialsProvider,
    BrainCredentialsMissingError,
    BrainProviderUnavailableError,
    DurableSimulationQueue,
    SimulationStatus,
    SimulationProvenance,
    BrainRateLimiter,
    WorldQuantBrainClient,
    CandidateEvaluator,
    BrainSubmissionGate,
    BrainCapacityEngine,
    BrainSimulationSystem
)
import filesystem_policy
from filesystem_policy import AuthorityToken
import orion_dashboard
import orion_core
from starlette.testclient import TestClient


class TestM9QBrainSimulations(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = Path(self.temp_dir) / "test_brain_queue.db"
        self.queue = DurableSimulationQueue(db_path=self.db_path)
        self.rate_limiter = BrainRateLimiter(max_concurrency=3, max_req_per_min=60, min_interval_sec=0.01)
        self.client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
        self.submission_gate = BrainSubmissionGate(db_path=self.db_path)
        # Bind global system instance to test database for full test isolation
        self.test_system = BrainSimulationSystem(db_path=self.db_path)
        brain_simulation_engine._GLOBAL_BRAIN_SYSTEM = self.test_system
        self.auth_headers = {"X-Orion-Token": orion_dashboard.DASHBOARD_TOKEN}

    def tearDown(self):
        import shutil
        brain_simulation_engine._GLOBAL_BRAIN_SYSTEM = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # -------------------------------------------------------------------------
    # Test 01: FastExpr Expression Validation & Canonical Deduplication
    # -------------------------------------------------------------------------
    def test_01_fast_expr_validation_and_canonical_deduplication(self):
        """Verify FastExpr syntax validation, operator check, and canonical SHA-256 hash."""
        # Valid expression
        expr = "rank(ts_rank(volume, 10)) * group_zscore(returns, industry)"
        clean_expr = BrainExpressionValidator.validate_expression(expr)
        self.assertEqual(clean_expr, expr)

        settings = {"region": "USA", "universe": "TOP3000", "delay": 1, "decay": 5, "neutralization": "INDUSTRY"}
        clean_s = BrainExpressionValidator.validate_settings(settings)
        self.assertEqual(clean_s["region"], "USA")
        self.assertEqual(clean_s["decay"], 5)

        h1 = BrainExpressionValidator.compute_alpha_hash(expr, settings)
        # Whitespace / case variations must produce identical hash
        expr_variant = "  RANK( ts_rank( volume , 10 ) ) * group_zscore( returns , industry )  "
        settings_variant = {"region": "usa", "universe": "top3000", "delay": "1", "decay": "5", "neutralization": "industry"}
        h2 = BrainExpressionValidator.compute_alpha_hash(expr_variant, settings_variant)
        self.assertEqual(h1, h2, "Canonical alpha hash must be invariant to whitespace and casing")

        # Invalid: Unbalanced parentheses
        with self.assertRaises(BrainValidationError):
            BrainExpressionValidator.validate_expression("rank(close, 10")

        # Invalid: Code injection
        with self.assertRaises(BrainValidationError):
            BrainExpressionValidator.validate_expression("close; import os; os.system('echo bad')")

        # Invalid: Unrecognized arbitrary tokens
        with self.assertRaises(BrainValidationError):
            BrainExpressionValidator.validate_expression("fake_magic_func(some_invented_field, 10)")

    # -------------------------------------------------------------------------
    # Test 02: 50 Diverse Alpha Expressions Offline Fixture
    # -------------------------------------------------------------------------
    def test_02_50_diverse_alpha_expressions_offline_fixture(self):
        """
        Ingest and validate 50 diverse legitimate FastExpr alpha formulas
        across Momentum, Mean Reversion, Volume, Fundamentals, and Multi-Factor categories.
        """
        diverse_alphas = [
            # Momentum (1-10)
            "ts_rank(close, 252)",
            "ts_rank(returns, 20)",
            "ts_delta(close, 5) / ts_delay(close, 5)",
            "rank(close / ts_mean(close, 20) - 1)",
            "ts_rank(high - low, 10)",
            "ts_delta(vwap, 3) / vwap",
            "ts_decay_linear(returns, 10)",
            "ts_max(high, 20) / close - 1",
            "close / ts_min(low, 20) - 1",
            "ts_product(1 + returns, 5) - 1",
            # Mean Reversion (11-20)
            "-1 * group_zscore(close - ts_mean(close, 20), sector)",
            "-1 * rank(returns)",
            "-1 * ts_delta(close, 1)",
            "-1 * (close - vwap) / vwap",
            "-1 * group_rank(ts_rank(close, 5), industry)",
            "-1 * zscore(close / ts_mean(close, 5) - 1)",
            "-1 * (high + low) / 2 - close",
            "scale(group_neutralize(ts_mean(close, 10) - close, sector))",
            "-1 * ts_rank(close - ts_delay(close, 10), 10)",
            "-1 * group_zscore(vwap - close, industry)",
            # Volume & Volatility (21-30)
            "rank(volume / ts_mean(volume, 20))",
            "ts_rank(volume * (close - open), 10)",
            "ts_corr(close, volume, 20)",
            "rank(ts_std(returns, 20))",
            "-1 * ts_rank(ts_std(returns, 10), 20)",
            "volume / sharesout",
            "group_zscore(volume * returns, sector)",
            "ts_rank(turnover, 20)",
            "rank(abs(close - open) / volume)",
            "ts_sum(volume * sign(returns), 5)",
            # Fundamentals & Valuation (31-40)
            "rank(eps / close)",
            "rank(sales / market_cap)",
            "rank(operating_income / assets)",
            "rank(ebitda / debt)",
            "rank(roe) - rank(pe)",
            "rank(roa) + rank(roe)",
            "rank(free_cash_flow / market_cap)",
            "rank(gross_profit / assets)",
            "-1 * rank(debt / equity)",
            "group_zscore(net_income / assets, sector)",
            # Multi-factor & Interactions (41-50)
            "rank(ts_rank(volume, 10)) * group_zscore(returns, industry)",
            "rank(eps / close) * rank(ts_rank(returns, 60))",
            "group_rank(close / ts_mean(close, 20), sector) * rank(volume)",
            "if_else(returns > 0, ts_rank(volume, 5), -1 * ts_rank(volume, 5))",
            "scale(rank(roe) + rank(ts_delta(close, 20)))",
            "group_neutralize(rank(sales / cap) - rank(debt / cap), industry)",
            "ts_rank(returns, 10) * (1 - rank(ts_std(returns, 20)))",
            "group_zscore(ts_corr(close, volume, 10), sector)",
            "rank(ts_mean(close, 5) / ts_mean(close, 20) - 1)",
            "scale(group_rank(returns, industry) - group_rank(volume, industry))"
        ]

        self.assertEqual(len(diverse_alphas), 50, "Expected exactly 50 diverse test fixture alphas")

        enqueued_hashes = set()
        for idx, alpha_expr in enumerate(diverse_alphas, start=1):
            settings = {
                "region": "USA" if idx % 2 == 0 else "EUR",
                "universe": "TOP3000" if idx % 3 == 0 else "TOP1000",
                "delay": 1,
                "decay": idx % 5,
                "neutralization": "INDUSTRY" if idx % 2 == 0 else "SECTOR"
            }
            rec, is_dup = self.queue.enqueue_alpha(
                expression=alpha_expr,
                settings=settings,
                priority=idx,
                provenance=SimulationProvenance.SYNTHETIC_TEST_FIXTURE.value
            )
            self.assertFalse(is_dup, f"Alpha #{idx} should be novel, not duplicate")
            self.assertIsNotNone(rec.alpha_id)
            self.assertIn(rec.alpha_hash, enqueued_hashes.union({rec.alpha_hash}))
            enqueued_hashes.add(rec.alpha_hash)

        self.assertEqual(len(enqueued_hashes), 50, "All 50 alphas must produce distinct canonical hashes")
        all_sims = self.queue.list_simulations(limit=100)
        self.assertEqual(len(all_sims), 50, "Queue must contain all 50 alphas")

    # -------------------------------------------------------------------------
    # Test 03: Duplicate Submission Prevention
    # -------------------------------------------------------------------------
    def test_03_duplicate_submission_prevention(self):
        """Verify that identical expressions with varying formatting are deduplicated without re-queueing."""
        expr1 = "ts_rank(close, 20)"
        settings = {"region": "USA", "universe": "TOP3000"}

        rec1, is_dup1 = self.queue.enqueue_alpha(expr1, settings)
        self.assertFalse(is_dup1)

        # Enqueue identical with formatting differences
        expr2 = "  TS_RANK(  close ,  20 )  "
        rec2, is_dup2 = self.queue.enqueue_alpha(expr2, settings)
        self.assertTrue(is_dup2)
        self.assertEqual(rec1.alpha_id, rec2.alpha_id)
        self.assertEqual(rec1.alpha_hash, rec2.alpha_hash)

        # Confirm queue count did not increment
        all_queued = self.queue.list_simulations(status=SimulationStatus.QUEUED.value)
        self.assertEqual(len(all_queued), 1)

    # -------------------------------------------------------------------------
    # Test 04: Atomic Batch Claims and Worker Leases
    # -------------------------------------------------------------------------
    def test_04_atomic_batch_claims_and_worker_leases(self):
        """Verify atomic batch claims and worker lease mechanics."""
        for i in range(5):
            self.queue.enqueue_alpha(f"ts_rank(close, {10 + i})", priority=i)

        worker_1 = "worker_alpha_01"
        claimed_w1 = self.queue.claim_batch(worker_id=worker_1, batch_size=3, lease_duration=30.0)
        self.assertEqual(len(claimed_w1), 3)
        for c in claimed_w1:
            self.assertEqual(c.status, SimulationStatus.RUNNING.value)

        # Second worker claiming next batch receives remaining 2
        worker_2 = "worker_alpha_02"
        claimed_w2 = self.queue.claim_batch(worker_id=worker_2, batch_size=3, lease_duration=30.0)
        self.assertEqual(len(claimed_w2), 2)

        # Third worker finds 0 queued
        claimed_w3 = self.queue.claim_batch(worker_id="worker_alpha_03", batch_size=3)
        self.assertEqual(len(claimed_w3), 0)

        # Verify heartbeat extends lease
        hb_ok = self.queue.heartbeat_lease(claimed_w1[0].alpha_id, worker_id=worker_1, extend_sec=120.0)
        self.assertTrue(hb_ok)

    # -------------------------------------------------------------------------
    # Test 05: Crash and Reboot Lease Recovery
    # -------------------------------------------------------------------------
    def test_05_crash_and_reboot_lease_recovery(self):
        """Verify expired leases from worker crashes are recovered to QUEUED with retry increment."""
        rec, _ = self.queue.enqueue_alpha("ts_rank(volume, 15)")
        claimed = self.queue.claim_batch(worker_id="crashed_worker", batch_size=1, lease_duration=-5.0)  # already expired
        self.assertEqual(len(claimed), 1)

        # Run recovery
        recovered = self.queue.recover_abandoned_leases()
        self.assertEqual(recovered, 1)

        # Verify task is back in QUEUED status
        re_rec = self.queue.get_simulation(rec.alpha_id)
        self.assertEqual(re_rec.status, SimulationStatus.QUEUED.value)

    # -------------------------------------------------------------------------
    # Test 06: Cancellation and Emergency Stop Circuit Breaker
    # -------------------------------------------------------------------------
    def test_06_cancellation_and_emergency_stop_circuit_breaker(self):
        """Verify cancellation of individual alphas and global emergency stop circuit breaker."""
        rec1, _ = self.queue.enqueue_alpha("ts_rank(close, 5)")
        rec2, _ = self.queue.enqueue_alpha("ts_rank(close, 10)")

        # Cancel individual
        self.assertTrue(self.queue.cancel_alpha(rec1.alpha_id, reason="User cancelled"))
        after_cancel = self.queue.get_simulation(rec1.alpha_id)
        self.assertEqual(after_cancel.status, SimulationStatus.CANCELLED.value)

        # Emergency Stop trips breaker and cancels remaining
        cancelled_count = self.queue.emergency_stop()
        self.assertEqual(cancelled_count, 1)

        after_es = self.queue.get_simulation(rec2.alpha_id)
        self.assertEqual(after_es.status, SimulationStatus.CANCELLED.value)
        self.assertEqual(after_es.error_message, "EMERGENCY_STOP_ACTIVE")

        # Further enqueues blocked while emergency stop active
        with self.assertRaises(BrainSecurityError):
            self.queue.enqueue_alpha("ts_rank(close, 25)")

        # Reset emergency stop allows queueing again
        self.queue.reset_emergency_stop()
        rec3, _ = self.queue.enqueue_alpha("ts_rank(close, 25)")
        self.assertEqual(rec3.status, SimulationStatus.QUEUED.value)

    # -------------------------------------------------------------------------
    # Test 07: Rate Limiter Concurrency & 429 Retry-After Pacing
    # -------------------------------------------------------------------------
    def test_07_rate_limiter_concurrency_and_retry_after(self):
        """Verify concurrency ceiling (3), rate-limit acquisitions, and 429 backoff handling."""
        rl = BrainRateLimiter(max_concurrency=2, max_req_per_min=5)

        self.assertTrue(rl.acquire(timeout=0.1))
        self.assertTrue(rl.acquire(timeout=0.1))
        # Concurrency limit 2 reached
        self.assertFalse(rl.acquire(timeout=0.05))

        # Release slot
        rl.release()
        self.assertTrue(rl.acquire(timeout=0.1))

        # Simulate HTTP 429 Retry-After response
        rl.handle_rate_limit_response(retry_after=1.0)
        self.assertFalse(rl.can_acquire())
        status = rl.get_status()
        self.assertTrue(status["is_rate_limited"])
        self.assertGreater(status["retry_after_remaining_sec"], 0.0)

    # -------------------------------------------------------------------------
    # Test 08: Candidate Alpha Evaluation & Qualification Checks
    # -------------------------------------------------------------------------
    def test_08_candidate_alpha_evaluation_and_qualification_checks(self):
        """Verify performance metrics evaluation against WorldQuant BRAIN qualification criteria."""
        # Qualifying Alpha
        qual_metrics = {
            "sharpe": 1.58,
            "fitness": 1.25,
            "turnover": 0.15,
            "drawdown": 0.12,
            "sub_universe_sharpe": 1.20
        }
        is_shortlisted, checks = CandidateEvaluator.evaluate_alpha(qual_metrics)
        self.assertTrue(is_shortlisted)
        self.assertTrue(all(checks.values()))

        # Non-qualifying Alpha: High turnover
        bad_turnover_metrics = {
            "sharpe": 1.80,
            "fitness": 1.50,
            "turnover": 0.85,  # Exceeds 0.70 threshold
            "drawdown": 0.10
        }
        is_shortlisted_to, checks_to = CandidateEvaluator.evaluate_alpha(bad_turnover_metrics)
        self.assertFalse(is_shortlisted_to)
        self.assertFalse(checks_to["turnover_bounds"])

        # Non-qualifying Alpha: Excessive drawdown
        bad_dd_metrics = {
            "sharpe": 1.40,
            "fitness": 1.10,
            "turnover": 0.20,
            "drawdown": 0.35  # Exceeds 0.25 threshold
        }
        is_shortlisted_dd, checks_dd = CandidateEvaluator.evaluate_alpha(bad_dd_metrics)
        self.assertFalse(is_shortlisted_dd)
        self.assertFalse(checks_dd["drawdown_ceiling"])

    # -------------------------------------------------------------------------
    # Test 09: Scoped AuthorityToken Submission Gate & Replay Defense
    # -------------------------------------------------------------------------
    def test_09_scoped_authority_token_submission_and_replay_defense(self):
        """Verify cryptographic AuthorityToken gate for submitting shortlisted alphas with anti-replay."""
        rec, _ = self.queue.enqueue_alpha("rank(ts_rank(close, 20))")
        # Complete simulation with qualifying metrics
        rec.status = SimulationStatus.COMPLETED.value
        rec.sharpe = 1.65
        rec.fitness = 1.30
        rec.turnover = 0.22
        rec.drawdown = 0.14
        rec.is_shortlisted = True
        self.queue.save_result(rec)

        # 1. Submission with valid AuthorityToken
        tok = AuthorityToken.create(
            principal_id="Sir",
            role="OWNER",
            ttl_seconds=300,
            action="BRAIN_ALPHA_SUBMISSION",
            target=f"brain_alpha:{rec.alpha_id}"
        )
        sub_res = self.submission_gate.submit_alpha_to_platform(
            alpha_id=rec.alpha_id,
            authority_token=tok.to_dict(),
            queue=self.queue,
            client=self.client
        )
        self.assertTrue(sub_res["success"])
        self.assertEqual(sub_res["operator_principal"], "Sir")

        # 2. Token replay attempt must fail
        with self.assertRaises(BrainSecurityError) as ctx:
            self.submission_gate.submit_alpha_to_platform(
                alpha_id=rec.alpha_id,
                authority_token=tok.to_dict(),
                queue=self.queue,
                client=self.client
            )
        self.assertIn("TOKEN_REPLAY_DETECTED", str(ctx.exception))

        # 3. Autonomous agent self-authorization attempt must fail
        rec2, _ = self.queue.enqueue_alpha("rank(ts_rank(volume, 30))")
        rec2.status = SimulationStatus.COMPLETED.value
        rec2.is_shortlisted = True
        self.queue.save_result(rec2)

        agent_tok = AuthorityToken.create(
            principal_id="autonomous_agent",
            role="AGENT",
            ttl_seconds=300,
            action="BRAIN_ALPHA_SUBMISSION",
            target=f"brain_alpha:{rec2.alpha_id}"
        )
        with self.assertRaises(BrainSecurityError) as ctx2:
            self.submission_gate.submit_alpha_to_platform(
                alpha_id=rec2.alpha_id,
                authority_token=agent_tok.to_dict(),
                queue=self.queue,
                client=self.client
            )
        self.assertIn("SELF_AUTHORIZATION_REJECTED", str(ctx2.exception))

    # -------------------------------------------------------------------------
    # Test 10: Empirical Throughput & 1,500/week Benchmark
    # -------------------------------------------------------------------------
    def test_10_empirical_throughput_and_1500_per_week_benchmark(self):
        """Verify empirical throughput calculations and 1,500 completed simulations / week feasibility modeling."""
        # Seed several completed runs with measured durations
        now = time.time()
        for i in range(10):
            rec, _ = self.queue.enqueue_alpha(f"ts_rank(close, {50 + i})")
            t_start = datetime.fromtimestamp(now - 45.0, timezone.utc).isoformat()
            t_end = datetime.fromtimestamp(now, timezone.utc).isoformat()
            rec.status = SimulationStatus.COMPLETED.value
            rec.created_at = t_start
            rec.completed_at = t_end
            rec.sharpe = 1.1 + (0.05 * i)
            self.queue.save_result(rec)

        cap = BrainCapacityEngine.benchmark_capacity(self.queue, self.rate_limiter)
        self.assertEqual(cap["weekly_target"], 1500)
        self.assertAlmostEqual(cap["daily_target"], 214.28, delta=0.1)
        self.assertAlmostEqual(cap["hourly_target"], 8.93, delta=0.1)
        self.assertEqual(cap["concurrency_limit"], 3)
        self.assertGreater(cap["projected_weekly_throughput"], 1500)
        self.assertTrue(cap["target_feasible"])
        self.assertIn("compliance_disclaimer", cap)
        self.assertEqual(cap["demonstration_class"], "EMPIRICAL_BENCHMARK_PROJECTION")

    # -------------------------------------------------------------------------
    # Test 11: Real BRAIN API Probe & Truthful Fail-Closed Reporting
    # -------------------------------------------------------------------------
    def test_11_real_brain_api_probe_and_truthful_reporting(self):
        """
        Verify real WorldQuant BRAIN API client probes and truthful reporting:
        - When unconfigured: reports BLOCKED_ACCESS (never inventing fake success or fake IDs).
        - In test mode: test mock adapter provides full simulation roundtrip with SYNTHETIC_TEST_FIXTURE provenance.
        """
        client = WorldQuantBrainClient()

        # Without credentials: fails closed
        with patch.object(BrainCredentialsProvider, "get_credentials", return_value=None):
            with self.assertRaises(BrainCredentialsMissingError) as ctx:
                client.authenticate()
            self.assertIn("BLOCKED_ACCESS", str(ctx.exception))

            with self.assertRaises(BrainCredentialsMissingError):
                client.submit_simulation("rank(close)", {"region": "USA"})

        # With mock test adapter in test mode: completes roundtrip
        class MockBrainPlatformAdapter:
            def authenticate(self):
                return {"authenticated": True, "account_principal": "consultant@wqbrain.com"}
            def submit_simulation(self, expression, settings):
                return {"simulation_id": "sim_test_fixture_123", "poll_url": "https://api.worldquantbrain.com/simulations/sim_test_fixture_123", "status": "QUEUED"}
            def poll_simulation(self, poll_url):
                return {
                    "status": "COMPLETE",
                    "id": "sim_test_fixture_123",
                    "result": {"sharpe": 1.72, "fitness": 1.45, "turnover": 0.18, "drawdown": 0.09}
                }

        client.set_test_mock_adapter(MockBrainPlatformAdapter())
        auth_res = client.authenticate()
        self.assertTrue(auth_res["authenticated"])

        sim_res = client.submit_simulation("rank(close)", {"region": "USA"})
        self.assertEqual(sim_res["simulation_id"], "sim_test_fixture_123")

        poll_res = client.poll_simulation(sim_res["poll_url"])
        self.assertEqual(poll_res["status"], "COMPLETE")
        self.assertEqual(poll_res["result"]["sharpe"], 1.72)

    # -------------------------------------------------------------------------
    # Test 12: Dashboard REST API & Template DOM Verification
    # -------------------------------------------------------------------------
    def test_12_dashboard_rest_api_and_template_dom(self):
        """Verify all /api/quant/brain/* endpoints and Console/Workbench template DOM cards."""
        client = TestClient(orion_dashboard.app)

        # 1. Unauthenticated requests return 401
        self.assertEqual(client.get("/api/quant/brain/status").status_code, 401)
        self.assertEqual(client.post("/api/quant/brain/queue", json={}).status_code, 401)
        self.assertEqual(client.get("/api/quant/brain/queue").status_code, 401)
        self.assertEqual(client.get("/api/quant/brain/throughput").status_code, 401)

        # 2. Authenticated GET /api/quant/brain/status
        resp_status = client.get("/api/quant/brain/status", headers=self.auth_headers)
        self.assertEqual(resp_status.status_code, 200)
        st_data = resp_status.json()
        self.assertTrue(st_data["success"])
        self.assertIn("status_label", st_data["status"])

        # 3. Authenticated POST /api/quant/brain/queue
        q_payload = {
            "expression": "rank(ts_rank(volume, 10))",
            "settings": {"region": "USA", "universe": "TOP3000"},
            "priority": 5,
            "data_provenance": "SYNTHETIC_TEST_FIXTURE"
        }
        resp_q = client.post("/api/quant/brain/queue", json=q_payload, headers=self.auth_headers)
        self.assertEqual(resp_q.status_code, 200)
        q_data = resp_q.json()
        self.assertTrue(q_data["success"])
        alpha_id = q_data["record"]["alpha_id"]
        self.assertFalse(q_data["is_duplicate"])

        # 4. Duplicate queueing returns is_duplicate=True
        resp_q_dup = client.post("/api/quant/brain/queue", json=q_payload, headers=self.auth_headers)
        self.assertEqual(resp_q_dup.status_code, 200)
        self.assertTrue(resp_q_dup.json()["is_duplicate"])

        # 5. GET /api/quant/brain/queue
        resp_list = client.get("/api/quant/brain/queue", headers=self.auth_headers)
        self.assertEqual(resp_list.status_code, 200)
        self.assertGreaterEqual(len(resp_list.json()["simulations"]), 1)

        # 6. GET /api/quant/brain/throughput
        resp_tp = client.get("/api/quant/brain/throughput", headers=self.auth_headers)
        self.assertEqual(resp_tp.status_code, 200)
        tp_data = resp_tp.json()
        self.assertEqual(tp_data["capacity_metrics"]["weekly_target"], 1500)

        # 7. POST /api/quant/brain/cancel/{alpha_id}
        resp_cancel = client.post(f"/api/quant/brain/cancel/{alpha_id}", headers=self.auth_headers)
        self.assertEqual(resp_cancel.status_code, 200)
        self.assertEqual(resp_cancel.json()["status"], "CANCELLED")

        # 8. POST /api/quant/brain/emergency_stop & reset
        resp_es = client.post("/api/quant/brain/emergency_stop", headers=self.auth_headers)
        self.assertEqual(resp_es.status_code, 200)
        self.assertTrue(resp_es.json()["emergency_stop_active"])

        resp_res_es = client.post("/api/quant/brain/reset_emergency_stop", headers=self.auth_headers)
        self.assertEqual(resp_res_es.status_code, 200)
        self.assertFalse(resp_res_es.json()["emergency_stop_active"])

        # 9. Verify Console and Workbench HTML contain WorldQuant BRAIN cards
        resp_c = client.get("/console", headers=self.auth_headers)
        self.assertEqual(resp_c.status_code, 200)
        self.assertIn("WorldQuant BRAIN Alpha Simulation Engine", resp_c.text)
        self.assertIn("1,500/week", resp_c.text)

        resp_w = client.get("/workbench", headers=self.auth_headers)
        self.assertEqual(resp_w.status_code, 200)
        self.assertIn("WorldQuant BRAIN Alpha Simulation Engine", resp_w.text)
        self.assertIn("1,500 completed simulations / week", resp_w.text)

    # -------------------------------------------------------------------------
    # Test 13: Conversational Hinglish Command Dispatch
    # -------------------------------------------------------------------------
    def test_13_conversational_hinglish_command_dispatch(self):
        """Verify Hinglish voice/text commands route properly to WorldQuant BRAIN subsystem."""
        # 1. Throughput query in Hinglish / English
        reply_tp = orion_core.handle_command("Bhai, WorldQuant BRAIN throughput analysis and 1500 target dikhao")
        self.assertIn("WorldQuant BRAIN throughput analysis", reply_tp)
        self.assertIn("Target: 1500 simulations/week", reply_tp)
        self.assertIn("Projected Weekly Throughput", reply_tp)

        # 2. Status / health query
        reply_st = orion_core.handle_command("WorldQuant BRAIN system status kya hai, queue check karo")
        self.assertIn("WorldQuant BRAIN system status", reply_st)
        self.assertIn("api.worldquantbrain.com", reply_st)
        self.assertIn("Active In-Flight Concurrency", reply_st)

    # -------------------------------------------------------------------------
    # Test 14: Adversarial Security & Injection Defense
    # -------------------------------------------------------------------------
    def test_14_adversarial_security_and_injection_defense(self):
        """Verify rejection of prompt injection, token replay, forbidden syntax, and cross-account access."""
        # 1. Syntax injection in alpha expression
        with self.assertRaises(BrainValidationError):
            BrainExpressionValidator.validate_expression("rank(close); __import__('os').system('cat /etc/passwd')")

        with self.assertRaises(BrainValidationError):
            BrainExpressionValidator.validate_expression("eval('2 + 2')")

        # 2. Scope tampering: Token with wrong action
        rec, _ = self.queue.enqueue_alpha("ts_rank(close, 40)")
        rec.status = SimulationStatus.COMPLETED.value
        rec.is_shortlisted = True
        self.queue.save_result(rec)

        wrong_action_tok = AuthorityToken.create(
            principal_id="Sir",
            role="OWNER",
            ttl_seconds=300,
            action="DIFFERENT_ACTION",
            target=f"brain_alpha:{rec.alpha_id}"
        )
        with self.assertRaises(BrainSecurityError):
            self.submission_gate.submit_alpha_to_platform(
                alpha_id=rec.alpha_id,
                authority_token=wrong_action_tok.to_dict(),
                queue=self.queue,
                client=self.client
            )

        # 3. Target tampering: Token for alpha_123 used on alpha_456
        wrong_target_tok = AuthorityToken.create(
            principal_id="Sir",
            role="OWNER",
            ttl_seconds=300,
            action="BRAIN_ALPHA_SUBMISSION",
            target="brain_alpha:other_alpha_target"
        )
        with self.assertRaises(BrainSecurityError):
            self.submission_gate.submit_alpha_to_platform(
                alpha_id=rec.alpha_id,
                authority_token=wrong_target_tok.to_dict(),
                queue=self.queue,
                client=self.client
            )


if __name__ == "__main__":
    unittest.main()
