"""Upload validation and file scanning.

1. validate_upload(): name, extension, declared MIME type and size, before anything is
   stored. The display name loses any path; storage keys are always generated.
2. check_signature(): the bytes must really be that type (PDF header, DOCX zip with a
   Word document part, text that decodes as UTF-8 with no NUL bytes).
3. scan(): built-in checks for active or hostile content (PDF JavaScript/launch actions/
   embedded files, Office macros/ActiveX, zip bombs, path traversal inside archives, the
   EICAR test signature), plus ClamAV when CLAMAV_HOST is set. A file that fails is
   quarantined and never processed.
"""

import asyncio
import io
import re
import struct
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from app.core.config import settings
from app.core.logger import get_logger
from app.responses.exceptions import (
    PayloadTooLargeException,
    ServiceUnavailableException,
    UnsupportedMediaTypeException,
    ValidationException,
)
from app.utils.text_utils import safe_filename

logger = get_logger(__name__)

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TXT = "text/plain"
CSV = "text/csv"
MARKDOWN = "text/markdown"

EXTENSIONS: dict[str, str] = {
    ".pdf": PDF,
    ".docx": DOCX,
    ".txt": TXT,
    ".csv": CSV,
    ".md": MARKDOWN,
    ".markdown": MARKDOWN,
}
MIME_ALIASES: dict[str, str] = {
    "application/x-pdf": PDF,
    "text/x-markdown": MARKDOWN,
    "application/csv": CSV,
    "text/x-csv": CSV,
    "application/vnd.ms-excel": CSV,
    "text/comma-separated-values": CSV,
}
GENERIC_TYPES = {"", "application/octet-stream", "binary/octet-stream"}
TEXT_TYPES = {TXT, CSV, MARKDOWN}
EXTENSION_FOR = {PDF: ".pdf", DOCX: ".docx", TXT: ".txt", CSV: ".csv", MARKDOWN: ".md"}

EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
_PDF_ACTIVE = re.compile(rb"/(JavaScript|JS|Launch|EmbeddedFile|RichMedia|XFA)\b")
MAX_UNZIPPED_BYTES = 200 * 1024 * 1024
MAX_ZIP_RATIO = 100
MAX_ZIP_ENTRIES = 2000


@dataclass(frozen=True)
class FileSpec:
    file_name: str
    extension: str
    content_type: str


@dataclass(frozen=True)
class ScanResult:
    clean: bool
    threat: str | None = None
    scanner: str = "builtin"


def supported_extensions() -> list[str]:
    return sorted(EXTENSIONS)


def validate_upload(
    file_name: str, declared_type: str | None, size: int, max_bytes: int
) -> FileSpec:
    if "\x00" in (file_name or ""):
        raise ValidationException("Invalid file name")
    name = safe_filename(file_name)
    extension = PurePosixPath(name.lower()).suffix
    content_type = EXTENSIONS.get(extension)
    if content_type is None:
        raise UnsupportedMediaTypeException(
            "Unsupported file type", {"supported": supported_extensions()}
        )
    declared = (declared_type or "").split(";")[0].strip().lower()
    declared = MIME_ALIASES.get(declared, declared)
    # e.g. "report.pdf" declared as text/html: refuse rather than guess (text types
    # may be declared as one another).
    if (
        declared not in GENERIC_TYPES
        and declared != content_type
        and not (content_type in TEXT_TYPES and declared in TEXT_TYPES)
    ):
        raise UnsupportedMediaTypeException(
            "The file type doesn't match its extension",
            {"extension": extension, "declared": declared},
        )
    if size <= 0:
        raise ValidationException("The file is empty")
    if size > max_bytes:
        raise PayloadTooLargeException(
            f"Files can be at most {max_bytes // (1024 * 1024)} MB",
            {"max_file_size_mb": max_bytes // (1024 * 1024)},
        )
    return FileSpec(name, extension, content_type)


def check_signature(data: bytes, content_type: str) -> None:
    head = data[:1024]
    if content_type == PDF:
        if b"%PDF-" not in head:
            raise UnsupportedMediaTypeException("The file isn't a valid PDF")
    elif content_type == DOCX:
        if not head.startswith(b"PK\x03\x04"):
            raise UnsupportedMediaTypeException("The file isn't a valid DOCX document")
    elif content_type in TEXT_TYPES:
        sample = data[: 64 * 1024]
        if b"\x00" in sample:
            raise UnsupportedMediaTypeException("The file isn't a text file")
        try:
            sample.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            if len(data) == len(sample) or exc.start < len(sample) - 4:
                raise UnsupportedMediaTypeException(
                    "Text files must be UTF-8 encoded"
                ) from exc
    else:
        raise UnsupportedMediaTypeException("Unsupported file type")


def _scan_pdf(data: bytes) -> str | None:
    match = _PDF_ACTIVE.search(data)
    return f"pdf_active_content:{match.group(1).decode()}" if match else None


def _scan_docx(data: bytes) -> str | None:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile, struct.error, ValueError:
        return "corrupt_archive"
    with archive:
        entries = archive.infolist()
        if len(entries) > MAX_ZIP_ENTRIES:
            return "zip_too_many_entries"
        total = 0
        names = set()
        for entry in entries:
            name = entry.filename
            if name.startswith(("/", "\\")) or ".." in PurePosixPath(name).parts:
                return "zip_path_traversal"
            lowered = name.lower()
            if lowered.endswith("vbaproject.bin") or "/activex/" in lowered:
                return "office_macros"
            total += entry.file_size
            if (
                entry.compress_size
                and entry.file_size / entry.compress_size > MAX_ZIP_RATIO
            ):
                return "zip_bomb"
            names.add(name)
        if total > MAX_UNZIPPED_BYTES:
            return "zip_bomb"
        if "[Content_Types].xml" not in names or "word/document.xml" not in names:
            return "not_a_word_document"
    return None


def builtin_scan(data: bytes, content_type: str) -> ScanResult:
    if EICAR in data:
        return ScanResult(False, "eicar_test_signature")
    threat = None
    if content_type == PDF:
        threat = _scan_pdf(data)
    elif content_type == DOCX:
        threat = _scan_docx(data)
    return ScanResult(threat is None, threat)


async def clamav_scan(data: bytes) -> ScanResult:
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(settings.CLAMAV_HOST, settings.CLAMAV_PORT),
            settings.CLAMAV_TIMEOUT_SECONDS,
        )
    except (OSError, TimeoutError) as exc:
        raise ServiceUnavailableException("The file scanner is unavailable") from exc
    try:
        writer.write(b"zINSTREAM\x00")
        for i in range(0, len(data), 64 * 1024):
            part = data[i : i + 64 * 1024]
            writer.write(struct.pack("!L", len(part)) + part)
        writer.write(struct.pack("!L", 0))
        await writer.drain()
        reply = await asyncio.wait_for(
            reader.read(4096), settings.CLAMAV_TIMEOUT_SECONDS
        )
    except (OSError, TimeoutError) as exc:
        raise ServiceUnavailableException("The file scanner is unavailable") from exc
    finally:
        writer.close()
    text = reply.decode(errors="replace").strip("\x00\n ")
    if text.endswith("OK"):
        return ScanResult(True, scanner="clamav")
    if text.endswith("FOUND"):
        signature = text.rsplit(":", 1)[-1].removesuffix("FOUND").strip()
        return ScanResult(False, f"clamav:{signature[:80]}", scanner="clamav")
    raise ServiceUnavailableException("The file scanner returned an error")


async def scan(data: bytes, content_type: str) -> ScanResult:
    """Built-in checks, then ClamAV when configured. Scanner outages: with
    DOCUMENT_SCAN_REQUIRED the error propagates (fail closed), otherwise logged."""
    result = builtin_scan(data, content_type)
    if not result.clean or not settings.CLAMAV_HOST:
        return result
    try:
        return await clamav_scan(data)
    except ServiceUnavailableException:
        if settings.DOCUMENT_SCAN_REQUIRED:
            raise
        logger.warning("clamav_unavailable_builtin_scan_only")
        return result
