"""Store files in a chat attachment directory and derive their metadata."""

import re
from pathlib import Path
from uuid import uuid4

from public.contracts.workspace import ID_PATTERN, Attachment
from public.files.detect import detect, sniff
from public.files.extract import extract_text

TEXT_SUFFIX = ".extracted.txt"
SUFFIX_PATTERN = re.compile(r"^\.[A-Za-z0-9]{1,10}$")
TEXT_MIME_TYPES = {
    ".cif": "chemical/x-cif",
    ".csv": "text/csv",
    ".htm": "text/html",
    ".html": "text/html",
    ".json": "application/json",
    ".log": "text/plain",
    ".md": "text/markdown",
    ".py": "text/x-python",
    ".tsv": "text/tab-separated-values",
    ".txt": "text/plain",
    ".xml": "application/xml",
    ".yaml": "text/yaml",
    ".yml": "text/yaml",
}


def _stored_suffix(
    name: str,
) -> str:
    """Keep a safe file extension from the original name.

    Args:
        name (str): Original file name.

    Returns:
        str: Extension such as ".pdf", or an empty string.
    """
    suffix = Path(name).suffix
    return suffix if SUFFIX_PATTERN.match(suffix) else ""


def _text_mime_type(
    name: str,
) -> str:
    """Map a text file name to a MIME type without consulting the system registry.

    The registry lookup of the mimetypes module differs between machines, for
    example when Office maps .csv to a spreadsheet type, so the stored metadata
    must not depend on it.

    Args:
        name (str): Original file name.

    Returns:
        str: MIME type for the extension, or "text/plain".
    """
    return TEXT_MIME_TYPES.get(Path(name).suffix.lower(), "text/plain")


def _mime_type(
    data: bytes,
    name: str,
) -> str:
    """Derive the MIME type of a file from its bytes, then its name.

    Args:
        data (bytes): File content.
        name (str): Display name used for text files.

    Returns:
        str: MIME type of the file.
    """
    found = sniff(data)
    return found[1] if found else _text_mime_type(name)


def save_attachment(
    data: bytes,
    name: str,
    directory: Path,
) -> Attachment:
    """Store an uploaded file and extract its text when it is a document.

    The original bytes are always kept. Text and PDF files also get a derived
    text file next to the original, which is what the model will read.

    Args:
        data (bytes): File content.
        name (str): Original file name, kept for display.
        directory (Path): Attachment folder from public.storage.chats.attachment_dir().

    Returns:
        Attachment: Metadata of the stored file.

    Raises:
        ValueError: If the file type is unsupported or text extraction fails.
    """
    attachment_id = str(uuid4())
    original = directory / f"{attachment_id}{_stored_suffix(name)}"
    original.write_bytes(data)
    try:
        return describe_attachment(original, name, extract=True)
    except ValueError:
        original.unlink(missing_ok=True)
        raise


def find_attachment(
    directory: Path,
    attachment_id: str,
) -> Path:
    """Locate the original file of an attachment.

    Args:
        directory (Path): Attachment folder of the chat.
        attachment_id (str): Attachment ID.

    Returns:
        Path: Stored original file.

    Raises:
        ValueError: If the ID is not a lowercase UUID.
        FileNotFoundError: If the folder holds no such file.
    """
    if not ID_PATTERN.fullmatch(attachment_id):
        raise ValueError("attachment_id must be a lowercase UUID")
    for item in directory.iterdir():
        if item.is_file() and item.stem == attachment_id:
            return item
    raise FileNotFoundError(attachment_id)


def describe_attachment(
    original: Path,
    name: str,
    *,
    extract: bool = False,
) -> Attachment:
    """Rebuild the metadata of an attachment from its stored original.

    Type, MIME type, size and text statistics come from the file itself, so a
    client can only influence the display name.

    Args:
        original (Path): Resolved original file.
        name (str): Display name reported by the client.
        extract (bool): Write the model input during upload.

    Returns:
        Attachment: Metadata derived from the file.

    Raises:
        ValueError: If the ID or the display name is invalid.
        FileNotFoundError: If the original file is missing.
    """
    attachment_id = original.stem
    data = original.read_bytes()
    kind = detect(data)
    if kind == "unsupported":
        raise ValueError(f"Unsupported file type: {name}")
    attachment = Attachment(
        id=attachment_id, type=kind, name=name, mime_type=_mime_type(data, name), size=len(data),
    )
    if kind in ("text", "pdf"):
        extracted = extract_text(original, kind)
        if extract:
            original.with_name(f"{attachment_id}{TEXT_SUFFIX}").write_text(extracted.text, encoding="utf-8")
        attachment.text_chars = len(extracted.text)
        attachment.truncated = extracted.truncated
    return attachment
