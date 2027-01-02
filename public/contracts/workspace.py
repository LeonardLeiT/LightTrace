"""Projects, chats and the entries stored inside them."""

import re
from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

ID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
AGENT_ID_PATTERN = r"^(?:[a-zA-Z0-9_-]{1,80})?$"
TOOL_NAME_PATTERN = r"^[a-zA-Z0-9_]{1,64}$"


def is_uuid(
    value: str,
) -> str:
    """Accept only UUID strings, which cannot contain path separators.

    Args:
        value (str): Identifier to check.

    Returns:
        str: The unchanged identifier.

    Raises:
        ValueError: If the value is not a lowercase UUID.
    """
    if not ID_PATTERN.fullmatch(value):
        raise ValueError("id must be a lowercase UUID")
    return value


Id = Annotated[str, AfterValidator(is_uuid)]


def is_uuid_or_empty(
    value: str,
) -> str:
    """Accept a UUID or an empty string, used for links between entries.

    Args:
        value (str): Identifier to check.

    Returns:
        str: The unchanged identifier.

    Raises:
        ValueError: If the value is neither empty nor a lowercase UUID.
    """
    if value and not ID_PATTERN.fullmatch(value):
        raise ValueError("id must be a lowercase UUID")
    return value


Link = Annotated[str, AfterValidator(is_uuid_or_empty)]


class Attachment(BaseModel):
    """A file the user attached to a message."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    id: Id
    type: Literal["image", "text", "pdf"]
    name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    size: int = Field(ge=0)
    text_chars: int = Field(default=0, ge=0)
    truncated: bool = False


class Citation(BaseModel):
    """A source an assistant answer drew on."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["attachment", "file", "chunk", "node", "web"]
    id: str = Field(min_length=1, max_length=2000)
    name: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=2000)


class Usage(BaseModel):
    """Token counts reported for one assistant message."""

    model_config = ConfigDict(extra="forbid")

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class MessageEntry(BaseModel):
    """One user or assistant message in a chat."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    type: Literal["message"] = "message"
    id: Id
    role: Literal["user", "assistant"]
    content: str = Field(max_length=200_000)
    at: datetime
    attachments: list[Attachment] = Field(default_factory=list, max_length=20)
    model: str = Field(default="", max_length=300)
    citations: list[Citation] = Field(default_factory=list, max_length=50)
    usage: Usage | None = None
    stopped: bool = False
    parent: Link = ""


class Source(BaseModel):
    """A web page that a tool result came from."""

    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=2000)
    title: str = Field(default="", max_length=500)


class ToolEntry(BaseModel):
    """One tool call stored in a chat."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    type: Literal["tool_call"] = "tool_call"
    id: Id
    call_id: str = Field(min_length=1, max_length=200)
    name: str = Field(pattern=TOOL_NAME_PATTERN)
    arguments: dict = Field(default_factory=dict)
    status: Literal["ok", "error"] = "ok"
    output: str = Field(default="", max_length=2000)
    sources: list[Source] = Field(default_factory=list, max_length=50)
    at: datetime
    parent: Link = ""


Entry = Annotated[Union[MessageEntry, ToolEntry], Field(discriminator="type")]


class ChatMeta(BaseModel):
    """The fields of a chat that are stored apart from its entries.

    The entries form a tree: each one names the entry it follows on its branch,
    and "head" is the last entry of the branch shown to the user. Regenerating
    an answer or editing a question adds a sibling entry instead of replacing
    the earlier one, and moving the head switches between the versions. The
    preview holds the start of the first question, shown until a title exists.
    """

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    version: Literal[2] = 2
    id: Id
    agent: str = Field(default="", pattern=AGENT_ID_PATTERN)
    kind: Literal["chat", "task"] = "chat"
    title: str = Field(default="", max_length=200)
    preview: str = Field(default="", max_length=200)
    created_at: datetime
    updated_at: datetime
    head: Link = ""


class ChatSummary(ChatMeta):
    """A chat as the sidebar lists it: its fields without the entries."""

    project: str | None = None


class Chat(ChatMeta):
    """One conversation with its stored entries."""

    entries: list[Entry] = Field(default_factory=list)


class Project(BaseModel):
    """A project space owned by one agent."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    version: Literal[1] = 1
    id: Id
    name: str = Field(min_length=1, max_length=100)
    agent: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    created_at: datetime
    updated_at: datetime
