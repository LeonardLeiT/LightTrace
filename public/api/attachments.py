"""Chat attachments, text previews and reusable project files."""

from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from public.files.attachments import save_attachment
from public.files.detect import decode_text, sniff
from public.runtime.live import project_guard
from public.storage import chats, project_files
from .common import storage_errors

router = APIRouter()
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
NAME_HEADER = "X-File-Name"
INLINE_KINDS = {"image", "pdf"}


def _limit_message() -> str:
    """Describe the upload size limit.

    Returns:
        str: Human-readable limit.
    """
    return f"Files up to {MAX_UPLOAD_BYTES // (1024 * 1024)} MB are accepted"


async def _save(
    chat_id: str,
    request: Request,
    project_id: str | None,
) -> dict:
    """Store a raw request body as an attachment of an existing chat.

    The body is the file content; the URL-encoded file name travels in the
    X-File-Name header. Type and size are judged from the content itself.

    Args:
        chat_id (str): Chat ID.
        request (Request): Upload request.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        dict: Metadata of the stored attachment.
    """
    name = Path(unquote(request.headers.get(NAME_HEADER, ""))).name.strip()
    if not name or len(name) > 255:
        raise HTTPException(422, f"Send the URL-encoded file name in the {NAME_HEADER} header")
    length = request.headers.get("content-length")
    if length and (not length.isdigit() or int(length) > MAX_UPLOAD_BYTES):
        raise HTTPException(413, _limit_message())
    data = await request.body()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, _limit_message())
    if not data:
        raise HTTPException(422, "The file is empty")
    with storage_errors(), project_guard(project_id):
        directory = chats.attachment_dir(chat_id, project_id=project_id)
        return save_attachment(data, name, directory).model_dump(mode="json")


def _serve(
    chat_id: str,
    attachment_id: str,
    project_id: str | None,
) -> FileResponse:
    """Return an attachment for display or download.

    Images and PDFs are shown inline with the MIME type read from their
    content; other files are offered for download as opaque bytes.

    Args:
        chat_id (str): Chat ID.
        attachment_id (str): Attachment ID.
        project_id (str | None): Owning project, or None for a personal chat.

    Returns:
        FileResponse: The stored original.
    """
    with storage_errors():
        directory = chats.attachment_dir(chat_id, project_id=project_id)
        path = project_files.resolve(directory, attachment_id, project_id)
    return _original(path)


def _original(path: Path) -> FileResponse:
    """Return the original with a safe content type for inline display."""
    with path.open("rb") as file:
        found = sniff(file.read(64))
    inline = found is not None and found[0] in INLINE_KINDS
    return FileResponse(
        path, media_type=found[1] if found else "application/octet-stream", filename=path.name,
        content_disposition_type="inline" if inline else "attachment",
    )


@router.post("/api/projects/{project_id}/chats/{chat_id}/attachments", status_code=201)
async def post_project_attachment(
    project_id: str,
    chat_id: str,
    request: Request,
) -> dict:
    """Upload a file to a chat of a project.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
        request (Request): Raw file body with the X-File-Name header.

    Returns:
        dict: Metadata of the stored attachment.
    """
    return await _save(chat_id, request, project_id)


@router.post("/api/chats/{chat_id}/attachments", status_code=201)
async def post_attachment(
    chat_id: str,
    request: Request,
) -> dict:
    """Upload a file to a personal chat.

    Args:
        chat_id (str): Chat ID.
        request (Request): Raw file body with the X-File-Name header.

    Returns:
        dict: Metadata of the stored attachment.
    """
    return await _save(chat_id, request, None)


@router.get("/api/projects/{project_id}/chats/{chat_id}/attachments/{attachment_id}")
def get_project_attachment(
    project_id: str,
    chat_id: str,
    attachment_id: str,
) -> FileResponse:
    """Download an attachment of a chat of a project.

    Args:
        project_id (str): Project that owns the chat.
        chat_id (str): Chat ID.
        attachment_id (str): Attachment ID.

    Returns:
        FileResponse: The stored original.
    """
    return _serve(chat_id, attachment_id, project_id)


@router.get("/api/chats/{chat_id}/attachments/{attachment_id}")
def get_attachment(
    chat_id: str,
    attachment_id: str,
) -> FileResponse:
    """Download an attachment of a personal chat.

    Args:
        chat_id (str): Chat ID.
        attachment_id (str): Attachment ID.

    Returns:
        FileResponse: The stored original.
    """
    return _serve(chat_id, attachment_id, None)


@router.get("/api/projects/{project_id}/chats/{chat_id}/attachments/{attachment_id}/text", response_model=None)
def preview_text(
    chat_id: str,
    attachment_id: str,
    project_id: str,
    offset: int = Query(0, ge=0),
    full: bool = False,
) -> dict | Response:
    """Read a text attachment in a project chat."""
    return _text_page(chat_id, attachment_id, project_id, offset, full)


@router.get("/api/chats/{chat_id}/attachments/{attachment_id}/text", response_model=None)
def preview_personal_text(
    chat_id: str,
    attachment_id: str,
    offset: int = Query(0, ge=0),
    full: bool = False,
) -> dict | Response:
    """Read a text attachment in a personal chat."""
    return _text_page(chat_id, attachment_id, None, offset, full)


def _text_page(
    chat_id: str,
    attachment_id: str,
    project_id: str | None,
    offset: int,
    full: bool,
) -> dict | Response:
    """Page through the original text independently of the model's extraction limit."""
    with storage_errors():
        directory = chats.attachment_dir(chat_id, project_id=project_id)
        data = project_files.resolve(directory, attachment_id, project_id).read_bytes()
        if sniff(data) or b"\x00" in data:
            raise ValueError("Expected a text file")
        text = decode_text(data)
        if full:
            return PlainTextResponse(text, headers={"X-Content-Type-Options": "nosniff"})
        end = min(offset + 40_000, len(text))
        return {"text": text[offset:end], "total": len(text), "next": end}


@router.get("/api/projects/{project_id}/files/{attachment_id}")
def get_project_file(project_id: str, attachment_id: str) -> FileResponse:
    """Serve a saved project file before it has been attached to a new chat."""
    with storage_errors():
        path = project_files.original(project_id, attachment_id)
    return _original(path)


class ProjectFileInput(BaseModel):
    chat_id: str
    attachment_id: str


@router.get("/api/projects/{project_id}/files")
def list_project_files(project_id: str) -> list[dict]:
    """List the project's reusable files and the conversations that reference them."""
    with storage_errors(), project_guard(project_id):
        return project_files.list_files(project_id)


@router.post("/api/projects/{project_id}/files")
def save_project_file(project_id: str, body: ProjectFileInput) -> dict:
    """Keep a sent attachment beyond the lifetime of its source chat."""
    with storage_errors(), project_guard(project_id):
        return project_files.save(project_id, body.chat_id, body.attachment_id).model_dump(mode="json")


@router.delete("/api/projects/{project_id}/files/{attachment_id}", status_code=204)
def delete_project_file(project_id: str, attachment_id: str) -> Response:
    """Reject deletion when a project conversation still references the file."""
    with storage_errors(), project_guard(project_id):
        try:
            project_files.delete(project_id, attachment_id)
        except project_files.FileInUse as error:
            raise HTTPException(409, str(error)) from None
    return Response(status_code=204)
