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
from datetime import datetime
from pathlib import Path

STATE_DIR = Path.home() / ".openjarvis/.state"
SESSION_FILE = STATE_DIR / "active_session.json"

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
    """Detect whether text is English, Hinglish, or Devanagari Hindi."""
    if not text:
        return "english"
    
    # Check for Devanagari characters
    if re.search(r"[\u0900-\u097F]", text):
        return "hindi_devanagari"
    
    # Check for Romanized Hindi keywords
    words = set(re.findall(r"\b[a-zA-Z]+\b", text.lower()))
    matches = words.intersection(HINGLISH_KEYWORDS)
    if len(matches) >= 1 or any(w in text.lower() for w in ["kaise ho", "kya haal", "kaam pending", "karna hai", "kar do", "bata do"]):
        return "hinglish"
    
    return "english"

def get_time_based_greeting():
    """Determine dynamic greeting based on actual local Mac time."""
    now = datetime.now()
    hour = now.hour
    
    if 5 <= hour < 12:
        return "Good morning, sir. ORION is online. Ready to get started?"
    elif 12 <= hour < 17:
        return "Good afternoon, sir. How is your day going?"
    elif 17 <= hour < 21:
        return "Good evening, sir. What have you been working on?"
    else:
        # Late night: 9:00 PM - 4:59 AM
        return "Still up, sir? ORION is online. How can I help?"

def is_wake_phrase(text):
    """Check if utterance matches explicit activation phrases (Hello Orion, Yo Orion, Orion)."""
    norm = re.sub(r"[^\w\s]", "", text.lower()).strip()
    wake_phrases = ["hello orion", "yo orion", "hey orion", "hi orion", "ok orion", "okay orion"]
    for wp in wake_phrases:
        if wp in norm:
            # Return True and remaining text after wake phrase
            parts = norm.split(wp, 1)
            remainder = parts[-1].strip()
            return True, remainder
    # Also support calling 'orion' directly as standalone or prefix
    if norm == "orion":
        return True, ""
    if norm.startswith("orion "):
        return True, norm[6:].strip()
    return False, ""

def is_standby_command(text):
    """Check if utterance matches an explicit directive to return to standby."""
    norm = re.sub(r"[^\w\s]", "", text.lower()).strip()
    standby_patterns = [
        "be quiet until i call you again",
        "be quiet",
        "were done for now",
        "we are done for now",
        "thats all for now",
        "that is all for now",
        "go to standby",
        "stop listening",
        "you can sleep now",
        "goodnight orion",
        "good night orion",
        "goodnight",
        "sleep now",
        "standby mode",
        "enter standby"
    ]
    return any(p in norm for p in standby_patterns)

class ConversationSession:
    def __init__(self):
        self.state = SessionState.STANDBY
        self.history = []
        self.context = {
            "active_project": "ZENITH",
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
            if SESSION_FILE.exists():
                data = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
                self.state = data.get("state", SessionState.STANDBY)
                self.history = data.get("history", [])
                self.context = data.get("context", self.context)
                self.session_start = data.get("session_start", time.time())
                self.last_interaction = data.get("last_interaction", time.time())
        except Exception:
            pass

    def save(self):
        try:
            SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "state": self.state,
                "history": self.history[-25:],  # Keep rolling last 25 turns
                "context": self.context,
                "session_start": self.session_start,
                "last_interaction": self.last_interaction
            }
            SESSION_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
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
        return "Understood, sir. I'll remain on standby until you call me again."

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
        
        # Context tracking heuristics
        lower = text.lower()
        if "zenith" in lower:
            self.context["active_project"] = "ZENITH"
        if "orion" in lower and "project" in lower:
            self.context["active_project"] = "ORION"
        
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

    def update_context(self, key, value):
        self.context[key] = value
        self.save()

    def resolve_contextual_references(self, text):
        """Resolve pronouns like 'its backend', 'that project', etc."""
        lower = text.lower()
        active_proj = self.context.get("active_project", "ZENITH")
        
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
