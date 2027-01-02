"""Assemble text, token usage and tool calls from streamed events."""

import json
from dataclasses import dataclass, field

from public.contracts.tools import ToolCall
from public.contracts.workspace import Usage

TEXT = "text"
THOUGHT = "thought"
USAGE = "usage"
TOOL_START = "tool_start"
TOOL_DELTA = "tool_delta"
TOOL_END = "tool_end"
# Why the model stopped, as the provider reports it; see truncated().
FINISH = "finish"
LIMIT_STOPS = frozenset({"length", "max_tokens", "MAX_TOKENS"})


def truncated(
    reason: str,
) -> bool:
    """Tell whether a stop reason means the output limit was reached.

    Args:
        reason (str): Stop reason of a response, as the provider named it.

    Returns:
        bool: True when the model ran out of output tokens.
    """
    return reason in LIMIT_STOPS


@dataclass(frozen=True)
class StreamEvent:
    """One piece of information from a streamed model response."""

    kind: str
    text: str = ""
    usage: Usage | None = None
    index: int = 0
    call_id: str = ""
    name: str = ""
    reason: str = ""


@dataclass
class _Call:
    """A tool call while its arguments are still arriving."""

    call_id: str
    name: str
    arguments: str = ""


class StreamState:
    """Collect the events of one streamed response into its final content."""

    def __init__(self) -> None:
        """Start with an empty response."""
        self.text = ""
        self.thought = ""
        self.usage = Usage()
        self.stop = ""
        self._calls: dict[int, _Call] = {}

    def feed(
        self,
        event: StreamEvent,
    ) -> None:
        """Fold one event into the response.

        Args:
            event (StreamEvent): Event produced by a protocol encoder.
        """
        if event.kind == TEXT:
            self.text += event.text
        elif event.kind == THOUGHT:
            self.thought += event.text
        elif event.kind == FINISH:
            self.stop = event.reason
        elif event.kind == USAGE and event.usage is not None:
            self.usage = Usage(input_tokens=max(self.usage.input_tokens, event.usage.input_tokens),
                               output_tokens=max(self.usage.output_tokens, event.usage.output_tokens))
        elif event.kind == TOOL_START:
            index = event.index
            while index in self._calls and self._calls[index].arguments:
                index += 1
            self._calls[index] = _Call(event.call_id, event.name)
        elif event.kind == TOOL_DELTA:
            call = self._calls.setdefault(event.index, _Call(event.call_id, event.name))
            call.arguments += event.text

    @property
    def tool_calls(self) -> tuple[ToolCall, ...]:
        """Tool calls in the order the provider sent them.

        Returns:
            tuple[ToolCall, ...]: Calls with parsed arguments. Arguments that
            are not a JSON object are kept under "__invalid__" so that tool
            validation reports them.
        """
        calls = []
        for _, call in sorted(self._calls.items()):
            try:
                arguments = json.loads(call.arguments) if call.arguments.strip() else {}
                if not isinstance(arguments, dict):
                    raise ValueError("arguments are not an object")
            except ValueError:
                arguments = {"__invalid__": call.arguments[:500]}
            calls.append(ToolCall(call.call_id, call.name, arguments))
        return tuple(calls)
