#!/usr/bin/env python3
"""
ORION Phase 2 Verification Test Suite: Private Owner Profile & Structured Memory
Verifies:
1. Owner profile structured storage (Identity, Career, Pedagogy, Communication).
2. Dynamic search and recall without hardcoding in core code.
3. WHAT -> WHY -> INTUITION learning framework presence.
4. Token-efficient LLM system prompt context injection.
5. Fact CRUD operations and schema integrity.
"""
import sys
import unittest
from pathlib import Path

# Add src and scripts directory to path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(1, str(Path.home() / ".openjarvis/scripts"))
import persistent_memory

class TestPhase2Memory(unittest.TestCase):

    def setUp(self):
        persistent_memory.seed_owner_profile()

    def test_01_owner_profile_identity(self):
        """Verify identity fields are present and accurate."""
        profile = persistent_memory.get_owner_profile()
        ident = profile.get("identity", {})
        self.assertIn("Sai Krishna", ident.get("name", ""))
        self.assertIn("26 April 2004", ident.get("date_of_birth", ""))
        self.assertIn("Newton School of Technology", ident.get("college", ""))
        self.assertIn("INTJ-T", ident.get("mbti_personality", ""))
        print("\n[PHASE 2 - TEST 01 PASS] Owner identity profile verified.")

    def test_02_owner_career_goals(self):
        """Verify career targets and placement ambitions."""
        profile = persistent_memory.get_owner_profile()
        career = profile.get("career", {})
        self.assertIn("Quantitative Trader", career.get("primary_ambitions", ""))
        self.assertIn("25+ LPA", career.get("placement_target", ""))
        self.assertIn("JPMorgan", career.get("target_companies", ""))
        print("[PHASE 2 - TEST 02 PASS] Career ambitions & targets verified.")

    def test_03_pedagogy_framework(self):
        """Verify WHAT -> WHY -> INTUITION learning framework."""
        profile = persistent_memory.get_owner_profile()
        ped = profile.get("pedagogy", {})
        framework = ped.get("learning_framework", "")
        self.assertIn("WHAT -> WHY -> INTUITION", framework)
        print("[PHASE 2 - TEST 03 PASS] WHAT -> WHY -> INTUITION pedagogical model verified.")

    def test_04_search_and_recall_facts(self):
        """Verify fuzzy search over memories."""
        results = persistent_memory.search_facts("JPMorgan")
        self.assertTrue(len(results) >= 1)
        self.assertEqual(results[0]["category"], "career")
        
        markdown_mem = persistent_memory.recall_facts("NST")
        self.assertIn("Newton School of Technology", markdown_mem)
        print("[PHASE 2 - TEST 04 PASS] Search and markdown recall verified.")

    def test_05_system_prompt_context_generation(self):
        """Verify compact system prompt generation for LLM routing."""
        ctx = persistent_memory.get_system_prompt_context()
        self.assertIn("Owner: Sai Krishna", ctx)
        self.assertIn("Career Target:", ctx)
        self.assertIn("WHAT -> WHY -> INTUITION", ctx)
        self.assertTrue(len(ctx) < 1000)  # Verify token efficiency
        print("[PHASE 2 - TEST 05 PASS] Token-efficient system prompt context generation verified.")

    def test_06_fact_mutation_lifecycle(self):
        """Verify dynamic storage, modification, and expunging of facts."""
        key = "favorite_ide"
        val = "Cursor and VS Code"
        persistent_memory.store_fact(key, val, category="tools")
        
        facts = persistent_memory.search_facts(key)
        self.assertTrue(any(f["key"] == key and f["value"] == val for f in facts))
        
        # Expunge
        persistent_memory.delete_fact(key)
        facts_after = persistent_memory.search_facts(key)
        self.assertFalse(any(f["key"] == key for f in facts_after))
        print("[PHASE 2 - TEST 06 PASS] Fact mutation lifecycle verified.")

if __name__ == "__main__":
    unittest.main()
