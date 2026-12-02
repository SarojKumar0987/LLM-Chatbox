"""Text extraction: PDF (per page, pypdf), DOCX (python-docx: headings, tables, page
breaks), CSV, Markdown and
plain text. Output is normalised text per page with document metadata.

Failures that retrying can't fix raise DocumentLoadError with a code: unsupported,
encrypted, corrupted, empty, too_large. Memory stays bounded: files are already capped by
the upload limit, PDFs are read page by page and stop at RAG_MAX_PAGES, and at most
RAG_MAX_EXTRACTED_CHARS characters of text are kept.
"""

import csv
import io
import zipfile
from dataclasses import dataclass, field
from typing import Any
from xml.etree import ElementTree

from app.core.config import settings
from app.core.logger import get_logger
from app.responses.exceptions import BadRequestException
from app.utils.file_validator import CSV, DOCX, MARKDOWN, PDF, TXT
from app.utils.text_utils import normalize_text, truncate

logger = get_logger(__name__)

MAX_DOCX_XML_BYTES = 50 * 1024 * 1024
MAX_CSV_ROWS = 200_000


class DocumentLoadError(BadRequestException):
    def __init__(self, code: str, message: str):
        super().__init__(message, {"error_code": code}, reason="DOCUMENT_UNREADABLE")
        self.error_code = code


@dataclass(frozen=True)
class PageText:
    number: int | None
    text: str


@dataclass
class LoadedDocument:
    pages: list[PageText]
    page_count: int | None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def char_count(self) -> int:
        return sum(len(p.text) for p in self.pages)


class _Budget:
    def __init__(self) -> None:
        self.left = settings.RAG_MAX_EXTRACTED_CHARS
        self.truncated = False

    def take(self, text: str) -> str:
        if self.left <= 0:
            self.truncated = True
            return ""
        if len(text) > self.left:
            self.truncated = True
            text = text[: self.left]
        self.left -= len(text)
        return text


def load_document(data: bytes, content_type: str) -> LoadedDocument:
    if not data:
        raise DocumentLoadError("empty", "The file is empty")
    loaders = {
        PDF: _load_pdf,
        DOCX: _load_docx,
        CSV: _load_csv,
        MARKDOWN: _load_text,
        TXT: _load_text,
    }
    loader = loaders.get(content_type)
    if loader is None:
        raise DocumentLoadError(
            "unsupported", f"Unsupported file type '{content_type}'"
        )
    document = loader(data)
    document.pages = [p for p in document.pages if p.text]
    if not document.pages:
        raise DocumentLoadError(
            "empty",
            "No text found in the document (scanned PDFs need OCR first)",
        )
    return document


def _clean_meta(value: Any) -> str | None:
    if value is None:
        return None
    text = truncate(str(value), 200)
    return text or None


def _load_pdf(data: bytes) -> LoadedDocument:
    from pypdf import PdfReader
    from pypdf.errors import FileNotDecryptedError, PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentLoadError(
                "encrypted", "Password-protected PDFs aren't supported"
            )
        page_count = len(reader.pages)
    except DocumentLoadError:
        raise
    except FileNotDecryptedError as exc:
        raise DocumentLoadError(
            "encrypted", "Password-protected PDFs aren't supported"
        ) from exc
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        raise DocumentLoadError(
            "corrupted", "The PDF is damaged and can't be read"
        ) from exc
    if page_count > settings.RAG_MAX_PAGES:
        raise DocumentLoadError(
            "too_large", f"Documents can have at most {settings.RAG_MAX_PAGES} pages"
        )
    budget = _Budget()
    pages = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            raw = page.extract_text() or ""
        except Exception:
            logger.warning("pdf_page_unreadable", extra={"page": number})
            raw = ""
        text = budget.take(normalize_text(raw))
        pages.append(PageText(number, text))
        if budget.truncated:
            break
    info: Any = {}
    try:
        info = reader.metadata or {}
    except Exception:
        info = {}
    metadata = {
        "title": _clean_meta(info.get("/Title")),
        "author": _clean_meta(info.get("/Author")),
        "truncated": budget.truncated,
    }
    return LoadedDocument(pages, page_count, {k: v for k, v in metadata.items() if v})


def _heading_level(style_name: str) -> int:
    name = style_name.lower()
    if name == "title":
        return 1
    if name.startswith("heading"):
        digits = "".join(c for c in name if c.isdigit())
        return min(int(digits or 1), 6)
    return 0


def _page_breaks(paragraph: Any) -> int:
    element = paragraph._element
    return len(element.xpath(".//w:br[@w:type='page']")) + len(
        element.xpath(".//w:lastRenderedPageBreak")
    )


def _load_docx(data: bytes) -> LoadedDocument:
    """With python-docx: body order kept (paragraphs and tables), headings as Markdown
    (so the splitter follows sections), page breaks counted for page numbers."""
    from docx import Document as WordDocument
    from docx.opc.exceptions import PackageNotFoundError
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("word/document.xml")
        if info.file_size > MAX_DOCX_XML_BYTES:
            raise DocumentLoadError("too_large", "The document is too large to process")
        document = WordDocument(io.BytesIO(data))
    except DocumentLoadError:
        raise
    except (
        zipfile.BadZipFile,
        KeyError,
        ValueError,
        PackageNotFoundError,
        ElementTree.ParseError,
    ) as exc:
        raise DocumentLoadError(
            "corrupted", "The DOCX file is damaged and can't be read"
        ) from exc
    except Exception as exc:
        raise DocumentLoadError(
            "corrupted", "The DOCX file is damaged and can't be read"
        ) from exc

    budget = _Budget()
    page = 1
    pages: dict[int, list[str]] = {1: []}
    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            text = block.text
            level = _heading_level(block.style.name if block.style is not None else "")
            if text.strip():
                line = ("#" * level + " " + text.strip()) if level else text
                pages.setdefault(page, []).append(budget.take(line))
            page += _page_breaks(block)
        elif isinstance(block, Table):
            for row in block.rows:
                cells = [cell.text.strip() for cell in row.cells]
                if any(cells):
                    pages.setdefault(page, []).append(budget.take(" | ".join(cells)))
        if budget.truncated:
            break
    properties = document.core_properties
    metadata: dict[str, Any] = {
        "title": _clean_meta(properties.title),
        "author": _clean_meta(properties.author),
        "truncated": budget.truncated,
    }
    result = [
        PageText(number, normalize_text("\n\n".join(lines)))
        for number, lines in sorted(pages.items())
    ]
    return LoadedDocument(result, max(pages), {k: v for k, v in metadata.items() if v})


def _decode(data: bytes) -> str:
    return data.decode("utf-8-sig", errors="replace")


def _load_text(data: bytes) -> LoadedDocument:
    budget = _Budget()
    text = budget.take(normalize_text(_decode(data)))
    return LoadedDocument([PageText(None, text)], None, {"truncated": budget.truncated})


def _load_csv(data: bytes) -> LoadedDocument:
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    budget = _Budget()
    lines: list[str] = []
    reader = csv.reader(io.StringIO(text), dialect)
    try:
        header = next(reader, None)
        if header is None:
            raise DocumentLoadError("empty", "The CSV file is empty")
        header = [h.strip() or f"column {i + 1}" for i, h in enumerate(header)]
        for count, row in enumerate(reader, start=1):
            if count > MAX_CSV_ROWS:
                budget.truncated = True
                break
            pairs = [
                f"{h}: {v.strip()}"
                for h, v in zip(header, row, strict=False)
                if v.strip()
            ]
            if pairs:
                lines.append(budget.take("; ".join(pairs)))
            if budget.truncated:
                break
    except csv.Error as exc:
        raise DocumentLoadError("corrupted", "The CSV file is malformed") from exc
    body = normalize_text("\n".join(lines))
    return LoadedDocument(
        [PageText(None, body)],
        None,
        {"columns": header[:50], "rows": len(lines), "truncated": budget.truncated},
    )
