"""Project records stored as directories under data/projects."""

import shutil
from pathlib import Path
from uuid import uuid4

from public.config.paths import PROJECTS
from public.contracts.workspace import ID_PATTERN, Project
from public.storage.jsonio import KeyedLocks, read_json, utc_now, write_json

PROJECT_FILE = "project.json"
CHATS_DIR = "chats"
_locks = KeyedLocks()


def _directory(
    project_id: str,
) -> Path:
    """Resolve the directory of a project ID.

    Args:
        project_id (str): Project ID.

    Returns:
        Path: Project directory, whether or not it exists.

    Raises:
        ValueError: If the ID is not a lowercase UUID.
    """
    if not ID_PATTERN.fullmatch(project_id):
        raise ValueError("project_id must be a lowercase UUID")
    return PROJECTS / project_id


def create_project(
    name: str,
    agent: str,
) -> Project:
    """Create a project directory with an empty chat list.

    Args:
        name (str): Display name, up to 100 characters.
        agent (str): Agent ID from the workspace registry.

    Returns:
        Project: Stored project.

    Raises:
        ValueError: If the name or agent is invalid.
        FileExistsError: If the generated directory already exists.
    """
    moment = utc_now()
    project = Project(id=str(uuid4()), name=name, agent=agent, created_at=moment, updated_at=moment)
    directory = _directory(project.id)
    (directory / CHATS_DIR).mkdir(parents=True, exist_ok=False)
    try:
        write_json(directory / PROJECT_FILE, project.model_dump(mode="json"))
    except BaseException:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    return project


def get_project(
    project_id: str,
) -> Project:
    """Read a project record.

    Args:
        project_id (str): Project ID.

    Returns:
        Project: Stored project.

    Raises:
        FileNotFoundError: If the project does not exist.
        ValueError: If the ID is malformed or the record is invalid.
    """
    return Project.model_validate(read_json(_directory(project_id) / PROJECT_FILE))


def list_projects() -> list[Project]:
    """List projects, most recently updated first.

    Returns:
        list[Project]: Projects ordered by update time.
    """
    projects = [Project.model_validate(read_json(path)) for path in PROJECTS.glob(f"*/{PROJECT_FILE}")]
    return sorted(projects, key=lambda item: item.updated_at, reverse=True)


def touch_project(
    project_id: str,
) -> None:
    """Mark a project as updated without changing its content.

    Args:
        project_id (str): Project ID.

    Returns:
        None: The record's updated_at is current.

    Raises:
        FileNotFoundError: If the project does not exist.
        ValueError: If the ID is malformed or the record is invalid.
    """
    path = _directory(project_id) / PROJECT_FILE
    with _locks.acquire(str(path)):
        project = Project.model_validate(read_json(path))
        project.updated_at = utc_now()
        write_json(path, project.model_dump(mode="json"))


def delete_project(
    project_id: str,
) -> int:
    """Delete a project together with its chats, attachments and files.

    Args:
        project_id (str): Project ID.

    Returns:
        int: Number of chat files that were removed.

    Raises:
        FileNotFoundError: If the project does not exist.
        ValueError: If the ID is malformed.
    """
    directory = _directory(project_id)
    # Each chat is a folder with a meta file inside.
    count = sum(1 for _ in (directory / CHATS_DIR).glob("*/meta.json"))
    shutil.rmtree(directory)
    return count


def project_dir(
    project_id: str,
) -> Path:
    """Return the root directory of an existing project.

    Args:
        project_id (str): Project ID.

    Returns:
        Path: Directory holding project.json and chats.

    Raises:
        FileNotFoundError: If the project does not exist.
        ValueError: If the ID is malformed.
    """
    directory = _directory(project_id)
    if not (directory / PROJECT_FILE).is_file():
        raise FileNotFoundError(directory)
    return directory
