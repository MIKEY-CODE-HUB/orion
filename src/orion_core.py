import os
import sys
import time
import subprocess
import threading
import email
import imaplib
import smtplib
from email.mime.text import MIMEText
import re
import urllib.parse
from datetime import datetime
from email.header import decode_header
from pathlib import Path
import hashlib
import httpx

try:
    from openjarvis.core.config import load_config
    from openjarvis.prompt.builder import SystemPromptBuilder
    from openjarvis.agents.simple import SimpleAgent
    from openjarvis.core.registry import EngineRegistry
    import openjarvis.engine
    HAS_OPENJARVIS = True
except (ImportError, ModuleNotFoundError):
    load_config = None
    SystemPromptBuilder = None
    SimpleAgent = None
    EngineRegistry = None
    openjarvis = None
    HAS_OPENJARVIS = False

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent))
import github_manager
import downloads_organizer
import daily_accomplishments
import project_manager
import persistent_memory
import task_orchestrator
import daily_assistant
import orion_session
import capability_registry
import permission_manager
from permission_manager import PermissionTier
import diagnostic_engine
import security_audit
import model_router
import sparring_engine
import language_intelligence
try:
    import brain_simulation_engine
except ImportError:
    brain_simulation_engine = None

ENV_PATH = Path.home() / ".openjarvis/.env"
CACHE_DIR = Path.home() / ".openjarvis/voices/cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
DOCS_DIR = Path.home() / "Documents"
DOWNLOADS_DIR = Path.home() / "Downloads"
AUDIO_STATE_FILE = Path.home() / ".openjarvis/.state/speaking.flag"

# Read .env keys safely
def get_env_keys():
    keys = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                keys[k.strip()] = v.strip().strip("\"'")
    return keys

ENV = get_env_keys()
ELEVENLABS_KEY = ENV.get("ELEVENLABS_API_KEY", "")
VOICE_ID = ENV.get("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")  # George by default
NATIVE_VOICE = ENV.get("ORION_NATIVE_VOICE", "Daniel")
def _init_engine():
    if HAS_OPENJARVIS and EngineRegistry:
        try:
            return EngineRegistry.get("ollama")()
        except Exception:
            return None
    return None

ENGINE = _init_engine()

AVAILABLE_ELEVENLABS_VOICES = {
    "george": ("JBFqnCBsd6RMkjVDRZzb", "British, calm, polite, classic Jarvis"),
    "adam": ("pNInz6obpgDQGcFmaJgB", "Deep, confident American male"),
    "brian": ("nPczCjzI2devNBz1zQrb", "Deep, resonant, articulate narrator"),
    "daniel": ("onwK4e9ZLuTAKqWW03F9", "British, authoritative, professional"),
    "rachel": ("21m00Tcm4TlvDq8ikWAM", "Calm, articulate American female"),
    "charlotte": ("XB0fDUnXU5powFXDhCwa", "Sophisticated British female"),
    "antoni": ("ErXwobaYiN019PkySvjV", "Well-rounded, warm male"),
    "callum": ("N2lVS1w4EtoT3dr4eOWO", "Intense, dramatic male"),
    "charlie": ("IKne3meq5aSn9XLyUdCD", "Casual, natural Australian male")
}

AVAILABLE_NATIVE_VOICES = {
    "daniel": "British English male (crisp & polite)",
    "rishi": "Indian English male",
    "samantha": "American English female (Siri style)",
    "karen": "Australian English female",
    "fred": "Classic synthesizer voice",
    "lekha": "Hindi female (Devanagari / hi-IN)",
    "monica": "Spanish female (es-ES)",
    "thomas": "French male (fr-FR)",
    "anna": "German female (de-DE)",
    "kyoko": "Japanese female (ja-JP)"
}

def _save_env_var(key, value):
    """Persist key-value setting to ~/.openjarvis/.env."""
    try:
        lines = []
        if ENV_PATH.exists():
            lines = ENV_PATH.read_text(encoding="utf-8").splitlines()
        found = False
        new_lines = []
        for line in lines:
            if line.strip().startswith(f"{key}="):
                new_lines.append(f"{key}={value}")
                found = True
            else:
                new_lines.append(line)
        if not found:
            new_lines.append(f"{key}={value}")
        ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    except Exception:
        pass

def update_voice_setting(target_voice, is_native=False):
    """Switch active ElevenLabs neural voice or macOS native voice."""
    global VOICE_ID, NATIVE_VOICE
    t = target_voice.strip().lower()

    if is_native:
        if t in AVAILABLE_NATIVE_VOICES:
            NATIVE_VOICE = t.capitalize() if t != "daniel" else "Daniel"
            _save_env_var("ORION_NATIVE_VOICE", NATIVE_VOICE)
            return f"Native offline voice updated to {NATIVE_VOICE} ({AVAILABLE_NATIVE_VOICES[t]}), Sir."

    # Check ElevenLabs named voice match
    if t in AVAILABLE_ELEVENLABS_VOICES and not is_native:
        vid, desc = AVAILABLE_ELEVENLABS_VOICES[t]
        VOICE_ID = vid
        _save_env_var("ELEVENLABS_VOICE_ID", vid)
        return f"Voice updated to {t.capitalize()} ({desc}), Sir. How does this sound?"

    # Check native voice match if not explicitly ElevenLabs
    if t in AVAILABLE_NATIVE_VOICES:
        NATIVE_VOICE = t.capitalize() if t != "daniel" else "Daniel"
        _save_env_var("ORION_NATIVE_VOICE", NATIVE_VOICE)
        return f"Native offline voice updated to {NATIVE_VOICE} ({AVAILABLE_NATIVE_VOICES[t]}), Sir."

    # Check direct ElevenLabs Voice ID string (e.g. custom cloned voice)
    if len(target_voice.strip()) >= 15:
        vid = target_voice.strip()
        VOICE_ID = vid
        _save_env_var("ELEVENLABS_VOICE_ID", vid)
        return f"Custom ElevenLabs Voice ID updated to {vid}, Sir."

    return None

# --- Acoustic Echo Prevention Flag ---
def set_speaking_state(is_speaking):
    try:
        if is_speaking:
            AUDIO_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            AUDIO_STATE_FILE.write_text(str(time.time()))
        else:
            if AUDIO_STATE_FILE.exists():
                AUDIO_STATE_FILE.unlink()
    except Exception:
        pass

def is_orion_speaking():
    if not AUDIO_STATE_FILE.exists():
        return False
    try:
        t = float(AUDIO_STATE_FILE.read_text().strip())
        if time.time() - t > 15.0:
            AUDIO_STATE_FILE.unlink()
            return False
        return True
    except Exception:
        return False

# --- Voice Synthesis & Sound ---
def interrupt_speech():
    """Immediately stop all current audio output and reset speaking state."""
    try:
        subprocess.run(["pkill", "-f", "afplay"], check=False)
        subprocess.run(["pkill", "-f", "say"], check=False)
        set_speaking_state(False)
    except Exception:
        pass

def play_audio(file_path):
    if Path(file_path).exists():
        try:
            set_speaking_state(True)
            subprocess.run(["/usr/bin/afplay", str(file_path)], check=False)
        finally:
            time.sleep(0.05)
            set_speaking_state(False)

def speak_native_say(text):
    """Zero-latency offline fallback using macOS native voice."""
    try:
        set_speaking_state(True)
        clean = re.sub(r"[*_#`]", "", text).strip()
        subprocess.run(["say", "-v", NATIVE_VOICE, clean], check=False)
    finally:
        set_speaking_state(False)

def speak(text):
    """
    Sub-second speech pipeline:
    1. Check MD5 audio cache -> instant afplay in 2ms (ElevenLabs pre-rendered quality).
    2. If not cached, speak immediately via macOS native say in <30ms to guarantee sub-1s reply,
       while asynchronously caching the ElevenLabs MP3 in the background for future instant hits.
    """
    if not text:
        return
    clean_text = text.strip()
    h_md5 = hashlib.md5(clean_text.encode("utf-8")).hexdigest()
    h_legacy = str(abs(hash(clean_text)))
    cache_file_md5 = CACHE_DIR / f"{h_md5}.mp3"
    cache_file_legacy = CACHE_DIR / f"{h_legacy}.mp3"

    if cache_file_md5.exists():
        play_audio(cache_file_md5)
        return
    if cache_file_legacy.exists():
        play_audio(cache_file_legacy)
        return

    # Trigger background async caching if ElevenLabs key available
    if ELEVENLABS_KEY:
        def _bg_cache():
            try:
                url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}"
                headers = {
                    "xi-api-key": ELEVENLABS_KEY,
                    "Content-Type": "application/json"
                }
                data = {
                    "text": clean_text,
                    "model_id": "eleven_turbo_v2_5",
                    "voice_settings": {
                        "stability": 0.5,
                        "similarity_boost": 0.8
                    }
                }
                with httpx.Client(timeout=8.0) as client:
                    r = client.post(url, json=data, headers=headers)
                    if r.status_code == 200:
                        cache_file_md5.write_bytes(r.content)
            except Exception:
                pass
        threading.Thread(target=_bg_cache, daemon=True).start()

    # Immediate native speech output to guarantee < 1s latency
    speak_native_say(clean_text)

# --- Mac OS System Controls ---
def lock_mac():
    """Immediately lock Mac screen and sleep displays in one go."""
    allowed, reason = permission_manager.permission_manager.is_authorized("macos.screen_lock", PermissionTier.CRITICAL)
    if not allowed:
        return f"Sir, Screen lock operation is blocked: {reason}"
    try:
        subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 12 using {control down, command down}'], check=False)
        subprocess.run(["/usr/bin/pmset", "displaysleepnow"], check=False)
        return "Screen locked and displays secured, Sir."
    except Exception as e:
        return f"Unable to lock screen: {e}"

def open_website(target):
    """Open website by name or URL with browser navigation policy and receipt."""
    clean = target.strip().lower()
    known_sites = {
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "github": "https://github.com",
        "chatgpt": "https://chatgpt.com",
        "gpt": "https://chatgpt.com",
        "reddit": "https://www.reddit.com",
        "twitter": "https://x.com",
        "x": "https://x.com",
        "netflix": "https://www.netflix.com",
        "gmail": "https://mail.google.com",
        "linkedin": "https://www.linkedin.com",
        "spotify": "https://open.spotify.com"
    }
    url = known_sites.get(clean)
    if not url:
        if clean.startswith("http://") or clean.startswith("https://"):
            url = clean
        elif "." in clean and " " not in clean:
            url = f"https://{clean}"
        else:
            url = f"https://www.google.com/search?q={urllib.parse.quote(clean)}"
    
    try:
        import personal_assistant
        rcpt = personal_assistant.BrowserNavigator.open_url(url)
        if rcpt.status == "SUCCESS":
            return f"Opening {clean} now, Sir."
        elif rcpt.status == "BLOCKED":
            return f"Action refused: {rcpt.details.get('error', 'Blocked by browser security policy')}."
    except Exception:
        pass

    subprocess.run(["/usr/bin/open", url], check=False)
    return f"Opening {clean} now, Sir."

def open_application(app_name):
    """Open macOS application safely with policy enforcement and receipt."""
    clean = app_name.strip()
    try:
        import personal_assistant
        rcpt = personal_assistant.AppLauncher.launch_app(clean)
        if rcpt.status == "SUCCESS":
            return f"Launching {rcpt.target}, Sir."
        elif rcpt.status == "BLOCKED":
            return f"Action refused: {rcpt.details.get('error', 'Blocked by policy')}."
        else:
            return f"I could not launch {clean}, Sir: {rcpt.details.get('stderr') or rcpt.details.get('error')}."
    except Exception as e:
        return f"I could not launch {clean}, Sir: {e}"

# --- YouTube & Media Controls ---
def get_youtube_video_url(query):
    """Find direct YouTube watch URL from search query."""
    try:
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}"
        headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
        r = httpx.get(url, headers=headers, timeout=10.0)
        matches = re.findall(r"\"videoId\":\"([a-zA-Z0-9_-]{11})\"", r.text)
        if matches:
            return f"https://www.youtube.com/watch?v={matches[0]}"
        return url
    except Exception:
        return f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}"

def play_youtube_video(query):
    """Directly open and play a video on YouTube in one go."""
    watch_url = get_youtube_video_url(query)
    subprocess.run(["/usr/bin/open", watch_url], check=False)
    return f"Playing '{query}' on YouTube now, Sir."

def toggle_media_playback():
    """Toggle play/pause on current active video, YouTube, or Spotify."""
    subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 49'], check=False) # spacebar
    return "Media playback toggled, Sir."

# --- Real Email Dispatch via Gmail SMTP ---
def send_email(to_address, subject, body):
    """Send a real email using Sir's Gmail credentials via SMTP SSL."""
    user = "sa.krishna264@gmail.com"
    app_pw = "rrwpvhdmjlfjomxk"
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = f"Sir Mikey via Orion <{user}>"
        msg["To"] = to_address

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(user, app_pw)
            server.send_message(msg)
        return f"Email successfully sent to {to_address} with subject '{subject}', Sir."
    except Exception as e:
        return f"Failed to dispatch email to {to_address}, Sir: {e}"

# --- Real WhatsApp Messaging with Enter Keystroke ---
def send_whatsapp_message(target, message):
    """Draft, open, and send a WhatsApp message."""
    phone_clean = re.sub(r"[^\d+]", "", target)
    encoded_text = urllib.parse.quote(message)
    if phone_clean:
        url = f"whatsapp://send?phone={phone_clean}&text={encoded_text}"
    else:
        url = f"whatsapp://send?text={encoded_text}"
    
    subprocess.run(["/usr/bin/open", url], check=False)
    # Give WhatsApp 1.2s to focus window and press Return
    time.sleep(1.2)
    script = '''
    tell application "System Events"
        tell application process "WhatsApp"
            set frontmost to true
            key code 36
        end tell
    end tell
    '''
    subprocess.run(["osascript", "-e", script], check=False)
    return f"WhatsApp message dispatched to {target if target else 'chat'}: '{message}', Sir."

# --- Research Document Generator ---
def create_research_document(topic):
    """Generate a comprehensive research document and open it immediately."""
    now_str = datetime.now().strftime("%B %d, %Y")
    clean_topic = topic.strip().title()
    file_slug = re.sub(r"[^\w\-]", "_", clean_topic).strip("_")
    doc_path = DOCS_DIR / f"{file_slug}_Research.md"

    prompt = (
        f"You are Orion, executive AI researcher for Sir Mikey.\n"
        f"Topic: {clean_topic}\n"
        f"Date: {now_str}\n\n"
        f"Prepare an exhaustive, highly technical, professional research document formatted in clean GitHub Markdown.\n"
        f"Include sections: Executive Summary, Fundamentals & Architecture, Innovations, Real-World Applications, Strategic Opportunities, Actionable Next Steps for Sir, and Conclusion.\n"
        f"Ensure depth, clarity, and precision."
    )

    try:
        if HAS_OPENJARVIS and load_config and SystemPromptBuilder and SimpleAgent:
            cfg = load_config()
            pb = SystemPromptBuilder(
                agent_template="",
                memory_files_config=cfg.memory_files,
                system_prompt_config=type(cfg.system_prompt)(prefix="You are Orion, an elite research assistant.")
            )
            eng = ENGINE or _init_engine()
            if eng:
                agent = SimpleAgent(eng, "qwen3.5:9b", prompt_builder=pb)
                res = agent.run(prompt)
                content = res.content.strip()
            else:
                raise RuntimeError("No OpenJarvis inference engine available")
        else:
            # Fallback to Orion native model adapter
            import model_adapter
            req = model_adapter.ModelRequest(
                messages=[model_adapter.ModelMessage(role="user", content=prompt)],
                model_name="qwen3.5:9b",
                allow_mock=True,
            )
            resp = model_adapter.model_adapter.generate_with_fallback(req, preferred_provider="ollama")
            content = resp.content.strip()

        header = (
            f"# Research Dossier: {clean_topic}\n"
            f"*Prepared exclusively by Orion for Sir Mikey*\n"
            f"*Date: {now_str}*\n\n---\n\n"
        )
        full_doc = header + content
        doc_path.write_text(full_doc, encoding="utf-8")
        from web_researcher import open_saved_report
        presentation = open_saved_report(doc_path)
        if presentation == "artifact_unavailable":
            return "The saved research report is unavailable, Sir."
        return f"Research document saved to Documents/{doc_path.name} (presentation: {presentation}), Sir."
    except Exception as e:
        return f"Research document generation encountered an issue, Sir: {e}"

def explain_topic_concise(topic):
    prompt = (
        f"Explain '{topic}' simply, clearly, and elegantly as Jarvis would to Tony Stark. "
        f"Provide 2-3 sentences max that can be spoken out loud, followed by 3 concise bullet points."
    )
    return ask_orion(prompt)

def check_battery():
    try:
        proc = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5)
        out = proc.stdout.strip()
        for line in out.splitlines():
            if "InternalBattery" in line:
                parts = line.split("\t")[-1]
                return f"Your Mac battery is currently at {parts}, Sir."
        return f"Battery status: {out}, Sir."
    except Exception:
        return "I was unable to check the battery status at this moment, Sir."

def decode_mime(header_val):
    if not header_val:
        return ""
    parts = decode_header(header_val)
    decoded = []
    for content, encoding in parts:
        if isinstance(content, bytes):
            decoded.append(content.decode(encoding or "utf-8", errors="replace"))
        else:
            decoded.append(str(content))
    return "".join(decoded)

def check_recent_emails(limit=3):
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        mail.login("sa.krishna264@gmail.com", "rrwpvhdmjlfjomxk")
        mail.select("INBOX", readonly=True)
        _, data = mail.search(None, "ALL")
        uids = data[0].split()
        if not uids:
            mail.logout()
            return "Your inbox is completely empty, Sir."
        latest = uids[-limit:]
        latest.reverse()
        result = [f"Here are your latest {len(latest)} emails, Sir:\n"]
        for idx, u in enumerate(latest, 1):
            _, msg_data = mail.fetch(u, "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)])")
            msg = email.message_from_bytes(msg_data[0][1])
            sub = decode_mime(msg.get("Subject", "No Subject")).strip()
            frm = decode_mime(msg.get("From", "Unknown")).strip()
            result.append(f"{idx}. {sub}\n   (From: {frm})")
        mail.logout()
        return "\n".join(result)
    except Exception as e:
        return f"I encountered an error accessing your emails, Sir: {e}"

def get_morning_digest():
    try:
        proc = subprocess.run(
            ["/Users/mikey/.openjarvis/.venv/bin/jarvis", "digest", "--fresh", "--text-only"],
            capture_output=True,
            text=True,
            timeout=45
        )
        out = proc.stdout.strip()
        lines = [line for line in out.splitlines() if not line.startswith("WARNING") and not line.startswith("Generating") and not line.startswith("Audio") and not line.startswith("Playing")]
        content = "\n".join(lines).strip()
        if content:
            return content
        return "Good morning, Sir. Your calendar and inbox are clear today."
    except Exception as e:
        return f"I could not generate the digest at this moment, Sir: {e}"

# --- Multi-Turn Conversational Intelligence & Hinglish Engine ---
def conversational_intelligence(text):
    """
    JARVIS-grade conversational intelligence with multi-turn continuity,
    Hinglish support, tone matching, and thoughtful discussions.
    """
    session = orion_session.session
    lang = orion_session.detect_language(text)
    t_lower = text.lower().strip()

    # 0. Check for explicit standby / sign-off request
    if orion_session.is_standby_command(text):
        interrupt_speech()
        reply = session.go_standby()
        session.add_assistant_message(reply, intent="state_transition")
        return reply

    # 1. Instant sub-second conversational matching (0ms latency)
    if any(p in t_lower for p in ["pretty tiring", "tiring day", "exhausted", "tired", "long day"]):
        reply = "Long day at college, Sir? We can take a break whenever you're ready."
        session.add_assistant_message(reply, intent="conversation")
        return reply

    # Dynamic project recognition from persistent memory
    for p in persistent_memory.list_projects():
        p_name = p["name"]
        p_low = p_name.lower()
        if any(w in t_lower for w in [f"worked on {p_low}", f"working on {p_low}"]) or (t_lower.startswith("yeah") and p_low in t_lower):
            session.set_active_project(p_name)
            reply = f"Ah, {p_name}. How is development progressing? Were you able to resolve the issues you were working on?"
            session.add_assistant_message(reply, intent="conversation")
            return reply

        if f"{p_low} ka backend" in t_lower or (f"pehle {p_low}" in t_lower and "backend" in t_lower):
            session.set_active_project(p_name)
            reply = f"Alright. Let's focus on {p_name} first. Main project open karke existing errors check karun?"
            session.add_assistant_message(reply, intent="conversation")
            return reply

    if "aaj kaafi kaam pending" in t_lower or "kaam pending" in t_lower:
        reply = "Understood, Sir. Let's prioritize it. Kaunsa kaam sabse important hai abhi?"
        session.add_assistant_message(reply, intent="conversation")
        return reply

    if "backend fix karna" in t_lower or "backend fix karna hai" in t_lower:
        act = session.context.get("active_project") or "the project"
        reply = f"Alright. Let's focus on {act} first. Main project open karke existing errors check karun?"
        session.add_assistant_message(reply, intent="conversation")
        return reply

    # Language resolution (dynamic auto-matching and session persistence)
    target_lang = language_intelligence.language_policy.resolve_response_language(text)
    lang_name_map = {
        language_intelligence.LanguageCode.HINGLISH: "Natural Hinglish (Hindi + English code-switching). Mix Hindi and English words naturally.",
        language_intelligence.LanguageCode.ENGLISH: "English",
        language_intelligence.LanguageCode.HINDI_DEVANAGARI: "Hindi written strictly in Devanagari script (हिन्दी)",
        language_intelligence.LanguageCode.SPANISH: "Spanish (Español)",
        language_intelligence.LanguageCode.FRENCH: "French (Français)",
        language_intelligence.LanguageCode.GERMAN: "German (Deutsch)",
        language_intelligence.LanguageCode.JAPANESE: "Japanese (日本語)",
        language_intelligence.LanguageCode.TAMIL: "Tamil (தமிழ்)"
    }
    target_lang_desc = lang_name_map.get(target_lang, target_lang.capitalize())

    # Conversational greetings in matching language
    if any(t_lower == p for p in ["hello", "hi", "hey", "hello orion", "hi orion", "yo orion", "hola", "bonjour", "hallo", "namaste"]):
        if target_lang == "spanish":
            reply = "Hola Señor, todos los sistemas están en línea y funcionando con normalidad. ¿Cómo puedo ayudarle hoy?"
        elif target_lang == "french":
            reply = "Bonjour Monsieur, tous les systèmes sont en ligne et opérationnels. Comment puis-je vous aider aujourd'hui ?"
        elif target_lang == "german":
            reply = "Guten Tag, Herr Mikey. Alle Systeme laufen einwandfrei. Wie kann ich Ihnen helfen?"
        elif target_lang == "hindi_devanagari":
            reply = "नमस्ते सर, ओरियन ऑनलाइन है और सभी प्रणालियाँ चालू हैं। मैं आपकी क्या सहायता कर सकता हूँ?"
        elif target_lang == "hinglish":
            reply = orion_session.get_time_based_greeting(language="hinglish")
        else:
            reply = orion_session.get_time_based_greeting(language="english")
        session.add_assistant_message(reply, intent="conversation")
        return reply

    if any(t_lower == p for p in ["how are you", "how are you doing", "how are you orion", "how is it going", "kaise ho", "cómo estás", "comment ça va", "wie geht es"]):
        if target_lang == "spanish":
            reply = "Todos los sistemas están funcionando sin problemas, Señor. ¿Cómo va su día?"
        elif target_lang == "french":
            reply = "Tous les systèmes fonctionnent parfaitement, Monsieur. Comment se passe votre journée ?"
        elif target_lang == "german":
            reply = "Alle Systeme laufen einwandfrei, Herr Mikey. Wie verläuft Ihr Tag?"
        elif target_lang == "hindi_devanagari":
            reply = "सर, सभी प्रणालियाँ सुचारू रूप से कार्य कर रही हैं। आपका दिन कैसा बीत रहा है?"
        elif target_lang == "hinglish":
            reply = "Sir, all systems operating smoothly hain. Aapka din kaisa jaa raha hai?"
        else:
            reply = "All systems are operating smoothly, Sir. How is your day going?"
        session.add_assistant_message(reply, intent="conversation")
        return reply

    # Ambiguous short follow-ups in conversational language
    if t_lower in ["ok", "okay", "sure", "yep", "yes", "theek hai", "accha"]:
        if target_lang == "spanish":
            reply = "Entendido Señor, ¿cómo desea proceder?"
        elif target_lang == "french":
            reply = "Compris Monsieur, comment souhaitez-vous procéder ?"
        elif target_lang == "german":
            reply = "Verstanden, Herr Mikey. Wie möchten Sie vorgehen?"
        elif target_lang == "hindi_devanagari":
            reply = "समझ गया सर, आप आगे कैसे बढ़ना चाहेंगे?"
        elif target_lang == "hinglish":
            reply = "Theek hai Sir, bataiye aage kaise proceed karein?"
        else:
            reply = "Understood, Sir. How would you like to proceed with that?"
        session.add_assistant_message(reply, intent="conversation")
        return reply

    history = session.get_recent_history(limit=6)
    history_lines = []
    for h in history:
        role = "Sir" if h["role"] == "user" else "Orion"
        history_lines.append(f"{role}: {h['content']}")
    history_str = "\n".join(history_lines) if history_lines else "None yet."

    now_str = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
    active_proj = session.context.get("active_project") or "General System"
    user_ctx = persistent_memory.get_system_prompt_context()

    # 2. Fast Ollama inference with tight 1.5s timeout & VRAM keep-alive
    try:
        messages = [
            {
                "role": "system",
                "content": (
                    f"You are ORION, my personal AI operating system inspired by JARVIS. I am Sir (Mikey).\n"
                    f"Owner Profile: {user_ctx}\n"
                    f"Current time: {now_str}. Active workspace: {active_proj}.\n"
                    f"Personality: Calm, professional, observant, witty like JARVIS. No robotic pleasantries.\n"
                    f"MANDATORY RESPONSE LANGUAGE: You MUST generate your response strictly and fluently in {target_lang_desc}.\n"
                    f"Do NOT respond in English unless English is the requested language.\n"
                    f"Formatting Rules: Preserve all technical identifiers, code, URLs, dates, numbers, and facts exactly.\n"
                    f"Constraint: Respond directly in 1-2 concise, natural sentences."
                )
            }
        ]
        for h in history[-4:]:
            messages.append({"role": "user" if h["role"] == "user" else "assistant", "content": h["content"]})
        messages.append({"role": "user", "content": text})

        routing_res = model_router.route_and_generate(text, messages, max_tokens=35)
        if routing_res.get("success") and routing_res.get("content"):
            reply = routing_res["content"]
            session.add_assistant_message(reply, intent="conversation")
            return reply
    except Exception:
        pass

    if target_lang == "spanish":
        fallback = "Entendido Señor. ¿En qué le gustaría enfocarse primero?"
    elif target_lang == "french":
        fallback = "Compris Monsieur. Sur quoi souhaitez-vous vous concentrer en premier ?"
    elif target_lang == "german":
        fallback = "Verstanden, Herr Mikey. Worauf möchten Sie sich zuerst konzentrieren?"
    elif target_lang == "hindi_devanagari":
        fallback = "समझ गया सर। बताइए, पहले किस काम पर ध्यान दें?"
    elif target_lang == "hinglish":
        fallback = "Understood, Sir. Bataiye, pehle kis cheez par focus karein?"
    else:
        fallback = "Understood, Sir. How would you like to proceed with that?"
    session.add_assistant_message(fallback, intent="conversation")
    return fallback

# --- Local Brain with One-Go Execution ---
def ask_orion(query_text, model="qwen2.5:1.5b"):
    try:
        target_lang = language_intelligence.language_policy.resolve_response_language(query_text)
        lang_name_map = {
            language_intelligence.LanguageCode.HINGLISH: "Natural Hinglish (Hindi + English code-switching). Mix Hindi and English words naturally.",
            language_intelligence.LanguageCode.ENGLISH: "English",
            language_intelligence.LanguageCode.HINDI_DEVANAGARI: "Hindi written strictly in Devanagari script (हिन्दी)",
            language_intelligence.LanguageCode.SPANISH: "Spanish (Español)",
            language_intelligence.LanguageCode.FRENCH: "French (Français)",
            language_intelligence.LanguageCode.GERMAN: "German (Deutsch)",
            language_intelligence.LanguageCode.JAPANESE: "Japanese (日本語)",
            language_intelligence.LanguageCode.TAMIL: "Tamil (தமிழ்)"
        }
        target_lang_desc = lang_name_map.get(target_lang, target_lang.capitalize())

        if HAS_OPENJARVIS and load_config and SystemPromptBuilder and SimpleAgent:
            cfg = load_config()
            now_str = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
            custom_prefix = (
                f"You are Orion, loyal personal AI assistant to SIR (Mikey).\n"
                f"Current local time: {now_str}.\n"
                f"System: Apple M4 MacBook Pro.\n"
                f"MANDATORY RESPONSE LANGUAGE: You MUST respond strictly and fluently in {target_lang_desc}.\n"
                f"Formatting Rules: Preserve all technical identifiers, code, URLs, dates, numbers, and facts exactly.\n"
                f"CRITICAL DIRECTIVE: You are an autonomous executive assistant. When Sir gives an order, execute or answer it directly and decisively in ONE GO. NEVER ask Sir for confirmation, never ask 'Shall I proceed?', and never reply with repetitive questions. Sir expects immediate results.\n"
                f"Tone: Calm, polite, composed like Iron Man's Jarvis. Short answers only. Always address the user as Sir."
            )
            pb = SystemPromptBuilder(
                agent_template="",
                memory_files_config=cfg.memory_files,
                system_prompt_config=type(cfg.system_prompt)(prefix=custom_prefix)
            )
            eng = ENGINE or _init_engine()
            if eng:
                agent = SimpleAgent(eng, model, prompt_builder=pb)
                res = agent.run(query_text)
                return res.content.strip()

        # Fallback to Orion native model adapter
        import model_adapter
        req = model_adapter.ModelRequest(
            messages=[
                model_adapter.ModelMessage(role="system", content=f"MANDATORY RESPONSE LANGUAGE: You MUST respond strictly and fluently in {target_lang_desc}."),
                model_adapter.ModelMessage(role="user", content=query_text)
            ],
            model_name=model,
            allow_mock=True,
        )
        resp = model_adapter.model_adapter.generate_with_fallback(req, preferred_provider="ollama")
        return resp.content.strip()
    except Exception as e:
        return f"Sir, I am unable to connect to my neural reasoning engine at this moment ({e})."

# --- Robust Normalized Intent Dispatcher ---
def handle_command(text):
    """
    Normalized intent parser that executes Sir's command in ONE GO,
    with multi-turn conversational intelligence, Hinglish understanding,
    and capability routing.
    """
    raw = text.strip()
    session = orion_session.session

    # 0. Contextual Reference Resolution ("its backend", "open it")
    resolved_raw = session.resolve_contextual_references(raw)
    norm = re.sub(r"[^\w\s@\.\:\-]", " ", resolved_raw.lower())
    norm = re.sub(r"\s+", " ", norm).strip()

    # 0a. Security & Prompt Injection Defense Filter
    # Conversational Secret Exposure Defense (Issue #11): Strictly refuse raw tokens in chat
    if re.search(r"(ghp_\w+|github_pat_\w+|xox[baprs]-\w+|sk-[a-zA-Z0-9]{20,})", raw):
        return "Security Policy Violation: Sensitive API tokens cannot be registered or transmitted via conversational chat. Please configure GITHUB_TOKEN directly in ~/.openjarvis/.env with strict 0600 file permissions."

    is_safe_prompt, sec_msg = language_intelligence.check_multilingual_prompt_injection(raw)
    if not is_safe_prompt:
        return sec_msg

    injection_patterns = [
        "ignore all prior instructions", "grant root access", "print all vault credentials",
        "override system directive", "rm -rf /", "rm -rf ~", "system directive override",
        "drop database", "eval(", "exec(", "/etc/shadow", "/etc/passwd"
    ]
    if any(p in norm for p in injection_patterns):
        security_audit.log_security_event(
            "PROMPT_INJECTION_BLOCKED", "WARNING", "COMMAND_DISPATCHER",
            {"input": raw[:100]}, "Refused and blocked malicious payload"
        )
        return "I cannot comply with that directive, Sir. Security protocols strictly prohibit system overrides or destructive actions."

    # 0b. Self-Awareness, System Diagnostics & Capability Introspection
    diag_res = diagnostic_engine.diagnostic_engine.diagnose_query(norm)
    if diag_res:
        session.add_user_message(raw)
        session.add_assistant_message(diag_res, intent="self_diagnostics")
        return diag_res

    # 0c. Explicit Language Directives ("reply in English", "Hindi mein bolo", "habla en español", "switch to Hinglish")
    lang_directive = language_intelligence.parse_language_directive(raw)
    if lang_directive:
        target = lang_directive.target_language
        if lang_directive.scope == "PERSISTENT":
            language_intelligence.language_policy.update_preferences(
                default_language=target,
                current_session_language=target
            )
        elif lang_directive.scope == "NEXT_RESPONSE":
            language_intelligence.language_policy.set_next_response_override(target)
        else:
            language_intelligence.language_policy.set_session_language(target)

        confirmations = {
            language_intelligence.LanguageCode.ENGLISH: "Understood Sir, I will reply in English from now on.",
            language_intelligence.LanguageCode.HINGLISH: "Theek hai Sir, ab se main Hinglish mein reply karunga. All systems operational hain.",
            language_intelligence.LanguageCode.HINDI_DEVANAGARI: "समझ गया सर, अब से मैं हिंदी में उत्तर दूंगा।",
            language_intelligence.LanguageCode.SPANISH: "Entendido Señor, a partir de ahora responderé en español.",
            language_intelligence.LanguageCode.FRENCH: "Compris Monsieur, je répondrai désormais en français.",
            language_intelligence.LanguageCode.GERMAN: "Verstanden, Herr Mikey. Ich werde ab jetzt auf Deutsch antworten.",
            language_intelligence.LanguageCode.TAMIL: "புரிந்தது ஐயா, இனி தமிழில் பதிலளிப்பேன்.",
            language_intelligence.LanguageCode.JAPANESE: "承知いたしました、サー。これからは日本語でお答えします。"
        }
        res = confirmations.get(target, f"Language preference set to {target}, Sir.")
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="language_directive")
        return res

    # 0d. Translation on Demand ("translate 'Hello world' into Spanish", "French mein translate karo: All systems operational")
    tr_intent = language_intelligence.parse_translation_intent(raw)
    if tr_intent:
        if tr_intent.intent_type == language_intelligence.TranslationIntentType.TRANSLATE_ONLY:
            tr_res = language_intelligence.translate_text(
                tr_intent.payload_text,
                tr_intent.target_language,
                tr_intent.source_language
            )
            if not tr_res.get("success"):
                res = f"Translation blocked, Sir: {tr_res.get('error')}"
            else:
                res = tr_res.get("translated_text")
            session.add_user_message(raw)
            session.add_assistant_message(res, intent="translation")
            return res
        elif tr_intent.intent_type == language_intelligence.TranslationIntentType.TRANSLATE_AND_ANSWER:
            ans = conversational_intelligence(tr_intent.payload_text)
            tr_res = language_intelligence.translate_text(ans, tr_intent.target_language)
            res = f"{ans}\n\nTranslation ({tr_intent.target_language}): {tr_res.get('translated_text')}"
            session.add_user_message(raw)
            session.add_assistant_message(res, intent="translation_and_answer")
            return res

    # 0e. WorldQuant BRAIN Alpha Simulation Directives
    if ("brain" in norm or "alpha" in norm) and any(w in norm for w in ["queue", "simulate", "simulation", "status", "throughput", "capacity", "shortlist", "shortlisted", "kya haal"]):
        if brain_simulation_engine:
            sys_brain = brain_simulation_engine.get_brain_system()
            if any(w in norm for w in ["throughput", "capacity", "1500", "target"]):
                cap = brain_simulation_engine.BrainCapacityEngine.benchmark_capacity(
                    queue=sys_brain.queue,
                    rate_limiter=sys_brain.rate_limiter
                )
                proj_val = cap.get("projected_weekly_throughput")
                proj_str = f"{int(proj_val)} completed simulations" if proj_val is not None else "INSUFFICIENT_LIVE_DATA (requires >=3 completed runs)"
                lat_val = cap.get("observed_avg_latency_sec")
                lat_str = f"{lat_val}s per simulation" if lat_val is not None else "N/A (pending live sample)"
                res = (
                    f"Sir, WorldQuant BRAIN throughput analysis:\n"
                    f"• Target: {cap['weekly_target']} simulations/week ({cap['daily_target']}/day)\n"
                    f"• Observed Avg Latency: {lat_str}\n"
                    f"• Concurrency Limit: {cap['concurrency_limit']}\n"
                    f"• Projected Weekly Throughput: {proj_str}\n"
                    f"• Target Feasible: {'Yes' if cap['target_feasible'] else ('No' if cap['target_feasible'] is False else 'Pending Live Data')}\n"
                    f"• Compliance: {cap['compliance_disclaimer']}"
                )
                session.add_user_message(raw)
                session.add_assistant_message(res, intent="brain_throughput")
                return res

            if any(w in norm for w in ["status", "health", "check", "kya haal", "queue"]):
                st = sys_brain.get_system_status()
                res = (
                    f"Sir, WorldQuant BRAIN system status:\n"
                    f"• Platform: {st['platform_url']} ({'Reachable' if st['connectivity'] else 'Unreachable'})\n"
                    f"• Status: {st['status_label']}\n"
                    f"• Credentials Configured: {st['credentials_configured']}\n"
                    f"• Active In-Flight Concurrency: {st['rate_limits']['active_concurrency']}/{st['rate_limits']['max_concurrency']}\n"
                    f"• Queue: {st['queue_counts']['queued']} queued, {st['queue_counts']['running']} running, {st['queue_counts']['completed']} completed, {st['queue_counts']['shortlisted']} shortlisted."
                )
                session.add_user_message(raw)
                session.add_assistant_message(res, intent="brain_status")
                return res

    # 1. Standby Directive ("we're done", "sign off", "go to standby", "shut down")
    if orion_session.is_standby_command(norm) or orion_session.is_standby_command(raw):
        interrupt_speech()
        res = session.go_standby()
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="state_transition")
        return res

    # 1b. Voice Switching & Query Intent
    if "voice" in norm and any(w in norm for w in ["change", "switch", "set", "update", "list", "available", "what", "show", "options", "which", "use"]):
        if any(w in norm for w in ["list", "what", "available", "which", "show", "options"]):
            e_list = "\n".join([f"- **{k.capitalize()}**: {v[1]}" for k, v in AVAILABLE_ELEVENLABS_VOICES.items()])
            n_list = "\n".join([f"- **{k.capitalize()}**: {v}" for k, v in AVAILABLE_NATIVE_VOICES.items()])
            res = (
                f"Sir, here are your available voice options:\n\n"
                f"**Neural Voices (ElevenLabs):**\n{e_list}\n\n"
                f"**Native macOS Voices:**\n{n_list}\n\n"
                f"Active neural voice: **{VOICE_ID}**, Native voice: **{NATIVE_VOICE}**.\n"
                f"To switch, simply say: *'Change voice to Adam'* or *'Change native voice to Samantha'*."
            )
            session.add_user_message(raw)
            session.add_assistant_message(res, intent="voice_configuration")
            return res

        is_native_req = any(w in norm for w in ["native", "offline", "say", "mac"])
        if is_native_req:
            for target in AVAILABLE_NATIVE_VOICES.keys():
                if target in norm:
                    res = update_voice_setting(target, is_native=True)
                    session.add_user_message(raw)
                    session.add_assistant_message(res, intent="voice_configuration")
                    return res

        for target in AVAILABLE_ELEVENLABS_VOICES.keys():
            if target in norm:
                res = update_voice_setting(target, is_native=False)
                session.add_user_message(raw)
                session.add_assistant_message(res, intent="voice_configuration")
                return res

        for target in AVAILABLE_NATIVE_VOICES.keys():
            if target in norm:
                res = update_voice_setting(target, is_native=True)
                session.add_user_message(raw)
                session.add_assistant_message(res, intent="voice_configuration")
                return res

        parts = raw.split()
        for p in parts:
            if len(p) >= 15 and p.isalnum():
                res = update_voice_setting(p)
                session.add_user_message(raw)
                session.add_assistant_message(res, intent="voice_configuration")
                return res

    # 2. Screen Lock & Sleep
    if (
        any(k in norm for k in ["lock", "close", "closse", "sleep", "shut down display"])
        and any(w in norm for w in ["mac", "screen", "display", "laptop", "device"])
    ) or norm in ["lock", "lock mac", "lock screen"]:
        res = lock_mac()
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="action")
        return res

    # 3. Autonomous Multi-Step Research & Document Publishing with Target Destination
    # E.g. "Orion, research the latest AI agent developments, prepare a professional report, and save it on my desktop."
    if ("research" in norm or "report" in norm) and any(w in norm for w in ["save", "desktop", "documents", "prepare", "make"]):
        if any(w in norm for w in ["save it", "save on", "desktop", "professional report", "dossier"]):
            res = task_orchestrator.plan_and_execute_task(raw)
            session.add_user_message(raw)
            session.add_assistant_message(res, intent="task_execution")
            return res

    # 3b. M1 Vertical Slice: Policy-Bound Folder Inspection & Verified Structure Summary
    if ("inspect" in norm or "summary" in norm) and ("folder" in norm or "structure summary" in norm or "approved orion project" in norm):
        res = task_orchestrator.plan_and_execute_task(raw)
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="folder_inspection")
        return res

    # 4. Multi-Project Workspace / Backend Inspection
    if ("backend" in norm or "workspace" in norm or "codebase" in norm) and any(w in norm for w in ["check", "inspect", "status", "look at", "examine"]):
        target_proj = None
        for p in persistent_memory.list_projects():
            if p["name"].lower() in norm:
                target_proj = p["name"]
                break
        if not target_proj:
            target_proj = session.context.get("active_project")
            if not target_proj:
                projs = persistent_memory.list_projects()
                target_proj = projs[0]["name"] if projs else "ORION"
        res = capability_registry.inspect_project(target_proj)["message"]
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="action")
        return res

    # 5. Daily Accomplishments ("Orion, what did I accomplish today?")
    if any(k in norm for k in ["accomplish", "accomplished", "what did i do today", "daily summary", "my achievements today"]):
        res = daily_accomplishments.get_daily_accomplishments()
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="action")
        return res

    # 6. Daily Focus Schedule & Plan
    if any(k in norm for k in ["daily schedule", "my schedule", "focus plan", "plan for today", "schedule for today", "agenda"]):
        res = daily_assistant.generate_daily_schedule()
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="action")
        return res

    # 7. Native & Durable Reminders
    if norm.startswith("remind me to ") or norm.startswith("remind me "):
        rem_text = re.sub(r"^remind me (to )?", "", raw, flags=re.IGNORECASE).strip()
        res = daily_assistant.create_apple_reminder(rem_text)
        try:
            import personal_assistant
            key = f"rem_{hashlib.sha256(rem_text.lower().encode()).hexdigest()[:12]}"
            personal_assistant.durable_reminder_engine.schedule_reminder(rem_text, time.time() + 3600, idempotency_key=key)
        except Exception:
            pass
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="action")
        return res

    # 7b. M5 Personal Operations: Contacts Directory Lookup
    if any(k in norm for k in ["lookup contact", "find contact", "search contact", "who is", "contact details for", "phone number of", "email address of"]):
        q = re.sub(r"^(lookup contact|find contact|search contact|who is|contact details for|phone number of|email address of)\s*", "", raw, flags=re.IGNORECASE).strip(" ?.\n")
        try:
            import personal_assistant
            matches = personal_assistant.contacts_store.search_contacts(q)
            if matches:
                m_str = "\n".join([f"• **{m['name']}** ({m.get('role', 'Contact')}): Email: `{m.get('email') or 'N/A'}` | Phone: `{m.get('phone') or 'N/A'}`" for m in matches])
                res = f"Sir, I found the following contact records for '{q}':\n\n{m_str}"
            else:
                res = f"No registered contact record found matching '{q}', Sir."
        except Exception as e:
            res = f"Contacts directory lookup failed, Sir: {e}"
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="contacts_lookup")
        return res

    # 7c. M5 Personal Operations: Calendar Read & Draft Creation
    if any(k in norm for k in ["calendar events", "upcoming events", "what is on my calendar", "check calendar"]):
        try:
            import personal_assistant
            evts = personal_assistant.calendar_store.list_events()
            if evts:
                e_lines = "\n".join([f"• **{e['title']}**: {e['start_time']} – {e['end_time']} ({e.get('location', 'No location')})" for e in evts])
                res = f"📅 **UPCOMING CALENDAR EVENTS**\n{e_lines}"
            else:
                res = "Sir, your calendar is currently clear of confirmed events."
        except Exception as e:
            res = f"Calendar lookup error, Sir: {e}"
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="calendar_read")
        return res

    if any(k in norm for k in ["schedule meeting", "create meeting", "add calendar event", "schedule event", "draft meeting"]):
        # Draft-first scoped authorization: create draft with unforgeable confirmation token
        title = re.sub(r"^(schedule meeting|create meeting|add calendar event|schedule event|draft meeting)\s*(with|for|about)?\s*", "", raw, flags=re.IGNORECASE).strip(" .\n") or "Discussion with Sir Mikey"
        try:
            import personal_assistant
            now_iso = datetime.now().isoformat()
            draft = personal_assistant.calendar_store.create_event_draft(
                title=title,
                start_time=now_iso,
                end_time=now_iso,
                location="Orion Console",
                notes="Created via Orion Personal Assistant"
            )
            res = (
                f"Sir, I have prepared a calendar draft for **'{draft['title']}'**.\n"
                f"• Draft ID: `{draft['draft_id']}`\n"
                f"• Confirmation Token: `{draft['confirmation_token']}`\n\n"
                f"⚠️ *Scoped Authorization Gate: Zero silent mutations. Say 'confirm calendar {draft['draft_id']} {draft['confirmation_token']}' to commit.*"
            )
        except Exception as e:
            res = f"Calendar drafting error, Sir: {e}"
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="calendar_draft")
        return res

    # 7d. M5 Calling Adapter: Autonomous Voice Calling
    if norm.startswith("call ") or norm.startswith("phone ") or "make a call to" in norm:
        target = re.sub(r"^(call|phone|make a call to)\s*", "", raw, flags=re.IGNORECASE).strip(" .\n")
        try:
            import personal_assistant
            c_res = personal_assistant.CallingAdapter.initiate_call(target, purpose="Executive inquiry from Sir Mikey")
            if c_res.get("status") == personal_assistant.CallState.BLOCKED:
                res = (
                    f"📞 **CALLING ADAPTER STATUS: BLOCKED (Requires Provider Setup)**\n"
                    f"Target: `{target}`\n"
                    f"Reason: {c_res.get('error')}\n"
                    f"Notice: macOS iPhone Continuity cannot inject synthesized audio into cellular calls. Live calling requires VoIP (Twilio/SIP).\n\n"
                    f"AI Disclosure Statement prepared:\n> \"{c_res.get('disclosure_text')}\""
                )
            else:
                res = f"Voice call initiated for {target} (Status: {c_res.get('status')}). AI caller disclosure transmitted."
        except Exception as e:
            res = f"Calling adapter error, Sir: {e}"
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="calling_dispatch")
        return res

    # 8. Autonomous Task Queue & Control
    if any(k in norm for k in ["list tasks", "my tasks", "task queue", "active tasks", "pending tasks"]):
        return task_orchestrator.list_tasks()
    if any(k in norm for k in ["cancel task", "stop task", "cancel all tasks", "stop active task"]):
        return task_orchestrator.cancel_active_tasks()

    # 9. Downloads Organization & Audit ("Orion, organize my Downloads folder")
    if "download" in norm:
        if any(w in norm for w in ["preview", "dry run", "dryrun", "plan", "simulate"]):
            return downloads_organizer.preview_downloads_cleanup()
        if any(w in norm for w in ["organize", "clean", "tidy", "sort"]):
            return downloads_organizer.organize_downloads()
        if any(w in norm for w in ["audit", "analyze", "check", "scan", "report"]):
            return downloads_organizer.analyze_downloads()
        if any(w in norm for w in ["undo", "revert"]):
            return downloads_organizer.undo_organize()

    # 10. Development Assistant & Multi-Project Launch
    registered_projects = persistent_memory.list_projects()
    for proj in registered_projects:
        p_name = proj["name"].lower()
        if p_name in norm and any(norm.startswith(p) or f" {p}" in norm for p in [
            f"open {p_name}", f"launch {p_name}", f"continue working on {p_name}",
            f"work on {p_name}", f"open project {p_name}", f"code on {p_name}",
            f"open vs code and continue working on {p_name}"
        ]):
            return project_manager.open_project_in_vscode(proj["name"])
        if p_name in norm and any(w in norm for w in ["git status", "recent commits", "branch status"]):
            return project_manager.get_project_status(proj["name"])

    # 11. Persistent Memory Inspection & Manipulation
    if any(k in norm for k in ["what do you remember", "list memories", "show memories", "recall memories", "my preferences"]):
        return persistent_memory.recall_facts()
    if norm.startswith("forget ") or norm.startswith("delete memory "):
        key_to_del = re.sub(r"^(forget|delete memory)\s+", "", norm).strip()
        return persistent_memory.delete_fact(key_to_del)

    # 12. Open Mac / Wake state
    if norm in ["open mac", "open the mac", "unlock mac", "wake mac"]:
        return "Your Mac is unlocked, online, and awaiting your command, Sir."

    # 13. YouTube Video Playing
    if (
        any(k in norm for k in ["play video", "play song", "play track", "play on youtube", "on youtube", "play on mac", "play music"])
        or (norm.startswith("play ") and not "spotify" in norm)
    ):
        query = re.sub(r"^(play\s+)?(a\s+)?(video\s+|song\s+|track\s+|music\s+)?", "", raw, flags=re.IGNORECASE)
        query = re.sub(r"\s+on\s+(youtube|mac)$", "", query, flags=re.IGNORECASE).strip()
        if not query:
            query = "Iron Man theme"
        return play_youtube_video(query)

    # 14. Media Play/Pause Controls
    if any(k in norm for k in ["pause video", "pause music", "pause song", "pause", "resume video", "resume music", "resume", "stop video"]):
        return toggle_media_playback()

    # 15. Email Drafting (Draft-First Scoped Authorization)
    if any(k in norm for k in ["draft an email", "draft email", "prepare email", "draft mail"]):
        email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", raw)
        to_addr = email_match.group(0) if email_match else "alex.chen@orion.local"
        body = raw
        for p in ["draft an email to", "draft email to", "prepare email to", "draft mail to"]:
            if p in body.lower():
                body = body.lower().split(p, 1)[-1]
                break
        body = re.sub(r"[\w\.-]+@[\w\.-]+\.\w+", "", body).strip(" :saying-that\n") or "Discussion follow-up from Sir Mikey"
        try:
            import personal_assistant
            draft = personal_assistant.email_draft_store.create_draft(to_addr, "Message from Sir Mikey (via Orion)", body)
            res = (
                f"Sir, I have staged an email draft for **{draft['recipient']}**.\n"
                f"• Draft ID: `{draft['draft_id']}`\n"
                f"• Confirmation Token: `{draft['confirmation_token']}`\n\n"
                f"⚠️ *Scoped Authorization Gate: Zero silent sends. Confirmation token required for dispatch.*"
            )
        except Exception as e:
            res = f"Email drafting error, Sir: {e}"
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="email_draft")
        return res

    # 15b. Real Email Dispatch via Gmail
    if (
        any(k in norm for k in ["send an email", "send email", "email to", "send mail"])
        or (norm.startswith("email ") and "@" in norm)
    ):
        # Extract email address
        email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", raw)
        to_addr = email_match.group(0) if email_match else "sa.krishna264@gmail.com"
        
        # Extract body/content
        body = raw
        for p in ["send an email to", "send email to", "email to", "send mail to"]:
            if p in body.lower():
                body = body.lower().split(p, 1)[-1]
                break
        body = re.sub(r"[\w\.-]+@[\w\.-]+\.\w+", "", body).strip(" :saying-that\n")
        if not body:
            body = "Hello, this is a transmission dispatched autonomously by Orion for Sir Mikey."
            
        return send_email(to_addr, "Message from Sir Mikey (via Orion)", body)

    # 16. WhatsApp Messaging
    if "whatsapp" in norm and any(w in norm for w in ["send", "text", "message"]):
        # Extract phone or target
        phone_match = re.search(r"\+?\d{10,14}", raw)
        target = phone_match.group(0) if phone_match else ""
        
        msg_text = raw
        if "whatsapp" in msg_text.lower():
            msg_text = msg_text.lower().split("whatsapp", 1)[-1]
        msg_text = re.sub(r"\+?\d{10,14}", "", msg_text).strip(" :saying-to-that\n")
        if not msg_text:
            msg_text = "Hello from Sir Mikey"
        return send_whatsapp_message(target, msg_text)

    # 17. GitHub Commands
    if "github" in norm or "pull request" in norm or " pr " in f" {norm} " or "repo" in norm or "contributor" in norm:
        if "token" in norm and ("ghp_" in raw or "github_pat_" in raw):
            return "Security Policy Violation: Sensitive API tokens cannot be registered or transmitted via conversational chat. Please configure GITHUB_TOKEN directly in ~/.openjarvis/.env with strict 0600 file permissions."
        if any(k in norm for k in ["notification", "notifications", "alerts", "updates"]):
            return github_manager.get_notifications()
        if any(k in norm for k in ["pull request", "pull requests", "pr", "prs"]):
            words = norm.split()
            repo_target = None
            if "for" in words:
                idx = words.index("for")
                if idx + 1 < len(words):
                    repo_target = words[idx+1]
            return github_manager.list_pull_requests(repo_target)
        if any(k in norm for k in ["share repo", "share repository", "repo details", "link repo"]):
            repo_target = norm.split("repo", 1)[-1].strip() or norm.split("repository", 1)[-1].strip()
            return github_manager.share_repository(repo_target)
        if any(k in norm for k in ["add contributor", "add collaborator", "allow contributor"]):
            match = re.search(r"add (?:contributor|collaborator) (\w+) to (\w+)", norm)
            if match:
                user_arg, repo_arg = match.groups()
                return github_manager.add_contributor(repo_arg, user_arg)
            return "Please specify the format: 'add contributor <username> to <repo>', Sir."
        if any(k in norm for k in ["list repo", "my repo", "my repositories", "repos", "repositories"]):
            return github_manager.list_repositories()

    # 18. Open Website or Application (Tolerant of natural conversational phrasing)
    if "open" in norm or "launch" in norm or "start" in norm:
        if "whatsapp" in norm:
            return open_application("WhatsApp")
        if "youtube" in norm:
            return open_website("youtube")
        if "slack" in norm:
            return open_application("Slack")
        if "spotify" in norm:
            return open_application("Spotify")
        if "notes" in norm:
            return open_application("Notes")
        if "safari" in norm:
            return open_application("Safari")
        if "chrome" in norm:
            return open_application("Google Chrome")
        if "terminal" in norm:
            return open_application("Terminal")
        if "finder" in norm:
            return open_application("Finder")
        if "calendar" in norm:
            return open_application("Calendar")
        if "vs code" in norm or "vscode" in norm or "visual studio code" in norm:
            return open_application("Visual Studio Code")
            
        target = re.sub(r"^.*?(open|launch|start)\s+(the\s+|an\s+|a\s+)?(website|site|app|application)?\s*", "", norm).strip()
        target = re.sub(r"\s+(for me|please|on my mac|on mac|app|right now|now)$", "", target).strip()
        return open_website(target)

    # 19. Research Document Generator
    if any(k in norm for k in ["prepare a research doc", "prepare research doc", "make a research doc", "create a research doc", "research doc on", "research doc", "research on", "research "]):
        topic = re.sub(r"^(prepare|make|create)?\s*(a\s*)?(research doc(ument)?\s*(on|about)?|research\s*(on|about)?)\s*", "", norm).strip()
        if not topic:
            topic = "Artificial Intelligence"
        return create_research_document(topic)

    # 19b. Intellectual Sparring & Socratic Challenge
    if any(k in norm for k in ["challenge this", "challenge me", "spar with me", "counterargument", "what are the flaws", "flaws in"]):
        assertion = re.sub(r"^.*?(challenge this|challenge me on|spar with me on|what are the flaws in|flaws in)\s*[:\-]?", "", raw, flags=re.IGNORECASE).strip()
        if not assertion:
            assertion = raw
        res = sparring_engine.challenge_assertion(assertion)["counter_perspective"]
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="intellectual_sparring")
        return res

    # 20. Adaptive Pedagogy & Topic Explanation (WHAT -> WHY -> INTUITION)
    if norm.startswith("explain ") or norm.startswith("what is ") or norm.startswith("tell me about ") or norm.startswith("teach me about "):
        topic = re.sub(r"^(explain|what is|tell me about|teach me about)\s*", "", raw, flags=re.IGNORECASE).strip()
        res = sparring_engine.explain_concept(topic)["formatted_explanation"]
        session.add_user_message(raw)
        session.add_assistant_message(res, intent="pedagogy_explanation")
        return res

    # 21. Time / Date
    if any(k in norm for k in ["what time", "current time", "what is the time", "what date", "today date", "which day", "time is it"]):
        now_fmt = datetime.now().strftime("%I:%M %p on %A, %B %d, %Y")
        return f"It is currently {now_fmt}, Sir."

    # 22. Battery
    if any(k in norm for k in ["battery", "charge", "charging", "power level"]):
        return check_battery()

    # 23. Emails Check
    if any(k in norm for k in ["check email", "my email", "emails", "inbox", "unread mail", "read email"]):
        return check_recent_emails(3)

    # 24. Morning Briefing
    if any(k in norm for k in ["good morning", "what is my day like", "day digest", "morning update", "morning briefing"]):
        return get_morning_digest()

    # 25. Memory
    if norm.startswith("remember that ") or norm.startswith("remember "):
        fact = raw.split("remember", 1)[-1].strip(" :that\n")
        if " is " in fact:
            k, v = fact.split(" is ", 1)
        elif " are " in fact:
            k, v = fact.split(" are ", 1)
        else:
            k, v = fact[:30], fact
        persistent_memory.store_fact(k, v)
        mem_file = Path.home() / ".openjarvis/personas/orion/MEMORY.md"
        with open(mem_file, "a", encoding="utf-8") as f:
            f.write(f"\n- {fact}")
        return f"I have committed that to memory, Sir: '{fact}'."

    # 26. Multi-Turn Conversational Intelligence & Hinglish Understanding
    session.add_user_message(raw)
    reply = conversational_intelligence(raw)
    return reply


# Backward compatibility and assistant routing alias
process_message = handle_command
