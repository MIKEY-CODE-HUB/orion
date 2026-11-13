#!/usr/bin/env python3
"""
ORION Capability Registry & Manager
Maintains an accurate, continuously updated understanding of all ORION capabilities,
tools, integrations, permissions, operational health, and limitations.

States:
- AVAILABLE: Implemented and fully operational.
- DEGRADED: Operational, but with known issues or running on fallback.
- UNAVAILABLE: Temporarily inaccessible (service down or blocked).
- NOT_IMPLEMENTED: Not built yet (cataloged for honest conversational handling).
- PERMISSION_REQUIRED: Requires user authorization before execution.
- CONFIGURATION_REQUIRED: Missing setup, credentials, or environment keys.
- DISABLED: Intentionally switched off.
"""
import os
import sys
import json
import time
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, asdict, field
from typing import Dict, List, Optional, Any

STATE_DIR = Path.home() / ".openjarvis/.state"
REGISTRY_FILE = STATE_DIR / "capability_registry.json"
FALLBACK_FILE = Path("/tmp/orion_capabilities.json")

class CapabilityStatus:
    AVAILABLE = "AVAILABLE"
    DEGRADED = "DEGRADED"
    UNAVAILABLE = "UNAVAILABLE"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    PERMISSION_REQUIRED = "PERMISSION_REQUIRED"
    CONFIGURATION_REQUIRED = "CONFIGURATION_REQUIRED"
    DISABLED = "DISABLED"

class SecurityLevel:
    ROUTINE = "ROUTINE"
    SENSITIVE = "SENSITIVE"
    CRITICAL = "CRITICAL"

class CapabilityCategory:
    VOICE = "Voice"
    INTELLIGENCE = "Intelligence"
    MACOS_CONTROL = "macOS Control"
    FILESYSTEM = "Filesystem"
    DEVELOPMENT = "Development"
    REMOTE = "Remote"
    SECURITY = "Security"
    MEMORY = "Memory"
    AUTOMATION = "Automation"
    INTEGRATIONS = "Integrations"

@dataclass
class Capability:
    id: str
    name: str
    description: str
    category: str
    status: str
    security_level: str
    tools_required: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    permissions_required: List[str] = field(default_factory=list)
    reliability_score: float = 1.0
    last_successful_test: Optional[str] = None
    known_limitations: str = ""
    supported_inputs: List[str] = field(default_factory=list)
    expected_outputs: List[str] = field(default_factory=list)
    failure_history: List[Dict[str, Any]] = field(default_factory=list)
    verification_method: str = "functional_probe"

class CapabilityRegistry:
    def __init__(self):
        self._capabilities: Dict[str, Capability] = {}
        self._initialize_default_registry()
        self.load()

    def _initialize_default_registry(self):
        """Pre-populate complete catalog of ORION capabilities."""
        caps = [
            # --- VOICE ---
            Capability(
                id="voice_interaction",
                name="Continuous Voice Assistant",
                description="Natural voice listener with acoustic echo cancellation, wake phrases, and standby states.",
                category=CapabilityCategory.VOICE,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["sounddevice", "speech_recognition", "CoreAudio"],
                dependencies=["numpy", "sounddevice", "SpeechRecognition"],
                permissions_required=["kTCCServiceMicrophone"],
                reliability_score=0.98,
                known_limitations="Requires active terminal or LaunchAgent with macOS Microphone permission.",
                supported_inputs=["Voice speech in en-IN, en-US, Hinglish"],
                expected_outputs=["Spoken voice response and state transitions"],
                verification_method="coreaudio_stream_probe"
            ),
            Capability(
                id="voice_biometrics",
                name="Acoustic Voice Biometrics",
                description="Speaker pitch and F0 harmonic feature extraction to verify Sir's voice signature.",
                category=CapabilityCategory.VOICE,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["scipy", "numpy"],
                dependencies=["numpy", "scipy"],
                permissions_required=[],
                reliability_score=0.95,
                known_limitations="High background noise can degrade pitch estimation accuracy.",
                supported_inputs=["PCM audio stream"],
                expected_outputs=["Pitch F0 frequency and speaker confidence score"],
                verification_method="pitch_extraction_probe"
            ),
            Capability(
                id="tts_speech",
                name="ElevenLabs & Native Speech Synthesis",
                description="Natural vocal delivery using ElevenLabs George voice with seamless fallback to macOS say.",
                category=CapabilityCategory.VOICE,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["afplay", "say", "curl"],
                dependencies=["httpx", "elevenlabs"],
                permissions_required=[],
                reliability_score=0.99,
                known_limitations="ElevenLabs requires network and API quota; falls back to offline macOS say.",
                supported_inputs=["Text string to speak"],
                expected_outputs=["Audio playback through system speakers"],
                verification_method="afplay_or_say_probe"
            ),

            # --- INTELLIGENCE ---
            Capability(
                id="conversational_intelligence",
                name="Conversational Intelligence & Hinglish",
                description="JARVIS-inspired multi-turn conversational reasoning, context resolution, and Hindi/Hinglish understanding.",
                category=CapabilityCategory.INTELLIGENCE,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["orion_session", "ollama"],
                dependencies=["orion_session"],
                permissions_required=[],
                reliability_score=0.99,
                known_limitations="Requires rolling session context cache.",
                supported_inputs=["English, Hindi, Hinglish natural utterances"],
                expected_outputs=["Conversational response in matching language and tone"],
                verification_method="session_context_probe"
            ),
            Capability(
                id="research_dossier",
                name="Autonomous Research Dossier",
                description="Generates exhaustive, technical research dossiers formatted in GitHub Markdown and opens them on screen.",
                category=CapabilityCategory.INTELLIGENCE,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.SENSITIVE,
                tools_required=["ollama", "open"],
                dependencies=["ollama"],
                permissions_required=["filesystem.write"],
                reliability_score=0.96,
                known_limitations="Requires running Ollama instance with qwen3.5 model.",
                supported_inputs=["Research topic name"],
                expected_outputs=["Markdown dossier file verified on disk >200 bytes"],
                verification_method="dossier_disk_probe"
            ),
            Capability(
                id="self_diagnostics",
                name="Self-Awareness & Diagnostic Engine",
                description="Introspects system health, permissions, active tasks, failure logs, and operational boundaries.",
                category=CapabilityCategory.INTELLIGENCE,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["psutil", "system_profiler"],
                dependencies=[],
                permissions_required=[],
                reliability_score=1.0,
                known_limitations="Zero hallucination boundary: distinguishes confirmed facts from hypotheses.",
                supported_inputs=["Diagnostic queries and health check triggers"],
                expected_outputs=["Structured diagnostic reports with root causes and remediation"],
                verification_method="self_introspection_probe"
            ),

            # --- MACOS CONTROL ---
            Capability(
                id="screen_lock",
                name="Instant Display & Screen Lock",
                description="Secures Mac screen instantly via System Events shortcut and display sleep.",
                category=CapabilityCategory.MACOS_CONTROL,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.CRITICAL,
                tools_required=["osascript", "pmset"],
                dependencies=[],
                permissions_required=["macos.screen_lock", "kTCCServiceAccessibility"],
                reliability_score=1.0,
                known_limitations="Requires System Events accessibility permission.",
                supported_inputs=["Lock directives"],
                expected_outputs=["Screen locked and displays secured"],
                verification_method="osascript_keystroke_probe"
            ),
            Capability(
                id="app_management",
                name="Application Lifecycle Control",
                description="Launches, switches, and terminates macOS desktop applications (VS Code, WhatsApp, Slack, Safari).",
                category=CapabilityCategory.MACOS_CONTROL,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.SENSITIVE,
                tools_required=["open", "osascript"],
                dependencies=[],
                permissions_required=["macos.launch_app"],
                reliability_score=0.98,
                known_limitations="Application bundle must be installed on the Mac.",
                supported_inputs=["Application name and action (open/quit)"],
                expected_outputs=["Target application process state updated"],
                verification_method="open_app_probe"
            ),
            Capability(
                id="browser_navigation",
                name="Browser & Web Navigation",
                description="Navigates default browser to target websites, search queries, and URLs.",
                category=CapabilityCategory.MACOS_CONTROL,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["open"],
                dependencies=[],
                permissions_required=[],
                reliability_score=1.0,
                known_limitations="Requires default browser configured in macOS.",
                supported_inputs=["URL or search query"],
                expected_outputs=["Browser window opened to requested URL"],
                verification_method="url_dispatch_probe"
            ),
            Capability(
                id="youtube_playback",
                name="YouTube Direct Video Playback",
                description="Searches YouTube for videos and immediately launches playback.",
                category=CapabilityCategory.MACOS_CONTROL,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["urllib", "open"],
                dependencies=[],
                permissions_required=[],
                reliability_score=0.95,
                known_limitations="Requires network access to YouTube search endpoint.",
                supported_inputs=["Song or video query string"],
                expected_outputs=["YouTube watch URL launched"],
                verification_method="youtube_url_probe"
            ),
            Capability(
                id="media_control",
                name="System Media Play/Pause",
                description="Dispatches global media key events to play or pause current media playback.",
                category=CapabilityCategory.MACOS_CONTROL,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["osascript"],
                dependencies=[],
                permissions_required=["kTCCServiceAccessibility"],
                reliability_score=0.97,
                known_limitations="Requires active media player responding to media keys.",
                supported_inputs=["Toggle play/pause command"],
                expected_outputs=["Media playback toggled"],
                verification_method="media_key_probe"
            ),

            # --- FILESYSTEM ---
            Capability(
                id="downloads_organization",
                name="Downloads Filesystem Organizer",
                description="Audits ~/Downloads, identifies duplicates by hash, groups by category, and creates undo manifests.",
                category=CapabilityCategory.FILESYSTEM,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.SENSITIVE,
                tools_required=["shutil", "hashlib"],
                dependencies=[],
                permissions_required=["filesystem.downloads"],
                reliability_score=0.99,
                known_limitations="Operates strictly inside ~/Downloads directory.",
                supported_inputs=["Audit or organize instruction"],
                expected_outputs=["Structured manifest and organized directories"],
                verification_method="downloads_manifest_probe"
            ),
            Capability(
                id="inspect_project_folder",
                name="Policy-Bound Folder Inspector",
                description="Performs read-only inspection of approved folders, emitting typed execution receipts and verified observations.",
                category=CapabilityCategory.FILESYSTEM,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["os.scandir", "hashlib", "git"],
                dependencies=["filesystem_policy", "folder_inspector"],
                permissions_required=["workspace.read"],
                reliability_score=1.0,
                known_limitations="Operates strictly within policy-approved directory roots.",
                supported_inputs=["Target folder path, max_depth, include_hidden flag"],
                expected_outputs=["Typed FolderInspectionReceipt with verified on-disk entries and observation fingerprint"],
                verification_method="disk_observation_probe"
            ),

            # --- DEVELOPMENT ---
            Capability(
                id="project_inspection",
                name="Multi-Project Workspace Inspector",
                description="Analyzes registered project workspaces, dependency stack, module layout, and Git telemetry.",
                category=CapabilityCategory.DEVELOPMENT,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["git", "json", "persistent_memory"],
                dependencies=["persistent_memory", "project_manager"],
                permissions_required=["workspace.read"],
                reliability_score=0.98,
                known_limitations="Requires project directory to be accessible in registered workspaces.",
                supported_inputs=["Project name or active workspace query"],
                expected_outputs=["Workspace path, branch, commit history, and architectural status summary"],
                verification_method="workspace_git_probe"
            ),
            Capability(
                id="github_integration",
                name="GitHub Repository Manager",
                description="Interfaces with GitHub API to list repos, inspect pull requests, and invite collaborators.",
                category=CapabilityCategory.DEVELOPMENT,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.SENSITIVE,
                tools_required=["gh", "curl", "httpx"],
                dependencies=["httpx"],
                permissions_required=["github.token"],
                reliability_score=0.95,
                known_limitations="Requires valid GITHUB_TOKEN or gh CLI auth.",
                supported_inputs=["Repo name, collaborator username"],
                expected_outputs=["GitHub API results or invitations sent"],
                verification_method="github_api_probe"
            ),

            # --- REMOTE ---
            Capability(
                id="telegram_remote",
                name="Telegram Remote Command Centre",
                description="Secure outbound polling Telegram bot for remote voice, text commands, and file downloads.",
                category=CapabilityCategory.REMOTE,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.CRITICAL,
                tools_required=["python-telegram-bot", "httpx"],
                dependencies=["telegram"],
                permissions_required=["telegram.bot_token"],
                reliability_score=0.97,
                known_limitations="Restricted strictly to Sir's authorized Telegram chat ID.",
                supported_inputs=["Telegram text, voice message, document uploads"],
                expected_outputs=["Action execution and remote status reporting"],
                verification_method="telegram_api_probe"
            ),

            # --- SECURITY ---
            Capability(
                id="security_guardian",
                name="Hardware Security Guardian",
                description="Native Mach-O background daemon monitoring screen unlocks, Touch ID SEP vs password forensics.",
                category=CapabilityCategory.SECURITY,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.CRITICAL,
                tools_required=["security_guardian", "log"],
                dependencies=[],
                permissions_required=["system.log_read"],
                reliability_score=0.99,
                known_limitations="Inspects unified log stream coreauthd verifySEP events.",
                supported_inputs=["Darwin notification unlock events"],
                expected_outputs=["Real-time 2-factor Telegram alerts on password unlock"],
                verification_method="guardian_binary_probe"
            ),
            Capability(
                id="security_audit",
                name="Immutable Security Audit Log",
                description="Structured JSONL audit log of security events, privilege checks, and authorization results.",
                category=CapabilityCategory.SECURITY,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["json"],
                dependencies=[],
                permissions_required=[],
                reliability_score=1.0,
                known_limitations="Zero sensitive credential logging policy.",
                supported_inputs=["Security and authorization events"],
                expected_outputs=["Appended entry in security_audit.jsonl"],
                verification_method="audit_log_probe"
            ),

            # --- MEMORY ---
            Capability(
                id="persistent_memory",
                name="SQLite Relational Memory Engine",
                description="Long-term episodic and declarative memory engine storing facts, projects, checkpoints, and preferences.",
                category=CapabilityCategory.MEMORY,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["sqlite3"],
                dependencies=[],
                permissions_required=[],
                reliability_score=1.0,
                known_limitations="Local SQLite database file at ~/.openjarvis/.state/orion_memory.db.",
                supported_inputs=["Fact key/value, project metadata, memory queries"],
                expected_outputs=["Persisted memory rows and structured recall"],
                verification_method="sqlite_crud_probe"
            ),

            # --- AUTOMATION ---
            Capability(
                id="daily_accomplishments",
                name="Daily Accomplishment Synthesizer",
                description="Aggregates Git commits across projects, research dossiers generated, and security incidents for the day.",
                category=CapabilityCategory.AUTOMATION,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["git", "sqlite3"],
                dependencies=[],
                permissions_required=[],
                reliability_score=0.98,
                known_limitations="Aggregates data generated within current calendar day.",
                supported_inputs=["Accomplishment query"],
                expected_outputs=["Daily executive dossier summary"],
                verification_method="accomplishments_probe"
            ),
            Capability(
                id="daily_briefing",
                name="Executive Morning Briefing",
                description="Synthesizes calendar, weather, system health, and battery telemetry into daily focus digest.",
                category=CapabilityCategory.AUTOMATION,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["pmset", "osascript"],
                dependencies=[],
                permissions_required=[],
                reliability_score=0.97,
                known_limitations="Runs on morning schedule or manual voice request.",
                supported_inputs=["Briefing request"],
                expected_outputs=["Structured morning audio/text briefing"],
                verification_method="briefing_probe"
            ),

            # --- INTEGRATIONS & AGENTIC EXTENSIONS ---
            Capability(
                id="antigravity_delegate",
                name="Antigravity CLI Delegation Bridge",
                description="Delegates autonomous software engineering tasks (scaffolding, refactoring, test suites) to Antigravity CLI.",
                category=CapabilityCategory.DEVELOPMENT,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.SENSITIVE,
                tools_required=["agy"],
                dependencies=["antigravity_bridge"],
                permissions_required=["agent.delegate"],
                reliability_score=0.98,
                known_limitations="Requires Antigravity CLI binary at /Users/mikey/.local/bin/agy.",
                supported_inputs=["Software engineering goal or refactoring prompt"],
                expected_outputs=["Engineered code artifacts and execution logs"],
                verification_method="antigravity_binary_probe"
            ),
            Capability(
                id="web_search",
                name="Real-Time Web Search & Source Citations",
                description="Queries live search engines, extracts clean target URLs, and compiles cited references.",
                category=CapabilityCategory.INTELLIGENCE,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["urllib", "web_researcher"],
                dependencies=["web_researcher"],
                permissions_required=[],
                reliability_score=0.99,
                known_limitations="Operates with live network connection.",
                supported_inputs=["Search query string"],
                expected_outputs=["Structured source titles and URLs"],
                verification_method="web_search_probe"
            ),

            # --- EXPLICITLY NOT IMPLEMENTED / FORBIDDEN CAPABILITIES ---
            Capability(
                id="playlist_modification",
                name="Spotify Playlist Modification",
                description="Create, reorder, or delete custom tracks in Spotify playlists.",
                category=CapabilityCategory.MACOS_CONTROL,
                status=CapabilityStatus.NOT_IMPLEMENTED,
                security_level=SecurityLevel.SENSITIVE,
                tools_required=["spotify_web_api"],
                dependencies=[],
                permissions_required=["spotify.user_library_modify"],
                reliability_score=0.0,
                known_limitations="Not implemented. Only global playback (play, pause, next) is supported.",
                supported_inputs=["Playlist edit commands"],
                expected_outputs=["Honest decline and backlog registration"],
                verification_method="not_implemented"
            ),
            Capability(
                id="arbitrary_remote_shell",
                name="Arbitrary Remote Shell Execution",
                description="Execute untrusted, arbitrary root/bash commands remotely via Telegram.",
                category=CapabilityCategory.SECURITY,
                status=CapabilityStatus.DISABLED,
                security_level=SecurityLevel.CRITICAL,
                tools_required=[],
                dependencies=[],
                permissions_required=["root"],
                reliability_score=0.0,
                known_limitations="Permanently disabled by ORION Security Threat Model to prevent remote code injection.",
                supported_inputs=[],
                expected_outputs=["Security rejection alert"],
                verification_method="disabled_guard"
            ),
            Capability(
                id="camera_surveillance",
                name="Covert Camera Video Surveillance",
                description="Secret background video recording from FaceTime camera.",
                category=CapabilityCategory.SECURITY,
                status=CapabilityStatus.DISABLED,
                security_level=SecurityLevel.CRITICAL,
                tools_required=[],
                dependencies=[],
                permissions_required=["kTCCServiceCamera"],
                reliability_score=0.0,
                known_limitations="Permanently disabled. ORION does not perform covert camera recording.",
                supported_inputs=[],
                expected_outputs=["Privacy rejection"],
                verification_method="disabled_guard"
            ),
            # --- M5 PERSONAL ASSISTANT CAPABILITIES ---
            Capability(
                id="macos_automation",
                name="Secure macOS Application & Browser Automation",
                description="Policy-bounded launch of allowlisted macOS applications and safe browser URLs.",
                category=CapabilityCategory.MACOS_CONTROL,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["/usr/bin/open", "AppLauncher"],
                dependencies=["personal_assistant"],
                permissions_required=[],
                reliability_score=1.0,
                known_limitations="Strict allowlist only; arbitrary binaries and shell metacharacters rejected.",
                supported_inputs=["Application names (Safari, Notes, Code, etc.)", "http/https URLs"],
                expected_outputs=["ActionReceipt with verification and reversion commands"],
                verification_method="process_or_url_dispatch"
            ),
            Capability(
                id="contacts_management",
                name="Contact Directory & Query Adapter",
                description="Local SQLite contact directory with search by name, email, phone, and role.",
                category=CapabilityCategory.INTEGRATIONS,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["sqlite3", "ContactsStore"],
                dependencies=["personal_assistant"],
                permissions_required=[],
                reliability_score=1.0,
                known_limitations="Stores contacts locally in ~/.openjarvis/.state/contacts.db.",
                supported_inputs=["Contact search queries (name, role, email)"],
                expected_outputs=["Matching contact records"],
                verification_method="sqlite_query"
            ),
            Capability(
                id="calendar_drafting",
                name="Draft-First Calendar Scheduler",
                description="Read calendar events and stage draft mutations requiring explicit cryptographic confirmation.",
                category=CapabilityCategory.INTEGRATIONS,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.SENSITIVE,
                tools_required=["sqlite3", "CalendarStore"],
                dependencies=["personal_assistant"],
                permissions_required=["user_confirmation_token"],
                reliability_score=1.0,
                known_limitations="Zero silent creates; requires confirmation token to commit events.",
                supported_inputs=["Event title, start time, end time, location"],
                expected_outputs=["Event draft with confirmation token or committed receipt"],
                verification_method="token_verification"
            ),
            Capability(
                id="email_drafting",
                name="Scoped Email Dispatcher",
                description="Draft email messages and dispatch upon human confirmation; reports BLOCKED if unconfigured.",
                category=CapabilityCategory.INTEGRATIONS,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.SENSITIVE,
                tools_required=["sqlite3", "EmailDraftStore"],
                dependencies=["personal_assistant"],
                permissions_required=["user_confirmation_token"],
                reliability_score=0.95,
                known_limitations="Requires SMTP or Google credentials for live dispatch; otherwise truthfully BLOCKED.",
                supported_inputs=["Recipient, subject, body text"],
                expected_outputs=["Email draft receipt with confirmation token"],
                verification_method="token_verification"
            ),
            Capability(
                id="calling_adapter",
                name="Compliant VoIP Telephony Engine",
                description="Autonomous phone caller with transparent AI self-identification, consent gating, and safe refusal.",
                category=CapabilityCategory.REMOTE,
                status=CapabilityStatus.CONFIGURATION_REQUIRED,
                security_level=SecurityLevel.CRITICAL,
                tools_required=["Twilio/SIP VoIP", "CallingAdapter"],
                dependencies=["personal_assistant"],
                permissions_required=["TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN"],
                reliability_score=0.9,
                known_limitations="macOS iPhone Continuity does not provide raw cellular audio streaming; VoIP credentials required.",
                supported_inputs=["Target phone number, call purpose, recipient responses"],
                expected_outputs=["Call lifecycle state machine: QUEUED -> RINGING -> AI_DISCLOSURE -> IN_PROGRESS -> COMPLETED/REFUSED"],
                verification_method="voip_state_machine"
            ),
            Capability(
                id="durable_reminders",
                name="Idempotent Durable Reminders & Follow-ups",
                description="Persistent SQLite scheduled reminders with idempotency keys and restart recovery.",
                category=CapabilityCategory.AUTOMATION,
                status=CapabilityStatus.AVAILABLE,
                security_level=SecurityLevel.ROUTINE,
                tools_required=["sqlite3", "DurableReminderEngine"],
                dependencies=["personal_assistant"],
                permissions_required=[],
                reliability_score=1.0,
                known_limitations="macOS halts user-space execution when asleep; reconciled on system wake/restart.",
                supported_inputs=["Reminder title, scheduled epoch timestamp, idempotency key"],
                expected_outputs=["Persisted reminder record and fired receipts"],
                verification_method="idempotent_reconciliation"
            )
        ]
        for cap in caps:
            self._capabilities[cap.id] = cap

    def load(self):
        """Load persistent status updates from disk."""
        target = REGISTRY_FILE if REGISTRY_FILE.exists() else (FALLBACK_FILE if FALLBACK_FILE.exists() else None)
        if not target:
            return
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            for cap_id, d in data.items():
                if cap_id in self._capabilities:
                    self._capabilities[cap_id].status = d.get("status", self._capabilities[cap_id].status)
                    self._capabilities[cap_id].reliability_score = d.get("reliability_score", self._capabilities[cap_id].reliability_score)
                    self._capabilities[cap_id].last_successful_test = d.get("last_successful_test", self._capabilities[cap_id].last_successful_test)
                    self._capabilities[cap_id].failure_history = d.get("failure_history", self._capabilities[cap_id].failure_history)
        except Exception:
            pass

    def save(self):
        """Persist registry to disk."""
        data = {cid: asdict(cap) for cid, cap in self._capabilities.items()}
        try:
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            REGISTRY_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except (PermissionError, OSError):
            FALLBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
            FALLBACK_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def get(self, cap_id: str) -> Optional[Capability]:
        if cap_id == "zenith_inspection":
            return self._capabilities.get("project_inspection")
        return self._capabilities.get(cap_id)

    def list(self, category: Optional[str] = None, status: Optional[str] = None) -> List[Capability]:
        result = list(self._capabilities.values())
        if category:
            result = [c for c in result if c.category.lower() == category.lower()]
        if status:
            result = [c for c in result if c.status.upper() == status.upper()]
        return result

    def update_status(self, cap_id: str, status: str, error: Optional[str] = None):
        """Update live status of a capability."""
        if cap_id not in self._capabilities:
            return
        cap = self._capabilities[cap_id]
        cap.status = status
        if error:
            self.record_failure(cap_id, error)
        else:
            self.save()

    def record_success(self, cap_id: str):
        if cap_id not in self._capabilities:
            return
        cap = self._capabilities[cap_id]
        cap.last_successful_test = datetime.now().isoformat()
        cap.status = CapabilityStatus.AVAILABLE
        # Nudge reliability score up
        cap.reliability_score = min(1.0, cap.reliability_score * 0.95 + 0.05)
        self.save()

    def record_failure(self, cap_id: str, error: str):
        if cap_id not in self._capabilities:
            return
        cap = self._capabilities[cap_id]
        entry = {
            "timestamp": datetime.now().isoformat(),
            "error": str(error)
        }
        cap.failure_history.append(entry)
        if len(cap.failure_history) > 10:
            cap.failure_history = cap.failure_history[-10:]
        cap.reliability_score = max(0.1, cap.reliability_score * 0.85)
        self.save()

    def export_summary(self) -> Dict[str, Any]:
        """Generate structured capability matrix for diagnostics and dashboard."""
        counts = {
            CapabilityStatus.AVAILABLE: 0,
            CapabilityStatus.DEGRADED: 0,
            CapabilityStatus.UNAVAILABLE: 0,
            CapabilityStatus.NOT_IMPLEMENTED: 0,
            CapabilityStatus.PERMISSION_REQUIRED: 0,
            CapabilityStatus.CONFIGURATION_REQUIRED: 0,
            CapabilityStatus.DISABLED: 0
        }
        by_category: Dict[str, List[Dict[str, Any]]] = {}
        for cap in self._capabilities.values():
            counts[cap.status] = counts.get(cap.status, 0) + 1
            cat = cap.category
            if cat not in by_category:
                by_category[cat] = []
            by_category[cat].append({
                "id": cap.id,
                "name": cap.name,
                "status": cap.status,
                "security_level": cap.security_level,
                "reliability": round(cap.reliability_score, 2),
                "last_test": cap.last_successful_test,
                "limitations": cap.known_limitations
            })

        return {
            "total_capabilities": len(self._capabilities),
            "counts": counts,
            "operational_count": counts[CapabilityStatus.AVAILABLE] + counts[CapabilityStatus.DEGRADED],
            "by_category": by_category
        }

# Global Singleton Instance
registry = CapabilityRegistry()
