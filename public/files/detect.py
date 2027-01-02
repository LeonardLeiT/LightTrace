"""Classify uploaded files by their content rather than by declared metadata."""

from typing import Literal

FileKind = Literal["image", "text", "pdf", "unsupported"]

SIGNATURES: tuple[tuple[bytes, FileKind, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image", "image/png"),
    (b"\xff\xd8\xff", "image", "image/jpeg"),
    (b"GIF87a", "image", "image/gif"),
    (b"GIF89a", "image", "image/gif"),
    (b"%PDF-", "pdf", "application/pdf"),
)
TEXT_ENCODINGS = ("utf-8-sig", "gb18030")


def decode_text(
    data: bytes,
) -> str:
    """Decode a text file as UTF-8, falling back to GB18030.

    Args:
        data (bytes): Raw file content.

    Returns:
        str: Decoded text with line breaks normalized to newlines.

    Raises:
        ValueError: If neither encoding can decode the content.
    """
    for encoding in TEXT_ENCODINGS:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        return text.replace("\r\n", "\n").replace("\r", "\n")
    raise ValueError("File is not UTF-8 or GB18030 text")


def sniff(
    data: bytes,
) -> tuple[FileKind, str] | None:
    """Identify a file by its leading bytes.

    Args:
        data (bytes): File content.

    Returns:
        tuple[FileKind, str] | None: Category and MIME type, or None when the
        content does not start with a known signature.
    """
    for prefix, kind, mime_type in SIGNATURES:
        if data.startswith(prefix):
            return kind, mime_type
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image", "image/webp"
    return None


def detect(
    data: bytes,
) -> FileKind:
    """Classify an upload as image, text, pdf or unsupported.

    Images and PDFs are recognized by signature. Anything else counts as text
    when it has no NUL bytes and decodes as UTF-8 or GB18030.

    Args:
        data (bytes): File content.

    Returns:
        FileKind: Category used by storage and text extraction.
    """
    found = sniff(data)
    if found:
        return found[0]
    if not data:
        return "text"
    if b"\x00" in data:
        return "unsupported"
    try:
        decode_text(data)
    except ValueError:
        return "unsupported"
    return "text"
