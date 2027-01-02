"""The sidebar listing of projects and chats, and the search over them."""

from fastapi import APIRouter, HTTPException, Query

from public.contracts.branches import active_entries
from public.storage import chats, projects
from .common import storage_errors, summary_model

router = APIRouter()


@router.get("/api/workspace")
def get_workspace() -> dict:
    """Read every project and chat for the workspace sidebar.

    Chats are listed without their entries; a chat is read in full when it is opened.

    Returns:
        dict: "projects" in order of recent activity and "chats" in order of
        recent activity, each carrying the ID of its project or None.
    """
    found = projects.list_projects()
    listed = [(chat, None) for chat in chats.list_chats()]
    for project in found:
        listed.extend((chat, project.id) for chat in chats.list_chats(project_id=project.id))
    listed.sort(key=lambda item: item[0].updated_at, reverse=True)
    return {"projects": [project.model_dump(mode="json") for project in found],
            "chats": [summary_model(chat, project_id) for chat, project_id in listed]}


@router.get("/api/workspace/search")
def search_workspace(
    q: str = Query(min_length=1, max_length=200),
    project: str = "",
) -> dict:
    """Find chats whose title, or the text of the branch shown, contains a term.

    Args:
        q (str): Term to look for, ignoring case.
        project (str): Project to look in, or "" for personal chats.

    Returns:
        dict: "chats" matching the term, most recently updated first.

    Raises:
        HTTPException: If the project does not exist.
    """
    needle = q.strip().lower()
    if not needle:
        raise HTTPException(422, "Enter a search term")
    project_id = project or None
    with storage_errors():
        found = []
        for meta in chats.list_chats(project_id=project_id):
            chat = chats.get_chat(meta.id, project_id=project_id)
            text = " ".join(entry.content for entry in active_entries(chat) if entry.type == "message")
            if needle in meta.title.lower() or needle in text.lower():
                found.append(meta)
        return {"chats": [summary_model(meta, project_id) for meta in found]}
