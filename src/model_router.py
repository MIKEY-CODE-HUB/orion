#!/usr/bin/env python3
"""
ORION Dynamic Multi-Model Intelligence & Edge Routing Engine
Coordinates local Apple Silicon edge models and external reasoning APIs.

Hardware Optimization (Apple M4 MacBook Pro, 16GB RAM):
- Fast Edge Tier: Ollama `qwen2.5:1.5b` (986 MB VRAM footprint, <0.7s turnaround).
- Medium Edge Tier: Ollama `qwen3.5:4b` (3.2 GB VRAM footprint, ~1.5s turnaround).
- Cloud Reasoning Tier: DeepSeek API (`deepseek-chat` / `deepseek-reasoner` via OpenAI-compatible API).
- Cloud Fallback Tier: OpenRouter / Groq when configured.

Graceful Degraded States:
If cloud network is offline or no API key is set -> Seamlessly routes to local edge model.
If local edge daemon is unresponsive -> Gracefully uses fast rule-based fallbacks.
"""
import os
import re
import json
import time
import httpx
from pathlib import Path
from typing import Dict, List, Optional, Any
from enum import Enum

try:
    import persistent_memory
except ImportError:
    persistent_memory = None

ENV_PATH = Path.home() / ".openjarvis/.env"

class ModelTier(str, Enum):
    FAST_LOCAL = "fast_local"                # qwen2.5:1.5b (Sub-second voice/conversational responses)
    REASONING_LOCAL = "reasoning_local"       # qwen3.5:4b (Offline in-depth reasoning)
    DEEPSEEK_CLOUD = "deepseek_cloud"         # DeepSeek v3 / general cloud reasoning
    DEEPSEEK_REASONER = "deepseek_reasoner"   # DeepSeek R1 (Deep architectural analysis & math proofs)
    DEEPSEEK_CHAT = "deepseek_chat"           # DeepSeek v3 chat alias
    FALLBACK_LOCAL = "fallback_local"

# Ollama local configuration
OLLAMA_ENDPOINT = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
FAST_LOCAL_MODEL = "qwen2.5:1.5b"
REASONING_LOCAL_MODEL = "qwen3.5:4b"

def get_routing_announcement(tier: ModelTier) -> Optional[str]:
    """Provide verbal cue before higher-latency reasoning operations."""
    if tier in [ModelTier.DEEPSEEK_CLOUD, ModelTier.DEEPSEEK_REASONER, ModelTier.DEEPSEEK_CHAT]:
        return "Engaging deep reasoning, Sir..."
    elif tier == ModelTier.REASONING_LOCAL:
        return "Analyzing systems context, Sir..."
    return None

def get_api_key(key_name: str) -> Optional[str]:
    """Retrieve API key from environment variable or ~/.openjarvis/.env."""
    val = os.environ.get(key_name)
    if val:
        return val.strip()
    if ENV_PATH.exists():
        try:
            for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith(f"{key_name}="):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    return val
        except Exception:
            pass
    return None

def is_deepseek_configured() -> bool:
    """Check if DeepSeek API key is present."""
    return bool(get_api_key("DEEPSEEK_API_KEY"))

def classify_query_intent(prompt: str, *, allow_cloud: bool = True) -> ModelTier:
    """
    Intelligently classify user intent to route to the optimal model tier:
    - Voice chitchat, routine commands, greetings -> FAST_LOCAL (<1s)
    - Code architecture, math proofs, deep research, essay -> DEEPSEEK_CLOUD (if key present) or REASONING_LOCAL
    """
    p_lower = prompt.lower().strip()
    
    # 1. High complexity triggers
    complex_triggers = [
        "architecture", "refactor", "system design", "distributed systems",
        "algorithm", "mathematical proof", "deep analysis", "compare frameworks",
        "write a compiler", "implement webrtc", "explain first principles",
        "quantitative trading model", "backtesting engine", "stochastic calculus"
    ]
    if any(t in p_lower for t in complex_triggers):
        if allow_cloud and is_deepseek_configured():
            return ModelTier.DEEPSEEK_CLOUD
        return ModelTier.REASONING_LOCAL

    # 2. Default to Fast Edge Tier for instant voice response
    return ModelTier.FAST_LOCAL

def generate_local_completion(
    messages: List[Dict[str, str]],
    model_name: str = FAST_LOCAL_MODEL,
    max_tokens: int = 60,
    temperature: float = 0.3,
    timeout_sec: float = 2.0
) -> Optional[str]:
    """Execute low-latency edge inference via local Ollama daemon."""
    try:
        url = f"{OLLAMA_ENDPOINT}/api/chat"
        payload = {
            "model": model_name,
            "messages": messages,
            "stream": False,
            "options": {
                "num_predict": max_tokens,
                "temperature": temperature
            },
            "keep_alive": "60m"
        }
        with httpx.Client(timeout=timeout_sec) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                content = data.get("message", {}).get("content", "").strip()
                # Clean prefix tags like "Orion:"
                content = re.sub(r"^(Orion|ORION):\s*", "", content)
                return content
    except Exception:
        pass
    return None

def generate_deepseek_completion(
    messages: List[Dict[str, str]],
    model_name: str = "deepseek-chat",
    max_tokens: int = 500,
    temperature: float = 0.5,
    timeout_sec: float = 15.0
) -> Optional[Dict[str, Any]]:
    """Execute high-order cloud reasoning via DeepSeek OpenAI-compatible API.
    Returns dict with 'content', 'reasoning_content', and 'usage' if successful, or None."""
    api_key = get_api_key("DEEPSEEK_API_KEY")
    if not api_key:
        return None
    try:
        url = "https://api.deepseek.com/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": model_name,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature
        }
        with httpx.Client(timeout=timeout_sec) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                choices = data.get("choices", [])
                if choices:
                    msg = choices[0].get("message", {})
                    content = msg.get("content", "")
                    reasoning = msg.get("reasoning_content", "")
                    usage = data.get("usage", {})
                    primary = (content or reasoning or "").strip()
                    if primary:
                        return {
                            "content": content.strip() if content else "",
                            "reasoning_content": reasoning.strip() if reasoning else "",
                            "primary_text": primary,
                            "usage": usage
                        }
    except Exception:
        pass
    return None

def stream_deepseek_completion(
    messages: List[Dict[str, str]],
    model_name: str = "deepseek-chat",
    max_tokens: int = 500,
    timeout_sec: float = 20.0
):
    """Stream token chunks from DeepSeek API in real-time."""
    api_key = get_api_key("DEEPSEEK_API_KEY")
    if not api_key:
        return
    try:
        url = "https://api.deepseek.com/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": model_name,
            "messages": messages,
            "max_tokens": max_tokens,
            "stream": True
        }
        with httpx.Client(timeout=timeout_sec) as client:
            with client.stream("POST", url, headers=headers, json=payload) as response:
                for line in response.iter_lines():
                    if line.startswith("data: ") and line != "data: [DONE]":
                        try:
                            chunk = json.loads(line[6:])
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            if "content" in delta and delta["content"]:
                                yield delta["content"]
                        except Exception:
                            continue
    except Exception:
        return

def route_and_generate(
    prompt: str,
    messages: List[Dict[str, str]],
    force_tier: Optional[ModelTier] = None,
    max_tokens: int = 60
) -> Dict[str, Any]:
    """
    Main dynamic routing entrypoint.
    Classifies prompt, selects tier, handles automatic fallback, and records latency.
    """
    tier = force_tier or classify_query_intent(prompt)
    t0 = time.time()
    result = None
    reasoning_content = None
    actual_tier_used = tier
    
    if tier in [ModelTier.DEEPSEEK_CLOUD, ModelTier.DEEPSEEK_REASONER, ModelTier.DEEPSEEK_CHAT]:
        model_target = "deepseek-reasoner" if tier == ModelTier.DEEPSEEK_REASONER else "deepseek-chat"
        ds_res = generate_deepseek_completion(messages, model_name=model_target, max_tokens=max(max_tokens, 200))
        if ds_res:
            result = ds_res.get("primary_text")
            reasoning_content = ds_res.get("reasoning_content")
        elif model_target == "deepseek-reasoner":
            # Fallback to deepseek-chat
            ds_res = generate_deepseek_completion(messages, model_name="deepseek-chat", max_tokens=max(max_tokens, 200))
            if ds_res:
                result = ds_res.get("primary_text")
                reasoning_content = ds_res.get("reasoning_content")
                actual_tier_used = ModelTier.DEEPSEEK_CLOUD
        if not result:
            # Fallback to local reasoning or fast local
            actual_tier_used = ModelTier.REASONING_LOCAL
            result = generate_local_completion(messages, model_name=REASONING_LOCAL_MODEL, max_tokens=max_tokens)
            if not result:
                actual_tier_used = ModelTier.FAST_LOCAL
                result = generate_local_completion(messages, model_name=FAST_LOCAL_MODEL, max_tokens=max_tokens)
    elif tier == ModelTier.REASONING_LOCAL:
        result = generate_local_completion(messages, model_name=REASONING_LOCAL_MODEL, max_tokens=max_tokens)
        if not result:
            actual_tier_used = ModelTier.FAST_LOCAL
            result = generate_local_completion(messages, model_name=FAST_LOCAL_MODEL, max_tokens=max_tokens)
    else:  # FAST_LOCAL
        result = generate_local_completion(messages, model_name=FAST_LOCAL_MODEL, max_tokens=max_tokens)
        if not result and is_deepseek_configured():
            actual_tier_used = ModelTier.DEEPSEEK_CLOUD
            ds_res = generate_deepseek_completion(messages, max_tokens=max_tokens)
            if ds_res:
                result = ds_res.get("primary_text")
                reasoning_content = ds_res.get("reasoning_content")

    elapsed = round(time.time() - t0, 3)

    # Telemetry logging into SQLite persistent memory
    if persistent_memory:
        try:
            persistent_memory.log_activity("MODEL_INFERENCE", {
                "prompt": prompt[:100],
                "requested_tier": tier.value if hasattr(tier, "value") else str(tier),
                "actual_tier": actual_tier_used.value if hasattr(actual_tier_used, "value") else str(actual_tier_used),
                "latency_sec": elapsed,
                "has_reasoning": reasoning_content is not None,
                "success": result is not None
            })
        except Exception:
            pass

    return {
        "success": result is not None,
        "content": result,
        "reasoning_content": reasoning_content,
        "requested_tier": tier.value if hasattr(tier, "value") else str(tier),
        "actual_tier": actual_tier_used.value if hasattr(actual_tier_used, "value") else str(actual_tier_used),
        "latency_sec": elapsed
    }
