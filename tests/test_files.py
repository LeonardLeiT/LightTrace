"""Verify file classification, text extraction and attachment storage."""

import logging
import tempfile
import unittest
from pathlib import Path

from public.files import attachments, detect, extract

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
GIF = b"GIF89a" + b"\x00" * 16
WEBP = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"\x00" * 16
PDF_HEAD = b"%PDF-1.4\n"


def pdf(
    text: str,
) -> bytes:
    """Build a one-page PDF that shows one line of text.

    Args:
        text (str): Text the page should contain.

    Returns:
        bytes: Complete PDF document.
    """
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 20 100 Td ({escaped}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 200] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    document = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(document))
        document += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = len(document)
    document += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        document += b"%010d 00000 n \n" % offset
    document += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table)
    return bytes(document)


class FileDetectionTests(unittest.TestCase):
    def test_signature_based_kinds(self) -> None:
        """Recognize images and PDFs by their leading bytes."""
        for data, kind in ((PNG, "image"), (JPEG, "image"), (GIF, "image"), (WEBP, "image"), (PDF_HEAD, "pdf")):
            self.assertEqual(detect.detect(data), kind)
        self.assertEqual(detect.sniff(PNG), ("image", "image/png"))
        self.assertEqual(detect.sniff(WEBP), ("image", "image/webp"))
        self.assertEqual(detect.sniff(PDF_HEAD), ("pdf", "application/pdf"))
        self.assertIsNone(detect.sniff(b"plain text"))

    def test_text_detection(self) -> None:
        """Accept UTF-8 and GB18030 text and refuse binary content."""
        self.assertEqual(detect.detect("中文内容\n".encode("utf-8")), "text")
        self.assertEqual(detect.detect("中文内容\n".encode("gb18030")), "text")
        self.assertEqual(detect.detect("\ufefftext".encode("utf-8")), "text")
        self.assertEqual(detect.detect(b""), "text")
        self.assertEqual(detect.detect(b"PK\x03\x04" + b"\x00" * 8), "unsupported")
        self.assertEqual(detect.detect(b"\x00\x01\x02"), "unsupported")

    def test_decode_normalizes_newlines(self) -> None:
        """Normalize line breaks and reject bytes that are not text."""
        self.assertEqual(detect.decode_text("a\r\nb\rc".encode("utf-8")), "a\nb\nc")
        with self.assertRaises(ValueError):
            detect.decode_text(b"\xff\xfe a")


class ExtractionTests(unittest.TestCase):
    def setUp(self) -> None:
        """Provide a temporary folder for generated files and silence pypdf's parse warnings."""
        logging.getLogger("pypdf").setLevel(logging.ERROR)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_text_file(self) -> None:
        """Decode a GB18030 text file and normalize its line breaks."""
        path = self.folder / "notes.txt"
        path.write_bytes("第一行\r\n第二行".encode("gb18030"))
        result = extract.extract_text(path, "text")
        self.assertEqual(result.text, "第一行\n第二行")
        self.assertFalse(result.truncated)

    def test_pdf_text_and_truncation(self) -> None:
        """Extract PDF text and cap it at MAX_CHARS characters."""
        path = self.folder / "doc.pdf"
        path.write_bytes(pdf("Hello PDF"))
        result = extract.extract_text(path, "pdf")
        self.assertEqual(result.text, "Hello PDF")
        self.assertFalse(result.truncated)
        path.write_bytes(pdf("word " * 12000))
        result = extract.extract_text(path, "pdf")
        self.assertTrue(result.truncated)
        self.assertEqual(len(result.text), extract.MAX_CHARS)

    def test_failures(self) -> None:
        """Report PDFs without a text layer, unreadable PDFs and other kinds."""
        path = self.folder / "scan.pdf"
        path.write_bytes(pdf(""))
        with self.assertRaisesRegex(ValueError, "no extractable text"):
            extract.extract_text(path, "pdf")
        path.write_bytes(b"%PDF-1.4\nnot a document")
        with self.assertRaisesRegex(ValueError, "Could not read the PDF"):
            extract.extract_text(path, "pdf")
        with self.assertRaisesRegex(ValueError, "Cannot extract text"):
            extract.extract_text(path, "image")


class AttachmentTests(unittest.TestCase):
    def setUp(self) -> None:
        """Provide a temporary attachment folder."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_image_keeps_original_only(self) -> None:
        """Store the image bytes under the attachment ID without a derived text."""
        attachment = attachments.save_attachment(PNG, "structure.png", self.folder)
        self.assertEqual((attachment.type, attachment.mime_type, attachment.size), ("image", "image/png", len(PNG)))
        self.assertEqual([item.name for item in self.folder.iterdir()], [f"{attachment.id}.png"])
        self.assertEqual(attachment.text_chars, 0)

    def test_document_writes_derived_text(self) -> None:
        """Keep the original next to the extracted text for PDF and text files."""
        document = attachments.save_attachment(pdf("Hello PDF"), "report.pdf", self.folder)
        self.assertEqual(sorted(item.name for item in self.folder.iterdir()),
                         [f"{document.id}.extracted.txt", f"{document.id}.pdf"])
        derived = (self.folder / f"{document.id}.extracted.txt").read_text(encoding="utf-8")
        self.assertEqual(derived, "Hello PDF")
        self.assertEqual((document.type, document.mime_type, document.text_chars), ("pdf", "application/pdf", 9))
        table = attachments.save_attachment("a,b\n1,2".encode("utf-8"), "data.csv", self.folder)
        self.assertEqual(table.mime_type, "text/csv")
        self.assertEqual(table.text_chars, 7)

    def test_truncation_is_recorded(self) -> None:
        """Expose truncation in the attachment metadata."""
        attachment = attachments.save_attachment(pdf("word " * 12000), "long.pdf", self.folder)
        self.assertTrue(attachment.truncated)
        self.assertEqual(attachment.text_chars, extract.MAX_CHARS)

    def test_rejected_files_leave_nothing_behind(self) -> None:
        """Remove the original when the type is unsupported or text extraction fails."""
        with self.assertRaisesRegex(ValueError, "Unsupported file type"):
            attachments.save_attachment(b"\x00\x01", "blob.bin", self.folder)
        with self.assertRaisesRegex(ValueError, "no extractable text"):
            attachments.save_attachment(pdf(""), "scan.pdf", self.folder)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_unsafe_suffix_is_dropped(self) -> None:
        """Store files whose name has no safe extension under the bare attachment ID."""
        attachment = attachments.save_attachment("notes".encode("utf-8"), "notes.tar.gz;rm", self.folder)
        self.assertEqual(sorted(item.name for item in self.folder.iterdir()),
                         [attachment.id, f"{attachment.id}.extracted.txt"])


if __name__ == "__main__":
    unittest.main()
