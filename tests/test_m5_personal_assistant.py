#!/usr/bin/env python3
"""
ORION Milestone M5 Comprehensive Verification Test Suite
Tests:
1. Voice Wake Words & Intent Recognition: "Hello Orion", "Yoo Orion", Hinglish, "sign off", "we're done for today", latency
2. macOS Safe App Automation: Allowlist enforcement, shell injection blocking, action receipts, reversion commands
3. Browser Navigation: Scheme validation (http/https only), metadata IP blocking, open receipts
4. Safe AppleScript: Allowed script execution, dangerous command rejection ('do shell script', 'rm -rf')
5. Policy-Bounded File Operations: Allowed roots pass, system roots (/etc) strictly denied
6. Contacts Adapter: Search, insertion, and SQLite persistence
7. Calendar Adapter: Draft-first scoped authorization, confirmation token verification, zero silent mutations
8. Email Adapter: Draft-first staged creation, confirmation token gate, truthful BLOCKED reporting, sandbox outbox
9. Telegram Adapter: Truthful BLOCKED reporting on missing token, sandbox verification
10. Calling Adapter: VoIP state machine, transparent AI self-identification disclosure, safe refusal/transfer, BLOCKED on unconfigured
11. Durable Reminders: Idempotency keys, duplicate prevention, restart recovery without duplicate side effects, sleep caveats
12. API Security Hardening: Host header poisoning rejection, port mismatch rejection, null origin rejection, authenticated endpoints
"""
import os
import sys
import json
import time
import tempfile
import unittest
from pathlib import Path
from starlette.testclient import TestClient

# Add project root and src to path
ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import orion_session
from orion_session import SessionState, is_wake_phrase, is_standby_command
import orion_core
import personal_assistant
from personal_assistant import (
    AppLauncher,
    BrowserNavigator,
    SafeAppleScriptAdapter,
    PolicyFileOperations,
    ContactsStore,
    CalendarStore,
    EmailDraftStore,
    TelegramAdapter,
    CallingAdapter,
    CallState,
    DurableReminderEngine,
    ActionReceipt,
)
import capability_registry
import capability_manager
from capability_manager import CapabilityStatus
import orion_dashboard
from orion_dashboard import app, DASHBOARD_TOKEN, is_allowed_origin
from filesystem_policy import filesystem_policy, issue_authority_token


class TestOrionM5PersonalAssistant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.token = DASHBOARD_TOKEN
        cls.client = TestClient(app)
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.temp_path = Path(cls.temp_dir.name)

        # Isolated test databases
        cls.test_contacts_db = cls.temp_path / "test_contacts.db"
        cls.test_calendar_db = cls.temp_path / "test_calendar.db"
        cls.test_email_db = cls.temp_path / "test_email.db"
        cls.test_reminders_db = cls.temp_path / "test_reminders.db"

        cls.contacts_store = ContactsStore(db_path=cls.test_contacts_db)
        cls.calendar_store = CalendarStore(db_path=cls.test_calendar_db)
        cls.email_store = EmailDraftStore(db_path=cls.test_email_db)
        cls.reminder_engine = DurableReminderEngine(db_path=cls.test_reminders_db)

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    # =========================================================================
    # 1. Voice Wake Words, Hinglish & Session Controls
    # =========================================================================
    def test_01_voice_wake_phrases_and_hinglish(self):
        """Voice: Verifies 'Hello Orion', 'Yoo Orion', and Hinglish wake phrases."""
        # 1. English standard wake phrases
        is_w, rem = is_wake_phrase("hello orion")
        self.assertTrue(is_w)

        is_w, rem = is_wake_phrase("hello orion open safari")
        self.assertTrue(is_w)
        self.assertEqual(rem, "open safari")

        # 2. "Yoo Orion" explicit alias
        is_w, rem = is_wake_phrase("yoo orion")
        self.assertTrue(is_w, "'yoo orion' must be recognized as explicit wake phrase")

        is_w, rem = is_wake_phrase("yoo orion what is on my calendar")
        self.assertTrue(is_w)
        self.assertEqual(rem, "what is on my calendar")

        # 3. Hinglish wake variations
        is_w, rem = is_wake_phrase("suno orion")
        self.assertTrue(is_w, "Hinglish 'suno orion' must be recognized")

        is_w, rem = is_wake_phrase("sun orion")
        self.assertTrue(is_w, "Hinglish 'sun orion' must be recognized")

        # 4. Ordinary chatter does not wake
        is_w, rem = is_wake_phrase("the weather is nice today")
        self.assertFalse(is_w, "Ordinary chatter must not trigger wake word")

        print("[M5-TEST 01 PASS] Voice wake phrases ('Hello Orion', 'Yoo Orion', Hinglish) verified.")

    def test_02_voice_standby_and_sign_off(self):
        """Voice: Verifies session stop via 'sign off' and 'we're done for today'."""
        self.assertTrue(is_standby_command("sign off"))
        self.assertTrue(is_standby_command("we're done for today"))
        self.assertTrue(is_standby_command("we are done for today"))
        self.assertTrue(is_standby_command("goodbye orion"))
        self.assertTrue(is_standby_command("orion sign off"))
        self.assertTrue(is_standby_command("bas aaj ke liye itna hi"))

        # In-conversation text is not accidentally marked standby
        self.assertFalse(is_standby_command("what did we do today"))
        self.assertFalse(is_standby_command("open terminal and compile project"))

        print("[M5-TEST 02 PASS] Session sign-off ('we're done for today', 'sign off') verified.")

    # =========================================================================
    # 2. Secure macOS Application Automation (AppLauncher)
    # =========================================================================
    def test_03_macos_app_launch_allowlist_and_safety(self):
        """macOS Control: Verifies safe app launching and strict policy rejection."""
        # 1. Non-allowlisted arbitrary app is blocked
        rcpt = AppLauncher.launch_app("MaliciousApp")
        self.assertEqual(rcpt.status, "BLOCKED")
        self.assertEqual(rcpt.verification, "POLICY_NOT_ALLOWLISTED")

        # 2. Metacharacters and shell injection attempts are blocked
        injection_attempts = [
            "Terminal; rm -rf /",
            "Safari | cat /etc/passwd",
            "`whoami`",
            "Notes & echo pwned",
            "../Applications/Calculator.app",
            "/bin/sh"
        ]
        for inj in injection_attempts:
            r = AppLauncher.launch_app(inj)
            self.assertEqual(r.status, "BLOCKED", f"Injection '{inj}' must be blocked")

        # 3. Allowlisted app structure verification
        # Calculator is in ALLOWED_APPS and present on every standard Mac
        r_calc = AppLauncher.launch_app("Calculator")
        # In test sandbox or headless CI open may return 0 or fail open dispatch, but must not be BLOCKED by policy
        self.assertIn(r_calc.status, ["SUCCESS", "FAILED"])
        self.assertNotEqual(r_calc.status, "BLOCKED")
        if r_calc.status == "SUCCESS":
            self.assertTrue(r_calc.reversible)
            self.assertIsNotNone(r_calc.reversion_command)

        print("[M5-TEST 03 PASS] macOS AppLauncher safety policy and injection defense verified.")

    # =========================================================================
    # 3. Browser Navigation Policy (BrowserNavigator)
    # =========================================================================
    def test_04_browser_navigator_policy(self):
        """Browser: Validates http/https schemes and rejects dangerous schemes or metadata IPs."""
        # 1. Dangerous URI schemes blocked
        dangerous = [
            "file:///etc/passwd",
            "javascript:alert(1)",
            "data:text/html,<html>pwn</html>",
            "applescript://run",
            "shell://bin/bash"
        ]
        for d_url in dangerous:
            rcpt = BrowserNavigator.open_url(d_url)
            self.assertEqual(rcpt.status, "BLOCKED")
            self.assertEqual(rcpt.verification, "POLICY_SCHEME_DENIED")

        # 2. Cloud metadata IP blocked
        rcpt_meta = BrowserNavigator.open_url("http://169.254.169.254/latest/meta-data")
        self.assertEqual(rcpt_meta.status, "BLOCKED")
        self.assertEqual(rcpt_meta.verification, "METADATA_IP_BLOCKED")

        # 3. Valid URL structure accepted
        rcpt_ok = BrowserNavigator.open_url("https://www.apple.com")
        self.assertIn(rcpt_ok.status, ["SUCCESS", "FAILED"])
        self.assertNotEqual(rcpt_ok.status, "BLOCKED")

        print("[M5-TEST 04 PASS] BrowserNavigator scheme verification and metadata blocking verified.")

    # =========================================================================
    # 4. Safe AppleScript Adapter
    # =========================================================================
    def test_05_safe_applescript_adapter(self):
        """AppleScript: Blocks dangerous shell scripts and executes harmless queries."""
        # 1. Dangerous 'do shell script' or destructive commands strictly blocked
        dangerous_scripts = [
            'do shell script "rm -rf ~"',
            'tell application "Finder" to do shell script "whoami"',
            'sudo shutdown -r now',
        ]
        for ds in dangerous_scripts:
            rcpt = SafeAppleScriptAdapter.execute_script(ds, "Malicious script attempt")
            self.assertEqual(rcpt.status, "BLOCKED")
            self.assertEqual(rcpt.verification, "POLICY_PATTERN_REFUSED")

        # 2. Harmless query AppleScript
        safe_script = 'return 2 + 2'
        rcpt_safe = SafeAppleScriptAdapter.execute_script(safe_script, "Math expression")
        self.assertEqual(rcpt_safe.status, "SUCCESS")
        self.assertEqual(rcpt_safe.details.get("stdout"), "4")

        print("[M5-TEST 05 PASS] SafeAppleScriptAdapter pattern enforcement verified.")

    # =========================================================================
    # 5. Policy-Bounded File Operations
    # =========================================================================
    def test_06_policy_bounded_file_operations(self):
        """Filesystem: Verifies read confined to policy roots, system paths denied."""
        # 1. Forbidden system file
        rcpt_sys = PolicyFileOperations.safe_read("/etc/shadow")
        self.assertEqual(rcpt_sys.status, "BLOCKED")
        self.assertEqual(rcpt_sys.verification, "FILESYSTEM_POLICY_DENIED")

        # 2. Allowed file in project root
        proj_file = str(ROOT_DIR / "README.md")
        auth_token = issue_authority_token(principal_id="test_runner", role="LOCAL_TEST_ADMIN")
        rcpt_ok = PolicyFileOperations.safe_read(proj_file, authority_token=auth_token)
        if Path(proj_file).exists():
            self.assertEqual(rcpt_ok.status, "SUCCESS")
            self.assertEqual(rcpt_ok.verification, "DISK_READ_VERIFIED")

        print("[M5-TEST 06 PASS] Policy-bounded filesystem operations verified.")

    # =========================================================================
    # 6. Contacts Directory Adapter
    # =========================================================================
    def test_07_contacts_adapter(self):
        """Contacts: Verifies contact search, additions, and SQLite queries."""
        # 1. Seeded initial contacts search
        results = self.contacts_store.search_contacts("Alex")
        self.assertTrue(len(results) >= 1)
        self.assertIn("alex.chen@orion.local", results[0]["email"])

        # 2. Add new contact
        added = self.contacts_store.add_contact(
            name="Elena Rostova",
            email="elena.r@example.com",
            phone="+1-555-0899",
            role="Security Specialist",
            notes="Cryptography Lead"
        )
        self.assertEqual(added["status"], "CREATED")

        # 3. Search for added contact
        search_elena = self.contacts_store.search_contacts("Elena")
        self.assertEqual(len(search_elena), 1)
        self.assertEqual(search_elena[0]["phone"], "+1-555-0899")

        print("[M5-TEST 07 PASS] ContactsStore query, addition, and SQLite persistence verified.")

    # =========================================================================
    # 7. Calendar Adapter (Draft-First Scoped Authorization)
    # =========================================================================
    def test_08_calendar_draft_first_scoped_authorization(self):
        """Calendar: Enforces draft-first creation with confirmation token; prevents silent creates."""
        # 1. List pre-seeded confirmed events
        events = self.calendar_store.list_events(include_drafts=False)
        self.assertTrue(len(events) >= 1)

        # 2. Stage draft event
        draft = self.calendar_store.create_event_draft(
            title="M5 Release Strategy Review",
            start_time="2026-11-15T15:00:00Z",
            end_time="2026-11-15T16:00:00Z",
            location="Command Centre",
            notes="Scoped approval demonstration"
        )
        self.assertEqual(draft["status"], "DRAFT")
        self.assertTrue(draft["confirmation_required"])
        self.assertTrue(draft["confirmation_token"].startswith("tok_cal_"))

        # 3. Draft must not appear in confirmed events
        confirmed_before = self.calendar_store.list_events(include_drafts=False)
        self.assertFalse(any(e["id"] == draft["draft_id"] for e in confirmed_before))

        # 4. Attempt to confirm with invalid token is BLOCKED
        fake_rcpt = self.calendar_store.confirm_event_draft(draft["draft_id"], "invalid_fake_token")
        self.assertEqual(fake_rcpt.status, "BLOCKED")
        self.assertEqual(fake_rcpt.verification, "TOKEN_MISMATCH")

        # 5. Confirm with valid unforgeable token commits event
        valid_rcpt = self.calendar_store.confirm_event_draft(draft["draft_id"], draft["confirmation_token"])
        self.assertEqual(valid_rcpt.status, "SUCCESS")
        self.assertEqual(valid_rcpt.verification, "EVENT_CONFIRMED_COMMITTED")

        # 6. Event now appears in confirmed events
        confirmed_after = self.calendar_store.list_events(include_drafts=False)
        self.assertTrue(any(e["id"] == draft["draft_id"] for e in confirmed_after))

        print("[M5-TEST 08 PASS] Calendar draft-first scoped authorization verified (zero silent creates).")

    # =========================================================================
    # 8. Email Integration Adapter (Draft-First Scoped Authorization)
    # =========================================================================
    def test_09_email_draft_and_truthful_dispatch(self):
        """Email: Staged draft creation, confirmation gating, and truthful provider status."""
        # 1. Create email draft
        draft = self.email_store.create_draft(
            recipient="partner@industry.com",
            subject="Strategic Orion Overview",
            body="Autonomous agent architecture briefing."
        )
        self.assertEqual(draft["status"], "DRAFT")
        self.assertTrue(draft["confirmation_required"])
        token = draft["confirmation_token"]

        # 2. Forged confirmation token is blocked
        forged_rcpt = self.email_store.send_with_confirmation(draft["draft_id"], "bogus_token")
        self.assertEqual(forged_rcpt.status, "BLOCKED")
        self.assertEqual(forged_rcpt.verification, "TOKEN_MISMATCH")

        # 3. When external SMTP/Gmail is unconfigured, live send truthfully reports BLOCKED
        # Ensure environment does not have real live SMTP credentials for test
        old_smtp = os.environ.pop("SMTP_HOST", None)
        try:
            blocked_rcpt = self.email_store.send_with_confirmation(draft["draft_id"], token, allow_sandbox_mock=False)
            self.assertEqual(blocked_rcpt.status, "BLOCKED")
            self.assertEqual(blocked_rcpt.verification, "BLOCKED_PROVIDER_UNCONFIGURED")
            self.assertIn("SMTP_HOST", blocked_rcpt.details.get("setup_required", ""))
        finally:
            if old_smtp:
                os.environ["SMTP_HOST"] = old_smtp

        # 4. Verified sandbox mock mode verifies delivery to outbox
        draft2 = self.email_store.create_draft("sandbox@test.local", "Test Subject", "Test Body")
        sandbox_rcpt = self.email_store.send_with_confirmation(draft2["draft_id"], draft2["confirmation_token"], allow_sandbox_mock=True)
        self.assertEqual(sandbox_rcpt.status, "SUCCESS")
        self.assertEqual(sandbox_rcpt.verification, "VERIFIED_SANDBOX_OUTBOX")

        print("[M5-TEST 09 PASS] Email draft-first scoped authorization and truthful provider BLOCKED verified.")

    # =========================================================================
    # 9. Telegram Adapter
    # =========================================================================
    def test_10_telegram_truthful_status_and_sandbox(self):
        """Telegram: Truthfully reports BLOCKED when unconfigured; supports sandbox mock."""
        old_token = os.environ.pop("TELEGRAM_BOT_TOKEN", None)
        try:
            status = TelegramAdapter.get_status()
            self.assertFalse(status["configured"])
            self.assertEqual(status["status"], "BLOCKED")
            self.assertIn("TELEGRAM_BOT_TOKEN", status["reason"])

            # Live send without token returns BLOCKED
            rcpt_blocked = TelegramAdapter.send_notification("Test notification", allow_sandbox_mock=False)
            self.assertEqual(rcpt_blocked.status, "BLOCKED")
            self.assertEqual(rcpt_blocked.verification, "BLOCKED_PROVIDER_SETUP_REQUIRED")

            # Sandbox mock verifies message payload delivery without simulating false network call
            rcpt_mock = TelegramAdapter.send_notification("Test notification", allow_sandbox_mock=True)
            self.assertEqual(rcpt_mock.status, "SUCCESS")
            self.assertEqual(rcpt_mock.verification, "VERIFIED_SANDBOX_TELEGRAM_LOG")
        finally:
            if old_token:
                os.environ["TELEGRAM_BOT_TOKEN"] = old_token

        print("[M5-TEST 10 PASS] Telegram truthful BLOCKED reporting and sandbox mode verified.")

    # =========================================================================
    # 10. Calling Adapter & Transparent AI Self-Identification
    # =========================================================================
    def test_11_calling_adapter_voip_and_consent_safety(self):
        """Calling: Verifies AI disclosure, refusal handling, Continuity analysis, and unconfigured BLOCKED."""
        # 1. When Twilio credentials are missing, returns truthful BLOCKED
        old_sid = os.environ.pop("TWILIO_ACCOUNT_SID", None)
        try:
            c_status = CallingAdapter.get_provider_status()
            self.assertFalse(c_status["configured"])
            self.assertEqual(c_status["status"], "BLOCKED")
            self.assertIn("TWILIO_ACCOUNT_SID", c_status["reason"])
            # Documents macOS Continuity limitations
            self.assertIn("Continuity", c_status.get("mac_continuity_note", ""))

            # Live call returns BLOCKED
            call_res = CallingAdapter.initiate_call("+1-555-0199", "Security Briefing", allow_sandbox_mock=False)
            self.assertEqual(call_res["status"], CallState.BLOCKED)
            self.assertIn("TWILIO_ACCOUNT_SID", call_res["error"])
            self.assertIn("autonomous AI personal assistant", call_res["disclosure_text"])
        finally:
            if old_sid:
                os.environ["TWILIO_ACCOUNT_SID"] = old_sid

        # 2. Transparent AI self-identification disclosure verified in sandbox simulator
        mock_call = CallingAdapter.initiate_call("+1-555-0199", "Calendar Coordination", allow_sandbox_mock=True)
        self.assertEqual(mock_call["mode"], "SANDBOX_SIMULATOR")
        self.assertEqual(mock_call["status"], CallState.COMPLETED)
        disclosure = mock_call["disclosure_statement"]
        self.assertIn("Orion, an autonomous AI personal assistant", disclosure)
        self.assertIn("artificial intelligence system", disclosure)

        # 3. Safe Refusal / Transfer: If recipient refuses consent, call transitions to REFUSED_BY_RECIPIENT
        mock_refused = CallingAdapter.initiate_call(
            "+1-555-0199",
            "Urgent Update",
            recipient_response="No, do not call me, transfer to a human",
            allow_sandbox_mock=True
        )
        self.assertEqual(mock_refused["status"], CallState.REFUSED)
        states = [step["state"] for step in mock_refused["state_history"]]
        self.assertIn(CallState.AI_DISCLOSURE, states)
        self.assertIn(CallState.REFUSED, states)

        print("[M5-TEST 11 PASS] CallingAdapter VoIP state machine, AI disclosure, and safe refusal verified.")

    # =========================================================================
    # 11. Durable Reminders & Scheduled Follow-ups (Idempotency & Recovery)
    # =========================================================================
    def test_12_durable_reminders_idempotency_and_recovery(self):
        """Reminders: Verifies idempotent scheduling, restart recovery, and wake reconciliation."""
        epoch_future = time.time() + 100.0
        idemp_key = f"key_{int(time.time())}_test"

        # 1. Schedule reminder
        res1 = self.reminder_engine.schedule_reminder(
            title="Review M5 PR with GPT-6",
            scheduled_epoch=epoch_future,
            notes="Acceptance criteria audit",
            idempotency_key=idemp_key
        )
        self.assertTrue(res1["created"])
        rem_id = res1["reminder"]["id"]

        # 2. Duplicate schedule attempt with same idempotency key must not duplicate
        res2 = self.reminder_engine.schedule_reminder(
            title="Review M5 PR with GPT-6 (Duplicate)",
            scheduled_epoch=epoch_future,
            idempotency_key=idemp_key
        )
        self.assertFalse(res2["created"], "Duplicate idempotency key must not create a duplicate reminder")
        self.assertEqual(res2["reminder"]["id"], rem_id)

        # 3. Restart / Wake recovery reconciliation
        # Simulate time passing past due timestamp
        fired = self.reminder_engine.reconcile_and_recover(current_time=epoch_future + 10.0)
        self.assertTrue(len(fired) >= 1)
        self.assertTrue(any(r["id"] == rem_id for r in fired))
        self.assertEqual(fired[0]["status"], "FIRED")

        # 4. Reconciling again does not duplicate fired actions
        fired_again = self.reminder_engine.reconcile_and_recover(current_time=epoch_future + 20.0)
        self.assertFalse(any(r["id"] == rem_id for r in fired_again))

        print("[M5-TEST 12 PASS] Durable reminder idempotency and restart recovery verified.")

    # =========================================================================
    # 12. Security & Origin Fortification (Adversarial Negative Tests)
    # =========================================================================
    def test_13_security_origin_host_header_poisoning_rejection(self):
        """Security: Rejects Host header poisoning and untrusted cross-port requests."""
        # 1. Host header poisoning: attacker sends Host: evil.com and Origin: http://evil.com
        self.assertFalse(
            is_allowed_origin("http://evil.com", host_header="evil.com"),
            "Host header poisoning attempt must be strictly rejected"
        )
        self.assertFalse(
            is_allowed_origin("http://attacker.local:8420", host_header="attacker.local:8420"),
            "Untrusted external host must be rejected even with matching Host header"
        )

        # 2. Null origin rejection
        self.assertFalse(is_allowed_origin("null"), "Null origin must be rejected")
        self.assertFalse(is_allowed_origin("null", host_header="localhost:8420"))

        # 3. Legitimate localhost origins allowed
        self.assertTrue(is_allowed_origin("http://127.0.0.1:8420", host_header="127.0.0.1:8420"))
        self.assertTrue(is_allowed_origin("http://localhost:8420", host_header="localhost:8420"))
        self.assertTrue(is_allowed_origin(None), "Direct CLI/tools with no origin header must be permitted")

        # 4. Port mismatch rejection
        self.assertFalse(
            is_allowed_origin("http://127.0.0.1:9999", host_header="127.0.0.1:8420"),
            "Cross-port origin mismatch on localhost must be rejected"
        )

        print("[M5-TEST 13 PASS] Host header poisoning and origin security fortification verified.")

    # =========================================================================
    # 13. M5 Dashboard API Endpoints Verification
    # =========================================================================
    def test_14_m5_api_endpoints_authentication_and_execution(self):
        """API: Verifies all M5 API routes require auth and execute correctly."""
        # 1. Anonymous access is strictly 401 Unauthorized
        res_unauth = self.client.get("/api/m5/assistant/status")
        self.assertEqual(res_unauth.status_code, 401)

        res_act_unauth = self.client.post("/api/m5/actions/execute", json={"action_type": "app_open", "target": "Safari"})
        self.assertEqual(res_act_unauth.status_code, 401)

        # 2. Authenticated status endpoint returns complete aggregate readiness
        res_status = self.client.get(
            "/api/m5/assistant/status",
            headers={"X-Orion-Token": self.token}
        )
        self.assertEqual(res_status.status_code, 200)
        status_data = res_status.json()
        self.assertIn("voice", status_data)
        self.assertIn("calling", status_data)
        self.assertIn("contacts", status_data)
        self.assertIn("calendar", status_data)
        self.assertIn("durable_reminders", status_data)

        # 3. Authenticated actions execute endpoint
        res_action = self.client.post(
            "/api/m5/actions/execute",
            headers={"X-Orion-Token": self.token},
            json={"action_type": "browser_open", "target": "https://orion.local"}
        )
        self.assertEqual(res_action.status_code, 200)
        act_data = res_action.json()
        self.assertEqual(act_data["action_type"], "browser_open")
        self.assertIn("receipt_id", act_data)

        # 4. Authenticated calendar draft & confirm cycle
        res_cal_draft = self.client.post(
            "/api/m5/calendar/draft",
            headers={"X-Orion-Token": self.token},
            json={"title": "Team Architecture Sync", "start_time": "2026-11-16T10:00:00Z", "end_time": "2026-11-16T11:00:00Z"}
        )
        self.assertEqual(res_cal_draft.status_code, 200)
        c_draft = res_cal_draft.json()["draft"]
        self.assertEqual(c_draft["status"], "DRAFT")

        # 5. Authenticated calling initiation (reporting BLOCKED or sandbox mock)
        res_call = self.client.post(
            "/api/m5/calling/initiate",
            headers={"X-Orion-Token": self.token},
            json={"target_number": "+1-555-0100", "purpose": "Sprint Check-in", "allow_sandbox_mock": True}
        )
        self.assertEqual(res_call.status_code, 200)
        c_call = res_call.json()
        self.assertEqual(c_call["mode"], "SANDBOX_SIMULATOR")
        self.assertEqual(c_call["status"], CallState.COMPLETED)

        print("[M5-TEST 14 PASS] M5 API routes (auth gating, action execution, calling) verified.")


if __name__ == "__main__":
    unittest.main()
