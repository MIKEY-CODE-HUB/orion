#!/usr/bin/env python3
"""
ORION Provider-Neutral Model Adapter & Tool-Calling Gateway (Milestone M2)
Decouples intelligence generation from specific LLM providers.
Supports:
- Local edge inference (Ollama / Qwen)
- Cloud reasoning endpoints (OpenAI / DeepSeek / Anthropic compatible)
- Deterministic mock provider for safe offline test execution
- Structured tool-calling contract schemas
- Automatic fallback and telemetry logging
"""
import asyncio
import ipaddress
import os
import time
import json
import httpx
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Any, Callable
from pathlib import Path
from urllib.parse import urlsplit

# Add src to path
SRC_DIR = Path(__file__).resolve().parent

try:
    import persistent_memory
except ImportError:
    persistent_memory = None


@dataclass
class ModelMessage:
    role: str  # 'system', 'user', 'assistant', 'tool'
    content: str
    name: Optional[str] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = {"role": self.role, "content": self.content}
        if self.name:
            d["name"] = self.name
        if self.tool_calls:
            d["tool_calls"] = self.tool_calls
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        return d


@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass
class ModelRequest:
    messages: List[ModelMessage]
    model_name: Optional[str] = None
    temperature: float = 0.2
    max_tokens: int = 2048
    tools: Optional[List[ToolDefinition]] = None
    stream: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    allow_mock: bool = False


@dataclass
class ModelResponse:
    content: str
    role: str = "assistant"
    tool_calls: Optional[List[Dict[str, Any]]] = None
    model_name: str = ""
    provider_name: str = ""
    usage: Dict[str, int] = field(default_factory=lambda: {"prompt_tokens": 0, "completion_tokens": 0})
    latency_sec: float = 0.0
    finish_reason: str = "stop"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BaseModelProvider(ABC):
    """Abstract interface for all language model providers."""

    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def generate(self, request: ModelRequest) -> ModelResponse:
        """Execute inference against the provider."""
        pass

    @abstractmethod
    def health_check(self) -> bool:
        """Check if provider endpoint and credentials are operational."""
        pass


class PrivateModelConfigurationError(ValueError):
    pass


class InvalidModelResponse(ValueError):
    pass


class OllamaModelProvider(BaseModelProvider):
    """Local edge model provider via Ollama HTTP API."""

    def __init__(self, host: Optional[str] = None, default_model: str = "qwen2.5:1.5b", timeout_sec: float = 5.0):
        super().__init__("ollama_local")
        self.host = host or os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
        self.default_model = default_model
        self.timeout_sec = timeout_sec

    def health_check(self) -> bool:
        try:
            resp = httpx.get(f"{self.host}/api/tags", timeout=1.0)
            return resp.status_code == 200
        except Exception:
            return False

    def _chat_payload(self, request):
        return {
            "model": request.model_name or self.default_model,
            "messages": [message.to_dict() for message in request.messages],
            "stream": False,
            "options": {"temperature": request.temperature, "num_predict": request.max_tokens},
        }

    def _chat_response(self, data, model, started):
        message = data.get("message", {})
        return ModelResponse(
            content=message.get("content", ""),
            role=message.get("role", "assistant"),
            model_name=model,
            provider_name=self.name,
            usage={
                "prompt_tokens": data.get("prompt_eval_count", 0),
                "completion_tokens": data.get("eval_count", 0),
            },
            latency_sec=round(time.monotonic() - started, 3),
        )

    def generate(self, request: ModelRequest) -> ModelResponse:
        started = time.monotonic()
        payload = self._chat_payload(request)
        try:
            response = httpx.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout_sec)
            response.raise_for_status()
            return self._chat_response(response.json(), payload["model"], started)
        except Exception as exc:
            raise RuntimeError(f"Ollama inference failed: {exc}") from exc

    async def generate_local_bounded(self, request: ModelRequest, *, deadline: float, context_tokens: int):
        """Private assistant transport. One loopback call with an absolute deadline."""
        started = time.monotonic()
        try:
            host = urlsplit(self.host)
            address = ipaddress.ip_address(host.hostname or "")
            valid_port = host.port is not None and host.port > 0
        except ValueError:
            raise PrivateModelConfigurationError("Invalid private Ollama address") from None
        if not address.is_loopback or host.scheme != "http" or host.username is not None or host.password is not None:
            raise PrivateModelConfigurationError("Private assistant requires an HTTP loopback Ollama address")
        if not valid_port or host.path not in {"", "/"} or host.query or host.fragment:
            raise PrivateModelConfigurationError("Invalid private Ollama endpoint")
        payload = self._chat_payload(request)
        payload["options"]["num_ctx"] = context_tokens
        body = bytearray()
        async with asyncio.timeout(deadline):
            async with httpx.AsyncClient(
                trust_env=False, timeout=deadline, headers={"Accept-Encoding": "identity"},
            ) as client:
                async with client.stream("POST", f"{self.host.rstrip('/')}/api/chat", json=payload) as response:
                    response.raise_for_status()
                    if response.headers.get("Content-Encoding", "identity") != "identity":
                        raise InvalidModelResponse("Unexpected provider response encoding")
                    async for chunk in response.aiter_raw(chunk_size=8192):
                        if len(body) + len(chunk) > 64 * 1024:
                            raise InvalidModelResponse("Provider response exceeds limit")
                        body.extend(chunk)
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            raise InvalidModelResponse("Invalid Ollama JSON response") from None
        if not isinstance(data, dict) or data.get("done") is not True or not isinstance(data.get("message"), dict):
            raise InvalidModelResponse("Incomplete Ollama response")
        if data["message"].get("tool_calls"):
            raise InvalidModelResponse("Unexpected tool request in text-only conversation")
        return self._chat_response(data, payload["model"], started)


class OpenAICompatibleProvider(BaseModelProvider):
    """Frontier cloud reasoning provider via standard OpenAI-compatible endpoints."""

    def __init__(
        self,
        base_url: str = "https://api.deepseek.com/v1",
        api_key_env: str = "DEEPSEEK_API_KEY",
        default_model: str = "deepseek-chat",
        timeout_sec: float = 15.0,
    ):
        super().__init__("openai_compatible")
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.default_model = default_model
        self.timeout_sec = timeout_sec

    def _get_api_key(self) -> Optional[str]:
        val = os.environ.get(self.api_key_env)
        if val:
            return val.strip()
        env_file = Path.home() / ".openjarvis/.env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if line.startswith(f"{self.api_key_env}="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
        return None

    def health_check(self) -> bool:
        return bool(self._get_api_key())

    def generate(self, request: ModelRequest) -> ModelResponse:
        api_key = self._get_api_key()
        if not api_key:
            raise ValueError(f"Missing API key for {self.api_key_env}")

        t0 = time.time()
        model = request.model_name or self.default_model

        payload: Dict[str, Any] = {
            "model": model,
            "messages": [m.to_dict() for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": False,
        }

        if request.tools:
            payload["tools"] = [t.to_dict() for t in request.tools]

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
                timeout=self.timeout_sec,
            )
            resp.raise_for_status()
            data = resp.json()
            latency = time.time() - t0

            choice = data["choices"][0]
            msg = choice["message"]
            raw_tools = msg.get("tool_calls")

            return ModelResponse(
                content=msg.get("content") or "",
                role=msg.get("role", "assistant"),
                tool_calls=raw_tools,
                model_name=model,
                provider_name=self.name,
                usage=data.get("usage", {}),
                latency_sec=round(latency, 3),
                finish_reason=choice.get("finish_reason", "stop"),
            )
        except Exception as e:
            raise RuntimeError(f"Cloud provider inference failed: {e}")


class DeterministicMockProvider(BaseModelProvider):
    """
    Verifiable deterministic model provider for tests and safe offline execution.
    Can be pre-loaded with scripted responses or mock tool invocations.
    """

    def __init__(self, name: str = "mock_deterministic"):
        super().__init__(name)
        self.preloaded_responses: Dict[str, str] = {}
        self.preloaded_tool_calls: Dict[str, List[Dict[str, Any]]] = {}
        self.call_history: List[ModelRequest] = []

    def set_response(self, prompt_substring: str, response_text: str):
        self.preloaded_responses[prompt_substring.lower()] = response_text

    def set_tool_call(self, prompt_substring: str, tool_calls: List[Dict[str, Any]]):
        self.preloaded_tool_calls[prompt_substring.lower()] = tool_calls

    def health_check(self) -> bool:
        return True

    def generate(self, request: ModelRequest) -> ModelResponse:
        self.call_history.append(request)
        combined_text = " ".join([m.content for m in request.messages]).lower()

        # Check for tool call trigger
        for pattern, tc in self.preloaded_tool_calls.items():
            if pattern in combined_text:
                return ModelResponse(
                    content="",
                    tool_calls=tc,
                    model_name=request.model_name or "mock_model",
                    provider_name=self.name,
                    finish_reason="tool_calls",
                )

        # Check for scripted response
        for pattern, reply in self.preloaded_responses.items():
            if pattern in combined_text:
                return ModelResponse(
                    content=reply,
                    model_name=request.model_name or "mock_model",
                    provider_name=self.name,
                )

        # Default fallback synthesis
        return ModelResponse(
            content=f"Deterministic synthesis: Acknowledged '{request.messages[-1].content[:60]}...'",
            model_name=request.model_name or "mock_model",
            provider_name=self.name,
        )


class UnifiedModelAdapter:
    """
    Central model gateway coordinating routing, provider fallback, and telemetry.
    """

    def __init__(self):
        self.providers: Dict[str, BaseModelProvider] = {}
        self._register_default_providers()

    def _register_default_providers(self):
        self.providers["ollama"] = OllamaModelProvider()
        self.providers["deepseek"] = OpenAICompatibleProvider(
            base_url="https://api.deepseek.com/v1",
            api_key_env="DEEPSEEK_API_KEY",
            default_model="deepseek-chat",
        )
        self.providers["mock"] = DeterministicMockProvider()

    def register_provider(self, name: str, provider: BaseModelProvider):
        provider.name = name
        self.providers[name] = provider

    def get_provider(self, name: str) -> Optional[BaseModelProvider]:
        return self.providers.get(name)

    def generate_with_fallback(
        self,
        request: ModelRequest,
        preferred_provider: Optional[str] = None,
        allow_mock: bool = False,
    ) -> ModelResponse:
        """
        Executes request trying preferred provider first, followed by real available providers.
        P0 FIX: Mock fallback is NEVER used in production/live mode.
        Mock provider is strictly gated behind allow_mock=True or ORION_TEST_MODE=1.
        If real providers fail in production, raises RuntimeError with provider error.
        """
        is_test_mode = allow_mock or request.allow_mock or os.environ.get("ORION_TEST_MODE") == "1"

        chain = []
        if preferred_provider and preferred_provider in self.providers:
            if preferred_provider != "mock" or is_test_mode:
                chain.append(preferred_provider)

        # Standard priority: deepseek (if configured) -> ollama
        if "deepseek" in self.providers and "deepseek" not in chain and self.providers["deepseek"].health_check():
            chain.append("deepseek")
        if "ollama" in self.providers and "ollama" not in chain:
            chain.append("ollama")

        # Mock is ONLY permitted in test mode
        if is_test_mode and "mock" in self.providers and "mock" not in chain:
            chain.append("mock")

        last_err = None
        for p_name in chain:
            p = self.providers[p_name]
            try:
                if p_name != "mock" and not p.health_check():
                    continue
                resp = p.generate(request)

                # Record telemetry
                if persistent_memory:
                    try:
                        persistent_memory.record_activity(
                            "MODEL_INFERENCE",
                            f"Provider: {p_name}, Model: {resp.model_name}, Latency: {resp.latency_sec}s",
                        )
                    except Exception:
                        pass

                return resp
            except Exception as e:
                last_err = e
                continue

        # P0 Guarantee: In live production, fail loudly and truthfully
        if not is_test_mode:
            raise RuntimeError(
                f"All configured live model providers failed or are offline. "
                f"Production execution will not simulate model success. Last error: {last_err}"
            )

        # In explicitly authorized test mode, mock can be engaged
        mock_p = self.providers.get("mock") or DeterministicMockProvider()
        return mock_p.generate(request)


# Global singleton instance
model_adapter = UnifiedModelAdapter()
