"""Chats: creating, reading, renaming and deleting them in either scope."""

from fastapi import APIRouter, HTTPException

from public.runtime.live import idle_chat, is_generating
from public.storage import chats
from .common import ChatInput, TitleInput, checked_title, chat_model, storage_errors, summary_model

router = APIRouter()


def _snapshot(
    chat_id: str,
    project_id: str | None,
) -> dict:
    """Read the busy flag first so a finishing reply cannot leave a stale idle snapshot."""
    generating = is_generating(chat_id)
    chat = chats.get_chat(chat_id, project_id=project_id)
    return {**chat_model(chat, project_id), "generating": generating}


@router.post("/api/chats", status_code=201)
def post_chat(
    body: ChatInput,
) -> dict:
    """Create a personal chat, which has no agent.

    Args:
        body (ChatInput): Kind of chat; only "chat" is allowed here.

    Returns:
        dict: Stored chat.
    """
    with storage_errors():
        return summary_model(chats.create_chat(kind=body.kind))


@router.get("/api/projects/{project_id}/chats/{chat_id}")
def get_project_chat(
    project_id: str,
    chat_id: str,
) -> dict:
    """Read one chat of a project.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.

    Returns:
        dict: Stored chat with its entries.
    """
    with storage_errors():
        return _snapshot(chat_id, project_id)


@router.get("/api/chats/{chat_id}")
def get_chat(
    chat_id: str,
) -> dict:
    """Read one personal chat.

    Args:
        chat_id (str): Chat ID.

    Returns:
        dict: Stored chat with its entries.
    """
    with storage_errors():
        return _snapshot(chat_id, None)


@router.patch("/api/projects/{project_id}/chats/{chat_id}")
def rename_project_chat(
    project_id: str,
    chat_id: str,
    body: TitleInput,
) -> dict:
    """Rename one chat of a project.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
        body (TitleInput): New title.

    Returns:
        dict: Updated chat.
    """
    with storage_errors():
        return summary_model(chats.rename_chat(chat_id, checked_title(body), project_id=project_id), project_id)


@router.delete("/api/projects/{project_id}/chats/{chat_id}", status_code=204)
def delete_project_chat(
    project_id: str,
    chat_id: str,
) -> None:
    """Delete one chat of a project together with its attachments.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
    """
    with storage_errors(), idle_chat(chat_id, project_id):
        chats.delete_chat(chat_id, project_id=project_id)


@router.patch("/api/chats/{chat_id}")
def rename_chat(
    chat_id: str,
    body: TitleInput,
) -> dict:
    """Rename one personal chat.

    Args:
        chat_id (str): Chat ID.
        body (TitleInput): New title.

    Returns:
        dict: Updated chat.
    """
    with storage_errors():
        return summary_model(chats.rename_chat(chat_id, checked_title(body)))


@router.delete("/api/chats/{chat_id}", status_code=204)
def delete_chat(
    chat_id: str,
) -> None:
    """Delete one personal chat together with its attachments.

    Args:
        chat_id (str): Chat ID.
    """
    with storage_errors(), idle_chat(chat_id):
        chats.delete_chat(chat_id)
