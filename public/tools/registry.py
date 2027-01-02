"""Registry of tools that models can call."""

import re
from dataclasses import dataclass
from typing import Callable
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from public.contracts.tools import ToolCall, ToolContext, ToolResult, ToolSpec
from public.contracts.workspace import Source, ToolEntry
from public.storage.jsonio import utc_now

NAME_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")


@dataclass(frozen=True)
class Tool:
    """A function the model can call, with validated arguments."""

    name: str
    description: str
    args: type[BaseModel]
    run: Callable[[BaseModel, ToolContext], ToolResult]
    max_calls: int = 3

    def spec(self) -> ToolSpec:
        """Describe the tool for the model.

        Returns:
            ToolSpec: Name, description, JSON Schema of the arguments and call limit.
        """
        return ToolSpec(name=self.name, description=self.description, parameters=self.args.model_json_schema(), max_calls=self.max_calls)


@dataclass(frozen=True)
class Execution:
    """The stored record and the model-facing text of one tool call."""

    entry: ToolEntry
    output: str


class Registry:
    """The tools available to a conversation."""

    def __init__(self, tools: tuple[Tool, ...] = ()) -> None:
        """Register tools under their names.

        Args:
            tools (tuple[Tool, ...]): Tools in registration order.
        """
        self._tools = {tool.name: tool for tool in tools}

    def specs(
        self,
        exclude: tuple[str, ...] = (),
    ) -> list[ToolSpec]:
        """Describe the registered tools that are offered to the model.

        Args:
            exclude (tuple[str, ...]): Names of tools to leave out.

        Returns:
            list[ToolSpec]: Definitions sent to the model.
        """
        return [tool.spec() for tool in self._tools.values() if tool.name not in exclude]

    def execute(
        self,
        call: ToolCall,
        context: ToolContext,
    ) -> Execution:
        """Validate the arguments, run the tool and record the outcome.

        Failures become error records that are reported to the model instead of
        interrupting the reply.

        Args:
            call (ToolCall): The call made by the model.
            context (ToolContext): Where the call runs.

        Returns:
            Execution: Stored entry and the text to send back to the model.
        """
        name = call.name if NAME_PATTERN.fullmatch(call.name or "") else "invalid_tool"
        entry = ToolEntry(
            id=str(uuid4()), call_id=call.call_id or "call", name=name, arguments=call.arguments, at=utc_now(),
        )
        tool = self._tools.get(call.name)
        if tool is None:
            return _failure(entry, "Unknown tool", f"There is no tool named {call.name!r}.")
        try:
            parsed = tool.args.model_validate(call.arguments)
        except ValidationError as error:
            return _failure(entry, "Invalid arguments", f"Invalid arguments for {tool.name}: {error}")
        try:
            result = tool.run(parsed, context)
        except Exception as error:
            return _failure(entry, "Tool failed", f"{tool.name} failed: {error}")
        entry.output = result.output[:2000]
        entry.sources = [Source(url=url, title=title) for url, title in result.sources]
        return Execution(entry, result.output)


def _failure(
    entry: ToolEntry,
    label: str,
    message: str,
) -> Execution:
    """Turn a tool problem into an error record.

    Args:
        entry (ToolEntry): Unfinished record of the call.
        label (str): Short cause.
        message (str): Text sent to the model.

    Returns:
        Execution: Error record and message.
    """
    entry.status = "error"
    entry.output = f"{label}: {message}"[:2000]
    return Execution(entry, entry.output)
