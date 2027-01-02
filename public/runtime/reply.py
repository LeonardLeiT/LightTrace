"""Generate assistant replies and chat titles, streamed or complete."""

import httpx
from concurrent.futures import ThreadPoolExecutor
from typing import Iterator
from uuid import uuid4

from public.config.secrets import get_secret
from public.contracts.messages import Message, TextPart
from public.contracts.tools import ToolCall, ToolContext
from public.contracts.workspace import Chat, Citation, MessageEntry, Source, ToolEntry, Usage
from public.contracts.branches import active_entries
from public.llm.client import complete, stream_complete
from public.llm.prompts import GENERAL_INSTRUCTIONS, TITLE_INSTRUCTIONS, TITLE_MAX_CHARS, TITLE_MAX_TOKENS
from public.llm.resolver import resolve_model
from public.llm.streaming import TEXT, THOUGHT, StreamState, truncated
from public.storage import chats
from public.storage.jsonio import utc_now
from public.tools import WEB_TOOL_NAMES
from public.tools.registry import Registry
from public.web.policy import ALLOWED, OFF, REQUIRED, WEB_INSTRUCTIONS, allow_web
from .context import build_context

TIMEOUT = 180
MAX_TURNS = 6
# Output allowance of one completion. Reasoning models spend part of it on
# thinking, so they get more; the provider's own limit may still be lower.
OUTPUT_TOKENS = 4096
REASONING_OUTPUT_TOKENS = 16384
# What providers say when they refuse an allowance above the model's limit.
LIMIT_REFUSALS = ("max_tokens", "maxoutputtokens", "max_completion_tokens", "max output tokens", "output token limit")


def output_limit(
    model,
) -> int:
    """Choose the output allowance of a chat model.

    A value configured for the model wins; otherwise reasoning models, which
    spend part of the allowance on thinking, get a larger one.

    Args:
        model (ModelConfig): Chat model about to be called.

    Returns:
        int: Maximum number of output tokens to request.
    """
    if model.max_output_tokens:
        return model.max_output_tokens
    return REASONING_OUTPUT_TOKENS if model.capabilities.get("reasoning") is not False else OUTPUT_TOKENS


def _limit_refused(
    error: httpx.HTTPStatusError,
) -> bool:
    """Tell whether a provider rejected a request because of its output allowance.

    Args:
        error (httpx.HTTPStatusError): Rejected request.

    Returns:
        bool: True when the error text names the output limit.
    """
    text = error.response.text.lower()
    return error.response.status_code == 400 and any(marker in text for marker in LIMIT_REFUSALS)


class _Stopped(Exception):
    """The user asked to stop the reply."""


# Chats whose reply is running, and those asked to stop; checked between events.
_active: set[str] = set()
_stops: set[str] = set()


def request_stop(
    chat_id: str,
) -> bool:
    """Ask the reply that is running for a chat to stop.

    Args:
        chat_id (str): Chat ID.

    Returns:
        bool: Whether a reply was running and will stop.
    """
    if chat_id not in _active:
        return False
    _stops.add(chat_id)
    return True


def reply_running(
    chat_id: str,
) -> bool:
    """Report whether a reply is being generated for a chat.

    Args:
        chat_id (str): Chat ID.

    Returns:
        bool: Whether a reply is in progress.
    """
    return chat_id in _active


def _stop_requested(
    chat_id: str,
) -> bool:
    """Check a pending stop request.

    Args:
        chat_id (str): Chat ID.

    Returns:
        bool: Whether a stop was requested for this reply.
    """
    return chat_id in _stops


def failure(
    error: Exception,
) -> str:
    """Describe a failed model request for the user.

    Args:
        error (Exception): Transport, validation or storage error.

    Returns:
        str: Message shown next to the unanswered user message.
    """
    if isinstance(error, httpx.HTTPStatusError):
        return f"The model provider returned HTTP {error.response.status_code}."
    if isinstance(error, httpx.TimeoutException):
        return "The model request timed out."
    if isinstance(error, ValueError):
        return str(error)
    return "The model request failed."


def _exceeded(
    call: ToolCall,
    limit: int,
) -> ToolEntry:
    """Record a call that was refused because its tool was used too often.

    Args:
        call (ToolCall): The call the model made.
        limit (int): Maximum calls allowed per reply.

    Returns:
        ToolEntry: Error record that is reported back to the model.
    """
    return ToolEntry(
        id=str(uuid4()), call_id=call.call_id, name=call.name, arguments=call.arguments, status="error",
        output=f"Limit reached: {call.name} may be called at most {limit} times per reply.", at=utc_now(),
    )


def reply_events(
    chat: Chat,
    model: str = "",
    *,
    project_id: str | None = None,
    registry: Registry | None = None,
    effort: str | None = None,
) -> Iterator[dict]:
    """Answer the latest user message of a chat, calling tools as the model asks.

    Args:
        chat (Chat): Chat whose active branch ends with the user message to answer.
        model (str): "provider/model" chosen by the user, or "" for the default assistant.
        project_id (str | None): Owning project, or None for a personal chat.
        registry (Registry | None): Tools the model may call; None offers no tools.
        effort (str | None): "low" or "high" reasoning level; None keeps the provider
            default. Models known not to reason ignore it.

    Returns:
        Iterator[dict]: Events of the reply: "thought" events with the model's
            reasoning text, "delta" events with new answer text, "tool_start"
            events before each tool runs and a "step" event with the entries
            stored for one round of tool calls, then a "done" event holding the
            updated chat, a "stopped" event when the user ended the reply, or an
            "error" event with a message. The user message is never removed;
            reasoning text is shown in the chat but not stored.
    """
    # Registered before the first event, so a second request for the chat is refused.
    _active.add(chat.id)
    return _stream(chat, model, project_id, registry, effort)


def _stream(
    chat: Chat,
    model: str,
    project_id: str | None,
    registry: Registry | None,
    effort: str | None,
) -> Iterator[dict]:
    """Yield the events of one reply and release the chat once they end.

    Args:
        chat (Chat): Chat whose active branch ends with the user message to answer.
        model (str): "provider/model" chosen by the user, or "" for the default assistant.
        project_id (str | None): Owning project, or None for a personal chat.
        registry (Registry | None): Tools the model may call, or None for none.
        effort (str | None): "low" or "high" reasoning level, or None for the default.

    Yields:
        dict: Events of the reply; see reply_events for the contract.
    """
    try:
        yield from _run(chat, model, project_id, registry, effort)
    finally:
        _active.discard(chat.id)
        _stops.discard(chat.id)


def _run(
    chat: Chat,
    model: str,
    project_id: str | None,
    registry: Registry | None,
    effort: str | None,
) -> Iterator[dict]:
    """Generate the events of one reply; see reply_events for the contract.

    Args:
        chat (Chat): Chat whose active branch ends with the user message to answer.
        model (str): "provider/model" chosen by the user, or "" for the default assistant.
        project_id (str | None): Owning project, or None for a personal chat.
        registry (Registry | None): Tools the model may call, or None for none.
        effort (str | None): "low" or "high" reasoning level, or None for the default.

    Yields:
        dict: Events of the reply.
    """
    try:
        latest = active_entries(chat)[-1]
        needs_vision = latest.type == "message" and any(item.type == "image" for item in latest.attachments)
        provider, chosen = resolve_model(model, needs_vision=needs_vision)
        level = effort if chosen.capabilities.get("reasoning") is not False else None
        secret = get_secret(provider) or ""
        directory = chats.attachment_dir(chat.id, project_id=project_id)
        policy = _web_policy(chat, latest)
        excluded = WEB_TOOL_NAMES if policy == OFF else ()
        specs = registry.specs(exclude=excluded) if registry is not None else []
        limits = {spec.name: spec.max_calls for spec in specs}
        context = ToolContext(chat_id=chat.id, project_id=project_id)
        identity = f"{chosen.id} model served by {provider.name}"
        messages = build_context(
            chat,
            instructions=f"{GENERAL_INSTRUCTIONS.format(identity=identity)} {WEB_INSTRUCTIONS[policy]}",
            directory=directory,
            project_id=project_id,
        )
        usage = Usage()
        sources: dict[str, Source] = {}
        counts: dict[str, int] = {}
        limit = output_limit(chosen)
        for turn in range(MAX_TURNS):
            state = StreamState()
            offer = specs if specs and turn < MAX_TURNS - 1 else []

            def opened(allowance: int, offer: list):
                """Start one streamed completion with the given output allowance.

                Args:
                    allowance (int): Maximum number of output tokens to request.
                    offer (list): Tools the model may call in this completion.

                Returns:
                    Iterator[StreamEvent]: Events of the completion.
                """
                return stream_complete(provider, secret, chosen.id, messages, timeout=TIMEOUT, tools=offer, effort=level,
                                       max_tokens=allowance)

            stream = opened(limit, offer)
            try:
                while True:
                    try:
                        for event in stream:
                            if _stop_requested(chat.id):
                                raise _Stopped
                            state.feed(event)
                            if event.kind == TEXT and event.text:
                                yield {"type": "delta", "text": event.text}
                            elif event.kind == THOUGHT and event.text:
                                yield {"type": "thought", "text": event.text}
                    except httpx.HTTPStatusError as error:
                        # The provider caps this model below the reasoning default; ask for the base allowance.
                        if limit == OUTPUT_TOKENS or not _limit_refused(error):
                            raise
                        limit = OUTPUT_TOKENS
                        stream = opened(limit, offer)
                        continue
                    break
            except _Stopped:
                stream.close()
                if not state.text.strip():
                    yield {"type": "stopped", "chat": chat}
                    return
                entry = MessageEntry(
                    id=str(uuid4()), role="assistant", content=state.text, at=utc_now(),
                    model=f"{provider.id}/{chosen.id}", stopped=True,
                )
                chat = chats.append_entries(chat.id, [entry], project_id=project_id)
                yield {"type": "stopped", "chat": chat}
                return
            usage = Usage(input_tokens=usage.input_tokens + state.usage.input_tokens,
                          output_tokens=usage.output_tokens + state.usage.output_tokens)
            calls = state.tool_calls
            if not calls:
                break
            if _stop_requested(chat.id):
                raise _Stopped
            messages.append(Message("assistant", [TextPart(state.text)] if state.text.strip() else [], tuple(calls)))
            stored = [MessageEntry(id=str(uuid4()), role="assistant", content=state.text, at=utc_now())] if state.text.strip() else []
            plan = []
            for position, call in enumerate(calls, 1):
                call = ToolCall(call.call_id or f"call_{turn}_{position}", call.name, call.arguments)
                allowed = None
                if counts.get(call.name, 0) < limits.get(call.name, 0):
                    counts[call.name] = counts.get(call.name, 0) + 1
                    allowed = registry
                plan.append((call, allowed))

            for call, _ in plan:
                yield {"type": "tool_start", "call_id": call.call_id, "name": call.name, "arguments": call.arguments}

            def run_item(item):
                """Execute one planned call.

                Args:
                    item: The call and the registry allowed to run it, or None
                    when the call exceeds its limit.

                Returns:
                    tuple: Stored entry and the text for the model.
                """
                call, allowed = item
                if allowed is None:
                    entry = _exceeded(call, limits.get(call.name, 0))
                    return entry, entry.output
                execution = allowed.execute(call, context)
                return execution.entry, execution.output

            # Calls of one round are independent, so run them at the same time.
            with ThreadPoolExecutor(max_workers=min(4, len(plan))) as pool:
                outcomes = list(pool.map(run_item, plan))
            for (call, _), (entry, output) in zip(plan, outcomes):
                stored.append(entry)
                messages.append(Message("tool", [TextPart(output)], tool_call_id=call.call_id, tool_name=call.name))
                for source in entry.sources:
                    sources.setdefault(source.url, source)
            chat = chats.append_entries(chat.id, stored, project_id=project_id)
            yield {"type": "step", "entries": [entry.model_dump(mode="json") for entry in stored]}
        if not state.text.strip():
            if truncated(state.stop):
                raise ValueError(f"The model used all {limit} output tokens on reasoning before writing an answer.")
            raise ValueError("The model returned no text.")
        citations = []
        if latest.type == "message":
            citations += [Citation(kind="attachment", id=item.id, name=item.name) for item in latest.attachments if item.type != "image"]
        citations += [Citation(kind="web", id=url, name=source.title, url=url) for url, source in sources.items()]
        entry = MessageEntry(
            id=str(uuid4()), role="assistant", content=state.text, at=utc_now(),
            model=f"{provider.id}/{chosen.id}", citations=citations, usage=usage,
        )
        chat = chats.append_entries(chat.id, [entry], project_id=project_id)
    except _Stopped:
        # Stopped between tool rounds: the preamble was stored with the tools.
        yield {"type": "stopped", "chat": chat}
        return
    except Exception as error:
        yield {"type": "error", "message": failure(error)}
        return
    if not chat.title:
        _title(chat, model, project_id)
        try:
            chat = chats.get_chat(chat.id, project_id=project_id)
        except (FileNotFoundError, ValueError):
            pass
    yield {"type": "done", "chat": chat}


def _web_policy(
    chat: Chat,
    latest,
) -> str:
    """Decide whether the reply may use the web.

    Args:
        chat (Chat): Chat whose last entry is the message to answer.
        latest: The last entry of the chat.

    Returns:
        str: "required", "allowed" or "off", as described in public.web.policy.
    """
    question = latest.content if latest.type == "message" else ""
    attachments = latest.type == "message" and bool(latest.attachments)
    earlier = [entry.content for entry in active_entries(chat)[:-1] if entry.type == "message" and entry.role == "user"]
    recent = any(allow_web(text) != OFF for text in earlier[-2:])
    return allow_web(question, has_attachments=attachments, recent_web=recent)


def _title(
    chat: Chat,
    model: str,
    project_id: str | None,
) -> None:
    """Summarize the first question of a chat into its title.

    The title is cosmetic, so a failed summary is left out and the chat keeps
    showing its first message as the title.

    Args:
        chat (Chat): Chat without a title.
        model (str): "provider/model" chosen by the user, or "" for the default assistant.
        project_id (str | None): Owning project, or None for a personal chat.
    """
    first = next((item for item in active_entries(chat) if item.type == "message" and item.role == "user" and item.content.strip()), None)
    if first is None:
        return
    try:
        provider, chosen = resolve_model(model)
        messages = [
            Message("system", [TextPart(TITLE_INSTRUCTIONS)]),
            Message("user", [TextPart(first.content)]),
        ]
        result = complete(provider, get_secret(provider) or "", chosen.id, messages, max_tokens=TITLE_MAX_TOKENS, timeout=TIMEOUT)
        title = result.text.strip().strip("\"“”").strip("。.").strip()[:TITLE_MAX_CHARS]
        if title:
            chats.rename_chat(chat.id, title, project_id=project_id)
    except Exception:
        return


def reply(
    chat: Chat,
    model: str = "",
    *,
    project_id: str | None = None,
    registry: Registry | None = None,
    effort: str | None = None,
) -> tuple[Chat, str | None]:
    """Answer the latest user message without streaming.

    Args:
        chat (Chat): Chat whose active branch ends with the user message to answer.
        model (str): "provider/model" chosen by the user, or "" for the default assistant.
        project_id (str | None): Owning project, or None for a personal chat.
        registry (Registry | None): Tools the model may call; None offers no tools.
        effort (str | None): "low" or "high" reasoning level; None keeps the provider default.

    Returns:
        tuple[Chat, str | None]: Updated chat and an error message, which is
        None when the reply was stored. The user message stays stored either way.
    """
    return collect_reply(chat, reply_events(chat, model, project_id=project_id, registry=registry, effort=effort))


def collect_reply(
    chat: Chat,
    events: Iterator[dict],
) -> tuple[Chat, str | None]:
    """Consume a started reply outside the chat's start lock.

    Args:
        chat (Chat): Stored question before generation.
        events (Iterator[dict]): Events registered by reply_events.

    Returns:
        tuple[Chat, str | None]: Chat and optional generation error.
    """
    for event in events:
        if event["type"] == "error":
            return chat, event["message"]
        if event["type"] in ("done", "stopped"):
            chat = event["chat"]
    return chat, None
