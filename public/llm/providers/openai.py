"""OpenAI-compatible requests: chat, tools, embeddings, image generation and discovery."""

import json

import httpx

from public.contracts.messages import ImagePart, Message, TextPart
from public.contracts.tools import ToolCall, ToolSpec
from public.contracts.workspace import Usage
from public.llm.providers.base import Protocol
from public.llm.streaming import FINISH, TEXT, THOUGHT, TOOL_DELTA, TOOL_START, USAGE, StreamEvent


def content(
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
    blocks = []
    for part in parts:
        if isinstance(part, TextPart):
            blocks.append({"type": "text", "text": part.text})
        else:
            blocks.append({"type": "image_url", "image_url": {"url": f"data:{part.mime_type};base64,{part.data}"}})
    return blocks


def message(
    item: Message,
    style: str = "openai",
) -> dict:
    """Encode one normalized message.

    Args:
        item (Message): Message, possibly carrying tool calls or a tool result.
        style (str): How the provider controls reasoning.

    Returns:
        dict: Chat Completions message.
    """
    if item.role == "tool":
        return {"role": "tool", "tool_call_id": item.tool_call_id, "content": content(item.parts)}
    entry = {"role": item.role, "content": content(item.parts)}
    if item.tool_calls:
        entry["content"] = entry["content"] or None
        entry["tool_calls"] = [
            {"id": call.call_id, "type": "function",
             "function": {"name": call.name, "arguments": json.dumps(call.arguments)}}
            for call in item.tool_calls
        ]
        # DeepSeek rejects a replayed tool call in thinking mode unless the
        # reasoning_content field is present; an empty value satisfies it.
        if style == "deepseek":
            entry["reasoning_content"] = ""
    return entry


def reasoning(
    effort: str | None,
    style: str = "openai",
) -> dict:
    """Map a reasoning level to the fields this provider understands.

    Args:
        effort (str | None): "low" or "high"; None keeps the provider default.
        style (str): "openai" sends reasoning_effort, "deepseek" switches thinking
            on or off, "none" has no control.

    Returns:
        dict: Request fields, empty when nothing should change.
    """
    if not effort or style == "none":
        return {}
    if style == "deepseek":
        return {"thinking": {"type": "disabled"}} if effort == "low" else {}
    return {"reasoning_effort": effort}


def definitions(
    tools: list[ToolSpec],
) -> list[dict]:
    """Encode tool definitions.

    Args:
        tools (list[ToolSpec]): Tools offered to the model.

    Returns:
        list[dict]: Function definitions.
    """
    return [{"type": "function", "function": {"name": spec.name, "description": spec.description,
                                              "parameters": spec.parameters}} for spec in tools]


def calls(
    result: dict,
) -> tuple[ToolCall, ...]:
    """Read the tool calls of a chat response.

    Args:
        result (dict): Parsed provider response.

    Returns:
        tuple[ToolCall, ...]: Calls whose arguments are not a JSON object are
        kept under "__invalid__" so that tool validation reports them.
    """
    found = []
    for call in result["choices"][0].get("message", {}).get("tool_calls") or []:
        raw = call["function"].get("arguments") or ""
        try:
            arguments = json.loads(raw or "{}")
            if not isinstance(arguments, dict):
                raise ValueError("arguments are not an object")
        except ValueError:
            arguments = {"__invalid__": raw[:500]}
        found.append(ToolCall(call.get("id", ""), call["function"]["name"], arguments))
    return tuple(found)


class OpenAI(Protocol):
    """Encoder for OpenAI-compatible endpoints."""

    name = "openai"

    def headers(
        self,
        secret: str,
    ) -> dict:
        """Build the bearer authentication header.

        Args:
            secret (str): API key.

        Returns:
            dict: Authorization header, empty when no key is set.
        """
        return {"Authorization": f"Bearer {secret}"} if secret else {}

    def base(
        self,
        host: str,
    ) -> str:
        """Keep the configured host as the API root.

        Args:
            host (str): Configured host.

        Returns:
            str: Host without a trailing slash.
        """
        return host.rstrip("/")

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
        """Build a chat completion request.

        Args:
            base (str): Base URL from base().
            headers (dict): Headers from headers().
            model (str): Model identifier.
            messages (list[Message]): Conversation turns.
            max_tokens (int | None): Output limit, or None for the provider default.
            temperature (float | None): Sampling temperature, or None for the default.
            stream (bool): Request token events and a final usage summary.
            tools (list[ToolSpec] | None): Tools the model may call, or None for none.
            effort (str | None): "low" or "high" reasoning level; None keeps the provider default.
            style (str): How the provider controls reasoning.

        Returns:
            httpx.Request: POST /chat/completions.
        """
        payload = {"model": model, "messages": [message(item, style) for item in messages]}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if temperature is not None:
            payload["temperature"] = temperature
        payload.update(reasoning(effort, style))
        if tools:
            payload["tools"] = definitions(tools)
            payload["tool_choice"] = "auto"
        if stream:
            payload["stream"] = True
            payload["stream_options"] = {"include_usage": True}
        return httpx.Request("POST", f"{base}/chat/completions", headers=headers, json=payload)

    def chat_text(
        self,
        result: dict,
    ) -> str:
        """Read the first choice.

        Args:
            result (dict): Parsed provider response.

        Returns:
            str: Assistant text, empty when the model only called tools.
        """
        return result["choices"][0].get("message", {}).get("content") or ""

    def chat_calls(
        self,
        result: dict,
    ) -> tuple[ToolCall, ...]:
        """Read the tool calls of the first choice.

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
        """Read prompt and completion token counts.

        Args:
            result (dict): Parsed provider response.

        Returns:
            Usage: Token counts, zero when the provider reports none.
        """
        usage = result.get("usage") or {}
        return Usage(input_tokens=usage.get("prompt_tokens", 0), output_tokens=usage.get("completion_tokens", 0))

    def stream_events(
        self,
        event: dict,
    ) -> list[StreamEvent]:
        """Read text, tool call fragments and usage from a delta chunk.

        Args:
            event (dict): One parsed server-sent event.

        Returns:
            list[StreamEvent]: Pieces carried by the chunk, possibly empty.

        Raises:
            ValueError: If the event reports a provider error.
        """
        if event.get("error"):
            raise ValueError("The provider reported an error while streaming")
        events = []
        if event.get("usage"):
            events.append(StreamEvent(USAGE, usage=self.chat_usage(event)))
        for choice in event.get("choices") or []:
            delta = choice.get("delta") or {}
            text = delta.get("content")
            if isinstance(text, str) and text:
                events.append(StreamEvent(TEXT, text=text))
            reasoning = delta.get("reasoning_content")
            if isinstance(reasoning, str) and reasoning:
                events.append(StreamEvent(THOUGHT, text=reasoning))
            if choice.get("finish_reason"):
                events.append(StreamEvent(FINISH, reason=choice["finish_reason"]))
            for call in delta.get("tool_calls") or []:
                function = call.get("function") or {}
                index = call.get("index", 0)
                if call.get("id") or function.get("name"):
                    events.append(StreamEvent(TOOL_START, index=index, call_id=call.get("id", ""), name=function.get("name", "")))
                if function.get("arguments"):
                    events.append(StreamEvent(TOOL_DELTA, text=function["arguments"], index=index))
        return events

    def embedding(
        self,
        base: str,
        headers: dict,
        model: str,
        text: str,
    ) -> httpx.Request:
        """Build an embedding request.

        Args:
            base (str): Base URL from base().
            headers (dict): Headers from headers().
            model (str): Embedding model identifier.
            text (str): Text to embed.

        Returns:
            httpx.Request: POST /embeddings.
        """
        return httpx.Request("POST", f"{base}/embeddings", headers=headers, json={"model": model, "input": text})

    def embedding_vector(
        self,
        result: dict,
    ) -> list:
        """Read the first embedding.

        Args:
            result (dict): Parsed provider response.

        Returns:
            list: Embedding values.
        """
        return result["data"][0]["embedding"]

    def image_generation(
        self,
        base: str,
        headers: dict,
        model: str,
        prompt: str,
    ) -> httpx.Request:
        """Build an image generation request.

        Args:
            base (str): Base URL from base().
            headers (dict): Headers from headers().
            model (str): Image model identifier.
            prompt (str): Image description.

        Returns:
            httpx.Request: POST /images/generations.
        """
        return httpx.Request("POST", f"{base}/images/generations", headers=headers, json={"model": model, "prompt": prompt})
