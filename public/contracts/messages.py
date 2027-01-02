"""Normalized messages exchanged between the runtime and the protocol encoders."""

from dataclasses import dataclass, field

from public.contracts.tools import ToolCall
from public.contracts.workspace import Usage


@dataclass(frozen=True)
class TextPart:
    """A piece of text inside a message."""

    text: str


@dataclass(frozen=True)
class ImagePart:
    """An image inside a message, held as base64 data."""

    mime_type: str
    data: str


Part = TextPart | ImagePart


@dataclass(frozen=True)
class Message:
    """One turn of a conversation in a provider-neutral form.

    An assistant message may carry the tool calls the model made; a tool
    message carries the result of one call and names it by its ID.
    """

    role: str
    parts: list[Part] = field(default_factory=list)
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str = ""
    tool_name: str = ""


@dataclass(frozen=True)
class ModelReply:
    """The text, tool calls and token usage of one model completion."""

    text: str
    usage: Usage
    tool_calls: tuple[ToolCall, ...] = ()
