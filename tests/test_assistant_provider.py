"""Validate provider configuration and response adaptation without live network calls.

Mocks and a local HTTP transport exercise the application provider module's model,
timeout, retry, storage, output-bound, and opt-in validation while keeping external
credentials and services out of the test process.
"""

import json
import sys
from types import SimpleNamespace

import httpx
import pytest
from openai import OpenAI

from app.assistant_provider import (
    DEFAULT_MODEL,
    MAX_OUTPUT_TOKENS,
    FunctionCall,
    OpenAIResponsesProvider,
    OllamaChatProvider,
    get_provider,
    configured_model,
)


def test_provider_defaults_to_verified_responses_model_and_requires_explicit_live_opt_in(monkeypatch):
    monkeypatch.delenv("ASSISTANT_LIVE_ENABLED", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key-canary")
    assert DEFAULT_MODEL == "gpt-6.1-sol"
    assert get_provider() is None


def test_provider_uses_bounded_timeout_and_disables_sdk_retries(monkeypatch):
    import app.assistant_provider as provider_module

    constructed = {}

    def fake_openai(**kwargs):
        constructed.update(kwargs)
        return SimpleNamespace(responses=object())

    monkeypatch.setattr(provider_module, "_provider", None)
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=fake_openai))
    monkeypatch.setenv("ASSISTANT_LIVE_ENABLED", "true")
    monkeypatch.setenv("ASSISTANT_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-only-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", "17")

    assert get_provider() is not None
    assert constructed["timeout"] == 17.0
    assert constructed["max_retries"] == 0


@pytest.mark.parametrize("value", ["0", "61", "invalid"])
def test_provider_rejects_out_of_range_timeout_without_constructing_sdk(monkeypatch, value):
    import app.assistant_provider as provider_module

    monkeypatch.setattr(provider_module, "_provider", None)
    monkeypatch.setenv("ASSISTANT_LIVE_ENABLED", "true")
    monkeypatch.setenv("ASSISTANT_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-only-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6.1-sol")
    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", value)

    assert get_provider() is None


def test_configured_model_rejects_invalid_identifier(monkeypatch):
    monkeypatch.setenv("OPENAI_MODEL", "gpt/unauthorized model")
    assert configured_model() == ""


def test_responses_adapter_sets_storage_and_output_bounds_without_live_network_calls():
    class FakeResponses:
        def __init__(self):
            self.kwargs = None

        def create(self, **kwargs):
            self.kwargs = kwargs
            return SimpleNamespace(
                output_text="test answer",
                output=[
                    SimpleNamespace(
                        model_dump=lambda **_kwargs: {
                            "type": "function_call",
                            "call_id": "call-1",
                            "name": "search_authorized_tickets",
                            "arguments": '{"query":"synthetic"}',
                        }
                    )
                ],
            )

    fake_responses = FakeResponses()
    provider = OpenAIResponsesProvider(SimpleNamespace(responses=fake_responses), "mock-model")
    result = provider.create_response(
        instructions="safe test instructions",
        input_items=[{"role": "user", "content": "synthetic test"}],
        tools=[{"type": "function", "name": "search_authorized_tickets"}],
    )

    assert result.output_text == "test answer"
    assert result.function_calls == [
        FunctionCall("call-1", "search_authorized_tickets", '{"query":"synthetic"}')
    ]
    assert fake_responses.kwargs["store"] is False
    assert fake_responses.kwargs["max_output_tokens"] == MAX_OUTPUT_TOKENS
    assert fake_responses.kwargs["tool_choice"] == "auto"
    assert fake_responses.kwargs["model"] == "mock-model"


def test_official_sdk_responses_call_uses_mock_http_transport_only():
    observed = {}

    def respond(request):
        observed.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "resp_synthetic",
                "object": "response",
                "created_at": 1,
                "model": "gpt-6.1-sol",
                "output": [
                    {
                        "id": "fc_synthetic",
                        "type": "function_call",
                        "status": "completed",
                        "arguments": '{"query":"synthetic"}',
                        "call_id": "call_synthetic",
                        "name": "search_authorized_tickets",
                    }
                ],
                "parallel_tool_calls": False,
                "tool_choice": "auto",
                "tools": [],
                "status": "completed",
            },
        )

    transport = httpx.MockTransport(respond)
    http_client = httpx.Client(transport=transport)
    sdk = OpenAI(
        api_key="synthetic-test-key",
        base_url="https://api.openai.com/v1",
        http_client=http_client,
        max_retries=0,
    )
    provider = OpenAIResponsesProvider(sdk, "gpt-6.1-sol")
    result = provider.create_response(
        instructions="test only",
        input_items=[{"role": "user", "content": "synthetic"}],
        tools=[
            {
                "type": "function",
                "name": "search_authorized_tickets",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                    "additionalProperties": False,
                },
                "strict": True,
            }
        ],
    )
    sdk.close()

    assert observed["model"] == "gpt-6.1-sol"
    assert observed["store"] is False
    assert observed["max_output_tokens"] == MAX_OUTPUT_TOKENS
    assert result.function_calls[0].name == "search_authorized_tickets"
    assert result.function_calls[0].call_id == "call_synthetic"


def test_ollama_chat_adapter_returns_text_and_translates_tool_calls():
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "message": {
                    "role": "assistant",
                    "content": "The document verifies the CEO Drive chooser.",
                    "tool_calls": [
                        {
                            "id": "call_local_1",
                            "function": {
                                "name": "search_selected_google_docs",
                                "arguments": {"query": "chooser"},
                            },
                        }
                    ],
                }
            }

    class FakeClient:
        def __init__(self):
            self.url = None
            self.kwargs = None

        def post(self, url, **kwargs):
            self.url = url
            self.kwargs = kwargs
            return FakeResponse()

    client = FakeClient()
    provider = OllamaChatProvider(
        client,
        "qwen-local",
        "http://127.0.0.1:11434/v1",
    )
    result = provider.create_response(
        instructions="safe local instructions",
        input_items=[{"role": "user", "content": "Find chooser documentation."}],
        tools=[
            {
                "type": "function",
                "name": "search_selected_google_docs",
                "description": "Search selected Docs.",
                "parameters": {"type": "object", "properties": {}},
                "strict": True,
            }
        ],
    )

    assert result.output_text == "The document verifies the CEO Drive chooser."
    assert result.function_calls == [
        FunctionCall("call_local_1", "search_selected_google_docs", '{"query":"chooser"}')
    ]
    assert client.kwargs["json"]["messages"][0] == {
        "role": "system",
        "content": "safe local instructions",
    }
    assert client.url == "http://127.0.0.1:11434/api/chat"
    assert client.kwargs["json"]["tools"][0]["function"]["name"] == "search_selected_google_docs"
    assert client.kwargs["json"]["options"]["num_predict"] == MAX_OUTPUT_TOKENS
    assert client.kwargs["json"]["think"] is False


def test_ollama_chat_adapter_rebuilds_tool_round_trip_messages():
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"role": "assistant", "content": "done"}}

    class FakeClient:
        def __init__(self):
            self.kwargs = None

        def post(self, _url, **kwargs):
            self.kwargs = kwargs
            return FakeResponse()

    client = FakeClient()
    provider = OllamaChatProvider(
        client,
        "qwen-local",
        "http://127.0.0.1:11434/v1",
    )
    provider.create_response(
        instructions="safe",
        input_items=[
            {"role": "user", "content": "look it up"},
            {
                "type": "ollama_chat_message",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_local_1",
                            "type": "function",
                            "function": {"name": "lookup", "arguments": "{}"},
                        }
                    ],
                },
            },
            {"type": "function_call_output", "call_id": "call_local_1", "output": "found"},
        ],
        tools=[],
    )

    messages = client.kwargs["json"]["messages"]
    assert messages[1]["role"] == "user"
    assert messages[2]["tool_calls"][0]["function"]["name"] == "lookup"
    assert messages[2]["tool_calls"][0]["function"]["arguments"] == {}
    assert messages[3] == {"role": "tool", "tool_name": "lookup", "content": "found"}
