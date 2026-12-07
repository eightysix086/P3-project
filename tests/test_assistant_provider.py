# These cases use controlled provider responses to check how each provider’s format is translated into the
# shared assistant response, including text and requested operations.

"""Validate provider configuration and response adaptation without live network calls.

Mocks and a local HTTP transport exercise the application provider module's model,
timeout, retry, storage, output-bound, and opt-in validation while keeping external
credentials and services out of the test process.
"""

# Bring in JSON for reading and writing JSON data.
import json
# Make sys available in this file.
import sys
# Make simple namespace available in this file.
from types import SimpleNamespace

# Make httpx available in this file.
import httpx
# Bring in pytest for running automated checks.
import pytest
# Make open ai available in this file.
from openai import OpenAI

# Use the listed helpers from the project’s assistant provider file.
from app.assistant_provider import (
    # Bring in default model.
    DEFAULT_MODEL,
    # Bring in max output tokens.
    MAX_OUTPUT_TOKENS,
    # Bring in function call.
    FunctionCall,
    # Bring in open ai responses provider.
    OpenAIResponsesProvider,
    # Bring in ollama chat provider.
    OllamaChatProvider,
    # Bring in get provider.
    get_provider,
    # Bring in configured model.
    configured_model,
)


# Check that provider defaults to verified responses model and requires explicit live opt in.
def test_provider_defaults_to_verified_responses_model_and_requires_explicit_live_opt_in(monkeypatch):
    # Run delenv using “ASSISTANT_LIVE_ENABLED”.
    monkeypatch.delenv("ASSISTANT_LIVE_ENABLED", raising=False)
    # Run setenv using “OPENAI_API_KEY”.
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key-canary")
    # Fail this check unless default model equals “gpt-6.1-sol”.
    assert DEFAULT_MODEL == "gpt-6.1-sol"
    # Fail this check unless get provider is no value.
    assert get_provider() is None


# Check that provider uses bounded timeout and disables sdk retries.
def test_provider_uses_bounded_timeout_and_disables_sdk_retries(monkeypatch):
    # Use provider module from the project’s assistant provider file.
    import app.assistant_provider as provider_module

    # Start a lookup table named constructed.
    constructed = {}

    # Work with fake openai.
    def fake_openai(**kwargs):
        # Update kwargs to constructed.
        constructed.update(kwargs)
        # Return simple namespace using responses set to object to the caller.
        return SimpleNamespace(responses=object())

    # Run setattr using provider module.
    monkeypatch.setattr(provider_module, "_provider", None)
    # Run setitem using modules from sys.
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=fake_openai))
    # Run setenv using “ASSISTANT_LIVE_ENABLED”.
    monkeypatch.setenv("ASSISTANT_LIVE_ENABLED", "true")
    # Run setenv using “ASSISTANT_PROVIDER”.
    monkeypatch.setenv("ASSISTANT_PROVIDER", "openai")
    # Run setenv using “OPENAI_API_KEY”.
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-only-test-key")
    # Run setenv using “OPENAI_MODEL”.
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6.1-sol")
    # Run setenv using “OPENAI_TIMEOUT_SECONDS”.
    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", "17")

    # Fail this check unless get provider is different from no value.
    assert get_provider() is not None
    # Fail this check unless “timeout” in constructed equals 17.0.
    assert constructed["timeout"] == 17.0
    # Fail this check unless “max_retries” in constructed equals 0.
    assert constructed["max_retries"] == 0


# Apply parametrize using “value”, “0” and “61” and “invalid” on mark from pytest to test provider rejects out of range timeout without constructing sdk.
@pytest.mark.parametrize("value", ["0", "61", "invalid"])
# Check that provider rejects out of range timeout without constructing sdk.
def test_provider_rejects_out_of_range_timeout_without_constructing_sdk(monkeypatch, value):
    # Use provider module from the project’s assistant provider file.
    import app.assistant_provider as provider_module

    # Run setattr using provider module.
    monkeypatch.setattr(provider_module, "_provider", None)
    # Run setenv using “ASSISTANT_LIVE_ENABLED”.
    monkeypatch.setenv("ASSISTANT_LIVE_ENABLED", "true")
    # Run setenv using “ASSISTANT_PROVIDER”.
    monkeypatch.setenv("ASSISTANT_PROVIDER", "openai")
    # Run setenv using “OPENAI_API_KEY”.
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-only-test-key")
    # Run setenv using “OPENAI_MODEL”.
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6.1-sol")
    # Run setenv using “OPENAI_TIMEOUT_SECONDS”.
    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", value)

    # Fail this check unless get provider is no value.
    assert get_provider() is None


# Check that configured model rejects invalid identifier.
def test_configured_model_rejects_invalid_identifier(monkeypatch):
    # Run setenv using “OPENAI_MODEL”.
    monkeypatch.setenv("OPENAI_MODEL", "gpt/unauthorized model")
    # Fail this check unless configured model equals empty text.
    assert configured_model() == ""


# Check that responses adapter sets storage and output bounds without live network calls.
def test_responses_adapter_sets_storage_and_output_bounds_without_live_network_calls():
    # Define the fields and behavior for fake responses.
    class FakeResponses:
        # Work with init.
        def __init__(self):
            # Start with an empty value for kwargs from self.
            self.kwargs = None

        # Create.
        def create(self, **kwargs):
            # Save kwargs as kwargs from self.
            self.kwargs = kwargs
            # Return simple namespace using output text set to “test answer”, output set to simple namespace using model dump set to a short operation that gives a record with “type”, “call_id”, “name”, “arguments” to the caller.
            return SimpleNamespace(
                # Give this call “test answer” for output text.
                output_text="test answer",
                # Give this call simple namespace using model dump set to a short operation that gives a record with “type”, “call_id”, “name”, “arguments” for output.
                output=[
                    # Use simple namespace using model dump set to a short operation that gives a record with “type”, “call_id”, “name”, “arguments” in the operation started above.
                    SimpleNamespace(
                        # Give this call a short operation that gives a record with “type”, “call_id”, “name”, “arguments” for model dump.
                        model_dump=lambda **_kwargs: {
                            # Put “function_call” in the “type” field.
                            "type": "function_call",
                            # Put “call-1” in the “call_id” field.
                            "call_id": "call-1",
                            # Put “search_authorized_tickets” in the “name” field.
                            "name": "search_authorized_tickets",
                            # Put “{"query":"synthetic"}” in the “arguments” field.
                            "arguments": '{"query":"synthetic"}',
                        }
                    )
                ],
            )

    # Save fake responses as fake responses.
    fake_responses = FakeResponses()
    # Save open ai responses provider using simple namespace using responses set to fake responses, “mock-model” as provider.
    provider = OpenAIResponsesProvider(SimpleNamespace(responses=fake_responses), "mock-model")
    # Save create response on provider as result.
    result = provider.create_response(
        # Give this call “safe test instructions” for instructions.
        instructions="safe test instructions",
        # Give this call a record with “role”, “content” for input items.
        input_items=[{"role": "user", "content": "synthetic test"}],
        # Give this call a record with “type”, “name” for tools.
        tools=[{"type": "function", "name": "search_authorized_tickets"}],
    )

    # Fail this check unless output text from result equals “test answer”.
    assert result.output_text == "test answer"
    # Fail this check unless function calls from result equals function call using “call-1”, “search_authorized_tickets”, “{"query":"synthetic"}”.
    assert result.function_calls == [
        # Use function call using “call-1”, “search_authorized_tickets”, “{"query":"synthetic"}” in the operation started above.
        FunctionCall("call-1", "search_authorized_tickets", '{"query":"synthetic"}')
    ]
    # Fail this check unless “store” in kwargs from fake responses is no.
    assert fake_responses.kwargs["store"] is False
    # Fail this check unless “max_output_tokens” in kwargs from fake responses equals max output tokens.
    assert fake_responses.kwargs["max_output_tokens"] == MAX_OUTPUT_TOKENS
    # Fail this check unless “tool_choice” in kwargs from fake responses equals “auto”.
    assert fake_responses.kwargs["tool_choice"] == "auto"
    # Fail this check unless “model” in kwargs from fake responses equals “mock-model”.
    assert fake_responses.kwargs["model"] == "mock-model"


# Check that official sdk responses call uses mock HTTP transport only.
def test_official_sdk_responses_call_uses_mock_http_transport_only():
    # Start a lookup table named observed.
    observed = {}

    # Work with respond.
    def respond(request):
        # Update loads using content from request on JSON to observed.
        observed.update(json.loads(request.content))
        # Return response using 200 on httpx to the caller.
        return httpx.Response(
            # Use 200 in the operation started above.
            200,
            # Give this call a record with “id”, “object”, “created_at”, “model” and more fields for JSON.
            json={
                # Put “resp_synthetic” in the “id” field.
                "id": "resp_synthetic",
                # Put “response” in the “object” field.
                "object": "response",
                # Put 1 in the “created_at” field.
                "created_at": 1,
                # Put “gpt-6.1-sol” in the “model” field.
                "model": "gpt-6.1-sol",
                # Put a record with “id”, “type”, “status”, “arguments” and more fields in the “output” field.
                "output": [
                    # Use a record with “id”, “type”, “status”, “arguments” and more fields in the operation started above.
                    {
                        # Put “fc_synthetic” in the “id” field.
                        "id": "fc_synthetic",
                        # Put “function_call” in the “type” field.
                        "type": "function_call",
                        # Put “completed” in the “status” field.
                        "status": "completed",
                        # Put “{"query":"synthetic"}” in the “arguments” field.
                        "arguments": '{"query":"synthetic"}',
                        # Put “call_synthetic” in the “call_id” field.
                        "call_id": "call_synthetic",
                        # Put “search_authorized_tickets” in the “name” field.
                        "name": "search_authorized_tickets",
                    }
                ],
                # Put no in the “parallel_tool_calls” field.
                "parallel_tool_calls": False,
                # Put “auto” in the “tool_choice” field.
                "tool_choice": "auto",
                # Put an empty list in the “tools” field.
                "tools": [],
                # Put “completed” in the “status” field.
                "status": "completed",
            },
        )

    # Save mock transport using respond on httpx as transport.
    transport = httpx.MockTransport(respond)
    # Save client using transport set to transport on httpx as HTTP client.
    http_client = httpx.Client(transport=transport)
    # Save open ai as sdk.
    sdk = OpenAI(
        # Give this call “synthetic-test-key” for API key.
        api_key="synthetic-test-key",
        # Give this call “https://api.openai.com/v1” for base URL.
        base_url="https://api.openai.com/v1",
        # Give this call HTTP client for HTTP client.
        http_client=http_client,
        # Give this call 0 for max retries.
        max_retries=0,
    )
    # Save open ai responses provider using sdk, “gpt-6.1-sol” as provider.
    provider = OpenAIResponsesProvider(sdk, "gpt-6.1-sol")
    # Save create response on provider as result.
    result = provider.create_response(
        # Give this call “test only” for instructions.
        instructions="test only",
        # Give this call a record with “role”, “content” for input items.
        input_items=[{"role": "user", "content": "synthetic"}],
        # Give this call a record with “type”, “name”, “parameters”, “strict” for tools.
        tools=[
            # Use a record with “type”, “name”, “parameters”, “strict” in the operation started above.
            {
                # Put “function” in the “type” field.
                "type": "function",
                # Put “search_authorized_tickets” in the “name” field.
                "name": "search_authorized_tickets",
                # Put a record with “type”, “properties”, “required”, “additionalProperties” in the “parameters” field.
                "parameters": {
                    # Put “object” in the “type” field.
                    "type": "object",
                    # Put a record with “query” in the “properties” field.
                    "properties": {"query": {"type": "string"}},
                    # Put “query” in the “required” field.
                    "required": ["query"],
                    # Put no in the “additionalProperties” field.
                    "additionalProperties": False,
                },
                # Put yes in the “strict” field.
                "strict": True,
            }
        ],
    )
    # Close sdk.
    sdk.close()

    # Fail this check unless “model” in observed equals “gpt-6.1-sol”.
    assert observed["model"] == "gpt-6.1-sol"
    # Fail this check unless “store” in observed is no.
    assert observed["store"] is False
    # Fail this check unless “max_output_tokens” in observed equals max output tokens.
    assert observed["max_output_tokens"] == MAX_OUTPUT_TOKENS
    # Fail this check unless name from item at position 0 in function calls from result (counting from zero) equals “search_authorized_tickets”.
    assert result.function_calls[0].name == "search_authorized_tickets"
    # Fail this check unless call ID from item at position 0 in function calls from result (counting from zero) equals “call_synthetic”.
    assert result.function_calls[0].call_id == "call_synthetic"


# Check that ollama chat adapter returns text and translates tool calls.
def test_ollama_chat_adapter_returns_text_and_translates_tool_calls():
    # Define the fields and behavior for fake response.
    class FakeResponse:
        # Work with raise for status.
        def raise_for_status(self):
            # Leave this block empty because there is no action to take here.
            pass

        # Work with JSON.
        def json(self):
            # Return a record with “message” to the caller.
            return {
                # Put a record with “role”, “content”, “tool_calls” in the “message” field.
                "message": {
                    # Put “assistant” in the “role” field.
                    "role": "assistant",
                    # Put “The document verifies the CEO Drive chooser.” in the “content” field.
                    "content": "The document verifies the CEO Drive chooser.",
                    # Put a record with “id”, “function” in the “tool_calls” field.
                    "tool_calls": [
                        # Use a record with “id”, “function” in the operation started above.
                        {
                            # Put “call_local_1” in the “id” field.
                            "id": "call_local_1",
                            # Put a record with “name”, “arguments” in the “function” field.
                            "function": {
                                # Put “search_selected_google_docs” in the “name” field.
                                "name": "search_selected_google_docs",
                                # Put a record with “query” in the “arguments” field.
                                "arguments": {"query": "chooser"},
                            },
                        }
                    ],
                }
            }

    # Define the fields and behavior for fake client.
    class FakeClient:
        # Work with init.
        def __init__(self):
            # Start with an empty value for URL from self.
            self.url = None
            # Start with an empty value for kwargs from self.
            self.kwargs = None

        # Work with post.
        def post(self, url, **kwargs):
            # Save URL as URL from self.
            self.url = url
            # Save kwargs as kwargs from self.
            self.kwargs = kwargs
            # Return fake response to the caller.
            return FakeResponse()

    # Save fake client as client.
    client = FakeClient()
    # Save ollama chat provider using client, “qwen-local”, “http://127.0.0.1:11434/v1” as provider.
    provider = OllamaChatProvider(
        # Use client in the operation started above.
        client,
        # Use “qwen-local” in the operation started above.
        "qwen-local",
        # Use “http://127.0.0.1:11434/v1” in the operation started above.
        "http://127.0.0.1:11434/v1",
    )
    # Save create response on provider as result.
    result = provider.create_response(
        # Give this call “safe local instructions” for instructions.
        instructions="safe local instructions",
        # Give this call a record with “role”, “content” for input items.
        input_items=[{"role": "user", "content": "Find chooser documentation."}],
        # Give this call a record with “type”, “name”, “description”, “parameters” and more fields for tools.
        tools=[
            # Use a record with “type”, “name”, “description”, “parameters” and more fields in the operation started above.
            {
                # Put “function” in the “type” field.
                "type": "function",
                # Put “search_selected_google_docs” in the “name” field.
                "name": "search_selected_google_docs",
                # Put “Search selected Docs.” in the “description” field.
                "description": "Search selected Docs.",
                # Put a record with “type”, “properties” in the “parameters” field.
                "parameters": {"type": "object", "properties": {}},
                # Put yes in the “strict” field.
                "strict": True,
            }
        ],
    )

    # Fail this check unless output text from result equals “The document verifies the CEO Drive chooser.”.
    assert result.output_text == "The document verifies the CEO Drive chooser."
    # Fail this check unless function calls from result equals function call using “call_local_1”, “search_selected_google_docs”, “{"query":"chooser"}”.
    assert result.function_calls == [
        # Use function call using “call_local_1”, “search_selected_google_docs”, “{"query":"chooser"}” in the operation started above.
        FunctionCall("call_local_1", "search_selected_google_docs", '{"query":"chooser"}')
    ]
    # Fail this check unless item at position 0 in “messages” in “json” in kwargs from client (counting from zero) equals a record with “role”, “content”.
    assert client.kwargs["json"]["messages"][0] == {
        # Put “system” in the “role” field.
        "role": "system",
        # Put “safe local instructions” in the “content” field.
        "content": "safe local instructions",
    }
    # Fail this check unless URL from client equals “http://127.0.0.1:11434/api/chat”.
    assert client.url == "http://127.0.0.1:11434/api/chat"
    # Fail this check unless “name” in “function” in item at position 0 in “tools” in “json” in kwargs from client (counting from zero) equals “search_selected_google_docs”.
    assert client.kwargs["json"]["tools"][0]["function"]["name"] == "search_selected_google_docs"
    # Fail this check unless “num_predict” in “options” in “json” in kwargs from client equals max output tokens.
    assert client.kwargs["json"]["options"]["num_predict"] == MAX_OUTPUT_TOKENS
    # Fail this check unless “think” in “json” in kwargs from client is no.
    assert client.kwargs["json"]["think"] is False


# Check that ollama chat adapter rebuilds tool round trip messages.
def test_ollama_chat_adapter_rebuilds_tool_round_trip_messages():
    # Define the fields and behavior for fake response.
    class FakeResponse:
        # Work with raise for status.
        def raise_for_status(self):
            # Leave this block empty because there is no action to take here.
            pass

        # Work with JSON.
        def json(self):
            # Return a record with “message” to the caller.
            return {"message": {"role": "assistant", "content": "done"}}

    # Define the fields and behavior for fake client.
    class FakeClient:
        # Work with init.
        def __init__(self):
            # Start with an empty value for kwargs from self.
            self.kwargs = None

        # Work with post.
        def post(self, _url, **kwargs):
            # Save kwargs as kwargs from self.
            self.kwargs = kwargs
            # Return fake response to the caller.
            return FakeResponse()

    # Save fake client as client.
    client = FakeClient()
    # Save ollama chat provider using client, “qwen-local”, “http://127.0.0.1:11434/v1” as provider.
    provider = OllamaChatProvider(
        # Use client in the operation started above.
        client,
        # Use “qwen-local” in the operation started above.
        "qwen-local",
        # Use “http://127.0.0.1:11434/v1” in the operation started above.
        "http://127.0.0.1:11434/v1",
    )
    # Create response.
    provider.create_response(
        # Give this call “safe” for instructions.
        instructions="safe",
        # Give this call a record with “role”, “content” and a record with “type”, “message” and a record with “type”, “call_id”, “output” for input items.
        input_items=[
            # Use a record with “role”, “content” in the operation started above.
            {"role": "user", "content": "look it up"},
            # Use a record with “type”, “message” in the operation started above.
            {
                # Put “ollama_chat_message” in the “type” field.
                "type": "ollama_chat_message",
                # Put a record with “role”, “content”, “tool_calls” in the “message” field.
                "message": {
                    # Put “assistant” in the “role” field.
                    "role": "assistant",
                    # Put no value in the “content” field.
                    "content": None,
                    # Put a record with “id”, “type”, “function” in the “tool_calls” field.
                    "tool_calls": [
                        # Use a record with “id”, “type”, “function” in the operation started above.
                        {
                            # Put “call_local_1” in the “id” field.
                            "id": "call_local_1",
                            # Put “function” in the “type” field.
                            "type": "function",
                            # Put a record with “name”, “arguments” in the “function” field.
                            "function": {"name": "lookup", "arguments": "{}"},
                        }
                    ],
                },
            },
            # Use a record with “type”, “call_id”, “output” in the operation started above.
            {"type": "function_call_output", "call_id": "call_local_1", "output": "found"},
        ],
        # Give this call an empty list for tools.
        tools=[],
    )

    # Save “messages” in “json” in kwargs from client as messages.
    messages = client.kwargs["json"]["messages"]
    # Fail this check unless “role” in item at position 1 in messages (counting from zero) equals “user”.
    assert messages[1]["role"] == "user"
    # Fail this check unless “name” in “function” in item at position 0 in “tool_calls” in item at position 2 in messages (counting from zero) (counting from zero) equals “lookup”.
    assert messages[2]["tool_calls"][0]["function"]["name"] == "lookup"
    # Fail this check unless “arguments” in “function” in item at position 0 in “tool_calls” in item at position 2 in messages (counting from zero) (counting from zero) equals an empty lookup table.
    assert messages[2]["tool_calls"][0]["function"]["arguments"] == {}
    # Fail this check unless item at position 3 in messages (counting from zero) equals a record with “role”, “tool_name”, “content”.
    assert messages[3] == {"role": "tool", "tool_name": "lookup", "content": "found"}
