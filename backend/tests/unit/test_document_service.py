"""Documents without a database: upload validation, signatures, malware heuristics,
extraction (PDF incl. encrypted/corrupted/empty, DOCX, CSV, text), text helpers, storage
(local signed uploads), upload tokens and the Celery step retry logic."""

import asyncio
import io
import uuid
import zipfile
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.responses.exceptions import (
    BadGatewayException,
    PayloadTooLargeException,
    ServiceUnavailableException,
    UnauthorizedException,
    UnsupportedMediaTypeException,
    ValidationException,
)
from app.services.rag.document_loader import DocumentLoadError, load_document
from app.services.storage.local_storage import LocalFileStorage
from app.services.storage_service import StorageService
from app.utils import file_validator as fv
from app.utils.file_hash import is_sha256, sha256_bytes, sha256_chunks, sha256_text
from app.utils.text_utils import csv_safe, normalize_text, safe_filename

MB = 1024 * 1024


def make_pdf(
    pages: list[str], password: str | None = None, blank: bool = False
) -> bytes:
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for text in pages:
        if not blank:
            y = 800
            for line in text.split("\n"):
                pdf.drawString(72, y, line)
                y -= 16
        pdf.showPage()
    pdf.save()
    data = buffer.getvalue()
    if password:
        from pypdf import PdfReader, PdfWriter

        writer = PdfWriter()
        for page in PdfReader(io.BytesIO(data)).pages:
            writer.add_page(page)
        writer.encrypt(password)
        out = io.BytesIO()
        writer.write(out)
        data = out.getvalue()
    return data


def para(text: str, style: str | None = None, page_break: bool = False) -> tuple:
    return ("p", text, style, page_break)


def table(rows: list[list[str]]) -> tuple:
    return ("table", rows)


def make_docx(blocks: list[tuple], extra: dict[str, bytes] | None = None) -> bytes:
    from docx import Document as WordDocument
    from docx.enum.text import WD_BREAK

    document = WordDocument()
    document.core_properties.title = "Handbook"
    document.core_properties.author = "Asha"
    for block in blocks:
        if block[0] == "table":
            rows = block[1]
            grid = document.add_table(rows=len(rows), cols=len(rows[0]))
            for r, values in enumerate(rows):
                for c, value in enumerate(values):
                    grid.cell(r, c).text = value
            continue
        _, text, style, page_break = block
        paragraph = document.add_paragraph(text, style=style)
        if page_break:
            paragraph.add_run().add_break(WD_BREAK.PAGE)
    buffer = io.BytesIO()
    document.save(buffer)
    if extra:
        with zipfile.ZipFile(buffer, "a") as archive:
            for name, data in extra.items():
                archive.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


def test_validate_upload_names_types_and_sizes():
    spec = fv.validate_upload("../../etc/Report Q1.PDF", "application/pdf", 10, MB)
    assert (spec.file_name, spec.extension, spec.content_type) == (
        "Report Q1.PDF",
        ".pdf",
        fv.PDF,
    )
    assert (
        fv.validate_upload("..\\..\\win\\notes.md", None, 5, MB).file_name == "notes.md"
    )
    assert (
        fv.validate_upload("a.csv", "application/vnd.ms-excel", 5, MB).content_type
        == fv.CSV
    )
    assert (
        fv.validate_upload("a.docx", "application/octet-stream", 5, MB).content_type
        == fv.DOCX
    )
    with pytest.raises(UnsupportedMediaTypeException):
        fv.validate_upload("virus.exe", None, 5, MB)
    with pytest.raises(UnsupportedMediaTypeException):
        fv.validate_upload("page.pdf", "text/html", 5, MB)
    with pytest.raises(UnsupportedMediaTypeException):
        fv.validate_upload("archive.docm", None, 5, MB)
    with pytest.raises(ValidationException):
        fv.validate_upload("empty.txt", None, 0, MB)
    with pytest.raises(PayloadTooLargeException):
        fv.validate_upload("big.txt", None, MB + 1, MB)
    with pytest.raises(ValidationException):
        fv.validate_upload("bad\x00.txt", None, 5, MB)


def test_signatures():
    fv.check_signature(make_pdf(["hi"]), fv.PDF)
    fv.check_signature(make_docx([para("hi")]), fv.DOCX)
    fv.check_signature("héllo, wörld".encode(), fv.TXT)
    for data, kind in (
        (b"<html>not a pdf</html>", fv.PDF),
        (b"%PDF-1.7 pretend", fv.DOCX),
        (b"text\x00with nul", fv.TXT),
        ("latin-1 é".encode("latin-1"), fv.CSV),
    ):
        with pytest.raises(UnsupportedMediaTypeException):
            fv.check_signature(data, kind)


def test_builtin_scan_flags_active_and_hostile_content():
    assert fv.builtin_scan(make_pdf(["fine"]), fv.PDF).clean
    assert (
        fv.builtin_scan(b"hello " + fv.EICAR, fv.TXT).threat == "eicar_test_signature"
    )
    js_pdf = make_pdf(["x"]).replace(b"%%EOF", b"/JavaScript (app.alert(1))\n%%EOF")
    assert fv.builtin_scan(js_pdf, fv.PDF).threat == "pdf_active_content:JavaScript"
    macros = make_docx([para("x")], {"word/vbaProject.bin": b"\x00" * 10})
    assert fv.builtin_scan(macros, fv.DOCX).threat == "office_macros"
    traversal = make_docx([para("x")], {"../../evil.txt": b"x"})
    assert fv.builtin_scan(traversal, fv.DOCX).threat == "zip_path_traversal"
    bomb = make_docx([para("x")], {"word/media/zeros.bin": b"\x00" * (5 * MB)})
    assert fv.builtin_scan(bomb, fv.DOCX).threat == "zip_bomb"
    assert fv.builtin_scan(b"PK\x03\x04garbage", fv.DOCX).threat == "corrupt_archive"


async def test_clamav_outage_fails_closed_only_when_required(monkeypatch):
    monkeypatch.setattr(settings, "CLAMAV_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "CLAMAV_PORT", 1)
    monkeypatch.setattr(settings, "CLAMAV_TIMEOUT_SECONDS", 2)
    assert (await fv.scan(b"plain text", fv.TXT)).clean
    monkeypatch.setattr(settings, "DOCUMENT_SCAN_REQUIRED", True)
    with pytest.raises(ServiceUnavailableException):
        await fv.scan(b"plain text", fv.TXT)


def test_pdf_pages_and_metadata():
    loaded = load_document(
        make_pdf(["Refunds take 5 days.", "Shipping is free."]), fv.PDF
    )
    assert loaded.page_count == 2
    assert [p.number for p in loaded.pages] == [1, 2]
    assert "Refunds take 5 days." in loaded.pages[0].text
    assert "Shipping is free." in loaded.pages[1].text


def test_pdf_failures_are_permanent_with_codes():
    with pytest.raises(DocumentLoadError) as encrypted:
        load_document(make_pdf(["secret"], password="pw"), fv.PDF)
    assert encrypted.value.error_code == "encrypted"
    with pytest.raises(DocumentLoadError) as corrupted:
        load_document(b"%PDF-1.4\n garbage without objects", fv.PDF)
    assert corrupted.value.error_code == "corrupted"
    with pytest.raises(DocumentLoadError) as empty:
        load_document(make_pdf(["", ""], blank=True), fv.PDF)
    assert empty.value.error_code == "empty"
    with pytest.raises(DocumentLoadError) as unsupported:
        load_document(b"x", "image/png")
    assert unsupported.value.error_code == "unsupported"


def test_pdf_page_limit(monkeypatch):
    monkeypatch.setattr(settings, "RAG_MAX_PAGES", 1)
    with pytest.raises(DocumentLoadError) as too_large:
        load_document(make_pdf(["a", "b"]), fv.PDF)
    assert too_large.value.error_code == "too_large"


def test_docx_structure_tables_and_page_breaks():
    body = [
        para("Employee Handbook", "Title"),
        para("Leave policy", "Heading 1"),
        para("You get 20 days of leave.", page_break=True),
        para("Expenses", "Heading 2"),
        table([["Item", "Limit"], ["Meals", "500"]]),
    ]
    loaded = load_document(make_docx(body), fv.DOCX)
    assert loaded.page_count == 2 and loaded.metadata["title"] == "Handbook"
    first, second = loaded.pages
    assert "# Employee Handbook" in first.text and "# Leave policy" in first.text
    assert "## Expenses" in second.text and "Meals | 500" in second.text
    with pytest.raises(DocumentLoadError) as corrupted:
        load_document(b"PK\x03\x04 broken", fv.DOCX)
    assert corrupted.value.error_code == "corrupted"


def test_csv_rows_keep_column_names_and_text_is_normalized(monkeypatch):
    loaded = load_document(b"name,city\nAsha,Pune\nRavi,\n", fv.CSV)
    assert loaded.pages[0].text == "name: Asha; city: Pune\nname: Ravi"
    assert loaded.metadata["columns"] == ["name", "city"]
    text = load_document(b"\xef\xbb\xbfHello\x00  wor-\nld\r\n\n\n\nbye", fv.TXT)
    assert text.pages[0].text == "Hello world\n\nbye"
    monkeypatch.setattr(settings, "RAG_MAX_EXTRACTED_CHARS", 5)
    capped = load_document(b"abcdefghij", fv.TXT)
    assert capped.pages[0].text == "abcde" and capped.metadata["truncated"] is True


def test_text_helpers():
    assert normalize_text("a\u00a0\u00a0b\x07") == "a b"
    assert safe_filename("../../.ssh/id_rsa") == "id_rsa"
    assert safe_filename("C:\\temp\\re<po>rt?.pdf") == "re_po_rt_.pdf"
    assert safe_filename("...") == "document"
    assert len(safe_filename("x" * 300 + ".pdf")) == 255
    assert [csv_safe(v) for v in ("=SUM(A1)", "+1", "-2", "@x", "\tx", "ok", None)] == [
        "'=SUM(A1)",
        "'+1",
        "'-2",
        "'@x",
        "'\tx",
        "ok",
        "",
    ]
    digest = sha256_bytes(b"abc")
    assert is_sha256(digest) and digest == sha256_chunks([b"a", b"bc"])
    assert sha256_text("m", "x") != sha256_text("mx")
    assert not is_sha256("xyz")


async def test_local_storage_refuses_traversal_and_partial_files(tmp_path):
    storage = LocalFileStorage(str(tmp_path / "root"))
    for key in ("../outside.txt", "/etc/passwd", "a/../../x"):
        with pytest.raises(ValueError):
            await storage.save(key, b"x", "text/plain")

    async def stream(parts):
        for part in parts:
            yield part

    assert (
        await storage.save_stream(
            "documents/u/d/f.txt", stream([b"ab", b"cd"]), "text/plain", 4
        )
        == 4
    )
    assert await storage.read("documents/u/d/f.txt") == b"abcd"
    with pytest.raises(PayloadTooLargeException):
        await storage.save_stream(
            "documents/u/d/g.txt", stream([b"abc", b"de"]), "text/plain", 4
        )
    assert await storage.stat("documents/u/d/g.txt") is None
    assert not list((tmp_path / "root" / "documents" / "u" / "d").glob("*.part"))
    await storage.move("documents/u/d/f.txt", "quarantine/u/d/f.txt")
    assert [o.key async for o in storage.list("quarantine/")] == [
        "quarantine/u/d/f.txt"
    ]


def test_storage_keys_are_generated_and_unique():
    user, doc = uuid.uuid4(), uuid.uuid4()
    a = StorageService.document_key(user, doc, ".pdf")
    b = StorageService.document_key(user, doc, ".pdf")
    assert a != b and a.startswith(f"documents/{user}/{doc}/") and a.endswith(".pdf")
    assert StorageService.quarantine_key(a).startswith(f"quarantine/{user}/{doc}/")


async def test_local_upload_tokens(tmp_path):
    service = StorageService(LocalFileStorage(str(tmp_path)))
    user, doc = uuid.uuid4(), uuid.uuid4()
    target = await service.upload_target(user, doc, "documents/k.pdf", fv.PDF, 1234)
    assert target.method == "PUT" and "/api/uploads/" in target.url
    token = target.url.rsplit("/", 1)[1]
    grant = service.read_upload_token(token)
    assert (grant.user_id, grant.document_id, grant.key, grant.max_bytes) == (
        user,
        doc,
        "documents/k.pdf",
        1234,
    )
    with pytest.raises(UnauthorizedException):
        service.read_upload_token(token[:-2] + "xx")
    from app.core.security import create_access_token

    with pytest.raises(UnauthorizedException):
        service.read_upload_token(create_access_token(user)[0])


class FakeProcessor:
    def __init__(self, failures: int, error: Exception):
        self.failures = failures
        self.error = error
        self.calls = 0
        self.failed: list[str] = []

    async def extract(self, document_id, run):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error

    async def fail(self, document_id, run, exc):
        self.failed.append(type(exc).__name__)


@pytest.fixture
def fake_worker(monkeypatch):
    from app.tasks import document_tasks

    holder = SimpleNamespace(processor=None)
    monkeypatch.setattr(
        document_tasks, "run_with_session", lambda work: asyncio.run(work(None))
    )
    monkeypatch.setattr(
        document_tasks,
        "worker_services",
        lambda session: SimpleNamespace(document_processor=holder.processor),
    )
    return holder


def test_document_step_retries_temporary_errors_then_succeeds(fake_worker):
    from app.tasks.document_tasks import extract_text

    fake_worker.processor = FakeProcessor(2, BadGatewayException("down"))
    result = extract_text.apply(args=(str(uuid.uuid4()), 1))
    assert result.successful() and fake_worker.processor.calls == 3
    assert fake_worker.processor.failed == []


def test_document_step_gives_up_and_marks_failed(fake_worker):
    from app.tasks.document_tasks import extract_text

    fake_worker.processor = FakeProcessor(99, BadGatewayException("down"))
    extract_text.apply(args=(str(uuid.uuid4()), 1))
    assert fake_worker.processor.calls == settings.DOCUMENT_MAX_PROCESSING_ATTEMPTS + 1
    assert fake_worker.processor.failed == ["BadGatewayException"]


def test_document_step_permanent_errors_are_not_retried(fake_worker):
    from app.tasks.document_tasks import extract_text

    fake_worker.processor = FakeProcessor(1, DocumentLoadError("encrypted", "locked"))
    extract_text.apply(args=(str(uuid.uuid4()), 1))
    assert fake_worker.processor.calls == 1
    assert fake_worker.processor.failed == ["DocumentLoadError"]


def test_document_tasks_are_registered_and_scheduled():
    from app.tasks.celery_app import celery_app
    from app.tasks.celery_schedule import BEAT_SCHEDULE

    celery_app.loader.import_default_modules()
    for name in (
        "documents.process",
        "documents.extract",
        "documents.chunk",
        "embeddings.generate",
        "embeddings.index",
        "documents.retry_failed",
        "documents.cleanup_deleted",
        "documents.cleanup_orphans",
        "documents.reconcile_storage",
    ):
        assert name in celery_app.tasks, name
    scheduled = {e["task"] for e in BEAT_SCHEDULE.values()}
    assert {
        "documents.retry_failed",
        "documents.cleanup_deleted",
        "documents.cleanup_orphans",
        "documents.reconcile_storage",
    } <= scheduled
