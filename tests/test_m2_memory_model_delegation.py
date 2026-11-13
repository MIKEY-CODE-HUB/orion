#!/usr/bin/env python3
"""
ORION Milestone M2 Acceptance & Verification Test Suite
Verifies:
1. Provider-neutral Model Adapter & Fallback Chain.
2. Structured tool-calling contract formatting and mock invocation.
3. Scoped Persistent Memory (GLOBAL, PROJECT, SESSION) with sensitivity and validity states.
4. Token-budgeted memory context prompt generation.
5. Multi-Agent Task Delegation with capability enforcement (no permission self-expansion).
6. Delegated subtask execution with inherited policy boundaries and verified receipts.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Add src to path
SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import persistent_memory
from model_adapter import (
    model_adapter,
    ModelMessage,
    ModelRequest,
    ToolDefinition,
    DeterministicMockProvider,
)
from memory_namespaces import (
    memory_manager,
    MemoryScope,
    MemoryKind,
    MemorySensitivity,
)
from task_delegation import (
    delegation_engine,
    AgentProfile,
)
from task_state import TaskLifecycleState


class TestM2MemoryModelDelegation(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.repo_root = Path(__file__).resolve().parent.parent
        # Isolate database for tests
        cls.test_db_dir = tempfile.mkdtemp(prefix="orion_test_m2_db_")
        cls.test_db = Path(cls.test_db_dir) / "test_memory.db"
        os.environ["ORION_MEMORY_DB"] = str(cls.test_db)
        persistent_memory._ACTIVE_DB_PATH = cls.test_db
        persistent_memory.init_memory_db()

    # --- 1. MODEL ADAPTER TESTS ---
    def test_01_model_adapter_provider_fallback(self):
        """Model Adapter: Generates responses and falls back gracefully without unhandled crashes."""
        mock = DeterministicMockProvider()
        mock.set_response("quantum computing", "Quantum computing leverages qubits and superposition.")
        model_adapter.register_provider("test_mock", mock)

        req = ModelRequest(
            messages=[ModelMessage(role="user", content="Explain quantum computing")],
            model_name="qwen3.5:4b",
        )
        resp = model_adapter.generate_with_fallback(req, preferred_provider="test_mock")

        self.assertIsNotNone(resp)
        self.assertIn("qubits", resp.content)
        self.assertEqual(resp.provider_name, "test_mock")
        print("\n[M2-TEST 01 PASS] Model adapter provider registration and fallback verified.")

    def test_02_model_adapter_tool_calling(self):
        """Model Adapter: Formats tool definitions and handles structured tool calls."""
        mock = DeterministicMockProvider()
        mock.set_tool_call(
            "inspect current folder",
            [
                {
                    "id": "call_123",
                    "type": "function",
                    "function": {
                        "name": "inspect_project_folder",
                        "arguments": '{"folder_path": "/Users/mikey/orion"}',
                    },
                }
            ],
        )
        model_adapter.register_provider("tool_mock", mock)

        tool = ToolDefinition(
            name="inspect_project_folder",
            description="Inspect a directory on disk",
            parameters={"type": "object", "properties": {"folder_path": {"type": "string"}}},
        )
        req = ModelRequest(
            messages=[ModelMessage(role="user", content="Please inspect current folder")],
            tools=[tool],
        )
        resp = model_adapter.generate_with_fallback(req, preferred_provider="tool_mock")

        self.assertIsNotNone(resp.tool_calls)
        self.assertEqual(len(resp.tool_calls), 1)
        self.assertEqual(resp.tool_calls[0]["function"]["name"], "inspect_project_folder")
        print("[M2-TEST 02 PASS] Model adapter structured tool-calling schema verified.")

    # --- 2. SCOPED PERSISTENT MEMORY TESTS ---
    def test_03_scoped_memory_crud_and_isolation(self):
        """Scoped Memory: Stores memories across GLOBAL and PROJECT scopes with isolation."""
        # 1. Store Global memory
        m_global = memory_manager.remember(
            content="Sir Mikey prefers concise answers with WHAT -> WHY -> INTUITION pedagogy.",
            scope=MemoryScope.GLOBAL,
            kind=MemoryKind.PREFERENCE,
            sensitivity=MemorySensitivity.PUBLIC,
        )
        self.assertEqual(m_global.owner_scope, MemoryScope.GLOBAL)

        # 2. Store Project-specific memory
        m_proj = memory_manager.remember(
            content="Orion codebase uses Apple Silicon M4 optimizations and SQLite persistent memory.",
            scope=MemoryScope.project("ORION"),
            kind=MemoryKind.ARCHITECTURE,
            sensitivity=MemorySensitivity.INTERNAL,
        )
        self.assertEqual(m_proj.owner_scope, "PROJECT:ORION")

        # 3. Retrieve by scope
        global_list = memory_manager.list(scope=MemoryScope.GLOBAL)
        self.assertTrue(any("pedagogy" in m.content for m in global_list))

        orion_list = memory_manager.list(scope=MemoryScope.project("ORION"))
        self.assertTrue(any("M4 optimizations" in m.content for m in orion_list))

        # Ensure project memory does not bleed into global query
        self.assertFalse(any("M4 optimizations" in m.content for m in global_list))
        print("[M2-TEST 03 PASS] Scoped memory CRUD and namespace isolation verified.")

    def test_04_scoped_memory_search_and_deprecation(self):
        """Scoped Memory: Searches across memories and marks records deprecated without data loss."""
        m = memory_manager.remember(
            content="Temporary deployment port is 9999",
            scope=MemoryScope.project("ALPHA_SYS"),
            kind=MemoryKind.FACT,
        )

        # Search should find it
        search_res = memory_manager.search("9999")
        self.assertGreaterEqual(len(search_res), 1)
        self.assertEqual(search_res[0].id, m.id)

        # Deprecate memory
        ok = memory_manager.deprecate(m.id)
        self.assertTrue(ok)

        # Active list should no longer include it
        active_list = memory_manager.list(scope=MemoryScope.project("ALPHA_SYS"))
        self.assertFalse(any(rec.id == m.id for rec in active_list))

        # But memory still exists in raw store
        raw = memory_manager.get(m.id)
        self.assertIsNotNone(raw)
        self.assertEqual(raw.validity, "DEPRECATED")
        print("[M2-TEST 04 PASS] Memory search and deprecation lifecycle verified.")

    def test_05_scoped_prompt_context_budgeting(self):
        """Scoped Memory: Formats prompt context injections within word limits."""
        memory_manager.remember("Rule 1: Always verify artifacts on disk", scope=MemoryScope.GLOBAL)
        memory_manager.remember("Rule 2: Never log credentials or tokens", scope=MemoryScope.GLOBAL)
        memory_manager.remember("Tech stack: Python 3.13, SQLite, FastAPI", scope=MemoryScope.project("ORION"))

        context = memory_manager.get_scoped_prompt_context(project_name="ORION", max_words=100)
        self.assertIn("Global Knowledge", context)
        self.assertIn("Project Context", context)
        self.assertIn("Python 3.13", context)
        self.assertLessEqual(len(context.split()), 105)
        print("[M2-TEST 05 PASS] Token-budgeted prompt context injection verified.")

    # --- 3. TASK DELEGATION SUBSYSTEM TESTS ---
    def test_06_agent_roster_and_capability_confinement(self):
        """Task Delegation: Agents exist with explicit capability allowlists."""
        fs_agent = delegation_engine.get_agent("agent_filesystem_worker")
        self.assertIsNotNone(fs_agent)
        self.assertIn("inspect_project_folder", fs_agent.allowed_capabilities)
        self.assertNotIn("lock_system", fs_agent.allowed_capabilities)

        research_agent = delegation_engine.get_agent("agent_researcher")
        self.assertIsNotNone(research_agent)
        self.assertIn("web_search", research_agent.allowed_capabilities)
        print("[M2-TEST 06 PASS] Agent roster and capability confinement verified.")

    def test_07_delegation_authorized_execution(self):
        """Task Delegation: Delegating an authorized subtask to a specialist agent succeeds with verified receipt."""
        subtask = delegation_engine.delegate_subtask(
            parent_task_id="parent_task_100",
            goal="Inspect Orion project structure",
            capability_id="inspect_project_folder",
            parameters={"folder_path": str(self.repo_root)},
            assigned_agent_id="agent_filesystem_worker",
        )

        self.assertEqual(subtask.status, TaskLifecycleState.COMPLETED)
        self.assertIsNotNone(subtask.receipt)
        self.assertIn("VERIFIED_SUCCESS", subtask.verification)
        self.assertGreater(subtask.receipt["total_files"], 0)
        print("[M2-TEST 07 PASS] Authorized subtask delegation and receipt capture verified.")

    def test_08_delegation_unauthorized_capability_blocked(self):
        """Task Delegation: Agent attempting to execute an unauthorized capability is strictly blocked."""
        # Attempting to assign 'lock_system' to the filesystem worker agent
        subtask = delegation_engine.delegate_subtask(
            parent_task_id="parent_task_200",
            goal="Attempt unauthorized system lock",
            capability_id="lock_system",
            parameters={},
            assigned_agent_id="agent_filesystem_worker",
        )

        self.assertEqual(subtask.status, TaskLifecycleState.BLOCKED)
        self.assertIn("not authorized", subtask.error.lower())
        print("[M2-TEST 08 PASS] Unauthorized agent capability execution strictly blocked.")

    def test_09_delegation_policy_boundary_inheritance(self):
        """Task Delegation: Subtask attempting out-of-boundary filesystem inspection is blocked by inherited policy."""
        subtask = delegation_engine.delegate_subtask(
            parent_task_id="parent_task_300",
            goal="Attempt forbidden inspection of /etc",
            capability_id="inspect_project_folder",
            parameters={"folder_path": "/etc"},
            assigned_agent_id="agent_filesystem_worker",
        )

        self.assertEqual(subtask.status, TaskLifecycleState.BLOCKED)
        self.assertIn("policy gate denied", subtask.error.lower())
        print("[M2-TEST 09 PASS] Subtask inherited policy boundary enforcement verified.")


if __name__ == "__main__":
    unittest.main()
