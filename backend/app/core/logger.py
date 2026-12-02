import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
user_id_var: ContextVar[str | None] = ContextVar("user_id", default=None)

_STANDARD_ATTRS = set(logging.makeLogRecord({}).__dict__) | {
    "message",
    "asctime",
    "taskName",
    "color_message",
}

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_EVENT_RE = re.compile(r"[a-z][a-z0-9_]*")
_SECRET_TEXT_RE = re.compile(
    r"eyJ[\w-]+\.[\w-]+\.[\w-]*"
    r"|(?i:bearer)\s+[\w.~+/=-]+"
    r"|\b(?:sk|rk|pk)_(?:live|test)_\w+"
    r"|(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"
)
_LOG_ONLY_SENSITIVE = ("jwt", "credential", "cookie", "private_key", "dsn")

_SENSITIVE_PARTS = (
    "password",
    "secret",
    "token",
    "signature",
    "authorization",
    "api_key",
    "apikey",
    "card",
    "cvv",
    "cvc",
    "account_number",
    "ifsc",
    "vpa",
    "otp",
)


def is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_PARTS)


def redact(value: object) -> object:
    if isinstance(value, dict):
        return {
            k: "[redacted]" if isinstance(k, str) and is_sensitive_key(k) else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(v) for v in value]
    return value


def _is_sensitive_log_key(key: str) -> bool:
    return is_sensitive_key(key) or any(p in key.lower() for p in _LOG_ONLY_SENSITIVE)


def scrub_text(text: str) -> str:
    """Drop terminal colour codes and mask secrets embedded in free text."""
    return _SECRET_TEXT_RE.sub("[redacted]", _ANSI_RE.sub("", text))


def _context_fields(record: logging.LogRecord) -> dict[str, object]:
    fields: dict[str, object] = {}
    if request_id := request_id_var.get():
        fields["request_id"] = request_id
    if user_id := user_id_var.get():
        fields["user_id"] = user_id
    for key, value in record.__dict__.items():
        if key not in _STANDARD_ATTRS and not key.startswith("_"):
            fields[key] = "[redacted]" if _is_sensitive_log_key(key) else redact(value)
    return fields


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_text(record.getMessage()),
        }
        payload.update(_context_fields(record))
        if record.exc_info:
            payload["exception"] = scrub_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        message = scrub_text(record.getMessage())
        if _EVENT_RE.fullmatch(message):  # "redis_connected" -> "Redis connected"
            message = message.replace("_", " ").capitalize()
        line = f"{record.levelname + ':':<9} {message}"
        fields = _context_fields(record)
        if fields:
            extras = ", ".join(f"{k}={scrub_text(str(v))}" for k, v in fields.items())
            line = f"{line} ({extras})"
        if record.exc_info:
            line = f"{line}\n{scrub_text(self.formatException(record.exc_info))}"
        if record.stack_info:
            line = f"{line}\n{scrub_text(self.formatStack(record.stack_info))}"
        return line


class HideReloadDirsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not (
            record.name.startswith("uvicorn")
            and isinstance(record.msg, str)
            and record.msg.startswith("Will watch for changes in these directories")
        )


_QUIET_LOGGERS = ("httpx", "stripe", "razorpay", "urllib3", "watchfiles")


def _formatter_path(json_output: bool) -> str:
    return f"{__name__}.{'JSONFormatter' if json_output else 'TextFormatter'}"


def uvicorn_log_config(level: str = "INFO", json_output: bool = True) -> dict[str, Any]:
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"app": {"()": _formatter_path(json_output)}},
        "filters": {"hide_reload_dirs": {"()": f"{__name__}.HideReloadDirsFilter"}},
        "handlers": {
            "stdout": {
                "class": "logging.StreamHandler",
                "formatter": "app",
                "filters": ["hide_reload_dirs"],
                "stream": "ext://sys.stdout",
            }
        },
        "root": {"handlers": ["stdout"], "level": level.upper()},
        "loggers": {
            "uvicorn": {"handlers": [], "propagate": True},
            "uvicorn.error": {"handlers": [], "propagate": True},
            "uvicorn.access": {"handlers": [], "propagate": False},
            **{name: {"level": "WARNING"} for name in _QUIET_LOGGERS},
        },
    }


def setup_logging(level: str = "INFO", json_output: bool = True) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter() if json_output else TextFormatter())
    handler.addFilter(HideReloadDirsFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    for name in ("uvicorn", "uvicorn.error"):
        uv = logging.getLogger(name)
        uv.handlers = []
        uv.propagate = True
    logging.getLogger("uvicorn.access").disabled = True
    for sdk in _QUIET_LOGGERS:
        logging.getLogger(sdk).setLevel(logging.WARNING)


def safe_request_path(path: str, api_prefix: str) -> str:
    upload_prefix = f"{api_prefix}/uploads/"
    if path.startswith(upload_prefix):
        return f"{upload_prefix}{{token}}"
    return path


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
