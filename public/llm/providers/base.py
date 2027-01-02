"""Interface implemented by every protocol encoder."""

from abc import ABC, abstractmethod

import httpx

from public.contracts.messages import Message
from public.contracts.tools import ToolCall, ToolSpec
from public.contracts.workspace import Usage
from public.llm.streaming import StreamEvent


class Protocol(ABC):
    """Turn normalized messages into the HTTP requests of one provider protocol."""

    name: str

    @abstractmethod
    def headers(
        self,
        secret: str,
    ) -> dict:
        """Build the authentication headers.

        Args:
            secret (str): API key.

        Returns:
            dict: Headers sent with every request.
        """

    @abstractmethod
    def base(
        self,
        host: str,
    ) -> str:
        """Normalize the API root of a provider.

        Args:
            host (str): Configured host.

        Returns:
            str: Base URL without a trailing slash.
        """

    @abstractmethod
    def list_models(
        self,
        base: str,
        headers: dict,
    ) -> httpx.Request:
        """Build a model discovery request.

        Args:
            base (str): Base URL from base().
            headers (dict): Headers from headers().

        Returns:
            httpx.Request: Prepared GET request.
        """

    @abstractmethod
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
    ) -> httpx.Request:
        """Build a chat completion request.

        Args:
            base (str): Base URL from base().
            headers (dict): Headers from headers().
            model (str): Model identifier.
            messages (list[Message]): System prompt, history and new input.
            max_tokens (int | None): Output limit, or None for the provider default.
            temperature (float | None): Sampling temperature, or None for the default.
            stream (bool): Request token events instead of one final response.
            tools (list[ToolSpec] | None): Tools the model may call, or None for none.

        Returns:
            httpx.Request: Prepared POST request.
        """

    @abstractmethod
    def chat_text(
        self,
        result: dict,
    ) -> str:
        """Extract the assistant text from a chat response.

        Args:
            result (dict): Parsed provider response.

        Returns:
            str: Assistant text, empty when the model only called tools.
        """

    @abstractmethod
    def chat_calls(
        self,
        result: dict,
    ) -> tuple[ToolCall, ...]:
        """Extract the tool calls from a chat response.

        Args:
            result (dict): Parsed provider response.

        Returns:
            tuple[ToolCall, ...]: Calls in the order the model made them.
        """

    @abstractmethod
    def stream_events(
        self,
        event: dict,
    ) -> list[StreamEvent]:
        """Split one streamed event into normalized pieces.

        Args:
            event (dict): One parsed server-sent event of a streaming response.

        Returns:
            list[StreamEvent]: Text, usage and tool call pieces; empty for events
            that carry none.

        Raises:
            ValueError: If the event reports a provider error.
        """

    def reasoning(
        self,
        effort: str | None,
        style: str = "openai",
    ) -> dict:
        """Map a normalized reasoning level to protocol fields.

        Args:
            effort (str | None): "low" or "high"; None keeps the provider default.
            style (str): How the provider controls reasoning, from its configuration.

        Returns:
            dict: Request fields for the level, empty when the protocol has no control.
        """
        return {}

    @abstractmethod
    def chat_usage(
        self,
        result: dict,
    ) -> Usage:
        """Extract token counts from a chat response.

        Args:
            result (dict): Parsed provider response.

        Returns:
            Usage: Token counts, zero when the provider reports none.
        """

    @abstractmethod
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
            httpx.Request: Prepared POST request.
        """

    @abstractmethod
    def embedding_vector(
        self,
        result: dict,
    ) -> list:
        """Extract the embedding vector from a response.

        Args:
            result (dict): Parsed provider response.

        Returns:
            list: Embedding values.
        """
