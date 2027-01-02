"""Pieces shared by the workspace, project, chat and message routes."""

from contextlib import contextmanager
from typing import Iterator, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from public.contracts.workspace import Chat, ChatMeta
from public.runtime.live import ReplyInProgress, is_generating


class ProjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    agent: str = Field(min_length=1, max_length=80)


class ChatInput(BaseModel):
    kind: Literal["chat", "task"] = "chat"


class AttachmentRef(BaseModel):
    id: str = Field(min_length=1, max_length=36)
    name: str = Field(min_length=1, max_length=255)


class ReplyInput(BaseModel):
    model: str = Field(default="", max_length=300)
    effort: Literal["low", "high"] | None = None


class MessageInput(ReplyInput):
    content: str = Field(max_length=100_000)
    attachments: list[AttachmentRef] = Field(default_factory=list, max_length=20)


class TitleInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)


def checked_title(
    body: TitleInput,
) -> str:
    """Validate a chat title after trimming.

    Args:
        body (TitleInput): Submitted title.

    Returns:
        str: Trimmed title.

    Raises:
        HTTPException: If the title is blank.
    """
    title = body.title.strip()
    if not title:
        raise HTTPException(422, "Enter a title")
    return title


@contextmanager
def storage_errors() -> Iterator[None]:
    """Turn storage exceptions into HTTP errors.

    Yields:
        None: Storage calls inside the block report 404, 409 or 422.
    """
    try:
        yield
    except ReplyInProgress as error:
        raise HTTPException(409, str(error)) from None
    except FileNotFoundError as error:
        raise HTTPException(404, "Not found") from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def chat_model(
    chat: Chat,
    project_id: str | None = None,
) -> dict:
    """Serialize a chat together with the ID of its owning project.

    Args:
        chat (Chat): Stored chat.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        dict: Chat fields plus "project".
    """
    return {**chat.model_dump(mode="json"), "project": project_id}


def summary_model(
    meta: ChatMeta,
    project_id: str | None = None,
) -> dict:
    """Serialize the fields of a chat without its entries, for the sidebar.

    Args:
        meta (ChatMeta): Fields of a stored chat.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        dict: Chat fields plus "project", and "generating" while a reply is
            being produced for the chat.
    """
    return {**meta.model_dump(mode="json"), "project": project_id, "generating": is_generating(meta.id)}
