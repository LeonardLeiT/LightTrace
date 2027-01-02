"""Chat records stored as one folder per chat: a small meta file and an append-only log."""

import os
import shutil
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from public.config.paths import CHATS
from public.contracts.branches import branch_leaf
from public.contracts.workspace import ID_PATTERN, Chat, ChatMeta, Entry, MessageEntry
from public.storage import projects
from public.storage.jsonio import KeyedLocks, read_json, utc_now, write_json

META_FILE = "meta.json"
LOG_FILE = "entries.jsonl"
PREVIEW_CHARS = 80
_locks = KeyedLocks()
_entry = TypeAdapter(Entry)


def _chat_path(
    chat_id: str,
    project_id: str | None,
) -> Path:
    """Resolve the folder of a chat inside its scope.

    Args:
        chat_id (str): Chat ID.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        Path: Chat folder, whether or not it exists.

    Raises:
        ValueError: If an ID is not a lowercase UUID.
        FileNotFoundError: If the project does not exist.
    """
    if not ID_PATTERN.fullmatch(chat_id):
        raise ValueError("chat_id must be a lowercase UUID")
    if project_id is None:
        return CHATS / chat_id
    return projects.project_dir(project_id) / projects.CHATS_DIR / chat_id


def _read_log(
    path: Path,
    *,
    repair: bool = False,
) -> list[Entry]:
    """Read the entries of a chat from its log.

    Args:
        path (Path): Chat folder.
        repair (bool): Trim an interrupted tail before appending under the chat lock.

    Returns:
        list[Entry]: Entries in the order they were added.

    Raises:
        ValueError: If a complete line is invalid.
    """
    entries: list[Entry] = []
    with (path / LOG_FILE).open("r+b" if repair else "rb") as handle:
        while True:
            offset = handle.tell()
            line = handle.readline()
            if not line:
                break
            if not line.strip():
                if repair and not line.endswith(b"\n"):
                    handle.truncate(offset)
                continue
            try:
                entries.append(_entry.validate_json(line))
            except ValidationError:
                if line.endswith(b"\n"):
                    raise ValueError("The chat log is damaged") from None
                if repair:
                    handle.truncate(offset)
                break
            if repair and not line.endswith(b"\n"):
                handle.write(b"\n")
    return entries


def _load(
    path: Path,
    *,
    repair: bool = False,
) -> Chat:
    """Read a chat from its folder.

    Args:
        path (Path): Chat folder.
        repair (bool): Repair an incomplete final line before the next write.

    Returns:
        Chat: The chat with its entries.

    Raises:
        FileNotFoundError: If the folder holds no chat.
        ValueError: If the record is invalid or the log is damaged.
    """
    if not (path / META_FILE).is_file():
        raise FileNotFoundError(path)
    meta = ChatMeta.model_validate(read_json(path / META_FILE))
    return Chat(**meta.model_dump(), entries=_read_log(path, repair=repair))


def _save_meta(
    path: Path,
    meta: ChatMeta,
) -> None:
    """Write the fields of a chat to its meta file atomically.

    Args:
        path (Path): Chat folder.
        meta (ChatMeta): Fields to store.
    """
    write_json(path / META_FILE, meta.model_dump(mode="json", exclude={"entries"}))


def _append(
    path: Path,
    entries: list[MessageEntry],
) -> None:
    """Add entries to the end of a chat's log.

    Args:
        path (Path): Chat folder.
        entries (list[MessageEntry]): Entries to add in order.
    """
    with (path / LOG_FILE).open("a", encoding="utf-8", newline="\n") as handle:
        for entry in entries:
            handle.write(entry.model_dump_json() + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def create_chat(
    *,
    project_id: str | None = None,
    kind: Literal["chat", "task"] = "chat",
) -> Chat:
    """Create an empty chat in its scope.

    A project chat takes the agent of its project; a personal chat has none.
    The folder of a chat also holds its attachments.

    Args:
        project_id (str | None): Owning project, or None for a personal chat.
        kind (str): "chat" for a conversation, "task" for project work.

    Returns:
        Chat: Stored chat without entries.

    Raises:
        FileNotFoundError: If the project does not exist.
        ValueError: If a task has no project or the kind is invalid.
    """
    if kind == "task" and project_id is None:
        raise ValueError("Task chats belong to a project")
    agent = projects.get_project(project_id).agent if project_id is not None else ""
    moment = utc_now()
    chat = Chat(id=str(uuid4()), agent=agent, kind=kind, created_at=moment, updated_at=moment)
    path = _chat_path(chat.id, project_id)
    path.mkdir(parents=True)
    _save_meta(path, chat)
    (path / LOG_FILE).touch()
    return chat


def get_chat(
    chat_id: str,
    *,
    project_id: str | None = None,
) -> Chat:
    """Read a chat from its scope.

    Args:
        chat_id (str): Chat ID.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        Chat: Stored chat.

    Raises:
        FileNotFoundError: If the chat or project does not exist.
        ValueError: If an ID is malformed or the record is invalid.
    """
    return _load(_chat_path(chat_id, project_id))


def list_chats(
    *,
    project_id: str | None = None,
) -> list[ChatMeta]:
    """List personal chats, or the chats of one project, most recently updated first.

    Only the small meta file of each chat is read, so the cost grows with the
    number of chats and not with the number of their entries.

    Args:
        project_id (str | None): Owning project, or None for personal chats.

    Returns:
        list[ChatMeta]: Chat fields without entries, ordered by update time.

    Raises:
        FileNotFoundError: If the project does not exist.
        ValueError: If an ID is malformed or a record is invalid.
    """
    directory = CHATS if project_id is None else projects.project_dir(project_id) / projects.CHATS_DIR
    metas = [ChatMeta.model_validate(read_json(path)) for path in directory.glob(f"*/{META_FILE}")]
    return sorted(metas, key=lambda item: item.updated_at, reverse=True)


def append_entries(
    chat_id: str,
    entries: list[MessageEntry],
    *,
    project_id: str | None = None,
    after: str | None = None,
) -> Chat:
    """Append entries as one chain and show them on the page.

    The first entry follows "after", or the current head of the chat when no
    entry is named; the others follow each other. The head moves to the last
    appended entry, so the new chain is the branch shown to the user. The
    entries are added to the end of the log; nothing already stored is rewritten.
    Writes to one chat are serialized, so concurrent appends never lose entries.
    Appending to a project chat also marks the project as updated.

    Args:
        chat_id (str): Chat ID.
        entries (list[MessageEntry]): Entries to append in order.
        project_id (str | None): Owning project, or None for a personal chat.
        after (str | None): ID of the entry the chain starts from; None uses the
            current head, and "" starts a new conversation root.

    Returns:
        Chat: Updated chat with its head on the last appended entry.

    Raises:
        FileNotFoundError: If the chat, project or the entry named by "after"
            does not exist.
        ValueError: If an ID is malformed or a record is invalid.
    """
    path = _chat_path(chat_id, project_id)
    with _locks.acquire(str(path)):
        chat = _load(path, repair=True)
        previous = chat.head if after is None else after
        if previous and previous not in {entry.id for entry in chat.entries}:
            raise FileNotFoundError(previous)
        for entry in entries:
            entry.parent = previous
            previous = entry.id
        _append(path, entries)
        chat.entries.extend(entries)
        chat.head = previous
        chat.updated_at = utc_now()
        if not chat.preview:
            root = next((entry for entry in entries
                         if entry.type == "message" and entry.role == "user" and not entry.parent), None)
            if root is not None:
                chat.preview = root.content[:PREVIEW_CHARS]
        _save_meta(path, chat)
    if project_id is not None:
        projects.touch_project(project_id)
    return chat


def set_head(
    chat_id: str,
    head: str,
    *,
    project_id: str | None = None,
) -> Chat:
    """Choose the entry the page ends with.

    Args:
        chat_id (str): Chat ID.
        head (str): ID of a stored entry, or "" for a chat without entries.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        Chat: Updated chat.

    Raises:
        FileNotFoundError: If the chat, project or entry does not exist.
        ValueError: If an ID is malformed.
    """
    path = _chat_path(chat_id, project_id)
    with _locks.acquire(str(path)):
        chat = _load(path)
        if head and head not in {entry.id for entry in chat.entries}:
            raise FileNotFoundError(head)
        chat.head = head
        _save_meta(path, chat)
    return chat


def select_entry(
    chat_id: str,
    entry_id: str,
    *,
    project_id: str | None = None,
) -> Chat:
    """Show the branch that starts at one entry.

    The head moves to the end of that branch, so everything said after the
    entry on that version is shown as well.

    Args:
        chat_id (str): Chat ID.
        entry_id (str): ID of a stored entry.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        Chat: Updated chat.

    Raises:
        FileNotFoundError: If the chat, project or entry does not exist.
        ValueError: If an ID is malformed.
    """
    if not ID_PATTERN.fullmatch(entry_id):
        raise ValueError("entry_id must be a lowercase UUID")
    path = _chat_path(chat_id, project_id)
    with _locks.acquire(str(path)):
        chat = _load(path)
        chat.head = branch_leaf(chat, entry_id)
        _save_meta(path, chat)
    return chat


def rename_chat(
    chat_id: str,
    title: str,
    *,
    project_id: str | None = None,
) -> ChatMeta:
    """Set the title of a chat without marking it as updated.

    Args:
        chat_id (str): Chat ID.
        title (str): New title, up to 200 characters.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        ChatMeta: The fields of the updated chat, without entries.

    Raises:
        FileNotFoundError: If the chat or project does not exist.
        ValueError: If the title or an ID is invalid.
    """
    path = _chat_path(chat_id, project_id)
    with _locks.acquire(str(path)):
        meta = ChatMeta.model_validate(read_json(path / META_FILE))
        meta.title = title
        _save_meta(path, meta)
    return meta


def delete_chat(
    chat_id: str,
    *,
    project_id: str | None = None,
) -> None:
    """Delete a chat folder together with its attachments.

    Args:
        chat_id (str): Chat ID.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        None: The chat no longer exists.

    Raises:
        FileNotFoundError: If the chat or project does not exist.
        ValueError: If an ID is malformed.
    """
    shutil.rmtree(_chat_path(chat_id, project_id))


def attachment_dir(
    chat_id: str,
    *,
    project_id: str | None = None,
) -> Path:
    """Create the attachment folder of an existing chat on demand.

    Args:
        chat_id (str): Chat ID.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        Path: Dedicated attachment folder.

    Raises:
        FileNotFoundError: If the chat or project does not exist.
        ValueError: If an ID is malformed.
    """
    path = _chat_path(chat_id, project_id)
    if not (path / META_FILE).is_file():
        raise FileNotFoundError(path)
    directory = path / "attachments"
    directory.mkdir(exist_ok=True)
    return directory
