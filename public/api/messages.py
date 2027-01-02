"""Messages: sending, stopping, streaming, regenerating, editing and switching versions.

A reply is generated in the background and recorded by public.runtime.live; the
HTTP responses only follow that record, so a reloaded page can attach again.
"""

import json
import time
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from public.contracts.branches import last_question
from public.contracts.workspace import Chat, MessageEntry
from public.files.attachments import describe_attachment
from public.runtime.live import Live, idle_chat, live_replies
from public.runtime.reply import collect_reply, failure, reply_events, request_stop
from public.storage import chats, project_files
from public.storage.jsonio import utc_now
from public.tools import platform_tools
from .common import AttachmentRef, MessageInput, ReplyInput, chat_model, storage_errors

router = APIRouter()

# How long text pieces of a reply are collected before they are sent together.
TEXT_WINDOW = 0.05


def _attachments(
    directory: Path,
    references: list[AttachmentRef],
    project_id: str | None,
) -> list:
    """Describe the uploaded files a message refers to.

    Args:
        directory: Attachment folder of the chat.
        references (list[AttachmentRef]): Attachments uploaded earlier.
        project_id (str | None): Project allowed to supply shared files.

    Returns:
        list: Attachment metadata in the order given.

    Raises:
        HTTPException: If an attachment is unknown.
    """
    found = []
    for reference in references:
        try:
            path = project_files.resolve(directory, reference.id, project_id)
            found.append(describe_attachment(path, reference.name))
        except FileNotFoundError:
            raise HTTPException(422, f"Unknown attachment {reference.id}") from None
    return found


def _store_user_message(
    chat_id: str,
    body: MessageInput,
    project_id: str | None,
    *,
    after: str | None = None,
) -> Chat:
    """Append a user message with attachments that were uploaded earlier.

    Args:
        chat_id (str): Chat ID.
        body (MessageInput): Message text, attachment references and model choice.
        project_id (str | None): Owning project, or None for a personal chat.
        after (str | None): Branch point for an edited question.

    Returns:
        Chat: Chat with the new user entry as its head.

    Raises:
        HTTPException: If the chat or an attachment is unknown, or the message is empty.
    """
    if not body.content.strip() and not body.attachments:
        raise HTTPException(422, "The message is empty")
    entry = MessageEntry(
        id=str(uuid4()), role="user", content=body.content, at=utc_now(),
        attachments=_attachments(chats.attachment_dir(chat_id, project_id=project_id), body.attachments, project_id),
    )
    return chats.append_entries(chat_id, [entry], project_id=project_id, after=after)


def _append_message(
    chat_id: str,
    body: MessageInput,
    project_id: str | None,
) -> dict:
    """Append a user message, then answer it with the selected model.

    The user message is stored before the model is called, so it survives a
    failed reply.

    Args:
        chat_id (str): Chat ID.
        body (MessageInput): Message text, attachment references and model choice.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        dict: Updated chat, plus an "error" key when the reply failed.
    """
    with storage_errors(), idle_chat(chat_id, project_id):
        chat = _store_user_message(chat_id, body, project_id)
        events = reply_events(chat, body.model, project_id=project_id, registry=platform_tools(), effort=body.effort)
    chat, error = collect_reply(chat, events)
    result = chat_model(chat, project_id)
    if error:
        result["error"] = error
    return result


def sse(
    event: dict,
) -> str:
    """Encode one event as a server-sent message.

    Args:
        event (dict): JSON-serializable event.

    Returns:
        str: Event frame separated by a blank line.
    """
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def _live_response(
    live: Live,
    after: int = 0,
) -> StreamingResponse:
    """Stream the recorded frames of a reply from a position on.

    The reply itself runs in the background; this response only follows its
    record and ends when the reply ends, so a reader that goes away does not
    interrupt anything.

    Args:
        live (Live): Record of the reply.
        after (int): Number of frames to skip.

    Returns:
        StreamingResponse: Server-sent event frames.
    """
    return StreamingResponse(live.tail(after), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


def _replay_response(
    chat_id: str,
    after: int,
    project_id: str | None,
) -> StreamingResponse:
    """Send what a reply produced so far, then follow it; for a page attaching again.

    Args:
        chat_id (str): Chat ID.
        after (int): Number of frames the reader already has.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        StreamingResponse: Server-sent event frames.

    Raises:
        HTTPException: If the chat is unknown or is not generating a reply.
    """
    with storage_errors():
        chats.attachment_dir(chat_id, project_id=project_id)
    live = live_replies.get(chat_id)
    if live is None:
        raise HTTPException(404, "The chat is not generating a reply")
    return _live_response(live, after)


def _message_stream(
    chat_id: str,
    body: MessageInput,
    project_id: str | None,
) -> StreamingResponse:
    """Append a user message and stream the reply as server-sent events.

    Args:
        chat_id (str): Chat ID.
        body (MessageInput): Message text, attachment references and model choice.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        StreamingResponse: A "user" event with the stored entry, "delta"
        events with new text, and a final "done" or "error" event.

    Raises:
        HTTPException: If the chat or an attachment is unknown, or the message is empty.
    """
    with storage_errors(), idle_chat(chat_id, project_id):
        chat = _store_user_message(chat_id, body, project_id)
        reply = reply_events(chat, body.model, project_id=project_id, registry=platform_tools(), effort=body.effort)

    def produce() -> Iterator[str]:
        """Yield the frames of one reply, which run on whether or not anyone reads them.

        Yields:
            str: Server-sent event frames.
        """
        yield sse({"type": "user", "entry": chat.entries[-1].model_dump(mode="json")})
        yield from _reply_frames(reply, project_id)

    return _live_response(live_replies.start(chat_id, produce, failure))


def _reply_frames(
    reply: Iterator[dict],
    project_id: str | None,
) -> Iterator[str]:
    """Encode the events of a reply as server-sent event frames.

    Text and thought arrive one piece at a time, thousands of times for a long
    reply. The pieces collected within a few dozen milliseconds are sent as one
    event, which keeps the browser and this server free for other work.

    Args:
        reply (Iterator[dict]): Events produced by reply_events.
        project_id (str | None): Owning project, or None for a personal chat.

    Yields:
        str: Server-sent event frames of the reply.
    """
    held: dict[str, str] = {}
    until = 0.0

    def flush() -> Iterator[str]:
        """Encode the text and thought pieces held back so far.

        Yields:
            str: At most one "thought" and one "delta" frame.
        """
        for kind in ("thought", "delta"):
            if held.get(kind):
                yield sse({"type": kind, "text": held.pop(kind)})

    for event in reply:
        kind = event["type"]
        if kind in ("thought", "delta"):
            now = time.monotonic()
            if now < until:
                held[kind] = held.get(kind, "") + event["text"]
                continue
            yield from flush()
            # A provider may pause after its first piece. Publish it immediately.
            yield sse(event)
            until = now + TEXT_WINDOW
        else:
            yield from flush()
            until = 0.0
            if kind in ("done", "stopped"):
                event = {"type": kind, "chat": chat_model(event["chat"], project_id)}
            yield sse(event)
    yield from flush()


def _regenerate_stream(
    chat_id: str,
    body: ReplyInput,
    project_id: str | None,
) -> StreamingResponse:
    """Answer the last question of a chat again, keeping the earlier answer.

    The head moves back to the question before the model is called, so the
    new answer becomes another version of that question while the earlier one
    stays stored on its own branch. When the new reply produces no answer,
    because it failed or was stopped before any text, the head returns to the
    earlier answer.

    Args:
        chat_id (str): Chat ID.
        body (ReplyInput): Model choice and reasoning level.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        StreamingResponse: A "chat" event with the updated chat, the reply
            events of a message stream, and a final "chat" event when the head
            returned to the earlier answer.

    Raises:
        HTTPException: If the chat is unknown, has no question, or a reply is
            already being generated for it.
    """
    with storage_errors(), idle_chat(chat_id, project_id):
        stored = chats.get_chat(chat_id, project_id=project_id)
        question = last_question(stored)
        if question is None:
            raise HTTPException(422, "The chat has no question to answer again")
        earlier = stored.head
        chat = chats.set_head(chat_id, question.id, project_id=project_id)
        reply = reply_events(chat, body.model, project_id=project_id, registry=platform_tools(), effort=body.effort)

    def produce() -> Iterator[str]:
        """Yield the frames of one regenerated reply, which run on whether or not anyone reads them.

        Yields:
            str: Server-sent event frames.
        """
        yield sse({"type": "chat", "chat": chat_model(chat, project_id)})
        yield from _reply_frames(reply, project_id)
        try:
            current = chats.get_chat(chat_id, project_id=project_id)
            # A reply that stored nothing, or only tool calls, left the question without an assistant message.
            head = next((entry for entry in current.entries if entry.id == current.head), None)
            unanswered = head is None or head.type != "message" or head.role != "assistant"
            restored = chats.set_head(chat_id, earlier, project_id=project_id) if unanswered else None
        except (FileNotFoundError, ValueError):
            restored = None
        if restored is not None:
            yield sse({"type": "chat", "chat": chat_model(restored, project_id)})

    return _live_response(live_replies.start(chat_id, produce, failure))


def _edit_stream(
    chat_id: str,
    entry_id: str,
    body: MessageInput,
    project_id: str | None,
) -> StreamingResponse:
    """Replace a stored question with an edited one and answer it.

    The edited question follows the same entry as the original, so it becomes
    another version of that question; the original and everything said after
    it stay stored on their own branch.

    Args:
        chat_id (str): Chat ID.
        entry_id (str): ID of the user message to edit.
        body (MessageInput): New text, the attachments to keep or add, and the
            model choice.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        StreamingResponse: A "chat" event with the edited question as the head,
            followed by the reply events of a message stream.

    Raises:
        HTTPException: If the chat, entry or an attachment is unknown, the
            message is empty, or a reply is already being generated.
    """
    with storage_errors(), idle_chat(chat_id, project_id):
        stored = chats.get_chat(chat_id, project_id=project_id)
        original = next((entry for entry in stored.entries
                         if entry.type == "message" and entry.role == "user" and entry.id == entry_id), None)
        if original is None:
            raise HTTPException(404, "Not found")
        chat = _store_user_message(chat_id, body, project_id, after=original.parent)
        reply = reply_events(chat, body.model, project_id=project_id, registry=platform_tools(), effort=body.effort)

    def produce() -> Iterator[str]:
        """Yield the frames of one reply to an edited question, which run on whether or not anyone reads them.

        Yields:
            str: Server-sent event frames.
        """
        yield sse({"type": "chat", "chat": chat_model(chat, project_id)})
        yield from _reply_frames(reply, project_id)

    return _live_response(live_replies.start(chat_id, produce, failure))


@router.post("/api/projects/{project_id}/chats/{chat_id}/messages")
def post_project_message(
    project_id: str,
    chat_id: str,
    body: MessageInput,
) -> dict:
    """Append a user message to a chat of a project and answer it.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
        body (MessageInput): Message text, attachment references and model choice.

    Returns:
        dict: Updated chat.
    """
    return _append_message(chat_id, body, project_id)


@router.post("/api/projects/{project_id}/chats/{chat_id}/stop", status_code=204)
def stop_project_reply(
    project_id: str,
    chat_id: str,
) -> None:
    """Stop the reply that is being generated for a chat of a project.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
    """
    with storage_errors():
        chats.get_chat(chat_id, project_id=project_id)
    request_stop(chat_id)


@router.post("/api/projects/{project_id}/chats/{chat_id}/regenerate")
def regenerate_project_reply(
    project_id: str,
    chat_id: str,
    body: ReplyInput,
) -> StreamingResponse:
    """Answer the last question of a project chat again.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
        body (ReplyInput): Model choice and reasoning level.

    Returns:
        StreamingResponse: Reply events as server-sent messages.
    """
    return _regenerate_stream(chat_id, body, project_id)


@router.post("/api/projects/{project_id}/chats/{chat_id}/entries/{entry_id}/select")
def select_project_entry(
    project_id: str,
    chat_id: str,
    entry_id: str,
) -> dict:
    """Show the branch of a project chat that starts at one entry.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
        entry_id (str): ID of a stored entry.

    Returns:
        dict: Updated chat.

    Raises:
        HTTPException: If the chat or entry is unknown, or a reply is being generated.
    """
    with storage_errors(), idle_chat(chat_id, project_id):
        return chat_model(chats.select_entry(chat_id, entry_id, project_id=project_id), project_id)


@router.post("/api/projects/{project_id}/chats/{chat_id}/messages/{entry_id}/edit")
def edit_project_message(
    project_id: str,
    chat_id: str,
    entry_id: str,
    body: MessageInput,
) -> StreamingResponse:
    """Edit a question of a project chat and answer the edited version.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
        entry_id (str): ID of the user message to edit.
        body (MessageInput): New text, attachments and model choice.

    Returns:
        StreamingResponse: Reply events as server-sent messages.
    """
    return _edit_stream(chat_id, entry_id, body, project_id)


@router.post("/api/projects/{project_id}/chats/{chat_id}/messages/stream")
def post_project_message_stream(
    project_id: str,
    chat_id: str,
    body: MessageInput,
) -> StreamingResponse:
    """Append a user message to a chat of a project and stream the reply.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
        body (MessageInput): Message text, attachment references and model choice.

    Returns:
        StreamingResponse: Reply events as server-sent messages.
    """
    return _message_stream(chat_id, body, project_id)


@router.get("/api/projects/{project_id}/chats/{chat_id}/stream")
def replay_project_reply(
    project_id: str,
    chat_id: str,
    after: int = Query(0, ge=0),
) -> StreamingResponse:
    """Send the frames of the reply a project chat is generating, from a position on.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
        after (int): Number of frames the reader already has.

    Returns:
        StreamingResponse: Server-sent event frames.

    Raises:
        HTTPException: If the chat is unknown or is not generating a reply.
    """
    return _replay_response(chat_id, after, project_id)


@router.post("/api/chats/{chat_id}/messages")
def post_message(
    chat_id: str,
    body: MessageInput,
) -> dict:
    """Append a user message to a personal chat and answer it.

    Args:
        chat_id (str): Chat ID.
        body (MessageInput): Message text, attachment references and model choice.

    Returns:
        dict: Updated chat, plus an "error" key when the reply failed.
    """
    return _append_message(chat_id, body, None)


@router.post("/api/chats/{chat_id}/stop", status_code=204)
def stop_reply(
    chat_id: str,
) -> None:
    """Stop the reply that is being generated for a personal chat.

    Args:
        chat_id (str): Chat ID.
    """
    with storage_errors():
        chats.get_chat(chat_id)
    request_stop(chat_id)


@router.post("/api/chats/{chat_id}/regenerate")
def regenerate_reply(
    chat_id: str,
    body: ReplyInput,
) -> StreamingResponse:
    """Answer the last question of a personal chat again.

    Args:
        chat_id (str): Chat ID.
        body (ReplyInput): Model choice and reasoning level.

    Returns:
        StreamingResponse: Reply events as server-sent messages.
    """
    return _regenerate_stream(chat_id, body, None)


@router.post("/api/chats/{chat_id}/entries/{entry_id}/select")
def select_entry(
    chat_id: str,
    entry_id: str,
) -> dict:
    """Show the branch of a personal chat that starts at one entry.

    Args:
        chat_id (str): Chat ID.
        entry_id (str): ID of a stored entry.

    Returns:
        dict: Updated chat.

    Raises:
        HTTPException: If the chat or entry is unknown, or a reply is being generated.
    """
    with storage_errors(), idle_chat(chat_id):
        return chat_model(chats.select_entry(chat_id, entry_id))


@router.post("/api/chats/{chat_id}/messages/{entry_id}/edit")
def edit_message(
    chat_id: str,
    entry_id: str,
    body: MessageInput,
) -> StreamingResponse:
    """Edit a question of a personal chat and answer the edited version.

    Args:
        chat_id (str): Chat ID.
        entry_id (str): ID of the user message to edit.
        body (MessageInput): New text, attachments and model choice.

    Returns:
        StreamingResponse: Reply events as server-sent messages.
    """
    return _edit_stream(chat_id, entry_id, body, None)


@router.post("/api/chats/{chat_id}/messages/stream")
def post_message_stream(
    chat_id: str,
    body: MessageInput,
) -> StreamingResponse:
    """Append a user message to a personal chat and stream the reply.

    Args:
        chat_id (str): Chat ID.
        body (MessageInput): Message text, attachment references and model choice.

    Returns:
        StreamingResponse: Reply events as server-sent messages.
    """
    return _message_stream(chat_id, body, None)


@router.get("/api/chats/{chat_id}/stream")
def replay_reply(
    chat_id: str,
    after: int = Query(0, ge=0),
) -> StreamingResponse:
    """Send the frames of the reply a personal chat is generating, from a position on.

    A page that was reloaded or opened again while the reply runs attaches
    here, catches up on everything produced so far and then follows the reply.

    Args:
        chat_id (str): Chat ID.
        after (int): Number of frames the reader already has.

    Returns:
        StreamingResponse: Server-sent event frames.

    Raises:
        HTTPException: If the chat is unknown or is not generating a reply.
    """
    return _replay_response(chat_id, after, None)
