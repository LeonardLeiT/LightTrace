"""Extract plain text from text and PDF attachments."""

from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from public.files.detect import FileKind, decode_text

MAX_CHARS = 50_000


@dataclass(frozen=True)
class ExtractedText:
    """Text extracted from a file, capped at MAX_CHARS characters."""

    text: str
    truncated: bool


def extract_text(
    path: Path,
    kind: FileKind,
) -> ExtractedText:
    """Read the text of a stored text or PDF attachment.

    Args:
        path (Path): Stored attachment.
        kind (FileKind): Category returned by detect().

    Returns:
        ExtractedText: Extracted text, cut at MAX_CHARS characters.

    Raises:
        ValueError: If the kind is neither text nor pdf, the PDF cannot be
            read, or the PDF has no extractable text.
    """
    if kind == "pdf":
        text = _pdf_text(path)
    elif kind == "text":
        text = decode_text(path.read_bytes())
    else:
        raise ValueError(f"Cannot extract text from {kind} files")
    return ExtractedText(text[:MAX_CHARS], len(text) > MAX_CHARS)


def _pdf_text(
    path: Path,
) -> str:
    """Join the text of every PDF page.

    Args:
        path (Path): Stored PDF.

    Returns:
        str: Page texts separated by blank lines.

    Raises:
        ValueError: If the PDF cannot be read or has no text layer.
    """
    try:
        pages = [(page.extract_text() or "").strip() for page in PdfReader(path).pages]
    except Exception as error:
        raise ValueError(f"Could not read the PDF: {error}") from error
    text = "\n\n".join(part for part in pages if part)
    if not text:
        raise ValueError("The PDF has no extractable text; it may be scanned or encrypted")
    return text
