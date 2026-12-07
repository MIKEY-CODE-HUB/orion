#!/usr/bin/env python3
"""
ORION Conversational Session & Context Manager
Maintains multi-turn conversational history, contextual references (its, that one, previous),
dynamic language detection (English/Hinglish/Hindi), and distinct session states.
"""
import os
import re
import json
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

STATE_DIR = Path.home() / ".openjarvis/.state"
DEFAULT_SESSION_FILE = STATE_DIR / "active_session.json"
FALLBACK_SESSION_FILE = Path("/tmp/orion_active_session.json")
_ACTIVE_SESSION_FILE = None

def get_session_file():
    global _ACTIVE_SESSION_FILE
    if _ACTIVE_SESSION_FILE:
        return _ACTIVE_SESSION_FILE
    p = Path(os.environ.get("ORION_SESSION_FILE", str(DEFAULT_SESSION_FILE)))
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and not os.access(str(p), os.W_OK):
            raise PermissionError("Session file is read-only")
        if not p.exists() and not os.access(str(p.parent), os.W_OK):
            raise PermissionError("Session dir is read-only")
        with open(p, "a") as f:
            pass
        _ACTIVE_SESSION_FILE = p
    except Exception:
        _ACTIVE_SESSION_FILE = FALLBACK_SESSION_FILE
    return _ACTIVE_SESSION_FILE

@dataclass(frozen=True)
class AssistantSession:
    """Durable conversation coordinates. Principal comes from the channel adapter."""

    principal: str
    project: str
    session_id: str

    def coordinates(self) -> tuple[str, str, str]:
        return self.principal, self.project, self.session_id


class SessionState:
    STANDBY = "STANDBY"
    ACTIVE_CONVERSATION = "ACTIVE_CONVERSATION"
    MUTED = "MUTED"
    TEMPORARILY_PAUSED = "TEMPORARILY_PAUSED"
    EMERGENCY_STOP = "EMERGENCY_STOP"

# Common Hindi / Hinglish keywords in Roman script
HINGLISH_KEYWORDS = {
    "aaj", "kal", "kaam", "hai", "hain", "karun", "karein", "karna", "karo", "kardo",
    "batao", "bataiye", "theek", "thik", "pehle", "kya", "kyu", "kyun", "kaunsa", "kaunsi",
    "sabse", "mera", "meri", "mere", "mujhe", "tum", "tumhe", "aap", "hum", "yeh", "woh",
    "kuchh", "kuch", "nahi", "nahin", "raha", "rahe", "rahi", "chal", "shuru", "abhi",
    "kahan", "kaise", "dekho", "samjho", "zara", "baat", "yaar", "bhai", "shukriya"
}

def detect_language(text):
    """Detect language using central language intelligence subsystem."""
    try:
        import language_intelligence
        res = language_intelligence.detect_language(text)
        return res.language
    except Exception:
        if not text:
            return "english"
        if re.search(r"[\u0900-\u097F]", text):
            return "hindi_devanagari"
        words = set(re.findall(r"\b[a-zA-Z]+\b", text.lower()))
        matches = words.intersection(HINGLISH_KEYWORDS)
        if len(matches) >= 1 or any(w in text.lower() for w in ["kaise ho", "kya haal", "kaam pending", "karna hai", "kar do", "bata do"]):
            return "hinglish"
        return "english"

def get_time_based_greeting(language=None):
    """Determine dynamic greeting based on actual local Mac time and active language preference."""
    if language is None:
        try:
            import language_intelligence
            prefs = language_intelligence.language_policy.get_preferences()
            language = prefs.current_session_language or prefs.default_language
        except Exception:
            language = "hinglish"

    now = datetime.now()
    hour = now.hour

    if language == "hinglish":
        if 5 <= hour < 12:
            return "Good morning, Sir. ORION online hai. Ready to get started?"
        elif 12 <= hour < 17:
            return "Good afternoon, Sir. Kaise hain aap? Kaam shuru karein?"
        elif 17 <= hour < 21:
            return "Good evening, Sir. Aaj ka din kaisa raha?"
        else:
            return "Still up, Sir? ORION online hai. Kaise help kar sakta hoon?"
    elif language == "spanish":
        return "Hola Señor, todos los sistemas están en línea y operativos. ¿Cómo puedo ayudarle hoy?"
    elif language == "french":
        return "Bonjour Monsieur, tous les systèmes sont en ligne. Comment puis-je vous aider aujourd'hui ?"
    elif language == "german":
        return "Guten Tag, Herr Mikey. Alle Systeme laufen einwandfrei. Wie kann ich Ihnen helfen?"
    elif language == "hindi_devanagari":
        return "नमस्ते सर, ओरियन ऑनलाइन है। मैं आपकी क्या सहायता कर सकता हूँ?"

    # Standard English
    if 5 <= hour < 12:
        return "Good morning, sir. ORION is online. Ready to get started?"
    elif 12 <= hour < 17:
        return "Good afternoon, sir. How is your day going?"
    elif 17 <= hour < 21:
        return "Good evening, sir. What have you been working on?"
    else:
        # Late night: 9:00 PM - 4:59 AM
        return "Still up, sir? ORION is online. How can I help?"

def normalize_speech(text):
    """Normalize colloquial speech and expand contractions for robust pattern matching."""
    if not text:
        return ""
    t = text.lower()
    t = t.replace("we're", "we are").replace("we’re", "we are")
    t = t.replace("i'm", "i am").replace("i’m", "i am")
    t = t.replace("that's", "that is").replace("that’s", "that is")
    t = re.sub(r"\bwere\b", "we are", t)
    t = re.sub(r"\bim\b", "i am", t)
    t = re.sub(r"\bthats\b", "that is", t)
    t = re.sub(r"[^\w\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t

def is_wake_phrase(text):
    """
    Check if utterance matches explicit activation phrases.
    Supports standard wake phrases plus phonetic aliases transcribed by SpeechRecognition
    under Indian English / Hinglish accents (e.g. 'aryan', 'arian', 'orian', 'oryon', 'o rion').
    """
    if not text:
        return False, ""
    norm = normalize_speech(text)

    orion_aliases = ["orion", "orian", "aryan", "arian", "oryon", "o rion", "ryan", "iron"]

    wake_phrases = [
        "hello orion", "hey orion", "hi orion", "yo orion", "yoo orion", "ok orion", "okay orion",
        "wake up orion", "wake up", "wake orion",
        "sign on orion", "sign on", "sign in orion", "sign in",
        "start listening", "listen to me", "activate orion", "activate",
        "orion utho", "utho orion", "sun rahe ho orion", "sun rahe ho", "suno orion", "sun orion",
        "namaste orion", "kya haal hai orion",
        "hello aryan", "hey aryan", "yo aryan", "yoo aryan", "ok aryan", "wake up aryan",
        "hello orian", "hey orian", "yo orian", "yoo orian", "ok orian"
    ]
    for wp in wake_phrases:
        if wp in norm:
            parts = norm.split(wp, 1)
            remainder = parts[-1].strip()
            return True, remainder

    # Standalone 'orion' or phonetic alias
    if norm in orion_aliases:
        return True, ""

    # Prefix 'orion <remainder>' or phonetic alias
    for alias in orion_aliases:
        if norm.startswith(f"{alias} "):
            return True, norm[len(alias) + 1:].strip()

    return False, ""

def is_standby_command(text):
    """
    Check if utterance matches an explicit directive to return to standby or sign off.
    Handles contractions ('we're done' -> 'we are done'), 'sign off', Hinglish, and polite variations.
    """
    if not text:
        return False
    norm = normalize_speech(text)

    # 1. Clean common vocative tokens
    clean = norm
    for prefix in ["orion ", "hey orion ", "hello orion ", "ok orion ", "yo orion ", "jarvis "]:
        if clean.startswith(prefix):
            clean = clean[len(prefix):].strip()
    for suffix in [" orion", " jarvis"]:
        if clean.endswith(suffix):
            clean = clean[:-len(suffix)].strip()

    standby_patterns = [
        # Done variations
        "we are done for today",
        "we are done today",
        "we are done for now",
        "we are done",
        "we done",
        "i am done for today",
        "i am done",
        "done for now",
        "done for today",
        "done now",
        "finished",
        "that is all",
        "that is it",

        # Sign off variations
        "sign off",
        "signing off",
        "signout",
        "sign out",
        "signing out",
        "log off",
        "logging off",
        "power down",

        # Standby variations
        "go to standby",
        "enter standby",
        "standby mode",
        "standby",
        "stand down",
        "take a rest",
        "take rest",

        # Sleep & Silence variations
        "you can sleep now",
        "go to sleep",
        "sleep now",
        "sleep",
        "goodnight",
        "good night",
        "stop listening",
        "stop talking",
        "be quiet",
        "quiet",
        "silence",
        "shut up",

        # Shut down
        "shut down",
        "shutdown",
        "shutting down",

        # Goodbyes
        "bye",
        "goodbye",
        "see you later",
        "catch you later",

        # Hinglish & Hindi
        "bas aaj ke liye itna hi",
        "aaj ke liye bas",
        "bas itna hi",
        "bas karo",
        "alvida",
        "so jao",
        "band karo",
        "shant ho jao",
        "kaam khatam"
    ]

    for p in standby_patterns:
        if p == clean or p == norm:
            return True
        if f" {p} " in f" {clean} " or clean.startswith(f"{p} ") or clean.endswith(f" {p}"):
            return True
        if f" {p} " in f" {norm} " or norm.startswith(f"{p} ") or norm.endswith(f" {p}"):
            return True

    return False

class ConversationSession:
    def __init__(self):
        self.state = SessionState.STANDBY
        self.history = []
        self.context = {
            "active_project": None,
            "last_topic": None,
            "last_action": None,
            "last_file": None,
            "last_target": None
        }
        self.session_start = time.time()
        self.last_interaction = time.time()
        self.load()

    def load(self):
        try:
            s_file = get_session_file()
            if s_file.exists():
                data = json.loads(s_file.read_text(encoding="utf-8"))
                self.state = data.get("state", SessionState.STANDBY)
                self.history = data.get("history", [])
                self.context = data.get("context", self.context)
                self.session_start = data.get("session_start", time.time())
                self.last_interaction = data.get("last_interaction", time.time())
                # Auto-transition stale active conversation to STANDBY after 5 minutes of inactivity
                if self.state == SessionState.ACTIVE_CONVERSATION:
                    if time.time() - self.last_interaction > 300:
                        self.state = SessionState.STANDBY
                        self.save()
        except Exception:
            pass

    def save(self):
        try:
            s_file = get_session_file()
            s_file.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "state": self.state,
                "history": self.history[-25:],  # Keep rolling last 25 turns
                "context": self.context,
                "session_start": self.session_start,
                "last_interaction": self.last_interaction
            }
            s_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def activate(self):
        """Transition from STANDBY to ACTIVE_CONVERSATION."""
        self.state = SessionState.ACTIVE_CONVERSATION
        self.session_start = time.time()
        self.last_interaction = time.time()
        self.save()
        return get_time_based_greeting()

    def go_standby(self):
        """Transition from ACTIVE_CONVERSATION to STANDBY."""
        self.state = SessionState.STANDBY
        self.last_interaction = time.time()
        self.save()
        return "Understood, Sir. Standing by."

    def add_user_message(self, text):
        lang = detect_language(text)
        self.last_interaction = time.time()
        entry = {
            "role": "user",
            "content": text,
            "timestamp": datetime.now().isoformat(),
            "language": lang
        }
        self.history.append(entry)
        
        # Dynamic context tracking across registered projects
        lower = text.lower()
        try:
            import persistent_memory
            for p in persistent_memory.list_projects():
                p_name = p.get("name", "").lower()
                if p_name and (p_name in lower or f"project {p_name}" in lower):
                    self.context["active_project"] = p["name"]
                    break
        except Exception:
            pass
        
        self.save()
        return entry

    def add_assistant_message(self, text, intent="conversation"):
        entry = {
            "role": "assistant",
            "content": text,
            "timestamp": datetime.now().isoformat(),
            "intent": intent
        }
        self.history.append(entry)
        self.last_interaction = time.time()
        self.save()
        return entry

    def set_active_project(self, project_name):
        """Set the active workspace/project context."""
        self.context["active_project"] = project_name
        self.save()

    def update_context(self, key, value):
        self.context[key] = value
        self.save()

    def resolve_contextual_references(self, text):
        """Resolve pronouns like 'its backend', 'that project', etc."""
        lower = text.lower()
        active_proj = self.context.get("active_project")
        if not active_proj:
            try:
                import persistent_memory
                projs = persistent_memory.list_projects()
                active_proj = projs[0]["name"] if projs else "ORION"
            except Exception:
                active_proj = "ORION"
        
        resolved = text
        if "its backend" in lower or "the backend" in lower:
            resolved = re.sub(r"\b(its|the)\s+backend\b", f"{active_proj} backend", resolved, flags=re.IGNORECASE)
        if "check it" in lower or "open it" in lower:
            resolved = re.sub(r"\b(check|open)\s+it\b", f"\\1 {active_proj}", resolved, flags=re.IGNORECASE)
        return resolved

    def get_recent_history(self, limit=10):
        return self.history[-limit:]

# Singleton session instance
session = ConversationSession()
