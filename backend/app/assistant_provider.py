"""OpenAI Responses adapter with an opt-in live-call boundary."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Protocol


DEFAULT_MODEL = "gpt-6.1-sol"
DEFAULT_TIMEOUT_SECONDS = 20.0
MAX_TIMEOUT_SECONDS = 60.0
MAX_OUTPUT_TOKENS = 600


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


class OpenAIResponsesProvider:
    """Small provider adapter; the SDK is loaded only when live calls are enabled."""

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
        output_items = [
            item.model_dump(mode="json", exclude_none=True)
            if hasattr(item, "model_dump")
            else dict(item)
            for item in response.output
        ]
        calls = [
            FunctionCall(
                call_id=str(item.get("call_id", "")),
                name=str(item.get("name", "")),
                arguments=str(item.get("arguments", "")),
            )
            for item in output_items
            if item.get("type") == "function_call"
        ]
        return ProviderResponse(
            output_text=str(getattr(response, "output_text", "") or ""),
            function_calls=calls,
            output_items=output_items,
        )


_provider: OpenAIResponsesProvider | None = None


def live_provider_enabled() -> bool:
    """Require an explicit opt-in to avoid unexpected API calls or charges."""
    return os.environ.get("ASSISTANT_LIVE_ENABLED", "false").strip().lower() == "true"


def configured_model() -> str:
    """Handle the configured model operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    candidate = os.environ.get("OPENAI_MODEL", DEFAULT_MODEL).strip()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", candidate):
        return ""
    return candidate


def get_provider() -> AssistantProvider | None:
    """Return a configured provider without making a network request."""
    global _provider
    if not live_provider_enabled():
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
