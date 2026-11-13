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
import sqlite3
import tempfile
import unittest
from unittest.mock import patch, MagicMock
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
    TypedAppleScriptAdapter,
    AppleScriptActionType,
    PolicyFileOperations,
    ContactsStore,
    CalendarStore,
    EmailDraftStore,
    TelegramAdapter,
    CallingAdapter,
    CallState,
    DurableReminderEngine,
    ReminderStatus,
    ActionReceipt,
)
import capability_registry
import capability_manager
from capability_manager import CapabilityStatus
import orion_dashboard
from orion_dashboard import app, DASHBOARD_TOKEN, is_allowed_origin
from filesystem_policy import filesystem_policy, issue_authority_token, issue_scoped_authority_token, verify_scoped_authority_token, reset_consumed_nonces_for_test


class TestOrionM5PersonalAssistant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["ORION_TEST_MODE"] = "1"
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
        """AppleScript: Strictly rejects raw code and executes allowlisted typed templates."""
        # 1. Arbitrary caller-supplied raw scripts strictly blocked with RAW_APPLESCRIPT_FORBIDDEN
        raw_scripts = [
            'do shell script "rm -rf ~"',
            'tell application "Finder" to do shell script "whoami"',
            'sudo shutdown -r now',
            'return 2 + 2',
            'beep'
        ]
        for s in raw_scripts:
            rcpt = SafeAppleScriptAdapter.execute_script(s, "Raw script attempt")
            self.assertEqual(rcpt.status, "BLOCKED")
            self.assertEqual(rcpt.verification, "RAW_APPLESCRIPT_FORBIDDEN")
            self.assertIn("prohibits execution of arbitrary raw AppleScript", rcpt.details.get("error", ""))

        # 2. Typed allowlisted actions execute correctly
        rcpt_front = TypedAppleScriptAdapter.execute_typed_action(AppleScriptActionType.GET_FRONTMOST_APP)
        self.assertIn(rcpt_front.status, ["SUCCESS", "FAILED"])
        self.assertNotEqual(rcpt_front.status, "BLOCKED")
        if rcpt_front.status == "SUCCESS":
            self.assertEqual(rcpt_front.verification, "TYPED_OSASCRIPT_SUCCESS")

        rcpt_vol = TypedAppleScriptAdapter.execute_typed_action(AppleScriptActionType.GET_AUDIO_VOLUME)
        self.assertIn(rcpt_vol.status, ["SUCCESS", "FAILED"])
        self.assertNotEqual(rcpt_vol.status, "BLOCKED")

        # 3. Non-allowlisted action types blocked
        rcpt_unauth = TypedAppleScriptAdapter.execute_typed_action("ARBITRARY_ACTION_TYPE")
        self.assertEqual(rcpt_unauth.status, "BLOCKED")
        self.assertEqual(rcpt_unauth.verification, "POLICY_ACTION_NOT_ALLOWLISTED")

        # 4. Activating non-allowlisted application blocked
        rcpt_app = TypedAppleScriptAdapter.execute_typed_action(
            AppleScriptActionType.ACTIVATE_APP,
            params={"app_name": "NonExistentOrMaliciousApp"}
        )
        self.assertEqual(rcpt_app.status, "BLOCKED")
        self.assertEqual(rcpt_app.verification, "TARGET_APP_NOT_ALLOWLISTED")

        print("[M5-TEST 05 PASS] TypedAppleScriptAdapter allowlist enforcement and raw script prohibition verified.")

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
        """Calendar: Clean initial state (CALENDAR_LOCAL) and draft-first scoped authorization."""
        # 1. Clean initial calendar state: zero fictional events
        clean_cal_db = self.temp_path / "clean_calendar.db"
        clean_store = CalendarStore(db_path=clean_cal_db)
        initial_events = clean_store.list_events(include_drafts=False)
        self.assertEqual(len(initial_events), 0, "Production calendar must start clean with 0 events")
        self.assertEqual(clean_store.provider_status, "CALENDAR_LOCAL")

        # 2. Test fixture helper on demand
        clean_store.seed_test_calendar_fixtures()
        seeded = clean_store.list_events(include_drafts=False)
        self.assertEqual(len(seeded), 2, "Test fixture seeding must provide sample events on demand")

        # 3. Stage draft event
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

        # 4. Draft must not appear in confirmed events
        confirmed_before = self.calendar_store.list_events(include_drafts=False)
        self.assertFalse(any(e["id"] == draft["draft_id"] for e in confirmed_before))

        # 5. Attempt to confirm with invalid token is BLOCKED
        fake_rcpt = self.calendar_store.confirm_event_draft(draft["draft_id"], "invalid_fake_token")
        self.assertEqual(fake_rcpt.status, "BLOCKED")
        self.assertEqual(fake_rcpt.verification, "TOKEN_MISMATCH")

        # 6. Confirm with valid unforgeable token commits event
        valid_rcpt = self.calendar_store.confirm_event_draft(draft["draft_id"], draft["confirmation_token"])
        self.assertEqual(valid_rcpt.status, "SUCCESS")
        self.assertEqual(valid_rcpt.verification, "EVENT_CONFIRMED_COMMITTED")

        # 7. Event now appears in confirmed events
        confirmed_after = self.calendar_store.list_events(include_drafts=False)
        self.assertTrue(any(e["id"] == draft["draft_id"] for e in confirmed_after))

        print("[M5-TEST 08 PASS] Calendar clean initial state (CALENDAR_LOCAL) and scoped authorization verified.")

    # =========================================================================
    # 8. Email Integration Adapter (Draft-First Scoped Authorization)
    # =========================================================================
    def test_09_email_draft_and_truthful_dispatch(self):
        """Email: Staged draft creation, confirmation gating, adversarial sandbox flag defense, and SMTP verification."""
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
        old_smtp = os.environ.pop("SMTP_HOST", None)
        old_test_mode = os.environ.get("ORION_TEST_MODE")
        try:
            # ADVERSARIAL: Client attempts allow_sandbox_mock=True in production mode
            os.environ["ORION_TEST_MODE"] = "0"
            blocked_mock = self.email_store.send_with_confirmation(draft["draft_id"], token, allow_sandbox_mock=True)
            self.assertEqual(blocked_mock.status, "BLOCKED")
            self.assertEqual(blocked_mock.verification, "BLOCKED_PROVIDER_UNCONFIGURED")

            # In test mode, allow_sandbox_mock=True is permitted
            os.environ["ORION_TEST_MODE"] = "1"
            draft_mock = self.email_store.create_draft("partner@industry.com", "Test Subject", "Body")
            sandbox_rcpt = self.email_store.send_with_confirmation(draft_mock["draft_id"], draft_mock["confirmation_token"], allow_sandbox_mock=True)
            self.assertEqual(sandbox_rcpt.status, "SUCCESS")
            self.assertEqual(sandbox_rcpt.verification, "VERIFIED_SANDBOX_OUTBOX")

            # 4. P0.1 ADVERSARIAL: Configured SMTP failure is reported truthfully (never false SENT)
            draft2 = self.email_store.create_draft("recipient@domain.com", "Subject", "Body")
            os.environ["SMTP_HOST"] = "127.0.0.1"
            os.environ["SMTP_PORT"] = "1"  # Unreachable port
            os.environ["SMTP_USER"] = "orion@domain.com"
            live_fail_rcpt = self.email_store.send_with_confirmation(draft2["draft_id"], draft2["confirmation_token"], allow_sandbox_mock=False)
            self.assertEqual(live_fail_rcpt.status, "FAILED")
            self.assertEqual(live_fail_rcpt.verification, "SMTP_DISPATCH_FAILED")
            self.assertIn("error", live_fail_rcpt.details)
        finally:
            os.environ.pop("SMTP_HOST", None)
            os.environ.pop("SMTP_PORT", None)
            os.environ.pop("SMTP_USER", None)
            if old_smtp:
                os.environ["SMTP_HOST"] = old_smtp
            if old_test_mode is not None:
                os.environ["ORION_TEST_MODE"] = old_test_mode

        print("[M5-TEST 09 PASS] Email draft-first scoped authorization, sandbox gating, and truthful SMTP reporting verified.")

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
        """Calling: Verifies AI disclosure, refusal handling, Continuity analysis, mock gating, and Twilio operator authority."""
        old_test_mode = os.environ.get("ORION_TEST_MODE")
        old_sid = os.environ.pop("TWILIO_ACCOUNT_SID", None)
        old_token = os.environ.pop("TWILIO_AUTH_TOKEN", None)
        old_num = os.environ.pop("TWILIO_CALLER_NUMBER", None)

        try:
            # 1. When Twilio credentials are missing, returns truthful BLOCKED
            c_status = CallingAdapter.get_provider_status()
            self.assertFalse(c_status["configured"])
            self.assertEqual(c_status["status"], "BLOCKED")
            self.assertIn("TWILIO_ACCOUNT_SID", c_status["reason"])
            self.assertIn("Continuity", c_status.get("mac_continuity_note", ""))

            # 2. ADVERSARIAL: Client attempts allow_sandbox_mock=True in production mode
            os.environ["ORION_TEST_MODE"] = "0"
            call_prod_mock = CallingAdapter.initiate_call("+1-555-0199", "Security Briefing", allow_sandbox_mock=True)
            self.assertEqual(call_prod_mock["status"], CallState.BLOCKED)
            self.assertEqual(call_prod_mock["verification"], "BLOCKED_PROVIDER_SETUP_REQUIRED")

            # 3. Transparent AI self-identification disclosure verified in sandbox simulator (test mode only)
            os.environ["ORION_TEST_MODE"] = "1"
            mock_call = CallingAdapter.initiate_call("+1-555-0199", "Calendar Coordination", allow_sandbox_mock=True)
            self.assertEqual(mock_call["mode"], "SANDBOX_SIMULATOR")
            self.assertEqual(mock_call["status"], CallState.COMPLETED)
            disclosure = mock_call["disclosure_statement"]
            self.assertIn("Orion, an autonomous AI personal assistant", disclosure)
            self.assertIn("artificial intelligence system", disclosure)

            # 4. Safe Refusal / Transfer: If recipient refuses consent, call transitions to REFUSED_BY_RECIPIENT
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

            # 5. P0.2 ADVERSARIAL: Twilio credentials present without operator authority token
            os.environ["TWILIO_ACCOUNT_SID"] = "AC_mock_test_12345"
            os.environ["TWILIO_AUTH_TOKEN"] = "mock_secret_token"
            os.environ["TWILIO_CALLER_NUMBER"] = "+15550001"

            call_no_token = CallingAdapter.initiate_call("+1-555-0199", "Outbound sync", allow_sandbox_mock=False)
            self.assertEqual(call_no_token["status"], "APPROVAL_REQUIRED")
            self.assertEqual(call_no_token["verification"], "OPERATOR_APPROVAL_TOKEN_REQUIRED")

            # 6. Twilio credentials present with INVALID operator token
            call_bad_token = CallingAdapter.initiate_call(
                "+1-555-0199",
                "Outbound sync",
                allow_sandbox_mock=False,
                operator_approval_token="fake_authority_token"
            )
            self.assertEqual(call_bad_token["status"], "APPROVAL_REQUIRED")

            # 7. Twilio credentials present with VALID operator token attempts actual network call
            auth_token = issue_authority_token(principal_id="operator_test", role="LOCAL_TEST_ADMIN")
            call_with_auth = CallingAdapter.initiate_call(
                "+1-555-0199",
                "Outbound sync",
                allow_sandbox_mock=False,
                operator_approval_token=auth_token
            )
            self.assertIn(call_with_auth["status"], ["FAILED", "QUEUED_LIVE"])
            self.assertIn(call_with_auth["verification"], ["TWILIO_API_ERROR", "NETWORK_ERROR", "TWILIO_CALL_SID_VERIFIED"])
            self.assertNotEqual(call_with_auth.get("verification"), "OPERATOR_APPROVAL_TOKEN_REQUIRED")

        finally:
            os.environ.pop("TWILIO_ACCOUNT_SID", None)
            os.environ.pop("TWILIO_AUTH_TOKEN", None)
            os.environ.pop("TWILIO_CALLER_NUMBER", None)
            if old_sid:
                os.environ["TWILIO_ACCOUNT_SID"] = old_sid
            if old_token:
                os.environ["TWILIO_AUTH_TOKEN"] = old_token
            if old_num:
                os.environ["TWILIO_CALLER_NUMBER"] = old_num
            if old_test_mode is not None:
                os.environ["ORION_TEST_MODE"] = old_test_mode

        print("[M5-TEST 11 PASS] CallingAdapter VoIP state machine, operator authority, and truthful reporting verified.")

    # =========================================================================
    # 11. Durable Reminders & Scheduled Follow-ups (Idempotency & Recovery)
    # =========================================================================
    def test_12_durable_reminders_idempotency_and_recovery(self):
        """Reminders: Verifies outbox state machine (SCHEDULED -> DUE -> QUEUED_FOR_UI -> DELIVERED) and crash recovery."""
        epoch_future = time.time() + 100.0
        idemp_key = f"key_{int(time.time())}_test"

        # 1. Schedule reminder (starts in SCHEDULED)
        res1 = self.reminder_engine.schedule_reminder(
            title="Review M5 PR with GPT-6",
            scheduled_epoch=epoch_future,
            notes="Acceptance criteria audit",
            idempotency_key=idemp_key
        )
        self.assertTrue(res1["created"])
        rem_id = res1["reminder"]["id"]
        self.assertEqual(res1["reminder"]["status"], ReminderStatus.SCHEDULED)

        # 2. Duplicate schedule attempt with same idempotency key must not duplicate
        res2 = self.reminder_engine.schedule_reminder(
            title="Review M5 PR with GPT-6 (Duplicate)",
            scheduled_epoch=epoch_future,
            idempotency_key=idemp_key
        )
        self.assertFalse(res2["created"], "Duplicate idempotency key must not create a duplicate reminder")
        self.assertEqual(res2["reminder"]["id"], rem_id)

        # 3. Channel validation: Reject unknown notification channels
        unknown_chan_res = self.reminder_engine.dispatch_due_reminder(rem_id, channel="unknown_carrier_sms")
        self.assertFalse(unknown_chan_res["success"])
        self.assertEqual(unknown_chan_res["verification"], "UNKNOWN_CHANNEL_REJECTED")

        # 4. Due reconciliation: overdue reminder transitions to DUE (not falsely DELIVERED)
        due_items = self.reminder_engine.reconcile_and_recover(current_time=epoch_future + 10.0)
        self.assertTrue(len(due_items) >= 1)
        self.assertTrue(any(r["id"] == rem_id for r in due_items))
        self.assertEqual(due_items[0]["status"], ReminderStatus.DUE)

        # 5. Outbox dispatch: UI/Console transitions DUE -> QUEUED_FOR_UI with ack_token (never false DELIVERED)
        dispatch_res = self.reminder_engine.dispatch_due_reminder(rem_id, channel="console")
        self.assertTrue(dispatch_res["success"])
        self.assertEqual(dispatch_res["status"], ReminderStatus.QUEUED_FOR_UI)
        self.assertEqual(dispatch_res["verification"], "AWAITING_CLIENT_ACK")
        self.assertIn("ack_token", dispatch_res)
        ack_token = dispatch_res["ack_token"]

        # Verify durable notification_outbox table contains QUEUED_FOR_UI item
        outbox_items = self.reminder_engine.get_outbox_items(status="QUEUED_FOR_UI")
        self.assertTrue(any(item["reminder_id"] == rem_id for item in outbox_items))

        # 6. Forged or mismatched acknowledgment token is strictly rejected
        bad_ack = self.reminder_engine.acknowledge_reminder_delivery(rem_id, "forged_ack_token")
        self.assertFalse(bad_ack["success"])
        self.assertEqual(bad_ack["verification"], "INVALID_ACK_TOKEN")

        # 7. Authentic consumer acknowledgment transitions reminder to DELIVERED
        good_ack = self.reminder_engine.acknowledge_reminder_delivery(rem_id, ack_token, client_id="test_suite_console")
        self.assertTrue(good_ack["success"])
        self.assertEqual(good_ack["status"], ReminderStatus.DELIVERED)
        self.assertTrue(good_ack["delivery_receipt"].startswith("rcpt_rem_"))
        self.assertEqual(good_ack["verification"], "CLIENT_ACK_VERIFIED")

        # 8. Duplicate acknowledgment handled gracefully (idempotent)
        dup_ack = self.reminder_engine.acknowledge_reminder_delivery(rem_id, ack_token)
        self.assertTrue(dup_ack["success"])
        self.assertEqual(dup_ack["verification"], "DUPLICATE_ACK_IGNORED")

        # 9. Duplicate dispatch attempt on already delivered reminder is prevented
        dup_disp = self.reminder_engine.dispatch_due_reminder(rem_id, channel="console")
        self.assertFalse(dup_disp["success"])
        self.assertEqual(dup_disp["verification"], "DUPLICATE_DISPATCH_PREVENTED")

        # 10. Reconciling again does not duplicate delivered actions
        due_again = self.reminder_engine.reconcile_and_recover(current_time=epoch_future + 20.0)
        self.assertFalse(any(r["id"] == rem_id for r in due_again))

        # 11. Crash Recovery: Unacknowledged QUEUED_FOR_UI recovers back to DUE upon wake/reconcile
        res_crash = self.reminder_engine.schedule_reminder(
            title="Crash Recovery Test",
            scheduled_epoch=epoch_future,
            idempotency_key=f"crash_{int(time.time())}"
        )
        crash_id = res_crash["reminder"]["id"]
        # Transition to DUE then QUEUED_FOR_UI (unacknowledged)
        self.reminder_engine.reconcile_and_recover(current_time=epoch_future + 10.0)
        disp_crash = self.reminder_engine.dispatch_due_reminder(crash_id, channel="console")
        self.assertEqual(disp_crash["status"], ReminderStatus.QUEUED_FOR_UI)

        # Simulate system restart / recovery: unacknowledged QUEUED_FOR_UI recovers to DUE
        recovered = self.reminder_engine.reconcile_and_recover(current_time=epoch_future + 15.0)
        self.assertTrue(any(r["id"] == crash_id for r in recovered))
        recovered_rem = next(r for r in recovered if r["id"] == crash_id)
        self.assertEqual(recovered_rem["status"], ReminderStatus.DUE)

        # 12. Direct Channel: macOS Notification channel verification
        res_mac = self.reminder_engine.schedule_reminder(
            title="Mac System Notification Test",
            scheduled_epoch=epoch_future,
            idempotency_key=f"mac_notif_{int(time.time())}"
        )
        mac_rem_id = res_mac["reminder"]["id"]
        self.reminder_engine.reconcile_and_recover(current_time=epoch_future + 10.0)
        mac_disp = self.reminder_engine.dispatch_due_reminder(mac_rem_id, channel="macos_notification")
        self.assertTrue(mac_disp["success"])
        self.assertEqual(mac_disp["status"], ReminderStatus.DELIVERED)
        self.assertEqual(mac_disp["verification"], "MACOS_NOTIFICATION_DISPLAYED")

        print("[M5-TEST 12 PASS] Durable reminder outbox state machine and crash recovery verified.")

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

        # 6. Raw AppleScript submission via API is strictly blocked
        res_raw_apple = self.client.post(
            "/api/m5/actions/execute",
            headers={"X-Orion-Token": self.token},
            json={"action_type": "applescript", "script": 'tell application "Finder" to activate'}
        )
        self.assertEqual(res_raw_apple.status_code, 200)
        self.assertEqual(res_raw_apple.json()["verification"], "RAW_APPLESCRIPT_FORBIDDEN")

        # 7. Typed AppleScript execution via API succeeds
        res_typed_apple = self.client.post(
            "/api/m5/actions/execute",
            headers={"X-Orion-Token": self.token},
            json={"action_type": "applescript", "typed_action": "GET_FRONTMOST_APP"}
        )
        self.assertEqual(res_typed_apple.status_code, 200)
        self.assertIn("receipt_id", res_typed_apple.json())

        # 8. Reminder schedule and dispatch endpoints
        res_rem_sched = self.client.post(
            "/api/m5/reminders",
            headers={"X-Orion-Token": self.token},
            json={"title": "M5 API Dispatch Verification", "scheduled_epoch": time.time() + 50.0}
        )
        self.assertEqual(res_rem_sched.status_code, 200)
        rem_data = res_rem_sched.json()["reminder"]
        rem_id = rem_data["id"]

        res_dispatch = self.client.post(
            f"/api/m5/reminders/{rem_id}/dispatch",
            headers={"X-Orion-Token": self.token},
            json={"channel": "console"}
        )
        self.assertEqual(res_dispatch.status_code, 200)
        self.assertEqual(res_dispatch.json()["status"], "QUEUED_FOR_UI")
        self.assertEqual(res_dispatch.json()["verification"], "AWAITING_CLIENT_ACK")
        ack_token = res_dispatch.json()["ack_token"]

        # 8b. Consumer acknowledgment via API commits DELIVERED
        res_ack = self.client.post(
            f"/api/m5/reminders/{rem_id}/ack",
            headers={"X-Orion-Token": self.token},
            json={"ack_token": ack_token, "client_id": "api_test_client"}
        )
        self.assertEqual(res_ack.status_code, 200)
        self.assertEqual(res_ack.json()["status"], "DELIVERED")
        self.assertTrue(res_ack.json()["delivery_receipt"].startswith("rcpt_rem_"))

        # 8c. Query outbox items via API
        res_outbox = self.client.get(
            "/api/m5/reminders/outbox",
            headers={"X-Orion-Token": self.token}
        )
        self.assertEqual(res_outbox.status_code, 200)
        self.assertTrue(res_outbox.json()["success"])

        # 9. Adversarial: Client attempts allow_sandbox_mock in production mode via API
        old_mode = os.environ.get("ORION_TEST_MODE")
        try:
            os.environ["ORION_TEST_MODE"] = "0"
            res_spoof = self.client.post(
                "/api/m5/calling/initiate",
                headers={"X-Orion-Token": self.token},
                json={"target_number": "+1-555-0100", "purpose": "Spoof Check", "allow_sandbox_mock": True}
            )
            self.assertEqual(res_spoof.status_code, 200)
            self.assertEqual(res_spoof.json()["status"], CallState.BLOCKED)
        finally:
            if old_mode is not None:
                os.environ["ORION_TEST_MODE"] = old_mode

        print("[M5-TEST 14 PASS] M5 API routes (auth gating, action execution, calling, outbox dispatch) verified.")

    # =========================================================================
    # 14. Conversational Secrets Redaction & Antigravity Governance
    # =========================================================================
    def test_15_conversational_secrets_and_antigravity_governance(self):
        """Governance: Prohibits conversational API tokens and verifies Antigravity permission enforcement."""
        # 1. Submitting GitHub PAT via conversational chat is strictly refused
        resp = orion_core.process_message("Here is my new token: ghp_1234567890abcdef1234567890abcdef123456")
        self.assertIn("Security Policy Violation", resp)
        self.assertIn("~/.openjarvis/.env", resp)

        # 2. Verify src/antigravity_bridge.py does NOT contain --dangerously-skip-permissions
        bridge_file = ROOT_DIR / "src" / "antigravity_bridge.py"
        if bridge_file.exists():
            content = bridge_file.read_text(encoding="utf-8")
            self.assertNotIn("--dangerously-skip-permissions", content, "Production Antigravity bridge must never include --dangerously-skip-permissions")

        print("[M5-TEST 15 PASS] Conversational secret refusal and Antigravity permission governance verified.")

    # =========================================================================
    # 15. Issue #12 P1.1: SMTP Provider Acceptance, Refused Recipients & Duplicate Protection
    # =========================================================================
    def test_16_smtp_provider_acceptance_receipt_and_refused_recipients(self):
        """P1.1 SMTP Receipt Correctness: Differentiates relay acceptance from inbox delivery; prevents duplicate sends."""
        with patch("smtplib.SMTP") as mock_smtp_class:
            mock_smtp = MagicMock()
            mock_smtp_class.return_value = mock_smtp
            mock_smtp.send_message.return_value = {}

            # 1. Draft creation
            draft = self.email_store.create_draft(
                recipient="verified@partner.com",
                subject="Architecture Alignment",
                body="Reviewing M5 receipt semantics."
            )
            draft_id = draft["draft_id"]
            token = draft["confirmation_token"]

            op_token = issue_scoped_authority_token(
                principal_id="supervisor_test",
                role="LOCAL_TEST_ADMIN",
                action="EMAIL_DISPATCH",
                target="verified@partner.com"
            )

            os.environ["SMTP_HOST"] = "mail.mock-relay.com"
            os.environ["SMTP_PORT"] = "587"
            os.environ["SMTP_USER"] = "agent@orion.local"

            try:
                # 2. Relay acceptance returns PROVIDER_ACCEPTED (never false DELIVERED)
                rcpt = self.email_store.send_with_confirmation(
                    draft_id,
                    token,
                    allow_sandbox_mock=False,
                    operator_authority_token=op_token
                )
                self.assertEqual(rcpt.status, "SUCCESS")
                self.assertEqual(rcpt.verification, "PROVIDER_ACCEPTED")
                self.assertIn("message_id", rcpt.details)
                self.assertIn("mail.mock-relay.com", rcpt.details["message_id"])
                self.assertIn("delivery_note", rcpt.details)
                self.assertIn("accepted by SMTP relay", rcpt.details["delivery_note"])

                # Check database status
                draft_record = self.email_store.get_draft(draft_id)
                self.assertEqual(draft_record["status"], "SUBMITTED_TO_SMTP")
                self.assertIsNotNone(draft_record["message_id"])

                # 3. Duplicate submission prevention: attempting to re-send already submitted draft is blocked
                dup_rcpt = self.email_store.send_with_confirmation(
                    draft_id,
                    token,
                    allow_sandbox_mock=False
                )
                self.assertEqual(dup_rcpt.status, "BLOCKED")
                self.assertEqual(dup_rcpt.verification, "DUPLICATE_SUBMISSION_PREVENTED")

                # 4. Refused recipient handling: SMTP relay rejects recipient
                mock_smtp.send_message.return_value = {"refused@partner.com": (550, b"User mailbox unknown")}
                draft_refused = self.email_store.create_draft(
                    recipient="refused@partner.com",
                    subject="Bad Mailbox",
                    body="Should be refused"
                )
                refused_rcpt = self.email_store.send_with_confirmation(
                    draft_refused["draft_id"],
                    draft_refused["confirmation_token"],
                    allow_sandbox_mock=False
                )
                self.assertEqual(refused_rcpt.status, "FAILED")
                self.assertEqual(refused_rcpt.verification, "SMTP_RECIPIENT_REFUSED")
                self.assertIn("refused@partner.com", refused_rcpt.details["refused"])

                draft_ref_rec = self.email_store.get_draft(draft_refused["draft_id"])
                self.assertEqual(draft_ref_rec["status"], "FAILED")

            finally:
                os.environ.pop("SMTP_HOST", None)
                os.environ.pop("SMTP_PORT", None)
                os.environ.pop("SMTP_USER", None)

        print("[M5-TEST 16 PASS] SMTP provider acceptance, Message-ID preservation, refused recipient, and duplicate dispatch prevention verified.")

    # =========================================================================
    # 16. Issue #12 P1.3: Calling E.164 Format, TwiML XML Escaping & Provider Lifecycle
    # =========================================================================
    def test_17_calling_e164_format_twiml_escaping_and_provider_lifecycle(self):
        """P1.3 Calling Provider Correctness: E.164 validation, TwiML escaping, provider acceptance, and webhook lifecycle."""
        # 1. Non-E.164 numbers are strictly rejected before dispatch
        for invalid_num in ["not-a-phone", "12345", "+1", "+abcdefghijk", ""]:
            res = CallingAdapter.initiate_call(target_number=invalid_num, purpose="Test")
            self.assertEqual(res["status"], "BLOCKED")
            self.assertEqual(res["verification"], "INVALID_DESTINATION_FORMAT")

        # 2. TwiML XML escaping and provider acceptance (201 response -> PROVIDER_ACCEPTED)
        os.environ["TWILIO_ACCOUNT_SID"] = "AC_test_account_sid_1234"
        os.environ["TWILIO_AUTH_TOKEN"] = "mock_auth_token_secret"
        os.environ["TWILIO_CALLER_NUMBER"] = "+15551234567"

        try:
            op_call_token = issue_scoped_authority_token(
                principal_id="call_supervisor",
                role="LOCAL_TEST_ADMIN",
                action="TELEPHONY_CALL",
                target="+15559876543"
            )

            with patch("httpx.post") as mock_post:
                mock_response = MagicMock()
                mock_response.status_code = 201
                mock_response.json.return_value = {
                    "sid": "CA_twilio_mock_call_sid_12345",
                    "status": "queued"
                }
                mock_post.return_value = mock_response

                adversarial_purpose = '<Say voice="man">Evil Injected TwiML & "Breakout"</Say>'
                call_res = CallingAdapter.initiate_call(
                    target_number="+15559876543",
                    purpose=adversarial_purpose,
                    operator_approval_token=op_call_token
                )

                self.assertEqual(call_res["status"], "PROVIDER_ACCEPTED")
                self.assertEqual(call_res["verification"], "TWILIO_CALL_SID_VERIFIED")
                self.assertEqual(call_res["call_sid"], "CA_twilio_mock_call_sid_12345")
                self.assertIn("delivery_note", call_res)

                mock_post.assert_called_once()
                call_kwargs = mock_post.call_args[1]
                data_sent = call_kwargs.get("data", {})
                twiml_sent = data_sent.get("Twiml", "")
                self.assertNotIn('<Say voice="man">', twiml_sent)
                self.assertIn("&lt;Say voice=&quot;man&quot;&gt;", twiml_sent)
                self.assertIn("&amp;", twiml_sent)

            # 3. Provider Webhook Lifecycle updates
            lifecycle_in_progress = CallingAdapter.record_provider_lifecycle_event(
                "CA_twilio_mock_call_sid_12345",
                twilio_status="in-progress"
            )
            self.assertEqual(lifecycle_in_progress["status"], "IN_PROGRESS")
            self.assertEqual(lifecycle_in_progress["verification"], "TWILIO_WEBHOOK_LIFECYCLE_VERIFIED")

            lifecycle_completed = CallingAdapter.record_provider_lifecycle_event(
                "CA_twilio_mock_call_sid_12345",
                twilio_status="completed",
                duration=48
            )
            self.assertEqual(lifecycle_completed["status"], "COMPLETED")
            self.assertEqual(CallingAdapter._ACTIVE_CALLS["CA_twilio_mock_call_sid_12345"]["duration"], 48)

        finally:
            os.environ.pop("TWILIO_ACCOUNT_SID", None)
            os.environ.pop("TWILIO_AUTH_TOKEN", None)
            os.environ.pop("TWILIO_CALLER_NUMBER", None)

        print("[M5-TEST 17 PASS] Calling E.164 validation, TwiML XML entity escaping, provider acceptance, and webhook lifecycle verified.")

    # =========================================================================
    # 17. Issue #12 P1.4: Scoped Authority Tokens, Action/Target Confinement & Replay Defense
    # =========================================================================
    def test_18_scoped_authority_token_boundaries_and_replay_defense(self):
        """P1.4 Token Confinement: Verifies action and target scoping and single-use replay prevention."""
        reset_consumed_nonces_for_test()

        # 1. Token issued specifically for TELEPHONY_CALL to target +15551234567
        tok = issue_scoped_authority_token(
            principal_id="supervisor_scoped",
            role="SUPERVISOR",
            action="TELEPHONY_CALL",
            target="+15551234567"
        )

        # Action mismatch check
        check_action_mismatch = verify_scoped_authority_token(
            tok,
            required_action="EMAIL_DISPATCH",
            required_target="+15551234567",
            consume=False
        )
        self.assertFalse(check_action_mismatch["valid"])
        self.assertEqual(check_action_mismatch["reason"], "SCOPE_ACTION_MISMATCH")

        # Target mismatch check
        check_target_mismatch = verify_scoped_authority_token(
            tok,
            required_action="TELEPHONY_CALL",
            required_target="+15559999999",
            consume=False
        )
        self.assertFalse(check_target_mismatch["valid"])
        self.assertEqual(check_target_mismatch["reason"], "SCOPE_TARGET_MISMATCH")

        # Valid presentation consumes the single-use nonce
        check_valid = verify_scoped_authority_token(
            tok,
            required_action="TELEPHONY_CALL",
            required_target="+15551234567",
            consume=True
        )
        self.assertTrue(check_valid["valid"])
        self.assertEqual(check_valid["reason"], "VALID")

        # Replay attack with same consumed token is strictly rejected
        check_replay = verify_scoped_authority_token(
            tok,
            required_action="TELEPHONY_CALL",
            required_target="+15551234567",
            consume=True
        )
        self.assertFalse(check_replay["valid"])
        self.assertEqual(check_replay["reason"], "TOKEN_REPLAY_DETECTED")

        print("[M5-TEST 18 PASS] Scoped authority token action/target bounds and single-use replay protection verified.")


if __name__ == "__main__":
    unittest.main()
