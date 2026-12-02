"""Edge and error paths of text extraction (PDF, DOCX, CSV), with small files built in
memory."""

import io

import pytest

from app.core.config import settings
from app.services.rag import document_loader
from app.services.rag.document_loader import (
    DocumentLoadError,
    _heading_level,
    load_document,
)
from app.utils import file_validator as fv
from tests.unit.test_document_service import make_docx, make_pdf, para, table


def _pdf_with_metadata(title: str, author: str) -> bytes:
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.setTitle(title)
    pdf.setAuthor(author)
    pdf.drawString(72, 800, "Body text")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _encrypted_pdf(user_password: str) -> bytes:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(make_pdf(["Open secret"]))).pages:
        writer.add_page(page)
    writer.encrypt(user_password=user_password, owner_password="owner-pw")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _error_code(data: bytes, content_type: str) -> str:
    with pytest.raises(DocumentLoadError) as info:
        load_document(data, content_type)
    assert info.value.reason == "DOCUMENT_UNREADABLE"
    assert info.value.details == {"error_code": info.value.error_code}
    return info.value.error_code


def test_empty_bytes_are_rejected_for_every_type():
    for content_type in (fv.PDF, fv.DOCX, fv.CSV, fv.TXT, fv.MARKDOWN):
        assert _error_code(b"", content_type) == "empty"


def test_whitespace_only_text_is_empty():
    assert _error_code(b"  \n\n\t ", fv.MARKDOWN) == "empty"


def test_pdf_title_and_author_metadata():
    loaded = load_document(_pdf_with_metadata("Price list", "Ravi"), fv.PDF)
    assert loaded.metadata == {"title": "Price list", "author": "Ravi"}
    assert loaded.char_count == len("Body text")


def test_pdf_with_an_empty_user_password_is_read():
    loaded = load_document(_encrypted_pdf(""), fv.PDF)
    assert "Open secret" in loaded.pages[0].text


def test_pdf_that_stays_locked_after_decrypt_is_encrypted(monkeypatch):
    from pypdf import PdfReader

    monkeypatch.setattr(PdfReader, "decrypt", lambda self, password: True)
    assert _error_code(_encrypted_pdf("pw"), fv.PDF) == "encrypted"


def test_pdf_unreadable_page_is_skipped(monkeypatch):
    from pypdf import PageObject

    original = PageObject.extract_text
    calls = []

    def flaky(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("bad content stream")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(PageObject, "extract_text", flaky)
    loaded = load_document(make_pdf(["First page", "Second page"]), fv.PDF)
    assert loaded.page_count == 2
    assert [p.number for p in loaded.pages] == [2]
    assert "Second page" in loaded.pages[0].text


def test_pdf_metadata_errors_are_ignored(monkeypatch):
    from pypdf import PdfReader

    def broken(self):
        raise ValueError("bad info dictionary")

    monkeypatch.setattr(PdfReader, "metadata", property(broken))
    loaded = load_document(make_pdf(["Hello"]), fv.PDF)
    assert loaded.metadata == {}
    assert "Hello" in loaded.pages[0].text


def test_pdf_text_is_capped_and_reading_stops(monkeypatch):
    monkeypatch.setattr(settings, "RAG_MAX_EXTRACTED_CHARS", 8)
    loaded = load_document(make_pdf(["abcdefghijkl", "second page"]), fv.PDF)
    assert loaded.page_count == 2
    assert [p.text for p in loaded.pages] == ["abcdefgh"]
    assert loaded.metadata["truncated"] is True


def test_heading_levels():
    assert _heading_level("Title") == 1
    assert _heading_level("Heading 3") == 3
    assert _heading_level("heading") == 1
    assert _heading_level("Heading 9") == 6
    assert _heading_level("Normal") == 0
    assert _heading_level("") == 0


def test_docx_xml_over_the_limit_is_too_large(monkeypatch):
    monkeypatch.setattr(document_loader, "MAX_DOCX_XML_BYTES", 10)
    assert _error_code(make_docx([para("Hello")]), fv.DOCX) == "too_large"


def test_docx_without_document_xml_is_corrupted():
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("other.xml", "<x/>")
    assert _error_code(buffer.getvalue(), fv.DOCX) == "corrupted"


def test_docx_skips_blank_paragraphs_and_empty_table_rows():
    body = [
        para("   "),
        para("Deep", "Heading 9"),
        table([["", ""], ["a", "b"]]),
    ]
    loaded = load_document(make_docx(body), fv.DOCX)
    assert loaded.page_count == 1
    assert loaded.pages[0].text == "###### Deep\n\na | b"
    assert loaded.metadata == {"title": "Handbook", "author": "Asha"}


def test_docx_text_is_capped(monkeypatch):
    monkeypatch.setattr(settings, "RAG_MAX_EXTRACTED_CHARS", 5)
    loaded = load_document(make_docx([para("abcdefghij"), para("never read")]), fv.DOCX)
    assert loaded.pages[0].text == "abcde"
    assert loaded.metadata["truncated"] is True


def test_docx_table_text_is_capped(monkeypatch):
    monkeypatch.setattr(settings, "RAG_MAX_EXTRACTED_CHARS", 4)
    loaded = load_document(make_docx([table([["abc", "def"], ["x", "y"]])]), fv.DOCX)
    assert loaded.pages[0].text == "abc"
    assert loaded.metadata["truncated"] is True


def test_csv_with_only_a_bom_is_empty():
    assert _error_code(b"\xef\xbb\xbf", fv.CSV) == "empty"


def test_csv_with_only_a_header_has_no_text():
    assert _error_code(b"name,city\n", fv.CSV) == "empty"


def test_csv_semicolons_blank_headers_and_blank_rows():
    loaded = load_document(b"name;;city\nAsha;x;Pune\n;;\nRavi;;Goa\n", fv.CSV)
    assert loaded.pages[0].text == (
        "name: Asha; column 2: x; city: Pune\nname: Ravi; city: Goa"
    )
    assert loaded.metadata == {
        "columns": ["name", "column 2", "city"],
        "rows": 2,
        "truncated": False,
    }


def test_csv_single_column_falls_back_to_the_default_dialect():
    loaded = load_document(b"note\nhello\nworld\n", fv.CSV)
    assert loaded.pages[0].text == "note: hello\nnote: world"


def test_csv_row_limit(monkeypatch):
    monkeypatch.setattr(document_loader, "MAX_CSV_ROWS", 2)
    loaded = load_document(b"n\n1\n2\n3\n4\n", fv.CSV)
    assert loaded.pages[0].text == "n: 1\nn: 2"
    assert loaded.metadata["rows"] == 2 and loaded.metadata["truncated"] is True


def test_csv_text_is_capped(monkeypatch):
    monkeypatch.setattr(settings, "RAG_MAX_EXTRACTED_CHARS", 6)
    loaded = load_document(b"n\nabcd\nefgh\n", fv.CSV)
    assert loaded.pages[0].text == "n: abc"
    assert loaded.metadata["truncated"] is True


def test_malformed_csv_is_corrupted():
    import csv

    huge = b'"' + b"x" * (csv.field_size_limit() + 10) + b'"'
    assert _error_code(b"name\n" + huge + b"\n", fv.CSV) == "corrupted"
