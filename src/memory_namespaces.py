#!/usr/bin/env python3
"""
ORION Scoped Persistent Memory Namespaces (Milestone M2)
Implements Blueprint Minimum Data Model:
Memory(id, owner_scope, kind, content, provenance, validity, sensitivity)
Supports:
- GLOBAL, PROJECT:<project_id>, and SESSION:<session_id> scopes
- Provenance and validity tracking
- Sensitivity filtering (PUBLIC, INTERNAL, CONFIDENTIAL)
- Token-budgeted context formatting for system prompts
"""
import sys
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Any
from datetime import datetime

# Add src to path
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import persistent_memory


class MemoryScope:
    GLOBAL = "GLOBAL"
    
    @staticmethod
    def project(project_name: str) -> str:
        return f"PROJECT:{project_name.upper().strip()}"
        
    @staticmethod
    def session(session_id: str) -> str:
        return f"SESSION:{session_id.strip()}"


class MemoryKind:
    FACT = "FACT"
    DECISION = "DECISION"
    PREFERENCE = "PREFERENCE"
    ARCHITECTURE = "ARCHITECTURE"
    EPISODIC = "EPISODIC"


class MemorySensitivity:
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"


@dataclass
class ScopedMemory:
    id: str
    owner_scope: str
    kind: str
    content: str
    provenance: str = "USER_PROMPT"
    validity: str = "ACTIVE"
    sensitivity: str = MemorySensitivity.INTERNAL
    metadata: Dict[str, Any] = field(default_factory=dict)
    metadata_json: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class MemoryManager:
    """
    High-level scoped memory manager interfacing with SQLite persistent storage.
    """

    def remember(
        self,
        content: str,
        scope: str = MemoryScope.GLOBAL,
        kind: str = MemoryKind.FACT,
        provenance: str = "USER_PROMPT",
        sensitivity: str = MemorySensitivity.INTERNAL,
        metadata: Optional[Dict[str, Any]] = None,
        memory_id: Optional[str] = None,
    ) -> ScopedMemory:
        """Persist a new memory entry within the specified scope."""
        record = persistent_memory.save_scoped_memory(
            owner_scope=scope,
            kind=kind,
            content=content,
            provenance=provenance,
            sensitivity=sensitivity,
            metadata=metadata,
            memory_id=memory_id,
        )
        return ScopedMemory(**record)

    def get(self, memory_id: str) -> Optional[ScopedMemory]:
        """Retrieve a specific memory by ID."""
        record = persistent_memory.get_scoped_memory(memory_id)
        if not record:
            return None
        return ScopedMemory(**record)

    def list(
        self,
        scope: Optional[str] = None,
        kind: Optional[str] = None,
        sensitivity: Optional[str] = None,
        limit: int = 50,
    ) -> List[ScopedMemory]:
        """List active memories filtered by scope, kind, or sensitivity."""
        records = persistent_memory.list_scoped_memories(
            owner_scope=scope,
            kind=kind,
            sensitivity=sensitivity,
            limit=limit,
        )
        return [ScopedMemory(**r) for r in records]

    def search(
        self,
        query: str,
        scope: Optional[str] = None,
        limit: int = 10,
    ) -> List[ScopedMemory]:
        """Search across memory content."""
        records = persistent_memory.search_scoped_memories(
            query=query,
            owner_scope=scope,
            limit=limit,
        )
        return [ScopedMemory(**r) for r in records]

    def deprecate(self, memory_id: str) -> bool:
        """Mark a memory as deprecated without physical deletion."""
        return persistent_memory.deprecate_scoped_memory(memory_id)

    def forget(self, memory_id: str) -> bool:
        """Permanently delete a memory record."""
        return persistent_memory.delete_scoped_memory(memory_id)

    SENSITIVITY_HIERARCHY = {
        MemorySensitivity.PUBLIC: 1,
        MemorySensitivity.INTERNAL: 2,
        MemorySensitivity.CONFIDENTIAL: 3,
    }

    def get_scoped_prompt_context(
        self,
        project_name: Optional[str] = None,
        max_words: int = 400,
        max_sensitivity: str = MemorySensitivity.INTERNAL,
        allow_confidential: bool = False,
    ) -> str:
        """
        Generate a token-efficient markdown context injection combining
        GLOBAL and PROJECT-specific memories within a strict word budget and sensitivity ceiling.
        P0 FIX: Confidential memories are strictly prevented from prompt injection
        unless allow_confidential=True is explicitly set for local secure operations.
        Cloud/untrusted callers must pass max_sensitivity=MemorySensitivity.PUBLIC.
        """
        if allow_confidential:
            ceiling_rank = self.SENSITIVITY_HIERARCHY[MemorySensitivity.CONFIDENTIAL]
        else:
            ceiling_rank = min(
                self.SENSITIVITY_HIERARCHY.get(max_sensitivity, 2),
                self.SENSITIVITY_HIERARCHY[MemorySensitivity.INTERNAL]
            )

        def is_permitted(mem: ScopedMemory) -> bool:
            mem_rank = self.SENSITIVITY_HIERARCHY.get(mem.sensitivity, 2)
            return mem_rank <= ceiling_rank

        sections = []

        # 1. Global facts/decisions
        globals_list = [m for m in self.list(scope=MemoryScope.GLOBAL, limit=20) if is_permitted(m)][:10]
        if globals_list:
            g_lines = [f"- [{m.kind}] {m.content}" for m in globals_list]
            sections.append("### Global Knowledge & Directives\n" + "\n".join(g_lines))

        # 2. Project-scoped facts/decisions
        if project_name:
            proj_scope = MemoryScope.project(project_name)
            proj_list = [m for m in self.list(scope=proj_scope, limit=20) if is_permitted(m)][:10]
            if proj_list:
                p_lines = [f"- [{m.kind}] {m.content}" for m in proj_list]
                sections.append(f"### Project Context ({project_name.upper()})\n" + "\n".join(p_lines))

        full_text = "\n\n".join(sections)
        words = full_text.split()
        if len(words) > max_words:
            return " ".join(words[:max_words]) + "..."
        return full_text


# Global singleton instance
memory_manager = MemoryManager()
