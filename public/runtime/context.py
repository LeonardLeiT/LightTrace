"""Assemble the conversation context that is sent to a model."""

import base64
from pathlib import Path

from public.contracts.branches import active_entries
from public.contracts.messages import ImagePart, Message, Part, TextPart
from public.contracts.tools import ToolCall
from public.contracts.workspace import Attachment, Chat
from public.files.attachments import TEXT_SUFFIX
from public.storage import project_files


def attachment_parts(
    attachment: Attachment,
    original: Path,
) -> list[Part]:
    """Turn one attachment into model input.

    Images are sent as image data. Documents are sent as the text extracted
    from them, introduced by their file name.

    Args:
        attachment (Attachment): Stored attachment metadata.
        original (Path): Resolved original file.

    Returns:
        list[Part]: Image data, or the document text.
    """
    if attachment.type == "image":
        return [ImagePart(attachment.mime_type, base64.b64encode(original.read_bytes()).decode("ascii"))]
    derived = original.parent / f"{attachment.id}{TEXT_SUFFIX}"
    body = derived.read_text(encoding="utf-8") if derived.is_file() else "(the text could not be read)"
    note = "\n(The file was cut because it is longer than the supported size.)" if attachment.truncated else ""
    return [TextPart(f"[File: {attachment.name}]\n{body}{note}")]


def _attach_calls(
    messages: list[Message],
    calls: list[ToolCall],
) -> None:
    """Attach tool calls to the assistant message that made them.

    Args:
        messages (list[Message]): Messages built so far; the last one is
            replaced when it is an assistant message, otherwise a new one is added.
        calls (list[ToolCall]): Calls made by the model.
    """
    if messages and messages[-1].role == "assistant":
        previous = messages[-1]
        messages[-1] = Message(previous.role, previous.parts, previous.tool_calls + tuple(calls))
    else:
        messages.append(Message("assistant", [], tuple(calls)))


def build_context(
    chat: Chat,
    *,
    instructions: str,
    directory: Path,
    project_id: str | None = None,
) -> list[Message]:
    """Build the system prompt and every stored turn of a chat.

    Tool calls stored in the chat are restored to the form the providers
    expect: the assistant message carries its calls and each call is followed
    by a tool message with the stored result.

    Args:
        chat (Chat): Stored chat with its entries.
        instructions (str): System prompt.
        directory (Path): Attachment folder of the chat.
        project_id (str | None): Project providing shared files.

    Returns:
        list[Message]: Messages in conversation order.
    """
    messages = [Message("system", [TextPart(instructions)])]
    # Only the branch shown to the user counts; earlier versions stay stored.
    entries = active_entries(chat)
    index = 0
    while index < len(entries):
        entry = entries[index]
        if entry.type == "tool_call":
            calls = []
            results = []
            while index < len(entries) and entries[index].type == "tool_call":
                call = entries[index]
                calls.append(ToolCall(call.call_id, call.name, call.arguments))
                results.append(Message("tool", [TextPart(call.output)], tool_call_id=call.call_id, tool_name=call.name))
                index += 1
            _attach_calls(messages, calls)
            messages.extend(results)
            continue
        if entry.role == "assistant":
            messages.append(Message("assistant", [TextPart(entry.content)]))
        else:
            parts = [TextPart(entry.content)] if entry.content.strip() else []
            for attachment in entry.attachments:
                path = project_files.resolve(directory, attachment.id, project_id)
                parts.extend(attachment_parts(attachment, path))
            messages.append(Message("user", parts))
        index += 1
    return messages
