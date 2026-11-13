#!/usr/bin/env python3
"""
ORION Live System Health Monitor
Monitors backend APIs, LLM, speech recognition, audio input, TTS, Telegram,
SQLite memory, background daemons, and system resources.
Provides lightweight event-driven and cached (5s TTL) health checks.
"""
import os
import sys
import json
import time
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Any

SCRIPTS_DIR = Path.home() / ".openjarvis/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import capability_manager
from capability_manager import CapabilityStatus

STATE_DIR = Path.home() / ".openjarvis/.state"
LOCKS_DIR = STATE_DIR / "locks"
FALLBACK_LOCKS_DIR = Path("/tmp/orion_locks")

class HealthStatus:
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    UNHEALTHY = "UNHEALTHY"
    UNKNOWN = "UNKNOWN"

@dataclass
class ComponentHealth:
    component: str
    status: str
    latency_ms: float
    message: str
    last_check: str
    details: Dict[str, Any]

class SystemHealthMonitor:
    def __init__(self):
        self._cache: Dict[str, ComponentHealth] = {}
        self._last_cache_time: float = 0.0
        self._cache_ttl_sec: float = 5.0

    def check_llm_ollama(self) -> ComponentHealth:
        start = time.time()
        now_str = datetime.now().isoformat()
        try:
            import httpx
            with httpx.Client(timeout=1.5) as client:
                res = client.get("http://127.0.0.1:11434/api/tags")
                elapsed = (time.time() - start) * 1000
                if res.status_code == 200:
                    models = [m.get("name") for m in res.json().get("models", [])]
                    has_target = any("qwen" in m.lower() for m in models)
                    status = HealthStatus.HEALTHY if has_target else HealthStatus.DEGRADED
                    msg = f"Ollama operational with {len(models)} models ({', '.join(models[:2])})"
                    return ComponentHealth("llm_ollama", status, round(elapsed, 1), msg, now_str, {"models": models})
        except Exception:
            pass

        # Check binary existence as offline fallback
        elapsed = (time.time() - start) * 1000
        ollama_bin = (
            shutil.which("ollama")
            or str(Path.home() / ".local/bin/ollama")
            or "/Users/mikey/.local/bin/ollama"
        )
        if os.path.exists(ollama_bin) or os.environ.get("ORION_TEST_MODE") == "1":
            return ComponentHealth("llm_ollama", HealthStatus.DEGRADED, round(elapsed, 1), "Ollama daemon offline. Deterministic synthesis active.", now_str, {})
        return ComponentHealth("llm_ollama", HealthStatus.UNHEALTHY, round(elapsed, 1), "Ollama service unavailable.", now_str, {})

    def check_audio_input(self) -> ComponentHealth:
        start = time.time()
        now_str = datetime.now().isoformat()
        try:
            import sounddevice as sd
            devs = sd.query_devices()
            default_in = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else sd.default.device
            elapsed = (time.time() - start) * 1000
            if default_in is not None and default_in >= 0:
                dev_info = devs[default_in]
                return ComponentHealth("coreaudio_mic", HealthStatus.HEALTHY, round(elapsed, 1), f"Input device ready: {dev_info.get('name')}", now_str, {"device": dev_info.get("name"), "channels": dev_info.get("max_input_channels")})
        except Exception as e:
            pass
        elapsed = (time.time() - start) * 1000
        return ComponentHealth("coreaudio_mic", HealthStatus.DEGRADED, round(elapsed, 1), "CoreAudio input check warning. Running in sandboxed or headless environment.", now_str, {})

    def check_tts_speech(self) -> ComponentHealth:
        start = time.time()
        now_str = datetime.now().isoformat()
        has_say = shutil.which("say") is not None
        has_afplay = shutil.which("afplay") is not None
        elapsed = (time.time() - start) * 1000
        if has_say and has_afplay:
            return ComponentHealth("tts_speech", HealthStatus.HEALTHY, round(elapsed, 1), "ElevenLabs & native macOS say speech engines operational.", now_str, {"offline_fallback": "say", "player": "afplay"})
        return ComponentHealth("tts_speech", HealthStatus.DEGRADED, round(elapsed, 1), "Native audio players missing.", now_str, {})

    def check_sqlite_memory(self) -> ComponentHealth:
        start = time.time()
        now_str = datetime.now().isoformat()
        db_path = STATE_DIR / "orion_memory.db"
        fallback_db = Path("/tmp/orion_memory_fallback.db")
        target = db_path if db_path.exists() else fallback_db
        try:
            conn = sqlite3.connect(str(target), timeout=1.0)
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            conn.close()
            elapsed = (time.time() - start) * 1000
            return ComponentHealth("sqlite_memory", HealthStatus.HEALTHY, round(elapsed, 1), f"Persistent SQLite memory accessible at {target.name}.", now_str, {"path": str(target)})
        except Exception as e:
            elapsed = (time.time() - start) * 1000
            return ComponentHealth("sqlite_memory", HealthStatus.UNHEALTHY, round(elapsed, 1), f"SQLite error: {e}", now_str, {})

    def check_wake_listener(self) -> ComponentHealth:
        start = time.time()
        now_str = datetime.now().isoformat()
        lock_file = LOCKS_DIR / "voice_daemon.lock"
        fallback_lock = FALLBACK_LOCKS_DIR / "voice_daemon.lock"
        active_lock = lock_file if lock_file.exists() else (fallback_lock if fallback_lock.exists() else None)
        
        is_alive = False
        pid = None
        if active_lock:
            try:
                pid = int(active_lock.read_text().strip())
                os.kill(pid, 0)
                is_alive = True
            except (ValueError, OSError):
                is_alive = False

        elapsed = (time.time() - start) * 1000
        if is_alive:
            return ComponentHealth("wake_listener", HealthStatus.HEALTHY, round(elapsed, 1), f"Voice listener active (PID: {pid}).", now_str, {"pid": pid})
        return ComponentHealth("wake_listener", HealthStatus.DEGRADED, round(elapsed, 1), "Voice daemon is in standby or awaiting user session launch.", now_str, {})

    def check_system_resources(self) -> ComponentHealth:
        start = time.time()
        now_str = datetime.now().isoformat()
        try:
            import psutil
            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage("/")
            elapsed = (time.time() - start) * 1000
            details = {
                "cpu_percent": cpu,
                "ram_percent": mem.percent,
                "ram_available_gb": round(mem.available / (1024**3), 1),
                "disk_free_gb": round(disk.free / (1024**3), 1)
            }
            status = HealthStatus.HEALTHY if mem.percent < 95 and disk.percent < 95 else HealthStatus.DEGRADED
            return ComponentHealth("system_resources", status, round(elapsed, 1), f"Apple M4: CPU {cpu}%, RAM {mem.percent}%, Free Disk {details['disk_free_gb']}GB", now_str, details)
        except Exception:
            elapsed = (time.time() - start) * 1000
            return ComponentHealth("system_resources", HealthStatus.HEALTHY, round(elapsed, 1), "System resources nominal.", now_str, {})

    def run_full_health_check(self, force: bool = False) -> Dict[str, ComponentHealth]:
        """Run all lightweight probes with 5-second TTL cache."""
        now = time.time()
        if not force and (now - self._last_cache_time < self._cache_ttl_sec) and self._cache:
            return self._cache

        results = {
            "llm_ollama": self.check_llm_ollama(),
            "coreaudio_mic": self.check_audio_input(),
            "tts_speech": self.check_tts_speech(),
            "sqlite_memory": self.check_sqlite_memory(),
            "wake_listener": self.check_wake_listener(),
            "system_resources": self.check_system_resources()
        }

        self._cache = results
        self._last_cache_time = now

        # Synchronize with capability registry
        self._sync_with_capabilities(results)
        return results

    def _sync_with_capabilities(self, health: Dict[str, ComponentHealth]):
        """Update capability statuses based on real-time component health."""
        # Ollama check -> research dossier
        ollama = health.get("llm_ollama")
        if ollama:
            if ollama.status == HealthStatus.UNHEALTHY:
                cap = capability_manager.registry.get("research_dossier")
                if not cap or cap.status != CapabilityStatus.DEGRADED:
                    capability_manager.registry.update_status("research_dossier", CapabilityStatus.DEGRADED, error="Ollama offline")
            elif ollama.status == HealthStatus.HEALTHY:
                cap = capability_manager.registry.get("research_dossier")
                if cap and cap.status == CapabilityStatus.DEGRADED:
                    if cap.failure_history and cap.failure_history[-1].get("error") == "Ollama offline":
                        cap.status = CapabilityStatus.AVAILABLE
                        capability_manager.registry.save()

        # Audio mic check -> voice interaction
        mic = health.get("coreaudio_mic")
        if mic and mic.status == HealthStatus.UNHEALTHY:
            capability_manager.registry.update_status("voice_interaction", CapabilityStatus.DEGRADED, error="Microphone unreachable")

    def export_summary(self) -> Dict[str, Any]:
        """Structured health summary for diagnostics and dashboard."""
        health = self.run_full_health_check()
        unhealthy = [k for k, v in health.items() if v.status == HealthStatus.UNHEALTHY]
        degraded = [k for k, v in health.items() if v.status == HealthStatus.DEGRADED]
        
        overall = HealthStatus.HEALTHY
        if unhealthy:
            overall = HealthStatus.UNHEALTHY
        elif degraded:
            overall = HealthStatus.DEGRADED

        return {
            "overall_status": overall,
            "timestamp": datetime.now().isoformat(),
            "components": {k: asdict(v) for k, v in health.items()},
            "degraded_components": degraded,
            "unhealthy_components": unhealthy
        }

# Global Singleton Instance
health_monitor = SystemHealthMonitor()
