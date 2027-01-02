"""Projects: creating, deleting and starting a chat inside one."""

from fastapi import APIRouter, HTTPException

from public.runtime.live import is_generating, project_guard
from public.storage import chats, projects
from .agents import agent_ids
from .common import ProjectInput, ChatInput, storage_errors, summary_model

router = APIRouter()


@router.post("/api/projects", status_code=201)
def post_project(
    body: ProjectInput,
) -> dict:
    """Create a project for a registered agent.

    Args:
        body (ProjectInput): Display name and agent ID.

    Returns:
        dict: Stored project.
    """
    if body.agent not in agent_ids():
        raise HTTPException(422, f"Unknown agent {body.agent!r}")
    with storage_errors():
        return projects.create_project(body.name, body.agent).model_dump(mode="json")


@router.delete("/api/projects/{project_id}", status_code=204)
def delete_project(
    project_id: str,
) -> None:
    """Delete a project with its chats and files.

    Args:
        project_id (str): Project ID.
    """
    with storage_errors(), project_guard(project_id):
        if any(is_generating(chat.id) for chat in chats.list_chats(project_id=project_id)):
            raise HTTPException(409, "Stop all replies in this project before deleting it.")
        projects.delete_project(project_id)


@router.post("/api/projects/{project_id}/chats", status_code=201)
def post_project_chat(
    project_id: str,
    body: ChatInput,
) -> dict:
    """Create a chat or task inside a project.

    Args:
        project_id (str): Project that owns the chat.
        body (ChatInput): "chat" or "task".

    Returns:
        dict: Stored chat; its agent comes from the project.
    """
    with storage_errors(), project_guard(project_id):
        return summary_model(chats.create_chat(project_id=project_id, kind=body.kind), project_id)
