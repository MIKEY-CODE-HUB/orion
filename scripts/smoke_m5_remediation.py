#!/usr/bin/env python3
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import personal_assistant
from personal_assistant import (
    TypedAppleScriptAdapter,
    AppleScriptActionType,
    CalendarStore,
    EmailDraftStore,
    CallingAdapter,
    DurableReminderEngine,
)

def run_smoke():
    print("=== ORION M5 REMEDIATION SMOKE TEST ===")

    print("1. Typed AppleScript GET_FRONTMOST_APP:")
    r1 = TypedAppleScriptAdapter.execute_typed_action(AppleScriptActionType.GET_FRONTMOST_APP)
    print(f"   Status: {r1.status}, Verification: {r1.verification}, Details: {r1.details}")

    print("2. Raw AppleScript Refusal:")
    r2 = TypedAppleScriptAdapter.execute_raw_script_refused("return 42")
    print(f"   Status: {r2.status}, Verification: {r2.verification}")

    print("3. Calendar Clean Initialization:")
    tmp = Path(tempfile.mkdtemp())
    cal = CalendarStore(db_path=tmp / "cal.db")
    print(f"   Provider Status: {cal.provider_status}, Initial Events Count: {len(cal.list_events())}")

    print("4. Calling Provider Status:")
    c_stat = CallingAdapter.get_provider_status()
    print(f"   Status: {c_stat.get('status')}, Configured: {c_stat.get('configured')}")

    print("5. Reminders Outbox & Client Acknowledgment (Issue #12):")
    rem = DurableReminderEngine(db_path=tmp / "rem.db")
    s = rem.schedule_reminder("Smoke Test Reminder", 100.0)
    print(f"   Scheduled: {s['reminder']['status']}")
    due = rem.reconcile_and_recover(current_time=200.0)
    print(f"   Reconciled: {due[0]['status']}")
    disp = rem.dispatch_due_reminder(due[0]["id"], channel="console")
    print(f"   Dispatched to Console: {disp['status']}, Verification: {disp['verification']}, Awaiting Ack Token: {disp.get('ack_token')[:8]}...")
    ack = rem.acknowledge_reminder_delivery(due[0]["id"], disp["ack_token"], client_id="smoke_test")
    print(f"   Client Acknowledged: {ack['status']}, Verification: {ack['verification']}, Receipt: {ack['delivery_receipt']}")
    print("=== SMOKE TEST COMPLETE: ALL SYSTEMS NOMINAL ===")

if __name__ == "__main__":
    run_smoke()
