"""Prometheus metrics, served at GET /metrics (see api/routes/health_routes.py).

Every label has a small fixed set of values (route templates, schema root fields,
provider names, outcomes), never user input, so a client can't create unbounded series.
Celery workers don't expose metrics; task failures are logged (tasks/celery_app.py).
"""

import re
import time
from collections.abc import Iterator
from contextlib import contextmanager

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

registry = CollectorRegistry(auto_describe=True)

LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30)
LLM_BUCKETS = (0.25, 0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300)

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "HTTP requests",
    ["method", "route", "status"],
    registry=registry,
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration",
    ["method", "route"],
    buckets=LATENCY_BUCKETS,
    registry=registry,
)
GRAPHQL_DURATION = Histogram(
    "graphql_operation_duration_seconds",
    "GraphQL operation duration, by operation type and first root field",
    ["operation", "field"],
    buckets=LATENCY_BUCKETS,
    registry=registry,
)
GRAPHQL_ERRORS = Counter(
    "graphql_errors_total",
    "GraphQL errors by extension code",
    ["code"],
    registry=registry,
)
LLM_REQUESTS = Counter(
    "llm_requests_total",
    "LLM provider calls by outcome (ok, error, stopped)",
    ["provider", "kind", "outcome"],
    registry=registry,
)
LLM_LATENCY = Histogram(
    "llm_request_duration_seconds",
    "LLM provider call duration (whole stream for replies)",
    ["provider", "kind"],
    buckets=LLM_BUCKETS,
    registry=registry,
)
WEBHOOKS = Counter(
    "payment_webhooks_total",
    "Payment webhooks by result (processed, duplicate, failed, deferred, rejected...)",
    ["provider", "result"],
    registry=registry,
)
DEPENDENCY_UP = Gauge(
    "dependency_up",
    "1 when the dependency answered the last check (database, redis)",
    ["dependency"],
    registry=registry,
)

_ID_SEGMENT = re.compile(
    r"/(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}|\d+)(?=/|$)"
)
KNOWN_PREFIXES = ("/graphql", "/health", "/metrics", "/api/")


def route_label(path: str, status: int) -> str:
    if status == 404 or not path.startswith(KNOWN_PREFIXES):
        return "unmatched"
    return _ID_SEGMENT.sub("/{id}", path.rstrip("/") or "/")[:100]


def observe_http(method: str, path: str, status: int, seconds: float) -> None:
    route = route_label(path, status)
    HTTP_REQUESTS.labels(method, route, str(status)).inc()
    HTTP_LATENCY.labels(method, route).observe(seconds)


@contextmanager
def track_llm(provider: str, kind: str) -> Iterator[dict[str, str]]:
    """Times an LLM call; the caller sets outcome["value"] (defaults to "error" when the
    block raises, "ok" otherwise)."""
    outcome = {"value": "ok"}
    start = time.perf_counter()
    try:
        yield outcome
    except BaseException:
        outcome["value"] = "error"
        raise
    finally:
        LLM_LATENCY.labels(provider, kind).observe(time.perf_counter() - start)
        LLM_REQUESTS.labels(provider, kind, outcome["value"]).inc()


def record_llm_call(provider: str, kind: str, outcome: str, seconds: float) -> None:
    LLM_LATENCY.labels(provider, kind).observe(seconds)
    LLM_REQUESTS.labels(provider, kind, outcome).inc()


def render() -> tuple[bytes, str]:
    return generate_latest(registry), CONTENT_TYPE_LATEST
