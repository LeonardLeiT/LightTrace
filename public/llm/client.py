"""Provider transport reusable by every agent."""

import json
from typing import Iterator

import httpx

from public.config.model_config import ProviderConfig
from public.contracts.messages import ImagePart, Message, ModelReply, TextPart
from public.contracts.tools import ToolSpec
from public.llm.providers import PROTOCOLS
from public.llm.providers.base import Protocol
from public.llm.streaming import StreamEvent

EMBEDDING_PROBE = "test"


def protocol_for(
    provider: ProviderConfig,
) -> Protocol:
    """Select the encoder for a provider's protocol.

    Args:
        provider (ProviderConfig): Endpoint and protocol configuration.

    Returns:
        Protocol: Encoder of the configured protocol.
    """
    return PROTOCOLS[provider.protocol]


async def request_provider(
    provider: ProviderConfig,
    secret: str,
    *,
    model_name: str | None = None,
    kind: str = "chat",
    prompt: str = "Reply OK.",
    max_tokens: int | None = 8,
    temperature: float | None = None,
    image: tuple[str, str] | None = None,
    timeout: float = 30,
    max_retries: int = 0,
) -> dict:
    """List models, generate an image or check chat and embedding connectivity.

    Args:
        provider (ProviderConfig): Endpoint and protocol configuration.
        secret (str): Credential read from the operating system vault.
        model_name (str | None): Model to use; None lists models.
        kind (str): chat, embedding or image generation request.
        prompt (str): User message for a chat request, or the image description.
        max_tokens (int | None): Maximum output token count.
        temperature (float | None): Optional sampling temperature.
        image (tuple[str, str] | None): Optional media type and base64 data for a chat request.
        timeout (float): Request timeout in seconds.
        max_retries (int): Number of connection retries.

    Returns:
        dict: Parsed provider JSON response.
    """
    request = build_request(provider, secret, model_name, kind, prompt, max_tokens, temperature, image)
    transport = httpx.AsyncHTTPTransport(retries=max_retries)
    async with httpx.AsyncClient(timeout=timeout, transport=transport, follow_redirects=False) as client:
        response = await client.send(request)
    return parse_response(response, provider, model_name, kind)


def request_provider_sync(
    provider: ProviderConfig,
    secret: str,
    *,
    model_name: str | None = None,
    kind: str = "chat",
    prompt: str = "Reply OK.",
    max_tokens: int | None = 4096,
    temperature: float | None = None,
    image: tuple[str, str] | None = None,
    timeout: float = 120,
    max_retries: int = 3,
) -> dict:
    """Use the shared protocol adapter from synchronous agent code.

    Args:
        provider (ProviderConfig): Endpoint and protocol.
        secret (str): Stored API key.
        model_name (str | None): Model ID, or None for discovery.
        kind (str): chat, embedding or image generation request.
        prompt (str): Text to send to the assistant, or the image description.
        max_tokens (int | None): Optional output limit.
        temperature (float | None): Optional sampling temperature.
        image (tuple[str, str] | None): Optional media type and base64 data for a chat request.
        timeout (float): Request timeout in seconds.
        max_retries (int): Number of connection retries.

    Returns:
        dict: Validated provider response.
    """
    request = build_request(provider, secret, model_name, kind, prompt, max_tokens, temperature, image)
    transport = httpx.HTTPTransport(retries=max_retries)
    with httpx.Client(timeout=timeout, transport=transport, follow_redirects=False) as client:
        response = client.send(request)
    return parse_response(response, provider, model_name, kind)


def build_request(
    provider: ProviderConfig,
    secret: str,
    model_name: str | None,
    kind: str,
    prompt: str,
    max_tokens: int | None,
    temperature: float | None,
    image: tuple[str, str] | None = None,
) -> httpx.Request:
    """Build a discovery, single-turn chat, embedding or image-generation request.

    Args:
        provider (ProviderConfig): Target service.
        secret (str): API key.
        model_name (str | None): Model ID or None for discovery.
        kind (str): Chat, embedding or image generation.
        prompt (str): Text prompt.
        max_tokens (int | None): Optional token limit.
        temperature (float | None): Optional sampling temperature.
        image (tuple[str, str] | None): Optional media type and base64 data for a chat request.

    Returns:
        httpx.Request: Prepared HTTP request.

    Raises:
        ValueError: If image generation is requested without a model or from a
            provider that does not use the OpenAI-compatible protocol.
    """
    if kind == "image" and (not model_name or provider.protocol != "openai"):
        raise ValueError("Image generation needs a model on an OpenAI-compatible provider")
    protocol = protocol_for(provider)
    headers = protocol.headers(secret)
    base = protocol.base(provider.host)
    if model_name is None:
        return protocol.list_models(base, headers)
    if kind == "embedding":
        return protocol.embedding(base, headers, model_name, EMBEDDING_PROBE)
    if kind == "image":
        return protocol.image_generation(base, headers, model_name, prompt)
    parts = [TextPart(prompt)]
    if image:
        parts.append(ImagePart(image[0], image[1]))
    return protocol.chat(base, headers, model_name, [Message("user", parts)], max_tokens, temperature)


def parse_response(
    response: httpx.Response,
    provider: ProviderConfig,
    model_name: str | None,
    kind: str,
) -> dict:
    """Validate the provider response before returning it to the caller.

    Args:
        response (httpx.Response): HTTP response.
        provider (ProviderConfig): Target service.
        model_name (str | None): Model ID or None for discovery.
        kind (str): Chat, embedding or image generation.

    Returns:
        dict: Parsed response.
    """
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict) or result.get("error"):
        raise ValueError("Provider returned an invalid response")
    if kind == "image":
        images = result.get("data")
        if not isinstance(images, list) or not images or not all(isinstance(item, dict) for item in images):
            raise ValueError("Provider returned no image")
    elif model_name is not None and kind == "embedding":
        vector = protocol_for(provider).embedding_vector(result)
        if not isinstance(vector, list) or not vector or not all(isinstance(x, (float, int)) for x in vector):
            raise ValueError("Provider returned no embedding vector")
    elif model_name is not None and not any(result.get(key) for key in ("choices", "content", "candidates")):
        raise ValueError("Provider returned no model output")
    return result


def assistant_text(
    protocol: str,
    result: dict,
) -> str:
    """Extract assistant text across supported providers.

    Args:
        protocol (str): Provider protocol.
        result (dict): Validated chat response.

    Returns:
        str: Assistant message text.

    Raises:
        ValueError: If the provider returned no text.
    """
    text = PROTOCOLS[protocol].chat_text(result)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Provider returned no assistant text")
    return text


def complete(
    provider: ProviderConfig,
    secret: str,
    model: str,
    messages: list[Message],
    *,
    max_tokens: int = 4096,
    temperature: float | None = None,
    timeout: float = 120,
    max_retries: int = 1,
    tools: list[ToolSpec] | None = None,
    effort: str | None = None,
) -> ModelReply:
    """Send a whole conversation to a chat model.

    Args:
        provider (ProviderConfig): Endpoint and protocol.
        secret (str): Stored API key.
        model (str): Chat model identifier.
        messages (list[Message]): System prompt, history and new input.
        max_tokens (int): Output limit; Anthropic requires one.
        temperature (float | None): Sampling temperature, or None for the provider default.
        timeout (float): Request timeout in seconds.
        max_retries (int): Number of connection retries.
        tools (list[ToolSpec] | None): Tools the model may call, or None for none.
        effort (str | None): "low" or "high" reasoning level; None keeps the provider default.

    Returns:
        ModelReply: Assistant text, tool calls and token usage.

    Raises:
        httpx.HTTPError: If the request fails or the provider rejects it.
        ValueError: If the response holds neither text nor tool calls.
    """
    protocol = protocol_for(provider)
    request = protocol.chat(
        protocol.base(provider.host), protocol.headers(secret), model, messages, max_tokens, temperature, tools=tools,
        effort=effort, style=provider.reasoning_style,
    )
    transport = httpx.HTTPTransport(retries=max_retries)
    with httpx.Client(timeout=timeout, transport=transport, follow_redirects=False) as client:
        response = client.send(request)
    result = parse_response(response, provider, model, "chat")
    text = protocol.chat_text(result)
    calls = protocol.chat_calls(result)
    if not isinstance(text, str):
        text = ""
    if not text.strip() and not calls:
        raise ValueError("Provider returned no text")
    return ModelReply(text=text, usage=protocol.chat_usage(result), tool_calls=calls)


def stream_complete(
    provider: ProviderConfig,
    secret: str,
    model: str,
    messages: list[Message],
    *,
    max_tokens: int = 4096,
    temperature: float | None = None,
    timeout: float = 180,
    max_retries: int = 1,
    tools: list[ToolSpec] | None = None,
    effort: str | None = None,
) -> Iterator[StreamEvent]:
    """Stream a chat completion as it is generated.

    Args:
        provider (ProviderConfig): Endpoint and protocol.
        secret (str): Stored API key.
        model (str): Chat model identifier.
        messages (list[Message]): System prompt, history and new input.
        max_tokens (int): Output limit; Anthropic requires one.
        temperature (float | None): Sampling temperature, or None for the provider default.
        timeout (float): Seconds to wait for each event, not for the whole reply.
        max_retries (int): Number of connection retries.
        tools (list[ToolSpec] | None): Tools the model may call, or None for none.
        effort (str | None): "low" or "high" reasoning level; None keeps the provider default.

    Yields:
        StreamEvent: Text, token usage and tool call fragments.

    Raises:
        httpx.HTTPError: If the request fails or the provider rejects it.
        ValueError: If the provider reports an error inside the stream.
    """
    protocol = protocol_for(provider)
    request = protocol.chat(
        protocol.base(provider.host), protocol.headers(secret), model, messages, max_tokens, temperature, stream=True, tools=tools,
        effort=effort, style=provider.reasoning_style,
    )
    transport = httpx.HTTPTransport(retries=max_retries)
    with httpx.Client(timeout=timeout, transport=transport, follow_redirects=False) as client:
        response = client.send(request, stream=True)
        try:
            if response.status_code >= 400:
                response.read()
                response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data and data != "[DONE]":
                    yield from protocol.stream_events(json.loads(data))
        finally:
            response.close()


async def complete_async(
    provider: ProviderConfig,
    secret: str,
    model: str,
    messages: list[Message],
    *,
    max_tokens: int = 4096,
    temperature: float | None = None,
    timeout: float = 120,
    max_retries: int = 1,
    effort: str | None = None,
) -> ModelReply:
    """Send a whole conversation to a chat model without blocking the event loop.

    Args:
        provider (ProviderConfig): Endpoint and protocol.
        secret (str): Stored API key.
        model (str): Chat model identifier.
        messages (list[Message]): System prompt, history and new input.
        max_tokens (int): Output limit; Anthropic requires one.
        temperature (float | None): Sampling temperature, or None for the provider default.
        timeout (float): Request timeout in seconds.
        max_retries (int): Number of connection retries.
        effort (str | None): "low" or "high" reasoning level; None keeps the provider default.

    Returns:
        ModelReply: Assistant text and token usage.

    Raises:
        httpx.HTTPError: If the request fails or the provider rejects it.
        ValueError: If the response holds no text.
    """
    protocol = protocol_for(provider)
    request = protocol.chat(
        protocol.base(provider.host), protocol.headers(secret), model, messages, max_tokens, temperature,
        effort=effort, style=provider.reasoning_style,
    )
    transport = httpx.AsyncHTTPTransport(retries=max_retries)
    async with httpx.AsyncClient(timeout=timeout, transport=transport, follow_redirects=False) as client:
        response = await client.send(request)
    result = parse_response(response, provider, model, "chat")
    return ModelReply(text=assistant_text(provider.protocol, result), usage=protocol.chat_usage(result))
