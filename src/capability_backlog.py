#!/usr/bin/env python3
"""
ORION Capability Backlog
Maintains a persistent record of features requested by Sir that are not yet implemented.
"""
import os
import sys
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

STATE_DIR = Path.home() / ".openjarvis/.state"
BACKLOG_FILE = STATE_DIR / "capability_backlog.json"
FALLBACK_FILE = Path("/tmp/orion_capability_backlog.json")

class CapabilityBacklog:
    def __init__(self):
        self._items: Dict[str, Dict[str, Any]] = {}
        self.load()

    def load(self):
        target = BACKLOG_FILE if BACKLOG_FILE.exists() else (FALLBACK_FILE if FALLBACK_FILE.exists() else None)
        if not target:
            return
        try:
            self._items = json.loads(target.read_text(encoding="utf-8"))
        except Exception:
            pass

    def save(self):
        try:
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            BACKLOG_FILE.write_text(json.dumps(self._items, indent=2), encoding="utf-8")
        except (PermissionError, OSError):
            FALLBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
            FALLBACK_FILE.write_text(json.dumps(self._items, indent=2), encoding="utf-8")

    def record_request(self, user_request: str, feature_name: str, category: str = "General", notes: str = "") -> Dict[str, Any]:
        """Record or increment a feature request in the backlog."""
        slug = feature_name.lower().strip().replace(" ", "_")
        now = datetime.now().isoformat()
        if slug in self._items:
            item = self._items[slug]
            item["requested_count"] = item.get("requested_count", 1) + 1
            item["last_requested"] = now
            item["user_requests"].append(user_request)
        else:
            item = {
                "id": f"backlog_{slug}_{uuid.uuid4().hex[:4]}",
                "feature_name": feature_name,
                "category": category,
                "requested_count": 1,
                "first_requested": now,
                "last_requested": now,
                "user_requests": [user_request],
                "notes": notes,
                "status": "PROPOSED"
            }
            self._items[slug] = item

        self.save()
        return item

    def list_items(self) -> List[Dict[str, Any]]:
        return list(self._items.values())

    def get_item(self, feature_name: str) -> Optional[Dict[str, Any]]:
        slug = feature_name.lower().strip().replace(" ", "_")
        return self._items.get(slug)

# Global Singleton Instance
backlog = CapabilityBacklog()
