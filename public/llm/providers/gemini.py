"""Gemini generateContent requests."""

import json
from urllib.parse import quote

import httpx

from public.contracts.messages import ImagePart, Message, TextPart
from public.contracts.tools import ToolCall, ToolSpec
from public.contracts.workspace import Usage
from public.llm.providers.base import Protocol
from public.llm.streaming import FINISH, TEXT, THOUGHT, TOOL_DELTA, TOOL_START, USAGE, StreamEvent

ROLES = {"user": "user", "assistant": "model", "tool": "user"}
SCHEMA_KEYS = {"type", "properties", "required", "description", "enum", "items", "anyOf"}


def schema(
    value: object,
) -> object:
    """Keep only the JSON Schema keywords that the API accepts.

    Args:
        value (object): Schema or a nested part of one.

    Returns:
        object: The same structure without titles, defaults and extensions.
    """
    if isinstance(value, dict):
        return {key: schema(item) for key, item in value.items() if key in SCHEMA_KEYS}
    if isinstance(value, list):
        return [schema(item) for item in value]
    return value


def parts(
    item: Message,
) -> list[dict]:
    """Encode one message as Gemini parts.

    Args:
        item (Message): Message, possibly carrying tool calls or a tool result.

    Returns:
        list[dict]: Text, inline image data, function calls or a function response.
    """
    if item.role == "tool":
        response = {"name": item.tool_name, "response": {"result": "\n\n".join(part.text for part in item.parts)}}
        if item.tool_call_id:
            response["id"] = item.tool_call_id
        return [{"functionResponse": response}]
    result = []
    for part in item.parts:
        if isinstance(part, TextPart):
            result.append({"text": part.text})
        else:
            result.append({"inline_data": {"mime_type": part.mime_type, "data": part.data}})
    for call in item.tool_calls:
        function = {"name": call.name, "args": call.arguments}
        if call.call_id:
            function["id"] = call.call_id
        result.append({"functionCall": function})
    return result


def calls(
    result: dict,
) -> tuple[ToolCall, ...]:
    """Read the function call parts of the first candidate.

    Args:
        result (dict): Parsed provider response.

    Returns:
        tuple[ToolCall, ...]: Calls in the order the model made them; the call
        ID is empty when the provider sends none.
    """
    found = []
    candidates = result.get("candidates") or []
    for part in (candidates[0].get("content", {}).get("parts", []) if candidates else []):
        function = part.get("functionCall")
        if function:
            found.append(ToolCall(function.get("id", ""), function["name"], function.get("args") or {}))
    return tuple(found)


class Gemini(Protocol):
    """Encoder for the Gemini generateContent API."""

    name = "gemini"

    def headers(
        self,
        secret: str,
    ) -> dict:
        """Build the API key header.

        Args:
            secret (str): API key.

        Returns:
            dict: Authentication header.
        """
        return {"x-goog-api-key": secret}

    def base(
        self,
        host: str,
    ) -> str:
        """Append the version segment that the API expects.

        Args:
            host (str): Configured host.

        Returns:
            str: Base URL ending in /v1beta.
        """
        base = host.rstrip("/")
        return base if base.endswith("/v1beta") else base + "/v1beta"

    def list_models(
        self,
        base: str,
        headers: dict,
    ) -> httpx.Request:
        """Build the model list request.

        Args:
            base (str): Base URL from base().
            headers (dict): Headers from headers().

        Returns:
            httpx.Request: GET /models.
        """
        return httpx.Request("GET", f"{base}/models", headers=headers)

    def model_path(
        self,
        base: str,
        model: str,
        action: str,
    ) -> str:
        """Build the URL of one model action.

        Args:
            base (str): Base URL from base().
            model (str): Model identifier, with or without a "models/" prefix.
            action (str): Action suffix such as ":generateContent".

        Returns:
            str: Fully quoted action URL.
        """
        return f"{base}/models/{quote(model.removeprefix('models/'), safe='')}{action}"

    def chat(
        self,
        base: str,
        headers: dict,
        model: str,
        messages: list[Message],
        max_tokens: int | None,
        temperature: float | None,
        stream: bool = False,
        tools: list[ToolSpec] | None = None,
        effort: str | None = None,
        style: str = "openai",
    ) -> httpx.Request:
        """Build a generateContent request with system instructions, tools and turns.

        Args:
            base (str): Base URL from base().
            headers (dict): Headers from headers().
            model (str): Model identifier.
            messages (list[Message]): Conversation turns.
            max_tokens (int | None): Output limit, or None for the provider default.
            temperature (float | None): Sampling temperature, or None for the default.
            stream (bool): Request server-sent events instead of one response.
            tools (list[ToolSpec] | None): Tools the model may call, or None for none.
            effort (str | None): "low" or "high" reasoning level; None keeps the provider default.
            style (str): Unused; part of the encoder interface.

        Returns:
            httpx.Request: POST .../models/{model}:generateContent, or
            :streamGenerateContent when streaming.
        """
        system = [part.text for item in messages if item.role == "system" for part in item.parts]
        payload = {"contents": [{"role": ROLES[item.role], "parts": parts(item)} for item in messages if item.role != "system"]}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": text} for text in system]}
        if tools:
            payload["tools"] = [{"functionDeclarations": [
                {"name": spec.name, "description": spec.description, "parameters": schema(spec.parameters)} for spec in tools
            ]}]
        generation = dict(self.reasoning(effort))
        if max_tokens is not None:
            generation["maxOutputTokens"] = max_tokens
        if temperature is not None:
            generation["temperature"] = temperature
        if generation:
            payload["generationConfig"] = generation
        path = self.model_path(base, model, ":streamGenerateContent" if stream else ":generateContent")
        return httpx.Request("POST", path + ("?alt=sse" if stream else ""), headers=headers, json=payload)

    def reasoning(
        self,
        effort: str | None,
        style: str = "openai",
    ) -> dict:
        """Map a reasoning level to the thinking budget.

        Args:
            effort (str | None): "low" sets the budget to zero, "high" and None
                keep the provider default; None keeps the provider default.
            style (str): Unused; part of the encoder interface.

        Returns:
            dict: Generation settings for the level, empty when nothing should change.
        """
        return {"thinkingConfig": {"thinkingBudget": 0}} if effort == "low" else {}

    def chat_text(
        self,
        result: dict,
    ) -> str:
        """Join the text parts of the first candidate, skipping thoughts.

        Args:
            result (dict): Parsed provider response.

        Returns:
            str: Assistant text, empty when the candidate holds none.
        """
        candidates = result.get("candidates") or []
        pieces = candidates[0].get("content", {}).get("parts", []) if candidates else []
        return "".join(part.get("text", "") for part in pieces if not part.get("thought"))

    def chat_calls(
        self,
        result: dict,
    ) -> tuple[ToolCall, ...]:
        """Read the function call parts of the first candidate.

        Args:
            result (dict): Parsed provider response.

        Returns:
            tuple[ToolCall, ...]: Calls in the order the model made them.
        """
        return calls(result)

    def chat_usage(
        self,
        result: dict,
    ) -> Usage:
        """Read prompt and candidate token counts.

        Args:
            result (dict): Parsed provider response.

        Returns:
            Usage: Token counts, zero when the provider reports none.
        """
        usage = result.get("usageMetadata") or {}
        return Usage(input_tokens=usage.get("promptTokenCount", 0), output_tokens=usage.get("candidatesTokenCount", 0))

    def stream_events(
        self,
        event: dict,
    ) -> list[StreamEvent]:
        """Read new text parts, function calls and cumulative token counts.

        Args:
            event (dict): One parsed server-sent event.

        Returns:
            list[StreamEvent]: Pieces carried by the chunk, possibly empty.

        Raises:
            ValueError: If the event reports a provider error.
        """
        if event.get("error"):
            raise ValueError("The provider reported an error while streaming")
        candidates = event.get("candidates") or []
        pieces = candidates[0].get("content", {}).get("parts", []) if candidates else []
        events = []
        if event.get("usageMetadata"):
            events.append(StreamEvent(USAGE, usage=self.chat_usage(event)))
        text = ""
        thought = ""
        for piece in pieces:
            function = piece.get("functionCall")
            if function:
                events.append(StreamEvent(TOOL_START, call_id=function.get("id", ""), name=function["name"]))
                events.append(StreamEvent(TOOL_DELTA, text=json.dumps(function.get("args") or {})))
            elif piece.get("text") and piece.get("thought"):
                thought += piece["text"]
            elif piece.get("text"):
                text += piece["text"]
        if thought:
            events.append(StreamEvent(THOUGHT, text=thought))
        if text:
            events.insert(0, StreamEvent(TEXT, text=text))
        reason = candidates[0].get("finishReason") if candidates else None
        if reason:
            events.append(StreamEvent(FINISH, reason=reason))
        return events

    def embedding(
        self,
        base: str,
        headers: dict,
        model: str,
        text: str,
    ) -> httpx.Request:
        """Build an embedContent request.

        Args:
            base (str): Base URL from base().
            headers (dict): Headers from headers().
            model (str): Embedding model identifier.
            text (str): Text to embed.

        Returns:
            httpx.Request: POST .../models/{model}:embedContent.
        """
        payload = {"content": {"parts": [{"text": text}]}}
        return httpx.Request("POST", self.model_path(base, model, ":embedContent"), headers=headers, json=payload)

    def embedding_vector(
        self,
        result: dict,
    ) -> list:
        """Read the embedding values.

        Args:
            result (dict): Parsed provider response.

        Returns:
            list: Embedding values.
        """
        return result["embedding"]["values"]
