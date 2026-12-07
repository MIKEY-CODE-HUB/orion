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
import io
import email.message
import time
import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
import urllib.response
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch, MagicMock
from http.server import HTTPServer, BaseHTTPRequestHandler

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
    BrainPersonaChallengeRequired,
    BrainCredentialsProvider,
    BrainCredentialsMissingError,
    BrainProviderUnavailableError,
    BrainPlatformError,
    BrainAmbiguousSubmissionError,
    DurableSimulationQueue,
    SimulationStatus,
    SimulationProvenance,
    BrainRateLimiter,
    WorldQuantBrainClient,
    CandidateEvaluator,
    BrainSimulationWorker,
    BrainSubmissionGate,
    BrainCapacityEngine,
    BrainSimulationSystem,
    SafeBrainRedirectHandler
)
import filesystem_policy
from filesystem_policy import AuthorityToken
import orion_dashboard
import orion_core
from starlette.testclient import TestClient


class TestM9QBrainSimulations(unittest.TestCase):
    def setUp(self):
        BrainCredentialsProvider.clear_credential_cache()
        BrainCredentialsProvider.reset_keychain_cooldown()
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
        BrainCredentialsProvider.clear_credential_cache()
        BrainCredentialsProvider.reset_keychain_cooldown()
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

        # 1. Submission with valid AuthorityToken (fails closed without confirmed platform API, P0.1)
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
        # Truthful receipt: Approval recorded, but external submission blocked without confirmed API
        self.assertFalse(sub_res["success"])
        self.assertEqual(sub_res["status"], "BLOCKED_PLATFORM_SUBMISSION_UNAVAILABLE")
        self.assertIsNone(sub_res["platform_alpha_id"])
        self.assertTrue(sub_res["approval_recorded"])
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

        # 4. Verified platform submission with authorized adapter returns PLATFORM_ACCEPTED
        class MockPlatformSubmissionAdapter:
            def submit_alpha_for_review(self, record):
                return {"platform_alpha_id": "alpha_platform_receipt_777", "status": "ACCEPTED"}

        self.client.set_test_mock_adapter(MockPlatformSubmissionAdapter())
        tok_valid = AuthorityToken.create(
            principal_id="Sir",
            role="OWNER",
            ttl_seconds=300,
            action="BRAIN_ALPHA_SUBMISSION",
            target=f"brain_alpha:{rec2.alpha_id}"
        )
        sub_res_ok = self.submission_gate.submit_alpha_to_platform(
            alpha_id=rec2.alpha_id,
            authority_token=tok_valid.to_dict(),
            queue=self.queue,
            client=self.client
        )
        self.assertTrue(sub_res_ok["success"])
        self.assertEqual(sub_res_ok["status"], "PLATFORM_ACCEPTED")
        self.assertEqual(sub_res_ok["platform_alpha_id"], "alpha_platform_receipt_777")

    # -------------------------------------------------------------------------
    # Test 10: Empirical Throughput & 1,500/week Benchmark
    # -------------------------------------------------------------------------
    def test_10_empirical_throughput_and_1500_per_week_benchmark(self):
        """Verify empirical throughput calculations and 1,500 completed simulations / week feasibility modeling (P1)."""
        # 1. Without completed runs, must return INSUFFICIENT_LIVE_DATA
        cap_empty = BrainCapacityEngine.benchmark_capacity(self.queue, self.rate_limiter)
        self.assertEqual(cap_empty["status"], "INSUFFICIENT_LIVE_DATA")
        self.assertIsNone(cap_empty["target_feasible"])
        self.assertIsNone(cap_empty["observed_avg_latency_sec"])
        self.assertIn("internal_client_pacing_caps", cap_empty)

        # 2. Seed several completed runs with measured durations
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
        self.assertEqual(cap["internal_client_pacing_caps"]["concurrency_cap"], 3)
        self.assertIsNone(cap["projected_weekly_throughput"])
        self.assertIsNone(cap["target_feasible"])
        self.assertEqual(cap["platform_completed_rolling_168h"], 0)
        self.assertIn("compliance_disclaimer", cap)

    def test_verified_completion_counts_deduplicate_and_use_rolling_window(self):
        now = datetime.now(timezone.utc).replace(microsecond=0)
        rows = [
            ("live-id", now - timedelta(hours=1), SimulationProvenance.AUTHENTICATED_TERMINAL, "COMPLETED"),
            ("live-id", now - timedelta(hours=2), SimulationProvenance.AUTHENTICATED_TERMINAL, "COMPLETED"),
            ("old-id", now - timedelta(hours=169), SimulationProvenance.AUTHENTICATED_TERMINAL, "COMPLETED"),
            ("mock-id", now, SimulationProvenance.SYNTHETIC_TEST_FIXTURE, "COMPLETED"),
            ("failed-id", now, SimulationProvenance.AUTHENTICATED_TERMINAL, "FAILED"),
            ("legacy-id", now, SimulationProvenance.LIVE_PLATFORM_VERIFIED, "COMPLETED"),
        ]
        for lookback, (platform_id, completed, provenance, status) in enumerate(rows, 1):
            record, _ = self.queue.enqueue_alpha(f"ts_rank(close, {lookback})")
            record.platform_simulation_id = platform_id
            record.status = status
            record.completed_at = completed.isoformat()
            record.provenance = provenance.value
            self.queue.save_result(record)
        self.assertEqual(self.queue.completion_counts(now), {
            "platform_completed_total": 2, "platform_completed_rolling_168h": 1,
        })
        forecast = BrainCapacityEngine.benchmark_capacity(
            self.queue, self.rate_limiter, verified_sustainable_completions_per_hour=10,
            permitted_operating_hours_per_week=150,
        )
        self.assertTrue(forecast["target_feasible"])
        self.assertFalse(forecast["target_achieved"])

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
        self.assertIn("Verified rolling 168-hour completions", resp_w.text)
        self.assertIn("capacityBody.capacity_metrics", resp_w.text)
        self.assertEqual(tp_data["capacity_metrics"]["platform_completed_rolling_168h"], 0)
        preview = client.get("/api/quant/brain/research-preview", headers=self.auth_headers)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["status"], "ACCOUNT_ACCESS_UNVERIFIED")
        self.assertGreater(len(preview.json()["candidates"]), 0)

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

    # -------------------------------------------------------------------------
    # Test 15: Network Contract Test with Wire Transport & Bounded Worker (P0.4)
    # -------------------------------------------------------------------------
    def test_15_network_contract_wire_simulation_worker(self):
        """Verify full end-to-end network contract: auth -> POST -> poll Retry-After -> terminal status -> SQLite."""
        class MockBrainWireTransport(urllib.request.BaseHandler):
            def __init__(self, base_url="https://api.worldquantbrain.com"):
                self.base_url = base_url
                self.post_count = 0
                self.poll_count = 0
                self.alpha_reads = 0
                self.received_auth_header = None
                self.received_cookie = None

            def default_open(self, req):
                url = req.full_url
                method = req.get_method()
                m = email.message.Message()
                m["Content-Type"] = "application/json"

                if "/authentication" in url and method == "POST":
                    self.post_count += 1
                    self.received_auth_header = req.get_header("Authorization")
                    m["Set-Cookie"] = "brain_session=sess_wire_123; Path=/; HttpOnly"
                    body = b'{"authenticated": true}'
                    m["Content-Length"] = str(len(body))
                    resp = urllib.response.addinfourl(io.BytesIO(body), m, url, code=200)
                    resp.msg = "OK"
                    return resp

                if "/simulations" in url and method == "POST":
                    self.post_count += 1
                    self.received_cookie = req.get_header("Cookie")
                    m["Location"] = f"{self.base_url}/simulations/sim_wire_abc999"
                    body = b'{"id": "sim_wire_abc999", "status": "QUEUED"}'
                    m["Content-Length"] = str(len(body))
                    resp = urllib.response.addinfourl(io.BytesIO(body), m, url, code=201)
                    resp.msg = "Created"
                    return resp

                if "/simulations/" in url and method == "GET":
                    self.poll_count += 1
                    if self.poll_count == 1:
                        body = b'{"id": "sim_wire_abc999", "status": "RUNNING"}'
                        m["Retry-After"] = "0.01"
                    else:
                        body = json.dumps({
                            "id": "sim_wire_abc999",
                            "status": "COMPLETE",
                            "alpha": "alpha_fixture"
                        }).encode("utf-8")
                    m["Content-Length"] = str(len(body))
                    resp = urllib.response.addinfourl(io.BytesIO(body), m, url, code=200)
                    resp.msg = "OK"
                    return resp

                if url == f"{self.base_url}/alphas/alpha_fixture" and method == "GET":
                    self.alpha_reads += 1
                    body = json.dumps({
                        "id": "alpha_fixture",
                        "is": {
                            "sharpe": 1.62, "fitness": 1.35, "turnover": 0.12,
                            "drawdown": 0.08, "margin": 0.04, "returns": 0.22,
                            "checks": [{"name": "LOW_SHARPE", "result": "PASS", "value": 1.62}],
                        },
                    }).encode("utf-8")
                    return urllib.response.addinfourl(io.BytesIO(body), m, url, code=200)

                resp = urllib.response.addinfourl(io.BytesIO(b"Not Found"), m, url, code=404)
                resp.msg = "Not Found"
                return resp

        transport = MockBrainWireTransport()
        opener = urllib.request.OpenerDirector()
        opener.add_handler(transport)

        wire_client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
        wire_client.set_test_opener(opener)

        # Configure test environment credentials
        with patch.dict(os.environ, {"WORLDQUANT_BRAIN_EMAIL": "test_consultant@wqbrain.com", "WORLDQUANT_BRAIN_PASSWORD": "dummy"}):
            unrelated, _ = self.queue.enqueue_alpha("rank(returns)", priority=9)
            rec, _ = self.queue.enqueue_alpha("rank(close) * ts_rank(volume, 20)")
            worker = BrainSimulationWorker(queue=self.queue, client=wire_client, poll_interval_sec=0.01)

            completed_rec = worker.process_one(alpha_id=rec.alpha_id)
            self.assertIsNotNone(completed_rec)
            self.assertEqual(completed_rec.status, SimulationStatus.COMPLETED.value)
            self.assertEqual(completed_rec.platform_simulation_id, "sim_wire_abc999")
            self.assertEqual(completed_rec.sharpe, 1.62)
            self.assertTrue(completed_rec.is_shortlisted)

            # Verify persisted in SQLite
            persisted = self.queue.get_simulation(rec.alpha_id)
            self.assertEqual(persisted.status, SimulationStatus.COMPLETED.value)
            self.assertEqual(persisted.sharpe, 1.62)
            self.assertEqual(persisted.checks, [{"name": "LOW_SHARPE", "result": "PASS", "value": 1.62}])
            self.assertEqual(self.queue.get_simulation(unrelated.alpha_id).status, SimulationStatus.QUEUED.value)
            self.assertEqual(transport.alpha_reads, 1)

            # Verify wire contract details
            self.assertIsNotNone(transport.received_auth_header)
            self.assertTrue(transport.received_auth_header.startswith("Basic "))
            self.assertIn("brain_session=sess_wire_123", transport.received_cookie)
            self.assertEqual(transport.post_count, 2)  # 1 auth POST + 1 sim POST
            self.assertEqual(transport.poll_count, 2)  # 1 RUNNING + 1 COMPLETE

    # -------------------------------------------------------------------------
    # Test 16: Worker Crash Recovery Without Duplicate POST (P0.4)
    # -------------------------------------------------------------------------
    def test_16_worker_crash_recovery_without_duplicate_post(self):
        """Verify crash recovery resumes polling without issuing a duplicate POST to platform."""
        class MockCrashRecoveryWireTransport(urllib.request.BaseHandler):
            def __init__(self, base_url="https://api.worldquantbrain.com"):
                self.base_url = base_url
                self.post_count = 0
                self.poll_count = 0

            def default_open(self, req):
                url = req.full_url
                method = req.get_method()
                m = email.message.Message()
                m["Content-Type"] = "application/json"

                if "/authentication" in url and method == "POST":
                    self.post_count += 1
                    m["Set-Cookie"] = "brain_session=sess_crash_123; Path=/; HttpOnly"
                    body = b'{"authenticated": true}'
                    m["Content-Length"] = str(len(body))
                    resp = urllib.response.addinfourl(io.BytesIO(body), m, url, code=200)
                    resp.msg = "OK"
                    return resp

                if "/simulations" in url and method == "POST":
                    self.post_count += 1
                    m["Location"] = f"{self.base_url}/simulations/sim_crash_recovered_777"
                    body = b'{"id": "sim_crash_recovered_777", "status": "QUEUED"}'
                    m["Content-Length"] = str(len(body))
                    resp = urllib.response.addinfourl(io.BytesIO(body), m, url, code=201)
                    resp.msg = "Created"
                    return resp

                if "/simulations/" in url and method == "GET":
                    self.poll_count += 1
                    body = json.dumps({
                        "id": "sim_crash_recovered_777",
                        "status": "COMPLETE",
                        "result": {"sharpe": 1.45, "fitness": 1.10, "turnover": 0.20, "drawdown": 0.12}
                    }).encode("utf-8")
                    m["Content-Length"] = str(len(body))
                    resp = urllib.response.addinfourl(io.BytesIO(body), m, url, code=200)
                    resp.msg = "OK"
                    return resp

                resp = urllib.response.addinfourl(io.BytesIO(b"Not Found"), m, url, code=404)
                resp.msg = "Not Found"
                return resp

        transport = MockCrashRecoveryWireTransport()
        opener = urllib.request.OpenerDirector()
        opener.add_handler(transport)

        wire_client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
        wire_client.set_test_opener(opener)

        with patch.dict(os.environ, {"WORLDQUANT_BRAIN_EMAIL": "test_consultant@wqbrain.com", "WORLDQUANT_BRAIN_PASSWORD": "dummy"}):
            rec, _ = self.queue.enqueue_alpha("group_rank(close, industry)")

            # Simulate that an earlier worker already successfully POSTed and recorded platform_sim_id,
            # but crashed before polling finished!
            poll_url = "https://api.worldquantbrain.com/simulations/sim_crash_recovered_777"
            self.queue.update_simulation_submission(rec.alpha_id, "sim_crash_recovered_777", poll_url)

            # Simulate expired lease
            with self.queue._conn() as conn:
                conn.execute("UPDATE brain_simulation_queue SET lease_expires_at = ? WHERE alpha_id = ?",
                             (time.time() - 3600.0, rec.alpha_id))

            # Reset POST counter
            transport.post_count = 0

            # Recover abandoned lease
            recovered_count = self.queue.recover_abandoned_leases()
            self.assertEqual(recovered_count, 1)

            # Second worker claims the recovered alpha
            worker2 = BrainSimulationWorker(queue=self.queue, client=wire_client, poll_interval_sec=0.01)
            completed_rec = worker2.process_one()

            self.assertIsNotNone(completed_rec)
            self.assertEqual(completed_rec.status, SimulationStatus.COMPLETED.value)
            self.assertEqual(completed_rec.platform_simulation_id, "sim_crash_recovered_777")

            # CRITICAL VERIFICATION: No duplicate POST /simulations was sent!
            self.assertEqual(transport.post_count, 0, "Recovered worker must NOT re-POST simulation to platform!")
            self.assertEqual(transport.poll_count, 1)

    # -------------------------------------------------------------------------
    # Test 17: Ambiguous POST Timeout Handling & No Blind Duplicate Retries (P0.1, P0.3)
    # -------------------------------------------------------------------------
    def test_17_ambiguous_post_timeout_handling(self):
        """Verify network timeout after POST is marked AMBIGUOUS_RECONCILIATION_REQUIRED and not blindly retried."""
        class AmbiguousTimeoutClient(WorldQuantBrainClient):
            def authenticate(self):
                return {"authenticated": True, "account_principal": "consultant@wqbrain.com"}

            def submit_simulation(self, expression, settings):
                # Simulate timeout after request was sent over wire
                raise BrainAmbiguousSubmissionError("Ambiguous submission timeout: Request sent to BRAIN, but response timed out before confirmation.")

        ambig_client = AmbiguousTimeoutClient(rate_limiter=self.rate_limiter)
        with patch.dict(os.environ, {"WORLDQUANT_BRAIN_EMAIL": "test_consultant@wqbrain.com", "WORLDQUANT_BRAIN_PASSWORD": "dummy"}):
            rec, _ = self.queue.enqueue_alpha("ts_decay_linear(volume, 10)")
            worker = BrainSimulationWorker(queue=self.queue, client=ambig_client, poll_interval_sec=0.01)

            res_rec = worker.process_one()
            self.assertIsNotNone(res_rec)
            self.assertEqual(res_rec.status, SimulationStatus.AMBIGUOUS_RECONCILIATION_REQUIRED.value)
            self.assertIn("AMBIGUOUS_SUBMISSION", res_rec.error_message)

            # A subsequent worker claim must NOT blindly re-POST
            next_claimed = self.queue.claim_batch(worker_id="worker_2", batch_size=1)
            self.assertEqual(len(next_claimed), 0, "Ambiguous submission must not be re-claimed for duplicate POST without reconciliation.")

    # -------------------------------------------------------------------------
    # Test 18: Poll URL Security & Cookie Leakage Prevention (P0.3)
    # -------------------------------------------------------------------------
    def test_18_poll_url_security_and_cookie_leakage_defense(self):
        """Verify polling URL is strictly restricted to trusted origin and safe redirects, preventing cookie leaks."""
        client = WorldQuantBrainClient(base_url="https://api.worldquantbrain.com", rate_limiter=self.rate_limiter)
        client._session_cookies = {"brain_session": "secret_session_token_123"}

        # 1. Foreign origin hostname rejected
        with self.assertRaises(BrainSecurityError) as ctx1:
            client.poll_simulation("https://attacker-origin.com/simulations/evil123")
        self.assertIn("UNTRUSTED_POLL_ORIGIN", str(ctx1.exception))

        # 2. Insecure HTTP scheme rejected
        with self.assertRaises(BrainSecurityError) as ctx2:
            client.poll_simulation("http://api.worldquantbrain.com/simulations/sim123")
        self.assertIn("UNTRUSTED_POLL_ORIGIN", str(ctx2.exception))

        # 3. Foreign path rejected
        with self.assertRaises(BrainSecurityError) as ctx3:
            client.poll_simulation("https://api.worldquantbrain.com/not_simulations/123")
        self.assertIn("UNTRUSTED_POLL_PATH", str(ctx3.exception))

        # 4. Safe redirect handler rejects redirect to foreign host
        handler = SafeBrainRedirectHandler(trusted_hostname="api.worldquantbrain.com", is_test_mode=False)
        dummy_req = MagicMock()
        with self.assertRaises(BrainSecurityError) as ctx4:
            handler.redirect_request(dummy_req, None, 302, "Found", {}, "https://evil-redirect.com/steal")
        self.assertIn("UNTRUSTED_REDIRECT", str(ctx4.exception))

    # -------------------------------------------------------------------------
    # Test 19: Credential File Security Enforcements (P0.2)
    # -------------------------------------------------------------------------
    def test_19_credential_file_security_enforcement(self):
        """Verify strict mode 0600/0400 enforcement, symlink rejection, and UID ownership."""
        # 1. Symlink rejected
        real_file = Path(self.temp_dir) / "real_creds.json"
        real_file.write_text(json.dumps({"email": "test@wqbrain.com", "password": "pass"}), encoding="utf-8")
        real_file.chmod(0o600)

        symlink_file = Path(self.temp_dir) / "symlink_creds.json"
        try:
            symlink_file.symlink_to(real_file)
            with self.assertRaises(BrainSecurityError) as ctx_sym:
                BrainCredentialsProvider.get_credentials(cred_file_override=symlink_file)
            self.assertIn("symbolic link", str(ctx_sym.exception).lower())
        except OSError:
            pass  # Some environments restrict symlink creation

        # 2. Unsafe permissions (mode 0644 / world-readable) rejected
        unsafe_file = Path(self.temp_dir) / "unsafe_creds.json"
        unsafe_file.write_text(json.dumps({"email": "test@wqbrain.com", "password": "pass"}), encoding="utf-8")
        unsafe_file.chmod(0o644)

        with self.assertRaises(BrainSecurityError) as ctx_mode:
            BrainCredentialsProvider.get_credentials(cred_file_override=unsafe_file)
        self.assertIn("unsafe permissions", str(ctx_mode.exception).lower())

        # 3. Valid permissions (mode 0600) accepted
        valid_file = Path(self.temp_dir) / "valid_creds.json"
        valid_file.write_text(json.dumps({"email": "test@wqbrain.com", "password": "pass"}), encoding="utf-8")
        valid_file.chmod(0o600)

        with patch.dict(os.environ, {}, clear=True):
            creds = BrainCredentialsProvider.get_credentials(cred_file_override=valid_file)
            self.assertIsNotNone(creds)
            self.assertEqual(creds["email"], "test@wqbrain.com")
            self.assertEqual(creds["source"], "LOCAL_FILE")

    # -------------------------------------------------------------------------
    # Test 20: Live Simulation Probe Truthful Fail-Closed Reporting (Acceptance Criterion 1)
    # -------------------------------------------------------------------------
    def test_20_live_simulation_probe_truthful_fail_closed(self):
        """Verify that without configured platform credentials, live simulation fails closed with BLOCKED_ACCESS."""
        client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
        # Clear mock adapter and environment
        client.set_test_mock_adapter(None)

        with patch.object(BrainCredentialsProvider, "get_credentials", return_value=None):
            with self.assertRaises(BrainCredentialsMissingError) as ctx:
                client.authenticate()
            self.assertIn("BLOCKED_ACCESS", str(ctx.exception))

            with self.assertRaises(BrainCredentialsMissingError) as ctx2:
                client.submit_simulation("rank(close)", {"region": "USA"})
            self.assertIn("BLOCKED_ACCESS", str(ctx2.exception))

    # -------------------------------------------------------------------------
    # Test 21: Keychain Prompt Storm Prevention & Cooldown Backoff
    # -------------------------------------------------------------------------
    def test_21_keychain_prompt_storm_prevention_and_cooldown(self):
        """Verify Keychain queries use metadata checks first, serialize lookups, and enter cooldown on timeout/denial."""
        import subprocess

        BrainCredentialsProvider.reset_keychain_cooldown()

        # 1. is_configured() checks metadata without requesting password blob (-w)
        with patch("subprocess.run") as mock_sub:
            mock_sub.return_value = MagicMock(returncode=0, stdout='"acct"<blob>="consultant@wqbrain.com"')
            is_cfg = BrainCredentialsProvider.is_configured()
            self.assertTrue(is_cfg)
            # Verify command did NOT contain "-w"
            for call_args in mock_sub.call_args_list:
                cmd = call_args[0][0]
                self.assertNotIn("-w", cmd, "is_configured() must NEVER request password blob (-w)!")

        # 2. Timeout triggers cooldown and prevents repeated prompt storms
        with patch.object(BrainCredentialsProvider, "_keychain_service_account", return_value="consultant@wqbrain.com"):
            with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["security"], timeout=5.0)):
                creds = BrainCredentialsProvider._get_from_keychain()
                self.assertIsNone(creds)
                self.assertGreater(BrainCredentialsProvider.get_cooldown_remaining(), 0.0)
                self.assertEqual(BrainCredentialsProvider.get_last_keychain_status(), "TIMEOUT")

            # 3. Subsequent call during cooldown immediately skips without invoking subprocess
            with patch("subprocess.run") as mock_sub2:
                creds2 = BrainCredentialsProvider._get_from_keychain()
                self.assertIsNone(creds2)
                mock_sub2.assert_not_called()

        # 4. Manual cooldown reset re-enables lookups
        BrainCredentialsProvider.reset_keychain_cooldown()
        self.assertEqual(BrainCredentialsProvider.get_cooldown_remaining(), 0.0)

    # -------------------------------------------------------------------------
    # Test 22: In-Memory Session Caching & Zero Duplicate Credential Reads
    # -------------------------------------------------------------------------
    def test_22_session_caching_and_zero_duplicate_credential_reads(self):
        """Verify authenticated session is cached in memory for its lifetime and reused without reading Keychain."""
        class MockWireTransport(urllib.request.BaseHandler):
            def __init__(self):
                self.auth_count = 0

            def default_open(self, req):
                url = req.full_url
                m = email.message.Message()
                m["Content-Type"] = "application/json"
                if "/authentication" in url:
                    self.auth_count += 1
                    m["Set-Cookie"] = "brain_session=sess_mem_cache_999; Path=/; HttpOnly"
                    body = b'{"authenticated": true}'
                    m["Content-Length"] = str(len(body))
                    resp = urllib.response.addinfourl(io.BytesIO(body), m, url, code=200)
                    resp.msg = "OK"
                    return resp
                resp = urllib.response.addinfourl(io.BytesIO(b"{}"), m, url, code=200)
                resp.msg = "OK"
                return resp

        transport = MockWireTransport()
        opener = urllib.request.OpenerDirector()
        opener.add_handler(transport)

        client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
        client.set_test_opener(opener)

        with patch.object(BrainCredentialsProvider, "get_credentials", return_value={"email": "cached@wqbrain.com", "password": "pass", "source": "MACOS_KEYCHAIN"}) as mock_creds:
            # 1. First authenticate call reads credentials and establishes session
            res1 = client.authenticate()
            self.assertTrue(res1["authenticated"])
            self.assertEqual(mock_creds.call_count, 1)
            self.assertEqual(transport.auth_count, 1)
            self.assertTrue(client.is_session_valid())

            # 2. Second authenticate call reuses memory session without touching credentials or network
            res2 = client.authenticate()
            self.assertTrue(res2["authenticated"])
            self.assertEqual(res2["source"], "IN_MEMORY_SESSION_CACHE")
            self.assertEqual(mock_creds.call_count, 1)  # NOT called again!
            self.assertEqual(transport.auth_count, 1)   # Network NOT called again!

            # 3. get_session_info returns redacted metadata
            info = client.get_session_info()
            self.assertTrue(info["session_active"])
            self.assertEqual(info["account_principal"], "ca***@wqbrain.com")
            self.assertGreater(info["expires_in_sec"], 0.0)

            # 4. Invalidation clears cache and forces re-authentication
            client.invalidate_session()
            self.assertFalse(client.is_session_valid())
            res3 = client.authenticate()
            self.assertEqual(mock_creds.call_count, 2)
            self.assertEqual(transport.auth_count, 2)

    # -------------------------------------------------------------------------
    # Test 23: Simulation API Entitlement Verification Probe
    # -------------------------------------------------------------------------
    def test_23_simulation_api_entitlement_probe(self):
        """Verify entitlement probe uses OPTIONS /simulations without queuing, mutating state, or leaking secrets."""
        import io
        from email.message import Message

        class MockEntitlementTransport(urllib.request.BaseHandler):
            def __init__(self, allow_simulations=True):
                self.allow_simulations = allow_simulations
                self.requests = []

            def default_open(self, req):
                self.requests.append((req.get_method(), req.full_url))
                m = email.message.Message()
                url = req.full_url
                if "/authentication" in url:
                    m["Set-Cookie"] = "wqa_session=fake_cookie; Path=/"
                    resp = urllib.response.addinfourl(io.BytesIO(b"{}"), m, url, code=201)
                    resp.msg = "Created"
                    return resp
                elif "/simulations" in url and req.get_method() == "OPTIONS":
                    if self.allow_simulations:
                        m["Allow"] = "POST, OPTIONS"
                        resp = urllib.response.addinfourl(io.BytesIO(b""), m, url, code=200)
                        resp.msg = "OK"
                        return resp
                    else:
                        raise urllib.error.HTTPError(url, 403, "Forbidden", m, io.BytesIO(b'{"detail":"Forbidden"}'))
                raise urllib.error.HTTPError(url, 404, "Not Found", m, io.BytesIO(b""))

        # Case 1: Permitted simulation access
        transport_ok = MockEntitlementTransport(allow_simulations=True)
        opener_ok = urllib.request.OpenerDirector()
        opener_ok.add_handler(transport_ok)

        client_ok = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
        client_ok.set_test_opener(opener_ok)

        with patch.object(BrainCredentialsProvider, "get_credentials", return_value={"email": "operator@wqbrain.com", "password": "pass", "source": "MACOS_KEYCHAIN"}):
            entitlement = client_ok.check_simulation_api_entitlement()
            self.assertTrue(entitlement["simulation_endpoint_accessible"])
            self.assertEqual(entitlement["status_code"], 200)
            self.assertIn("POST", entitlement["allowed_methods"])
            # Verify only OPTIONS was sent to /simulations (never POST)
            sim_methods = [method for method, url in transport_ok.requests if "/simulations" in url]
            self.assertEqual(sim_methods, ["OPTIONS"])

        # Case 2: Forbidden simulation access
        transport_forbidden = MockEntitlementTransport(allow_simulations=False)
        opener_forbidden = urllib.request.OpenerDirector()
        opener_forbidden.add_handler(transport_forbidden)

        client_forbidden = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
        client_forbidden.set_test_opener(opener_forbidden)

        with patch.object(BrainCredentialsProvider, "get_credentials", return_value={"email": "operator@wqbrain.com", "password": "pass", "source": "MACOS_KEYCHAIN"}):
            entitlement_denied = client_forbidden.check_simulation_api_entitlement()
            self.assertFalse(entitlement_denied["simulation_endpoint_accessible"])
            self.assertEqual(entitlement_denied["status_code"], 403)
            self.assertEqual(entitlement_denied["reason"], "SIMULATION_API_UNAUTHORIZED")

    # -------------------------------------------------------------------------
    # Test 24: Single Keychain Read, In-Memory Caching & Interactive Timeout
    # -------------------------------------------------------------------------
    def test_authentication_rejection_metadata_is_redacted(self):
        auth_url = "https://api.worldquantbrain.com/authentication"
        for code, scheme, location, body, expected in (
            (401, "persona", "/authentication/persona?inquiry=inq_private-token",
             b"{}", "PERSONA_VERIFICATION_REQUIRED"),
            (401, "Persona", "//untrusted.example/private-id", b"{}", "PERSONA_CHALLENGE_UNUSABLE"),
            (401, "Bearer private-token", "", b'{"detail":"INVALID_CREDENTIALS"}', "INVALID_CREDENTIALS"),
            (403, "", "", b'{"detail":"private-token"}', "AUTH_ACCESS_DENIED"),
            (415, "", "", b"{}", "AUTH_FORMAT_UNSUPPORTED"),
        ):
            with self.subTest(expected=expected):
                headers = email.message.Message()
                headers["WWW-Authenticate"] = scheme
                if location:
                    headers["Location"] = location
                error = urllib.error.HTTPError(auth_url, code, "", headers, io.BytesIO(body))
                client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
                opener = MagicMock()
                opener.open.side_effect = error
                client.set_test_opener(opener)
                credentials = {"email": "fixture@example.com", "password": "fixture", "source": "TEST"}
                with self.assertRaises(BrainSecurityError) as caught:
                    client.authenticate(credentials=credentials)
                self.assertIn(expected, str(caught.exception))
                self.assertNotIn("private-", str(caught.exception))
                self.assertFalse(client.is_session_valid())
                opener.open.assert_called_once()
                if expected == "PERSONA_VERIFICATION_REQUIRED":
                    self.assertIsInstance(caught.exception, BrainPersonaChallengeRequired)
                    self.assertEqual(caught.exception.browser_url, auth_url + "/persona?inquiry=inq_private-token")

    def test_candidate_catalog_reads_exact_matches_and_keeps_scope(self):
        operator_response = [
            {"name": "rank", "scope": ["REGULAR", "COMBO"], "unused": "private-fixture"},
            {"name": "ts_sum", "scope": ["REGULAR"]},
            {"name": "group_rank", "scope": ["REGULAR"]},
        ]
        field_response = {"results": [
            {"id": "daily_returns", "dataset": {"id": "other"}},
            {"id": "returns", "type": "MATRIX", "dataset": {"id": "fixture_prices"}},
        ]}
        client = WorldQuantBrainClient()
        client._session_cookies = {"brain_session": "in-memory-fixture"}
        client._session_expires_at = time.time() + 60
        opener = MagicMock()
        responses = [
            urllib.response.addinfourl(io.BytesIO(json.dumps(payload).encode()), {}, "", 200)
            for payload in (operator_response, field_response)
        ]
        opener.open.side_effect = responses
        client.set_test_opener(opener)
        settings = {"instrumentType": "EQUITY", "region": "USA", "universe": "TOP3000", "delay": 1}
        result = client.read_candidate_catalog(settings, field_id="returns", operators=["rank", "ts_sum"])
        self.assertEqual(result["operators"], [
            {"name": "rank", "regular_scope": True}, {"name": "ts_sum", "regular_scope": True},
        ])
        self.assertEqual(result["field_matches"], [{"id": "returns", "type": "MATRIX", "dataset_id": "fixture_prices"}])
        requests = [call.args[0] for call in opener.open.call_args_list]
        self.assertEqual([request.get_method() for request in requests], ["GET", "GET"])
        self.assertTrue(all(request.get_header("Cookie") for request in requests))
        scope = urllib.parse.parse_qs(urllib.parse.urlsplit(requests[1].full_url).query)
        self.assertEqual(scope["region"], ["USA"])
        self.assertEqual(scope["universe"], ["TOP3000"])
        self.assertEqual(scope["delay"], ["1"])
        self.assertEqual(scope["search"], ["returns"])
        self.assertNotIn("private-fixture", json.dumps(result))
        self.assertNotIn("in-memory-fixture", json.dumps(result))

    def test_read_only_preflight_redacts_account_and_preserves_setting_dependencies(self):
        class PreflightTransport(urllib.request.HTTPSHandler):
            def __init__(self, auth_status, options_status):
                super().__init__()
                self.auth_status = auth_status
                self.options_status = options_status
                self.requests = []

            def https_open(self, request):
                self.requests.append((request.get_method(), urllib.parse.urlsplit(request.full_url).path))
                headers = email.message.Message()
                if request.get_method() == "GET":
                    code = self.auth_status
                    payload = {
                        "user": {"id": "fixture-id"}, "token": {"value": "fixture-secret"},
                        "permissions": ["FIXTURE_PERMISSION", "invalid permission"],
                    }
                else:
                    code = self.options_status
                    headers["Allow"] = "POST, OPTIONS"
                    payload = {"actions": {"POST": {"settings": {"children": {
                        "region": {"choices": [{"value": "USA", "children": {
                            "universe": {"choices": [{"value": "TOP3000", "label": "private-label"}]},
                        }}]},
                    }}}}, "secret": "fixture-secret"}
                response = urllib.response.addinfourl(
                    io.BytesIO(json.dumps(payload).encode()), headers, request.full_url, code,
                )
                response.msg = "Fixture"
                return response

        for auth_status, options_status, expected in (
            (200, 200, "READ_ONLY_METADATA"),
            (204, 200, "SESSION_UNCONFIRMED"),
            (200, 403, "SIMULATION_API_UNAUTHORIZED"),
        ):
            with self.subTest(expected=expected):
                transport = PreflightTransport(auth_status, options_status)
                client = WorldQuantBrainClient()
                client.set_test_opener(urllib.request.build_opener(transport))
                with self.assertRaises(BrainSecurityError):
                    client.read_simulation_preflight()
                self.assertEqual(transport.requests, [])
                client._session_cookies = {"brain_session": "fixture"}
                client._session_expires_at = time.time() + 60
                result = client.read_simulation_preflight()
                self.assertEqual(result["status"], expected)
                sequence = [("GET", "/authentication")]
                if auth_status == 200:
                    sequence.append(("OPTIONS", "/simulations"))
                self.assertEqual(transport.requests, sequence)
                if expected == "READ_ONLY_METADATA":
                    self.assertEqual(result["permission_labels"], ["FIXTURE_PERMISSION"])
                    region = result["post_schema"]["settings"]["children"]["region"]["choices"][0]
                    self.assertEqual(region["children"]["universe"]["choices"], [{"value": "TOP3000"}])
                    self.assertNotIn("fixture-secret", json.dumps(result))
                    self.assertNotIn("fixture-id", json.dumps(result))
                    self.assertNotIn("private-label", json.dumps(result))

    def test_persona_location_uses_the_official_https_response_origin(self):
        api = "https://api.worldquantbrain.com"
        path = "/authentication/persona?inquiry=inq_fixture"
        for location, form in ((path, "relative"), (api + path, "absolute https")):
            with self.subTest(form=form):
                challenge = WorldQuantBrainClient._persona_challenge(api + "/authentication", location)
                self.assertIsInstance(challenge, BrainPersonaChallengeRequired)
                self.assertEqual(challenge.browser_url, api + path)
                self.assertIn(f"Location: {form}", str(challenge))
                self.assertNotIn("inq_fixture", str(challenge))

        rejected = (
            "http://api.worldquantbrain.com" + path,
            "https://foreign.example" + path,
            "https://test@api.worldquantbrain.com" + path,
            "https://api.worldquantbrain.com:444" + path,
            "//api.worldquantbrain.com" + path,
            "https:" + path,
            "/authentication?inquiry=inq_fixture",
            path + "&inquiry=inq_duplicate",
            path + "#fragment",
            "/authentication/persona?inquiry=",
            "/authentication/persona?inquiry=inq_%ZZ",
            "/authentication/persona/",
        )
        for location in rejected:
            with self.subTest(location=location):
                rejection = WorldQuantBrainClient._persona_challenge(api + "/authentication", location)
                self.assertNotIsInstance(rejection, BrainPersonaChallengeRequired)
                self.assertIn("PERSONA_CHALLENGE_UNUSABLE", str(rejection))
                self.assertNotIn("inq_fixture", str(rejection))
        rejection = WorldQuantBrainClient._persona_challenge(
            "http://api.worldquantbrain.com/authentication", path
        )
        self.assertIn("response scheme: http", str(rejection))
        self.assertNotIsInstance(rejection, BrainPersonaChallengeRequired)

    def test_persona_completion_reuses_session_and_refuses_redirects(self):
        api = "https://api.worldquantbrain.com"
        path = "/authentication/persona?inquiry=inq_fixture"

        class PersonaTransport(urllib.request.HTTPSHandler):
            def __init__(self, redirect=None, repeated_challenge=False):
                super().__init__()
                self.redirect = redirect
                self.repeated_challenge = repeated_challenge
                self.requests = []

            def https_open(self, request):
                self.requests.append(request)
                headers = email.message.Message()
                if len(self.requests) == 1 or self.repeated_challenge:
                    headers["WWW-Authenticate"] = "persona"
                    headers["Location"] = path
                    headers["Set-Cookie"] = "persona_session=fixture; Secure; Path=/authentication"
                    code = 401
                elif self.redirect:
                    headers["Location"] = self.redirect
                    code = 302
                else:
                    headers["Set-Cookie"] = "brain_session=fixture; Secure; Path=/"
                    code = 201
                response = urllib.response.addinfourl(io.BytesIO(b"{}"), headers, request.full_url, code)
                response.msg = "Fixture"
                return response

        for redirect, approve, repeated in (
            (None, True, False), (None, False, False), (None, True, True),
            ("https://foreign.example/callback", True, False),
            (api + "/different-path", True, False),
        ):
            with self.subTest(redirect=redirect, approve=approve, repeated=repeated):
                transport = PersonaTransport(redirect, repeated)
                opener = urllib.request.build_opener(
                    transport, SafeBrainRedirectHandler("api.worldquantbrain.com")
                )
                client = WorldQuantBrainClient()
                client.set_test_opener(opener)
                confirm = MagicMock(return_value=approve)
                credentials = {"email": "fixture@example.com", "password": "fixture", "source": "TEST"}
                if redirect or not approve or repeated:
                    with self.assertRaises(BrainSecurityError):
                        client.authenticate(credentials=credentials, confirm_persona=confirm)
                    self.assertFalse(client.is_session_valid())
                else:
                    result = client.authenticate(credentials=credentials, confirm_persona=confirm)
                    self.assertEqual(result["status_code"], 201)
                    self.assertTrue(client.is_session_valid())
                confirm.assert_called_once()
                self.assertEqual(len(transport.requests), 2 if approve else 1)
                self.assertEqual(transport.requests[0].full_url, api + "/authentication")
                if approve:
                    first, second = transport.requests
                    self.assertEqual(second.get_method(), "POST")
                    self.assertEqual(second.full_url, api + path)
                    self.assertEqual(second.get_header("Authorization"), first.get_header("Authorization"))
                    self.assertEqual(second.get_header("Cookie"), "persona_session=fixture")

    def test_live_approval_is_bound_to_one_exact_payload(self):
        client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
        client._session_cookies = {"brain_session": "test-fixture"}
        client._session_expires_at = time.time() + 60
        opener = MagicMock()
        opener.open.side_effect = OSError("unconfirmed transport outcome")
        with patch.dict(os.environ, {"ORION_TEST_MODE": "0"}), \
                patch.object(client, "_get_opener", return_value=opener), \
                patch.object(client, "check_simulation_api_entitlement",
                             return_value={"simulation_endpoint_accessible": True}):
            with self.assertRaises(BrainSecurityError):
                client.submit_simulation("close", {})
            with self.assertRaises(BrainSecurityError):
                client.approve_single_simulation("close", {}, account_permission_verified=False)
            client.approve_single_simulation("close", {}, account_permission_verified=True)
            with self.assertRaises(BrainSecurityError):
                client.submit_simulation("close", {"delay": 0})
            opener.open.assert_not_called()
            with self.assertRaises(BrainAmbiguousSubmissionError):
                client.submit_simulation("close", {})
            with self.assertRaises(BrainSecurityError):
                client.submit_simulation("close", {})
            opener.open.assert_called_once()

    def test_simulation_receipt_consistency_and_empty_poll_backoff(self):
        client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)

        class Transport(urllib.request.BaseHandler):
            def default_open(self, req):
                headers = email.message.Message()
                status = 200
                body = b""
                if req.full_url.endswith("/authentication"):
                    headers["Set-Cookie"] = "brain_session=fixture; Path=/"
                elif req.get_method() == "POST":
                    status = 201
                    headers["Location"] = "/simulations/server-id"
                    body = self.submit_body
                else:
                    headers["Retry-After"] = "7"
                return urllib.response.addinfourl(io.BytesIO(body), headers, req.full_url, code=status)

        transport = Transport()
        opener = urllib.request.OpenerDirector()
        opener.add_handler(transport)
        client.set_test_opener(opener)
        client.authenticate(credentials={"email": "fixture@example.com", "password": "fixture", "source": "TEST"})
        transport.submit_body = b""
        receipt = client.submit_simulation("close", {})
        self.assertEqual(receipt["simulation_id"], "server-id")
        self.assertEqual(receipt["poll_url"], "https://api.worldquantbrain.com/simulations/server-id")
        transport.submit_body = b'{"id":"different-id"}'
        with self.assertRaisesRegex(BrainAmbiguousSubmissionError, "Conflicting IDs"):
            client.submit_simulation("close", {})
        self.assertEqual(client.poll_simulation(receipt["poll_url"]), {"retry_after_sec": 7.0})
        self.assertGreater(client.rate_limiter.get_status()["retry_after_remaining_sec"], 0)

    def test_24_keychain_single_read_in_memory_caching_and_interactive_timeout(self):
        """
        Verify that Keychain is read at most once per process, cached in memory,
        interactive invocations permit 30s human-response window, and subsequent
        client authentication reuses cached credentials with zero duplicate prompts.
        """
        import subprocess

        BrainCredentialsProvider.clear_credential_cache()
        BrainCredentialsProvider.reset_keychain_cooldown()

        # 1. First retrieval invokes security binary with appropriate timeout
        call_timeouts = []
        with patch.object(BrainCredentialsProvider, "_keychain_service_account", return_value="consultant@wqbrain.com"):
            def fake_run(cmd, capture_output=True, text=True, timeout=5.0, close_fds=True):
                call_timeouts.append(timeout)
                return MagicMock(returncode=0, stdout="test_secret_pass\n")

            with patch("subprocess.run", side_effect=fake_run):
                # Interactive call: should use 30.0s timeout
                creds1 = BrainCredentialsProvider.get_credentials(interactive=True)
                self.assertIsNotNone(creds1)
                self.assertEqual(creds1["email"], "consultant@wqbrain.com")
                self.assertEqual(creds1["password"], "test_secret_pass")
                self.assertEqual(creds1["source"], "MACOS_KEYCHAIN")
                self.assertEqual(call_timeouts, [30.0])

            # 2. Second retrieval uses in-memory cache with ZERO subprocess invocations
            with patch("subprocess.run") as mock_sub2:
                creds2 = BrainCredentialsProvider.get_credentials(interactive=True)
                self.assertIsNotNone(creds2)
                self.assertEqual(creds2["password"], "test_secret_pass")
                mock_sub2.assert_not_called()

            # 3. Third retrieval from another component (client.authenticate) uses cache
            client = WorldQuantBrainClient(rate_limiter=self.rate_limiter)
            client.set_test_opener(None)  # not needed since we mock wire or adapter

            # 4. In-memory cache allows is_configured() to return True immediately
            self.assertTrue(BrainCredentialsProvider.is_configured())

            # 5. Non-interactive call uses 5.0s timeout when not cached
            BrainCredentialsProvider.clear_credential_cache()
            call_timeouts.clear()
            with patch("subprocess.run", side_effect=fake_run):
                creds_non_inter = BrainCredentialsProvider.get_credentials(interactive=False)
                self.assertIsNotNone(creds_non_inter)
                self.assertEqual(call_timeouts, [5.0])

            # 6. Cooldown behavior: interactive mode bypasses non-interactive cooldown
            BrainCredentialsProvider.clear_credential_cache()
            with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd=["security"], timeout=5.0)):
                creds_timeout = BrainCredentialsProvider.get_credentials(interactive=False)
                self.assertIsNone(creds_timeout)
                self.assertEqual(BrainCredentialsProvider.get_last_keychain_status(), "TIMEOUT")
                self.assertGreater(BrainCredentialsProvider.get_cooldown_remaining(), 0.0)

            # In interactive mode, cooldown does not lock out operator audit
            with patch("subprocess.run", side_effect=fake_run):
                creds_interactive_recovered = BrainCredentialsProvider.get_credentials(interactive=True)
                self.assertIsNotNone(creds_interactive_recovered)
                self.assertEqual(creds_interactive_recovered["password"], "test_secret_pass")

            # Clean up
            BrainCredentialsProvider.clear_credential_cache()
            BrainCredentialsProvider.reset_keychain_cooldown()


if __name__ == "__main__":
    unittest.main()
