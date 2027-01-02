"""Anthropic Messages API requests."""

import json

import httpx

from public.contracts.messages import ImagePart, Message, TextPart
from public.contracts.tools import ToolCall, ToolSpec
from public.contracts.workspace import Usage
from public.llm.providers.base import Protocol
from public.llm.streaming import FINISH, TEXT, THOUGHT, TOOL_DELTA, TOOL_START, USAGE, StreamEvent

DEFAULT_MAX_TOKENS = 4096
THINKING_BUDGET = 4096


def blocks(
    parts: list,
) -> str | list[dict]:
    """Encode message parts as plain text or as content blocks.

    Args:
        parts (list): Text and image parts of one message.

    Returns:
        str | list[dict]: Joined text when no image is present, else blocks.
    """
    if all(isinstance(part, TextPart) for part in parts):
        return "\n\n".join(part.text for part in parts)
    result = []
    for part in parts:
        if isinstance(part, TextPart):
            result.append({"type": "text", "text": part.text})
        else:
            result.append({"type": "image", "source": {"type": "base64", "media_type": part.mime_type, "data": part.data}})
    return result


def turns(
    messages: list[Message],
) -> list[dict]:
    """Group messages into alternating turns.

    The API requires user and assistant turns to alternate, so consecutive
    turns of the same role are merged. Tool results are user turns.

    Args:
        messages (list[Message]): Conversation without the system prompt.

    Returns:
        list[dict]: Turns with "role", "parts", "uses" and "results".
    """
    grouped = []
    for item in messages:
        if item.role == "system":
            continue
        role = "user" if item.role == "tool" else item.role
        if grouped and grouped[-1]["role"] == role:
            turn = grouped[-1]
        else:
            turn = {"role": role, "parts": [], "uses": [], "results": []}
            grouped.append(turn)
        if item.role == "tool":
            text = "\n\n".join(part.text for part in item.parts)
            turn["results"].append((item.tool_call_id, text))
        else:
            turn["parts"].extend(item.parts)
            turn["uses"].extend(item.tool_calls)
    return grouped


def content(
    turn: dict,
) -> str | list[dict]:
    """Encode one turn.

    Tool results come first, as the API requires, followed by text and images,
    and an assistant turn ends with its tool calls.

    Args:
        turn (dict): A turn produced by turns().

    Returns:
        str | list[dict]: Text, or a list of content blocks.
    """
    body = blocks(turn["parts"])
    if not turn["uses"] and not turn["results"]:
        return body
    pieces = [{"type": "tool_result", "tool_use_id": call_id, "content": text} for call_id, text in turn["results"]]
    if isinstance(body, str):
        if body:
            pieces.append({"type": "text", "text": body})
    else:
        pieces.extend(body)
    pieces.extend({"type": "tool_use", "id": call.call_id, "name": call.name, "input": call.arguments} for call in turn["uses"])
    return pieces


def calls(
    result: dict,
) -> tuple[ToolCall, ...]:
    """Read the tool use blocks of a response.

    Args:
        result (dict): Parsed provider response.

    Returns:
        tuple[ToolCall, ...]: Calls in the order the model made them.
    """
    found = []
    for block in result.get("content") or []:
        if block.get("type") == "tool_use":
            found.append(ToolCall(block.get("id", ""), block["name"], block.get("input") or {}))
    return tuple(found)


class Anthropic(Protocol):
    """Encoder for the Anthropic Messages API."""

    name = "anthropic"

    def headers(
        self,
        secret: str,
    ) -> dict:
        """Build the API key header with the required protocol version.

        Args:
            secret (str): API key.

        Returns:
            dict: Authentication headers.
        """
        return {"x-api-key": secret, "anthropic-version": "2023-06-01"}

    def base(
        self,
        host: str,
    ) -> str:
        """Append the version segment that the Messages API expects.

        Args:
            host (str): Configured host.

        Returns:
            str: Base URL ending in /v1.
        """
        base = host.rstrip("/")
        return base if base.endswith("/v1") else base + "/v1"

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
        """Build a Messages request with system text, tools and alternating turns.

        Args:
            base (str): Base URL from base().
            headers (dict): Headers from headers().
            model (str): Model identifier.
            messages (list[Message]): Conversation turns.
            max_tokens (int | None): Output limit; the API requires one, so
                None falls back to DEFAULT_MAX_TOKENS.
            temperature (float | None): Sampling temperature, or None for the default.
            stream (bool): Request server-sent events instead of one response.
            tools (list[ToolSpec] | None): Tools the model may call, or None for none.
            effort (str | None): "low" or "high" reasoning level; None keeps the provider default.
            style (str): Unused; part of the encoder interface.

        Returns:
            httpx.Request: POST /messages.
        """
        system = "\n\n".join(part.text for item in messages if item.role == "system" for part in item.parts)
        limit = max_tokens if max_tokens is not None else DEFAULT_MAX_TOKENS
        payload = {
            "model": model,
            "max_tokens": limit,
            "messages": [{"role": turn["role"], "content": content(turn)} for turn in turns(messages)],
        }
        if system:
            payload["system"] = system
        if temperature is not None:
            payload["temperature"] = temperature
        thinking = self.reasoning(effort, limit)
        if thinking:
            payload["thinking"] = thinking
        if tools:
            payload["tools"] = [{"name": spec.name, "description": spec.description, "input_schema": spec.parameters}
                                for spec in tools]
            payload["tool_choice"] = {"type": "auto"}
        if stream:
            payload["stream"] = True
        return httpx.Request("POST", f"{base}/messages", headers=headers, json=payload)

    def chat_text(
        self,
        result: dict,
    ) -> str:
        """Join the text blocks of the response.

        Args:
            result (dict): Parsed provider response.

        Returns:
            str: Assistant text, empty when the model only called tools.
        """
        return "".join(block["text"] for block in result.get("content") or [] if block.get("type") == "text")

    def chat_calls(
        self,
        result: dict,
    ) -> tuple[ToolCall, ...]:
        """Read the tool use blocks of the response.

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
        """Read input and output token counts.

        Args:
            result (dict): Parsed provider response.

        Returns:
            Usage: Token counts, zero when the provider reports none.
        """
        usage = result.get("usage") or {}
        return Usage(input_tokens=usage.get("input_tokens", 0), output_tokens=usage.get("output_tokens", 0))

    def stream_events(
        self,
        event: dict,
    ) -> list[StreamEvent]:
        """Read text deltas, tool call fragments and usage from one event.

        Args:
            event (dict): One parsed server-sent event.

        Returns:
            list[StreamEvent]: Pieces carried by the event, possibly empty.

        Raises:
            ValueError: If the event reports a provider error.
        """
        kind = event.get("type")
        if kind == "error" or event.get("error"):
            raise ValueError("The provider reported an error while streaming")
        if kind == "content_block_delta":
            delta = event["delta"]
            if delta.get("type") == "text_delta":
                return [StreamEvent(TEXT, text=delta["text"])]
            if delta.get("type") == "thinking_delta":
                return [StreamEvent(THOUGHT, text=delta.get("thinking", ""))]
            if delta.get("type") == "input_json_delta":
                return [StreamEvent(TOOL_DELTA, text=delta.get("partial_json", ""), index=event.get("index", 0))]
        if kind == "content_block_start" and event["content_block"].get("type") == "tool_use":
            block = event["content_block"]
            return [StreamEvent(TOOL_START, index=event.get("index", 0), call_id=block.get("id", ""), name=block.get("name", ""))]
        if kind == "message_start":
            return [StreamEvent(USAGE, usage=Usage(input_tokens=event["message"]["usage"]["input_tokens"], output_tokens=0))]
        if kind == "message_delta":
            events = [StreamEvent(USAGE, usage=Usage(input_tokens=0, output_tokens=event["usage"]["output_tokens"]))]
            reason = (event.get("delta") or {}).get("stop_reason")
            return events + [StreamEvent(FINISH, reason=reason)] if reason else events
        return []

    def reasoning(
        self,
        effort: str | None,
        limit: int = DEFAULT_MAX_TOKENS,
    ) -> dict:
        """Map a reasoning level to the thinking budget of the Messages API.

        Args:
            effort (str | None): "low" turns thinking off, "high" sets a budget;
                None keeps the provider default.
            limit (int): Output limit of the request; the budget stays below it.

        Returns:
            dict: Thinking configuration, empty when thinking stays off.
        """
        if effort != "high":
            return {}
        return {"type": "enabled", "budget_tokens": min(THINKING_BUDGET, limit // 2)}

    def embedding(
        self,
        base: str,
        headers: dict,
        model: str,
        text: str,
    ) -> httpx.Request:
        """Refuse embedding requests, which this protocol does not offer.

        Args:
            base (str): Unused; part of the encoder interface.
            headers (dict): Unused; part of the encoder interface.
            model (str): Unused; part of the encoder interface.
            text (str): Unused; part of the encoder interface.

        Returns:
            httpx.Request: Never returned.

        Raises:
            ValueError: Always, because Anthropic has no embedding endpoint.
        """
        raise ValueError("Anthropic does not support embedding checks")

    def embedding_vector(
        self,
        result: dict,
    ) -> list:
        """Refuse embedding responses, which this protocol never produces.

        Args:
            result (dict): Unused; part of the encoder interface.

        Returns:
            list: Never returned.

        Raises:
            ValueError: Always.
        """
        raise ValueError("Anthropic does not support embedding checks")
