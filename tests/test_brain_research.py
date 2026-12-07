import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from brain_research import ResearchProfile, analyze_expression, classify_candidate, first_candidate_preview, generate_candidates
from brain_simulation_engine import BrainValidationError


class TestBrainResearch(unittest.TestCase):
    def setUp(self):
        self.profile = ResearchProfile(
            version="fixture-v1", category="REGULAR", source="fixture only",
            operators=frozenset({"rank", "ts_sum", "ts_corr", "subtract", "add"}),
            field_datasets={"returns": "prices", "volume": "prices", "pb": "fundamentals"},
            settings={"region": "USA", "delay": 1},
            required_checks=frozenset({"WEIGHT", "ROBUSTNESS"}),
        )

    def test_first_preview_is_single_exact_payload_with_unverified_account_evidence(self):
        preview = first_candidate_preview()
        self.assertEqual(preview["payload"]["regular"], "rank(ts_sum(returns, 60))")
        self.assertEqual(preview["payload"]["type"], "REGULAR")
        self.assertEqual(preview["payload"]["settings"]["neutralization"], "INDUSTRY")
        self.assertEqual(preview["analysis"]["operator_occurrences"], 2)
        self.assertEqual(preview["analysis"]["unique_operators"], ["rank", "ts_sum"])
        self.assertEqual(preview["analysis"]["unique_fields"], ["returns"])
        self.assertFalse(preview["analysis"]["dataset_provenance_complete"])
        self.assertEqual(preview["status"], "ACCOUNT_EVIDENCE_REQUIRED")
        self.assertEqual(preview["consultant_eligibility"], "NOT_EVALUATED")

    def test_counts_independent_metrics_and_normalizes_structure(self):
        result = analyze_expression("rank(returns) + rank(volume) + pb", self.profile)
        equivalent = analyze_expression("add(add(rank((returns)), rank(volume)), pb)", self.profile)
        self.assertEqual(result["structure"], equivalent["structure"])
        self.assertEqual(result["operator_occurrences"], 4)
        self.assertEqual(result["unique_operators"], ["add", "rank"])
        self.assertEqual(result["unique_fields"], ["pb", "returns", "volume"])
        self.assertEqual(result["unique_datasets"], ["fundamentals", "prices"])
        self.assertIsNone(result["instrument_coverage"])
        for invalid in ("x(returns)", "rank(close)", "rank(returns[0])", "rank(returns); rank(pb)"):
            with self.subTest(invalid=invalid), self.assertRaises(BrainValidationError):
                analyze_expression(invalid, self.profile)

    def test_generation_and_eligibility_fail_closed(self):
        candidates = generate_candidates(replace(self.profile, max_operator_occurrences=2))
        self.assertEqual(candidates, generate_candidates(replace(self.profile, max_operator_occurrences=2)))
        self.assertIn("price_volume", {candidate["hypothesis"] for candidate in candidates})
        self.assertNotIn("reversal", {candidate["hypothesis"] for candidate in candidates})
        analysis = candidates[0]["analysis"]
        verified = replace(self.profile, eligibility_verified=True, min_instrument_coverage=10)
        checks = {"WEIGHT": "PASS", "ROBUSTNESS": "PASS"}
        self.assertEqual(classify_candidate(verified, analysis, checks, authenticated_terminal_result=False), "UNKNOWN")
        self.assertEqual(classify_candidate(verified, analysis, checks, authenticated_terminal_result=True), "REQUIRES_REVIEW")
        self.assertEqual(classify_candidate(verified, analysis, checks, authenticated_terminal_result=True,
                                            instrument_coverage=15), "SUBMISSION_ELIGIBLE")
        self.assertEqual(classify_candidate(self.profile, analysis, checks, authenticated_terminal_result=True,
                                            instrument_coverage=15), "REQUIRES_REVIEW")
