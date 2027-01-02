"""Project files shared by conversations in the same project."""

import shutil
from pathlib import Path

from public.contracts.workspace import ID_PATTERN, Attachment, MessageEntry
from public.files.attachments import TEXT_SUFFIX, find_attachment
from public.storage import chats, projects
from public.storage.jsonio import read_json, write_json


def _folder(project_id: str, attachment_id: str) -> Path:
    if not ID_PATTERN.fullmatch(attachment_id):
        raise ValueError("Invalid attachment ID")
    return projects.project_dir(project_id) / "files" / attachment_id


def resolve(directory: Path, attachment_id: str, project_id: str | None) -> Path:
    """Prefer the chat's private upload, then check its own project library."""
    try:
        return find_attachment(directory, attachment_id)
    except FileNotFoundError:
        if project_id is None:
            raise
    return original(project_id, attachment_id)


def original(project_id: str, attachment_id: str) -> Path:
    """Read only files published in this project."""
    folder = _folder(project_id, attachment_id)
    if not (folder / "meta.json").is_file():
        raise FileNotFoundError(attachment_id)
    return find_attachment(folder, attachment_id)


def save(project_id: str, chat_id: str, attachment_id: str) -> Attachment:
    """Publish a sent attachment once, independently of the source chat."""
    chat = chats.get_chat(chat_id, project_id=project_id)
    attachment = next((
        item for entry in chat.entries if isinstance(entry, MessageEntry)
        for item in entry.attachments if item.id == attachment_id
    ), None)
    if attachment is None:
        raise FileNotFoundError(attachment_id)
    folder = _folder(project_id, attachment_id)
    if (folder / "meta.json").is_file():
        return Attachment.model_validate(read_json(folder / "meta.json"))

    directory = chats.attachment_dir(chat_id, project_id=project_id)
    source = find_attachment(directory, attachment_id)
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, folder / source.name)
    if attachment.type != "image":
        derived = f"{attachment_id}{TEXT_SUFFIX}"
        shutil.copyfile(directory / derived, folder / derived)
    write_json(folder / "meta.json", attachment.model_dump(mode="json"))
    return attachment


def list_files(project_id: str) -> list[dict]:
    """Include references from all branches, including tasks and edited questions."""
    root = projects.project_dir(project_id) / "files"
    files = {}
    for path in sorted(root.glob("*/meta.json")):
        item = Attachment.model_validate(read_json(path))
        files[item.id] = {**item.model_dump(mode="json"), "references": []}
    if not files:
        return []
    for meta in chats.list_chats(project_id=project_id):
        chat = chats.get_chat(meta.id, project_id=project_id)
        used = {
            item.id for entry in chat.entries if isinstance(entry, MessageEntry)
            for item in entry.attachments if item.id in files
        }
        for key in used:
            files[key]["references"].append({
                "id": chat.id, "title": chat.title or chat.preview or chat.id, "kind": chat.kind,
            })
    return list(files.values())


class FileInUse(Exception):
    """A conversation still references this project file."""


def delete(project_id: str, attachment_id: str) -> None:
    """Check current references under the project lock before removing a file."""
    folder = _folder(project_id, attachment_id)
    for item in list_files(project_id):
        if item["id"] == attachment_id:
            if item["references"]:
                raise FileInUse("This file is still referenced by a chat or task.")
            shutil.rmtree(folder)
            return
    raise FileNotFoundError(attachment_id)
