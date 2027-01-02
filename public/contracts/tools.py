"""Tool definitions, calls and results exchanged between the runtime and tools."""

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field


class ToolSpec(BaseModel):
    """The definition of a tool as it is offered to the model."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-zA-Z0-9_]{1,64}$")
    description: str = Field(min_length=1, max_length=4000)
    parameters: dict = Field(default_factory=dict)
    max_calls: int = Field(default=3, ge=0)


@dataclass(frozen=True)
class ToolCall:
    """A call the model made to a tool."""

    call_id: str
    name: str
    arguments: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ToolContext:
    """Where a tool call runs."""

    chat_id: str
    project_id: str | None = None


@dataclass(frozen=True)
class ToolResult:
    """What a tool returns to the runtime."""

    output: str
    summary: str = ""
    sources: tuple = ()
