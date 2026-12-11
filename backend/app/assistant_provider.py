# Ollama and OpenAI use different request and response formats. This file translates those formats into a
# shared response with answer text and requested tool calls. The assistant code can then make its own
# access decisions without having to understand both providers’ message shapes.

"""OpenAI Responses adapter with an opt-in live-call boundary."""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in os for reading operating-system settings.
import os
# Bring in re for matching patterns in text.
import re
# Make dataclass available in this file.
from dataclasses import dataclass
# Bring in any, protocol for describing what kind of values the code expects.
from typing import Any, Protocol
# Bring in urlsplit for working with web addresses or requests.
from urllib.parse import urlsplit


# Save “gpt-6.1-sol” as default model.
DEFAULT_MODEL = "gpt-6.1-sol"
# Save 20.0 as default timeout seconds.
DEFAULT_TIMEOUT_SECONDS = 20.0
# Save 60.0 as max timeout seconds.
MAX_TIMEOUT_SECONDS = 60.0
# Save 600 as max output tokens.
MAX_OUTPUT_TOKENS = 600
# Save “ollama” as default assistant provider.
DEFAULT_ASSISTANT_PROVIDER = "ollama"
# Save “qwen3.5:9b” as default ollama model.
DEFAULT_OLLAMA_MODEL = "qwen3.5:9b"
# Save “http://127.0.0.1:11434/v1” as default ollama base URL.
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
# Save 60.0 as default ollama timeout seconds.
DEFAULT_OLLAMA_TIMEOUT_SECONDS = 60.0
# Save 180.0 as max ollama timeout seconds.
MAX_OLLAMA_TIMEOUT_SECONDS = 180.0


# Apply dataclass using frozen set to yes to function call.
@dataclass(frozen=True)
# Define the fields and behavior for function call.
class FunctionCall:
    # Expect call ID to be str.
    call_id: str
    # Expect name to be str.
    name: str
    # Expect arguments to be str.
    arguments: str


# Apply dataclass using frozen set to yes to provider response.
@dataclass(frozen=True)
# Define the fields and behavior for provider response.
class ProviderResponse:
    # Expect output text to be str.
    output_text: str
    # Expect function calls to be function call in list.
    function_calls: list[FunctionCall]
    # Expect output items to be str and any in dict in list.
    output_items: list[dict[str, Any]]


# Define the fields and behavior for assistant provider.
class AssistantProvider(Protocol):
    # Expect model to be str.
    model: str
    # Expect provider name to be str.
    provider_name: str

    # Describe the provider response contract implemented by concrete adapters.
    def create_response(
        # Accept self.
        self,
        *,
        # Accept instructions as str.
        instructions: str,
        # Accept input items as str and any in dict in list.
        input_items: list[dict[str, Any]],
        # Accept tools as str and any in dict in list.
        tools: list[dict[str, Any]],
    # Use provider response in the operation started above.
    ) -> ProviderResponse:
        """Describe the provider response contract implemented by concrete adapters."""
        # Use Ellipsis in the operation started above.
        ...


# Normalize a Responses API result for the guarded assistant tool loop.
def _provider_response(response: Any) -> ProviderResponse:
    """Normalize a Responses API result for the guarded assistant tool loop."""
    # Save model dump using mode set to “json”, exclude none set to yes on item when hasattr using item, “model_dump”, otherwise a lookup table made from item for each item in output from response as output items.
    output_items = [
        # Give this call “json” for mode.
        item.model_dump(mode="json", exclude_none=True)
        # Include this condition in the check above.
        if hasattr(item, "model_dump")
        # Use a lookup table made from item in the operation started above.
        else dict(item)
        # Use item in the operation started above.
        for item in response.output
    ]
    # Start a list named calls.
    calls = []
    # Repeat these steps for each item in output items.
    for item in output_items:
        # Continue here if “type” from item if present differs from “function_call”.
        if item.get("type") != "function_call":
            # Skip the rest of these steps and go to the next item.
            continue
        # Save “arguments” from item, using empty text when it is missing as arguments.
        arguments = item.get("arguments", "")
        # Continue here if the check for isinstance using arguments, str fails.
        if not isinstance(arguments, str):
            # Bring in JSON for reading and writing JSON data.
            import json

            # Save dumps using arguments on JSON as arguments.
            arguments = json.dumps(arguments, ensure_ascii=False, separators=(",", ":"))
        # Append function call to calls.
        calls.append(
            # Use function call in the operation started above.
            FunctionCall(
                # Give this call “call_id” from item, using empty text when it is missing as text for call ID.
                call_id=str(item.get("call_id", "")),
                # Give this call “name” from item, using empty text when it is missing as text for name.
                name=str(item.get("name", "")),
                # Give this call arguments for arguments.
                arguments=arguments,
            )
        )
    # Return provider response to the caller.
    return ProviderResponse(
        # Give this call getattr using response, “output_text”, empty text or empty text as text for output text.
        output_text=str(getattr(response, "output_text", "") or ""),
        # Give this call calls for function calls.
        function_calls=calls,
        # Give this call output items for output items.
        output_items=output_items,
    )


# Define the fields and behavior for open ai responses provider.
class OpenAIResponsesProvider:
    """Small provider adapter; the SDK is loaded only when live calls are enabled."""

    # Save “openai” as provider name.
    provider_name = "openai"

    # Internal helper for the init step.
    def __init__(self, client: Any, model: str) -> None:
        """Internal helper for the init step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
        # Save client as client from self.
        self._client = client
        # Save model as model from self.
        self.model = model

    # Handle the create response operation exposed by this module.
    def create_response(
        # Accept self.
        self,
        *,
        # Accept instructions as str.
        instructions: str,
        # Accept input items as str and any in dict in list.
        input_items: list[dict[str, Any]],
        # Accept tools as str and any in dict in list.
        tools: list[dict[str, Any]],
    # Use provider response in the operation started above.
    ) -> ProviderResponse:
        """Handle the create response operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
        # Save create on responses from client from self as response.
        response = self._client.responses.create(
            # Give this call model from self for model.
            model=self.model,
            # Give this call instructions for instructions.
            instructions=instructions,
            # Give this call input items for input.
            input=input_items,
            # Give this call tools for tools.
            tools=tools,
            # Give this call max output tokens for max output tokens.
            max_output_tokens=MAX_OUTPUT_TOKENS,
            # Give this call no for store.
            store=False,
            # Give this call “auto” for tool choice.
            tool_choice="auto",
        )
        # Return provider response using response to the caller.
        return _provider_response(response)


# Define the fields and behavior for ollama chat provider.
class OllamaChatProvider:
    """Use Ollama's loopback chat API without cloud credentials.

    Qwen 3.5 may place the entire completion in its private thinking field and
    leave the visible answer empty when thinking is enabled. The native Ollama
    API exposes a documented top-level ``think`` switch, so disable it and
    consume only ``message.content``.
    """

    # Save “ollama” as provider name.
    provider_name = "ollama"

    # Work with init.
    def __init__(self, client: Any, model: str, base_url: str) -> None:
        # Save client as client from self.
        self._client = client
        # Save model as model from self.
        self.model = model
        # Save removesuffix using “/v1” on rstrip using “/” on base URL as base URL from self.
        self._base_url = base_url.rstrip("/").removesuffix("/v1")

    # Create response.
    def create_response(
        # Accept self.
        self,
        *,
        # Accept instructions as str.
        instructions: str,
        # Accept input items as str and any in dict in list.
        input_items: list[dict[str, Any]],
        # Accept tools as str and any in dict in list.
        tools: list[dict[str, Any]],
        output_schema: dict[str, Any] | None = None,
    # Use provider response in the operation started above.
    ) -> ProviderResponse:
        # Save a record with “role”, “content” as messages.
        messages: list[dict[str, Any]] = [{"role": "system", "content": instructions}]
        # Start a lookup table named tool names.
        tool_names: dict[str, str] = {}
        # Repeat these steps for each item in input items.
        for item in input_items:
            # Continue here if “type” from item if present equals “ollama_chat_message”.
            if item.get("type") == "ollama_chat_message":
                # Save “message” from item if present as message.
                message = item.get("message")
                # Continue here if isinstance using message, dict.
                if isinstance(message, dict):
                    # Save a lookup table made from message as message copy.
                    message_copy = dict(message)
                    # Continue here if “role” from message copy if present equals “assistant”.
                    if message_copy.get("role") == "assistant":
                        # Start a list named normalized calls.
                        normalized_calls = []
                        # Repeat these steps for each tool call in “tool_calls” from message copy if present or an empty list.
                        for tool_call in message_copy.get("tool_calls") or []:
                            # Continue here if the check for isinstance using tool call, dict fails.
                            if not isinstance(tool_call, dict):
                                # Skip the rest of these steps and go to the next item.
                                continue
                            # Save “function” from tool call if present as function.
                            function = tool_call.get("function")
                            # Continue here if the check for isinstance using function, dict fails.
                            if not isinstance(function, dict):
                                # Skip the rest of these steps and go to the next item.
                                continue
                            # Save “id” from tool call, using empty text when it is missing as text as call ID.
                            call_id = str(tool_call.get("id", ""))
                            # Save “name” from function, using empty text when it is missing as text as name.
                            name = str(function.get("name", ""))
                            # Continue here if call ID.
                            if call_id:
                                # Save name as call ID in tool names.
                                tool_names[call_id] = name
                            # Save “arguments” from function, using an empty lookup table when it is missing as arguments.
                            arguments = function.get("arguments", {})
                            # Continue here if isinstance using arguments, str.
                            if isinstance(arguments, str):
                                # Bring in JSON for reading and writing JSON data.
                                import json

                                # Try the indented steps so the error handling below can respond if something fails.
                                try:
                                    # Save loads using arguments on JSON as arguments.
                                    arguments = json.loads(arguments)
                                # Use this recovery path if JSON decode error from JSON occurs.
                                except json.JSONDecodeError:
                                    # Start a lookup table named arguments.
                                    arguments = {}
                            # Append a record with “function” to normalized calls.
                            normalized_calls.append(
                                # Use a record with “function” in the operation started above.
                                {
                                    # Put a record with “name”, “arguments” in the “function” field.
                                    "function": {
                                        # Put name in the “name” field.
                                        "name": name,
                                        # Put arguments when isinstance using arguments, dict, otherwise an empty lookup table in the “arguments” field.
                                        "arguments": arguments if isinstance(arguments, dict) else {},
                                    }
                                }
                            )
                        # Continue here if “tool_calls” appears in message copy.
                        if "tool_calls" in message_copy:
                            # Save normalized calls as “tool_calls” in message copy.
                            message_copy["tool_calls"] = normalized_calls
                    # Append message copy to messages.
                    messages.append(message_copy)
            # If the previous checks failed, try this case when “type” from item if present equals “function_call_output”.
            elif item.get("type") == "function_call_output":
                # Save “call_id” from item, using empty text when it is missing as text as call ID.
                call_id = str(item.get("call_id", ""))
                # Append a record with “role”, “tool_name”, “content” to messages.
                messages.append(
                    # Use a record with “role”, “tool_name”, “content” in the operation started above.
                    {
                        # Put “tool” in the “role” field.
                        "role": "tool",
                        # Put “tool_name” from item, using empty text when it is missing or call ID from tool names, using empty text when it is missing as text in the “tool_name” field.
                        "tool_name": str(item.get("tool_name", "") or tool_names.get(call_id, "")),
                        # Put “output” from item, using empty text when it is missing as text in the “content” field.
                        "content": str(item.get("output", "")),
                    }
                )
            # If the previous checks failed, try this case when “type” from item if present appears in “function_call” and “message”.
            elif item.get("type") in {"function_call", "message"}:
                # Skip the rest of these steps and go to the next item.
                continue
            # Use this path when none of the preceding conditions matched.
            else:
                # Save “role” from item if present as role.
                role = item.get("role")
                # Continue here if role appears in “user” and “assistant” and “system”.
                if role in {"user", "assistant", "system"}:
                    # Append a record with “role”, “content” to messages.
                    messages.append({"role": role, "content": _chat_content(item.get("content"))})

        # Save a record with “model”, “messages”, “stream”, “think” and more fields as request.
        request: dict[str, Any] = {
            # Put model from self in the “model” field.
            "model": self.model,
            # Put messages in the “messages” field.
            "messages": messages,
            # Put no in the “stream” field.
            "stream": False,
            # Put no in the “think” field.
            "think": False,
            # Put a record with “num_predict” in the “options” field.
            "options": {"num_predict": MAX_OUTPUT_TOKENS},
        }
        if output_schema is not None:
            # The local backend constrains generation to a data shape. The
            # application still validates that shape before preparing a ticket.
            request["format"] = output_schema
            request["options"]["temperature"] = 0.1
        # Continue here if tools.
        if tools:
            # Save chat tool using tool for each tool in tools as “tools” in request.
            request["tools"] = [_chat_tool(tool) for tool in tools]
        # Save post using text combining “/api/chat” with base URL from self on client from self as response.
        response = self._client.post(f"{self._base_url}/api/chat", json=request)
        # Run raise for status.
        response.raise_for_status()
        # Save JSON on response as payload.
        payload = response.json()
        # Save “message” from payload if present when isinstance using payload, dict, otherwise no value as message.
        message = payload.get("message") if isinstance(payload, dict) else None
        # Continue here if the check for isinstance using message, dict fails.
        if not isinstance(message, dict):
            # Return provider response using empty text, an empty list, an empty list to the caller.
            return ProviderResponse("", [], [])
        # Save chat content using “content” from message if present as content.
        content = _chat_content(message.get("content"))
        # Start a list named calls.
        calls: list[FunctionCall] = []
        # Start a list named chat tool calls.
        chat_tool_calls: list[dict[str, Any]] = []
        # Repeat these steps for each index and tool call in enumerate using “tool_calls” from message if present or an empty list.
        for index, tool_call in enumerate(message.get("tool_calls") or []):
            # Save “function” from tool call if present when isinstance using tool call, dict, otherwise no value as function.
            function = tool_call.get("function") if isinstance(tool_call, dict) else None
            # Continue here if the check for isinstance using function, dict fails.
            if not isinstance(function, dict):
                # Skip the rest of these steps and go to the next item.
                continue
            # Save “name” from function, using empty text when it is missing or empty text as text as name.
            name = str(function.get("name", "") or "")
            # Save “arguments” from function, using empty text when it is missing as arguments.
            arguments = function.get("arguments", "")
            # Continue here if the check for isinstance using arguments, str fails.
            if not isinstance(arguments, str):
                # Bring in JSON for reading and writing JSON data.
                import json

                # Save dumps using arguments on JSON as arguments.
                arguments = json.dumps(arguments, ensure_ascii=False, separators=(",", ":"))
            # Save “id” from tool call, using empty text when it is missing or text combining “ollama-call-” with index plus 1 as text as call ID.
            call_id = str(tool_call.get("id", "") or f"ollama-call-{index + 1}")
            # Append function call using call ID, name, arguments to calls.
            calls.append(FunctionCall(call_id, name, arguments))
            # Append a record with “id”, “function” to chat tool calls.
            chat_tool_calls.append(
                # Use a record with “id”, “function” in the operation started above.
                {
                    # Put call ID in the “id” field.
                    "id": call_id,
                    # Put a record with “name”, “arguments” in the “function” field.
                    "function": {"name": name, "arguments": arguments},
                }
            )

        # Save a record with “role”, “content” as assistant message.
        assistant_message: dict[str, Any] = {"role": "assistant", "content": content}
        # Continue here if chat tool calls.
        if chat_tool_calls:
            # Save chat tool calls as “tool_calls” in assistant message.
            assistant_message["tool_calls"] = chat_tool_calls
        # Save a record with “type”, “message” as output items.
        output_items = [{"type": "ollama_chat_message", "message": assistant_message}]
        # Return provider response using content, calls, output items to the caller.
        return ProviderResponse(content, calls, output_items)

    def create_structured_response(
        self, *, instructions: str, input_items: list[dict[str, Any]], schema: dict[str, Any],
    ) -> ProviderResponse:
        return self.create_response(
            instructions=instructions, input_items=input_items, tools=[], output_schema=schema,
        )

    # Check the local service and required model without sending user data.
    def is_ready(self) -> bool:
        """Check the local service and required model without sending user data."""
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Make httpx available in this file.
            import httpx

            # Save removesuffix using “/v1” on base URL from self as root URL.
            root_url = self._base_url.removesuffix("/v1")
            # Save a GET request from httpx to text combining “/api/tags” with root URL as response.
            response = httpx.get(
                # Use text combining “/api/tags” with root URL in the operation started above.
                f"{root_url}/api/tags",
                # Give this call 1.0 for timeout.
                timeout=1.0,
                # Give this call no for trust env.
                trust_env=False,
            )
            # Run raise for status.
            response.raise_for_status()
            # Save “models” from JSON on response, using an empty list when it is missing as models.
            models = response.json().get("models", [])
            # Return whether any item meets the check in isinstance using item, dict and “name” from item, using “model” from item, using empty text when it is missing when it is missing as text equals model from self for each item in models to the caller.
            return any(
                # Use isinstance using item, dict and “name” from item, using “model” from item, using empty text when it is missing when it is missing as text equals model from self in the operation started above.
                isinstance(item, dict)
                # Include this condition in the check above.
                and str(item.get("name", item.get("model", ""))) == self.model
                # Use item in the operation started above.
                for item in models
            )
        # Use this recovery path if exception occurs.
        except Exception:
            # Return no to the caller.
            return False


# Normalize Ollama/OpenAI chat message content to plain text.
def _chat_content(content: Any) -> str:
    """Normalize Ollama/OpenAI chat message content to plain text."""
    # Continue here if isinstance using content, str.
    if isinstance(content, str):
        # Return content to the caller.
        return content
    # Continue here if isinstance using content, list.
    if isinstance(content, list):
        # Return join using “text” from item, using empty text when it is missing as text for each item in content where isinstance using item, dict and isinstance using “text” from item, using empty text when it is missing, str on empty text to the caller.
        return "".join(
            # Use “text” from item, using empty text when it is missing as text in the operation started above.
            str(item.get("text", ""))
            # Use item in the operation started above.
            for item in content
            # Include this condition in the check above.
            if isinstance(item, dict) and isinstance(item.get("text", ""), str)
        )
    # Return empty text to the caller.
    return ""


# Translate a Responses-style function schema for Ollama's chat API.
def _chat_tool(tool: dict[str, Any]) -> dict[str, Any]:
    """Translate a Responses-style function schema for Ollama's chat API."""
    # Save key paired with key in tool for each key in a group of 4 items where key appears in tool as function.
    function = {
        # Use key in the operation started above.
        key: tool[key]
        # Use key in the operation started above.
        for key in ("name", "description", "parameters", "strict")
        # Include this condition in the check above.
        if key in tool
    }
    # Return a record with “type”, “function” to the caller.
    return {"type": "function", "function": function}


# Start with an empty value for provider.
_provider: AssistantProvider | None = None


# Require an explicit opt-in to avoid unexpected API calls or charges.
def live_provider_enabled() -> bool:
    """Require an explicit opt-in to avoid unexpected API calls or charges."""
    # Return the “ASSISTANT_LIVE_ENABLED” setting from the environment, using “false” when it is missing with surrounding spaces removed in lowercase equals “true” to the caller.
    return os.environ.get("ASSISTANT_LIVE_ENABLED", "false").strip().lower() == "true"


# Handle the configured model operation exposed by this module.
def configured_model() -> str:
    """Handle the configured model operation exposed by this module. The implementation below keeps request validation, authorization, persistence, and returned data aligned with the surrounding API."""
    # Save the “OPENAI_MODEL” setting from the environment, using default model when it is missing with surrounding spaces removed as candidate.
    candidate = os.environ.get("OPENAI_MODEL", DEFAULT_MODEL).strip()
    # Continue here if the check for fullmatch using “[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}”, candidate on re fails.
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", candidate):
        # Return empty text to the caller.
        return ""
    # Return candidate to the caller.
    return candidate


# Work with valid model.
def _valid_model(value: str) -> str:
    # Save value with surrounding spaces removed as candidate.
    candidate = value.strip()
    # Return candidate when fullmatch using “[a-zA-Z0-9][a-zA-Z0-9._:-]{0,99}”, candidate on re, otherwise empty text to the caller.
    return candidate if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,99}", candidate) else ""


# Work with valid ollama base URL.
def _valid_ollama_base_url(value: str) -> str:
    # Save rstrip using “/” on value with surrounding spaces removed as candidate.
    candidate = value.strip().rstrip("/")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save urlsplit using candidate as parsed.
        parsed = urlsplit(candidate)
        # Continue here if scheme from parsed differs from “http” or hostname from parsed is missing from “127.0.0.1” and “localhost” and “::1” or username from parsed is different from no value or password from parsed is different from no value or query from parsed or fragment from parsed or path from parsed is missing from empty text and “/v1”.
        if (
            # Use scheme from parsed differs from “http” or hostname from parsed is missing from “127.0.0.1” and “localhost” and “::1” or username from parsed is different from no value or password from parsed is different from no value or query from parsed or fragment from parsed or path from parsed is missing from empty text and “/v1” in the operation started above.
            parsed.scheme != "http"
            # Include this condition in the check above.
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            # Include this condition in the check above.
            or parsed.username is not None
            # Include this condition in the check above.
            or parsed.password is not None
            # Include this condition in the check above.
            or parsed.query
            # Include this condition in the check above.
            or parsed.fragment
            # Include this condition in the check above.
            or parsed.path not in {"", "/v1"}
        ):
            # Return empty text to the caller.
            return ""
    # Use this recovery path if value error occurs.
    except ValueError:
        # Return empty text to the caller.
        return ""
    # Return text combining “/v1” with candidate when path from parsed equals empty text, otherwise candidate to the caller.
    return f"{candidate}/v1" if parsed.path == "" else candidate


# Return a configured provider without making a network request.
def get_provider() -> AssistantProvider | None:
    """Return a configured provider without making a network request."""
    global _provider
    # Continue here if the check for live provider enabled fails.
    if not live_provider_enabled():
        # Return no value to the caller.
        return None

    # Save the “ASSISTANT_PROVIDER” setting from the environment, using default assistant provider when it is missing with surrounding spaces removed in lowercase as provider name.
    provider_name = os.environ.get(
        # Use “ASSISTANT_PROVIDER” in the operation started above.
        "ASSISTANT_PROVIDER", DEFAULT_ASSISTANT_PROVIDER
    ).strip().lower()
    # Continue here if provider name equals “ollama”.
    if provider_name == "ollama":
        # Save valid ollama base URL using the “OLLAMA_BASE_URL” setting from the environment, using default ollama base URL when it is missing as base URL.
        base_url = _valid_ollama_base_url(
            # Use the “OLLAMA_BASE_URL” setting from the environment, using default ollama base URL when it is missing in the operation started above.
            os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
        )
        # Save valid model using the “OLLAMA_MODEL” setting from the environment, using default ollama model when it is missing as model.
        model = _valid_model(os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL))
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Save the “OLLAMA_TIMEOUT_SECONDS” setting from the environment, using default ollama timeout seconds as text when it is missing as a number as timeout.
            timeout = float(
                # Use the “OLLAMA_TIMEOUT_SECONDS” setting from the environment, using default ollama timeout seconds as text when it is missing in the operation started above.
                os.environ.get(
                    # Use “OLLAMA_TIMEOUT_SECONDS” in the operation started above.
                    "OLLAMA_TIMEOUT_SECONDS", str(DEFAULT_OLLAMA_TIMEOUT_SECONDS)
                )
            )
        # Use this recovery path if value error occurs.
        except ValueError:
            # Return no value to the caller.
            return None
        # Continue here if the opposite of base URL or the opposite of model or the opposite of 1.0 is at most timeout is at most max ollama timeout seconds.
        if not base_url or not model or not 1.0 <= timeout <= MAX_OLLAMA_TIMEOUT_SECONDS:
            # Return no value to the caller.
            return None
        # Continue here if provider is no value.
        if _provider is None:
            # Try the indented steps so the error handling below can respond if something fails.
            try:
                # Make httpx available in this file.
                import httpx
            # Use this recovery path if import error occurs.
            except ImportError:
                # Return no value to the caller.
                return None
            # Save ollama chat provider using client using trust env set to no, timeout set to timeout on httpx as provider.
            _provider = OllamaChatProvider(
                # Give this call no for trust env.
                httpx.Client(trust_env=False, timeout=timeout),
                # Give this call model for model.
                model=model,
                # Give this call base URL for base URL.
                base_url=base_url,
            )
        # Return provider to the caller.
        return _provider

    # Continue here if provider name differs from “openai”.
    if provider_name != "openai":
        # Return no value to the caller.
        return None

    # Save the “OPENAI_API_KEY” setting from the environment, using empty text when it is missing with surrounding spaces removed as API key.
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    # Save configured model as model.
    model = configured_model()
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save the “OPENAI_TIMEOUT_SECONDS” setting from the environment, using default timeout seconds as text when it is missing as a number as timeout.
        timeout = float(os.environ.get("OPENAI_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
    # Use this recovery path if value error occurs.
    except ValueError:
        # Return no value to the caller.
        return None
    # Continue here if the opposite of API key or the opposite of model or the opposite of 1.0 is at most timeout is at most max timeout seconds.
    if not api_key or not model or not 1.0 <= timeout <= MAX_TIMEOUT_SECONDS:
        # Return no value to the caller.
        return None
    # Continue here if provider is no value.
    if _provider is None:
        # Try the indented steps so the error handling below can respond if something fails.
        try:
            # Make open ai available in this file.
            from openai import OpenAI
        # Use this recovery path if import error occurs.
        except ImportError:
            # Return no value to the caller.
            return None
        # Save open ai responses provider using open ai as provider.
        _provider = OpenAIResponsesProvider(
            # Give this call API key for API key.
            OpenAI(api_key=api_key, timeout=timeout, max_retries=0),
            # Give this call model for model.
            model=model,
        )
    # Return provider to the caller.
    return _provider
