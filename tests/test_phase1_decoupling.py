#!/usr/bin/env python3
"""
ORION Phase 1 Verification Test Suite: Core Decoupling & Project Independence
Verifies:
1. Project Independence (Part 21): Personal projects are stored dynamically in SQLite memory.
2. Dynamic Project Registration and Listing.
3. Multi-Project Workspace Inspection without hardcoding.
4. Active Project switching and contextual reference resolution.
5. Task Orchestration across dynamic projects.
"""
import sys
import unittest
import tempfile
import json
from pathlib import Path

# Add src and scripts directory to path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(1, str(Path.home() / ".openjarvis/scripts"))
import persistent_memory
import project_manager
import capability_registry
import capability_manager
import orion_session
import task_orchestrator

class TestPhase1Decoupling(unittest.TestCase):

    def setUp(self):
        project_manager.ensure_default_projects()

    def test_01_dynamic_project_registry(self):
        """Verify dynamic registration and retrieval of projects from persistent memory."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            proj_name = "QUANT_TRADER"
            persistent_memory.register_project(
                name=proj_name,
                path=tmp_dir,
                tech_stack="Python, Pandas, WebSockets",
                description="Algorithmic HFT trading platform"
            )
            
            projects = persistent_memory.list_projects()
            names = [p["name"] for p in projects]
            self.assertIn(proj_name, names)
            
            proj = persistent_memory.get_project(proj_name)
            self.assertIsNotNone(proj)
            self.assertEqual(proj["tech_stack"], "Python, Pandas, WebSockets")
            print("\n[PHASE 1 - TEST 01 PASS] Dynamic project registration in SQLite memory verified.")

    def test_02_multi_project_inspection(self):
        """Verify inspect_project dynamically inspects any registered workspace."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            (p / "package.json").write_text(json.dumps({"dependencies": {"react": "^18.0.0", "next": "^14.0.0"}}))
            (p / "src").mkdir()
            
            persistent_memory.register_project("DASHBOARD_V2", str(p), tech_stack="Next.js, React")
            
            res = capability_registry.inspect_project("DASHBOARD_V2")
            self.assertTrue(res["success"])
            self.assertEqual(res["project"], "DASHBOARD_V2")
            self.assertTrue("next" in res["message"].lower() or "react" in res["message"].lower())
            print("[PHASE 1 - TEST 02 PASS] Multi-project workspace inspection verified.")

    def test_03_active_project_session_switching(self):
        """Verify that orion_session seamlessly switches active project without defaults to Zenith."""
        session = orion_session.session
        session.set_active_project("PODSELF")
        self.assertEqual(session.context.get("active_project"), "PODSELF")
        
        # Test reference resolution
        resolved = session.resolve_contextual_references("check its backend")
        self.assertIn("PODSELF", resolved)
        
        session.set_active_project(None)
        print("[PHASE 1 - TEST 03 PASS] Active project session context switching verified.")

    def test_04_generic_task_orchestration(self):
        """Verify task orchestrator executes inspection for any registered project."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            p = Path(tmp_dir)
            persistent_memory.register_project("ALPHA_SYS", str(p))
            
            task = task_orchestrator.create_task(
                description="inspect alpha_sys workspace backend",
                subtasks=[{"step": 1, "description": "inspect alpha_sys workspace backend", "output": None}]
            )
            result = task_orchestrator.execute_autonomous_task(task["id"])
            self.assertIn("ALPHA_SYS", result)
            print("[PHASE 1 - TEST 04 PASS] Task orchestrator multi-project execution verified.")

    def test_05_legacy_zenith_alias_backward_compatibility(self):
        """Verify legacy inspect_project_zenith still functions seamlessly for backwards compatibility."""
        res = capability_registry.inspect_project_zenith()
        self.assertTrue(res["success"])
        self.assertEqual(res["project"], "ZENITH")
        print("[PHASE 1 - TEST 05 PASS] Backwards-compatible legacy alias verified.")

if __name__ == "__main__":
    unittest.main()
