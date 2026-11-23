"""OpenAI Responses adapter with an opt-in live-call boundary."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlsplit


DEFAULT_MODEL = "gpt-6.1-sol"
DEFAULT_TIMEOUT_SECONDS = 20.0
MAX_TIMEOUT_SECONDS = 60.0
MAX_OUTPUT_TOKENS = 600
DEFAULT_ASSISTANT_PROVIDER = "ollama"
DEFAULT_OLLAMA_MODEL = "qwen3.5:9b"
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
DEFAULT_OLLAMA_TIMEOUT_SECONDS = 60.0
MAX_OLLAMA_TIMEOUT_SECONDS = 180.0


@dataclass(frozen=True)
class FunctionCall:
    call_id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ProviderResponse:
    output_text: str
    function_calls: list[FunctionCall]
    output_items: list[dict[str, Any]]


class AssistantProvider(Protocol):
    model: str
    provider_name: str

    # Keep the provider contract explicit so the live adapter and test doubles share one data shape.
    def create_response(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse:
        """Describe the provider response contract implemented by concrete adapters."""
        ...


def _provider_response(response: Any) -> ProviderResponse:
    """Normalize a Responses API result for the guarded assistant tool loop."""
    output_items = [
        item.model_dump(mode="json", exclude_none=True)
        if hasattr(item, "model_dump")
        else dict(item)
        for item in response.output
    ]
    calls = []
    for item in output_items:
        if item.get("type") != "function_call":
            continue
        arguments = item.get("arguments", "")
        if not isinstance(arguments, str):
            import json

            arguments = json.dumps(arguments, ensure_ascii=False, separators=(",", ":"))
        calls.append(
            FunctionCall(
                call_id=str(item.get("call_id", "")),
                name=str(item.get("name", "")),
                arguments=arguments,
            )
        )
    return ProviderResponse(
        output_text=str(getattr(response, "output_text", "") or ""),
        function_calls=calls,
        output_items=output_items,
    )


class OpenAIResponsesProvider:
    """Small provider adapter; the SDK is loaded only when live calls are enabled."""

    provider_name = "openai"

    def __init__(self, client: Any, model: str) -> None:
        """Internal helper for the init step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
        self._client = client
        self.model = model

    def create_response(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse:
        """Handle the create response operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
        response = self._client.responses.create(
            model=self.model,
            instructions=instructions,
            input=input_items,
            tools=tools,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            store=False,
            tool_choice="auto",
        )
        return _provider_response(response)


class OllamaChatProvider:
    """Use Ollama's loopback chat API without cloud credentials.

    Qwen 3.5 may place the entire completion in its private thinking field and
    leave the visible answer empty when thinking is enabled. The native Ollama
    API exposes a documented top-level ``think`` switch, so disable it and
    consume only ``message.content``.
    """

    provider_name = "ollama"

    def __init__(self, client: Any, model: str, base_url: str) -> None:
        self._client = client
        self.model = model
        self._base_url = base_url.rstrip("/").removesuffix("/v1")

    def create_response(
        self,
        *,
        instructions: str,
        input_items: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ProviderResponse:
        messages: list[dict[str, Any]] = [{"role": "system", "content": instructions}]
        tool_names: dict[str, str] = {}
        for item in input_items:
            if item.get("type") == "ollama_chat_message":
                message = item.get("message")
                if isinstance(message, dict):
                    message_copy = dict(message)
                    if message_copy.get("role") == "assistant":
                        normalized_calls = []
                        for tool_call in message_copy.get("tool_calls") or []:
                            if not isinstance(tool_call, dict):
                                continue
                            function = tool_call.get("function")
                            if not isinstance(function, dict):
                                continue
                            call_id = str(tool_call.get("id", ""))
                            name = str(function.get("name", ""))
                            if call_id:
                                tool_names[call_id] = name
                            arguments = function.get("arguments", {})
                            if isinstance(arguments, str):
                                import json

                                try:
                                    arguments = json.loads(arguments)
                                except json.JSONDecodeError:
                                    arguments = {}
                            normalized_calls.append(
                                {
                                    "function": {
                                        "name": name,
                                        "arguments": arguments if isinstance(arguments, dict) else {},
                                    }
                                }
                            )
                        if "tool_calls" in message_copy:
                            message_copy["tool_calls"] = normalized_calls
                    messages.append(message_copy)
            elif item.get("type") == "function_call_output":
                call_id = str(item.get("call_id", ""))
                messages.append(
                    {
                        "role": "tool",
                        "tool_name": str(item.get("tool_name", "") or tool_names.get(call_id, "")),
                        "content": str(item.get("output", "")),
                    }
                )
            elif item.get("type") in {"function_call", "message"}:
                continue
            else:
                role = item.get("role")
                if role in {"user", "assistant", "system"}:
                    messages.append({"role": role, "content": _chat_content(item.get("content"))})

        request: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {"num_predict": MAX_OUTPUT_TOKENS},
        }
        if tools:
            request["tools"] = [_chat_tool(tool) for tool in tools]
        response = self._client.post(f"{self._base_url}/api/chat", json=request)
        response.raise_for_status()
        payload = response.json()
        message = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(message, dict):
            return ProviderResponse("", [], [])
        content = _chat_content(message.get("content"))
        calls: list[FunctionCall] = []
        chat_tool_calls: list[dict[str, Any]] = []
        for index, tool_call in enumerate(message.get("tool_calls") or []):
            function = tool_call.get("function") if isinstance(tool_call, dict) else None
            if not isinstance(function, dict):
                continue
            name = str(function.get("name", "") or "")
            arguments = function.get("arguments", "")
            if not isinstance(arguments, str):
                import json

                arguments = json.dumps(arguments, ensure_ascii=False, separators=(",", ":"))
            call_id = str(tool_call.get("id", "") or f"ollama-call-{index + 1}")
            calls.append(FunctionCall(call_id, name, arguments))
            chat_tool_calls.append(
                {
                    "id": call_id,
                    "function": {"name": name, "arguments": arguments},
                }
            )

        assistant_message: dict[str, Any] = {"role": "assistant", "content": content}
        if chat_tool_calls:
            assistant_message["tool_calls"] = chat_tool_calls
        output_items = [{"type": "ollama_chat_message", "message": assistant_message}]
        return ProviderResponse(content, calls, output_items)

    def is_ready(self) -> bool:
        """Check the local service and required model without sending user data."""
        try:
            import httpx

            root_url = self._base_url.removesuffix("/v1")
            response = httpx.get(
                f"{root_url}/api/tags",
                timeout=1.0,
                trust_env=False,
            )
            response.raise_for_status()
            models = response.json().get("models", [])
            return any(
                isinstance(item, dict)
                and str(item.get("name", item.get("model", ""))) == self.model
                for item in models
            )
        except Exception:
            return False


def _chat_content(content: Any) -> str:
    """Normalize Ollama/OpenAI chat message content to plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(item.get("text", ""))
            for item in content
            if isinstance(item, dict) and isinstance(item.get("text", ""), str)
        )
    return ""


def _chat_tool(tool: dict[str, Any]) -> dict[str, Any]:
    """Translate a Responses-style function schema for Ollama's chat API."""
    function = {
        key: tool[key]
        for key in ("name", "description", "parameters", "strict")
        if key in tool
    }
    return {"type": "function", "function": function}


_provider: AssistantProvider | None = None


def live_provider_enabled() -> bool:
    """Require an explicit opt-in to avoid unexpected API calls or charges."""
    return os.environ.get("ASSISTANT_LIVE_ENABLED", "false").strip().lower() == "true"


def configured_model() -> str:
    """Handle the configured model operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    candidate = os.environ.get("OPENAI_MODEL", DEFAULT_MODEL).strip()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", candidate):
        return ""
    return candidate


def _valid_model(value: str) -> str:
    candidate = value.strip()
    return candidate if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,99}", candidate) else ""


def _valid_ollama_base_url(value: str) -> str:
    candidate = value.strip().rstrip("/")
    try:
        parsed = urlsplit(candidate)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/v1"}
        ):
            return ""
    except ValueError:
        return ""
    return f"{candidate}/v1" if parsed.path == "" else candidate


def get_provider() -> AssistantProvider | None:
    """Return a configured provider without making a network request."""
    global _provider
    if not live_provider_enabled():
        return None

    provider_name = os.environ.get(
        "ASSISTANT_PROVIDER", DEFAULT_ASSISTANT_PROVIDER
    ).strip().lower()
    if provider_name == "ollama":
        base_url = _valid_ollama_base_url(
            os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
        )
        model = _valid_model(os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL))
        try:
            timeout = float(
                os.environ.get(
                    "OLLAMA_TIMEOUT_SECONDS", str(DEFAULT_OLLAMA_TIMEOUT_SECONDS)
                )
            )
        except ValueError:
            return None
        if not base_url or not model or not 1.0 <= timeout <= MAX_OLLAMA_TIMEOUT_SECONDS:
            return None
        if _provider is None:
            try:
                import httpx
            except ImportError:
                return None
            _provider = OllamaChatProvider(
                httpx.Client(trust_env=False, timeout=timeout),
                model=model,
                base_url=base_url,
            )
        return _provider

    if provider_name != "openai":
        return None

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    model = configured_model()
    try:
        timeout = float(os.environ.get("OPENAI_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
    except ValueError:
        return None
    if not api_key or not model or not 1.0 <= timeout <= MAX_TIMEOUT_SECONDS:
        return None
    if _provider is None:
        try:
            from openai import OpenAI
        except ImportError:
            return None
        _provider = OpenAIResponsesProvider(
            OpenAI(api_key=api_key, timeout=timeout, max_retries=0),
            model=model,
        )
    return _provider
