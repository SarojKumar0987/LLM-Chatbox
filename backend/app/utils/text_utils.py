import re
import unicodedata
from pathlib import PurePosixPath, PureWindowsPath

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACES = re.compile("[ \t\u00a0\u2000-\u200b\u3000]+")
_HYPHENATED = re.compile(r"(\w)-\n(\w)")
_MANY_BLANK_LINES = re.compile(r"\n{3,}")
_FILENAME_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def normalize_text(text: str) -> str:
    """Unicode NFC, no control characters or NULs, words split across lines joined,
    runs of spaces collapsed, at most one blank line in a row."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub("", text)
    text = _HYPHENATED.sub(r"\1\2", text)
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _MANY_BLANK_LINES.sub("\n\n", text)
    return text.strip()


def safe_filename(name: str, default: str = "document", max_length: int = 255) -> str:
    """A display name without any path (neither / nor \\), control or reserved
    characters. Never used to build storage paths (those are generated)."""
    base = PureWindowsPath(PurePosixPath(name or "").name).name
    base = _FILENAME_BAD.sub("_", unicodedata.normalize("NFC", base)).strip(" .")
    if not base:
        return default
    if len(base) > max_length:
        stem, dot, ext = base.rpartition(".")
        if dot and len(ext) <= 10:
            base = stem[: max_length - len(ext) - 1] + "." + ext
        else:
            base = base[:max_length]
    return base


def csv_safe(value: object) -> str:
    """A cell value that spreadsheets won't run as a formula (CSV injection): values
    starting with = + - @ tab or CR get a leading apostrophe."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(CSV_FORMULA_PREFIXES) else text


def truncate(text: str, limit: int, suffix: str = "...") -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: max(limit - len(suffix), 0)] + suffix
