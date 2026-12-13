"""Read-only supervision of Alpha Harness, including independently running V3.

Never launches, pauses, retries, or submits tasks. The existing runner is the
single simulation owner. Observations are not execution confirmations.
"""
import argparse
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from alpha_harness_bridge import Harness, BridgeError

DEFAULT_DB = Path.home() / ".openjarvis" / ".state" / "quant_observations.sqlite3"


def snapshot(client):
    status = client.status()
    progress = client.progress()
    tasks = progress["tasks"]
    active = [t for t in tasks if t["status"] in ("RUNNING", "QUEUED")]
    # These are Harness processed counts, not successful simulations.
    processed = sum(t["simulated"] for t in tasks)
    errors = sum(t["failed"] for t in tasks)
    result = {
        "observedAt": datetime.now(timezone.utc).isoformat(),
        "signedIn": status["signedIn"],
        "catalogSynced": status["catalogSynced"],
        "quotaExact": status["exact"],
        "remaining": status["remaining"],
        "unclaimed": status["unspoken"],
        "activeTaskIds": [t["id"] for t in active],
        "processed": processed,
        "errors": errors,
        "errorRate": errors / processed if processed else None,
        "tasks": tasks,
        "alerts": [],
    }
    if not result["signedIn"]:
        result["alerts"].append("BRAIN sign-in required")
    if not result["quotaExact"]:
        result["alerts"].append("Quota is estimated")
    for t in active:
        if t["failed"]:
            result["alerts"].append("Active task %s has simulation errors" % t["id"])
    return result


def record(report, db=DEFAULT_DB):
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Do not store credentials, raw session responses, or personal profile fields.
    fd = os.open(db, os.O_CREAT | os.O_RDWR, 0o600)
    os.close(fd)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS observations (id INTEGER PRIMARY KEY, observed_at TEXT NOT NULL, report_json TEXT NOT NULL)")
        conn.execute("INSERT INTO observations (observed_at, report_json) VALUES (?, ?)",
                     (report["observedAt"], json.dumps(report, sort_keys=True, allow_nan=False)))


def observe(authorize, client_factory=Harness, db=DEFAULT_DB):
    allowed, reason = authorize("quant.read")
    if not allowed:
        raise BridgeError("Quant observation denied: " + reason)
    result = snapshot(client_factory())
    record(result, db)
    return result


def main():
    parser = argparse.ArgumentParser(description="Read-only ORION Quant observer")
    parser.parse_args()
    from permission_manager import permission_manager, PermissionTier
    try:
        result = observe(lambda scope: permission_manager.is_authorized(scope, PermissionTier.ROUTINE))
        print(json.dumps(result, indent=2))
    except (BridgeError, OSError, sqlite3.Error, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, "Observation failed: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
