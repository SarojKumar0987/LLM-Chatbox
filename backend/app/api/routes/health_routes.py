import secrets

import anyio
from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine
from app.core.metrics import DEPENDENCY_UP, render
from app.core.redis import check_redis

router = APIRouter(tags=["health"])

CHECK_TIMEOUT_SECONDS = 3.0


async def dependency_checks() -> tuple[dict[str, str], float | None]:
    """Database and Redis reachability ("ok" or "error: <type>"); also updates the
    dependency_up gauges."""
    checks: dict[str, str] = {}
    try:
        with anyio.fail_after(CHECK_TIMEOUT_SECONDS):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {type(exc).__name__}"
    redis = await check_redis()
    checks["redis"] = "ok" if redis.ok else f"error: {redis.error}"
    for name, result in checks.items():
        DEPENDENCY_UP.labels(name).set(1 if result == "ok" else 0)
    return checks, redis.latency_ms


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
async def ready() -> JSONResponse:
    checks, redis_latency_ms = await dependency_checks()
    healthy = all(v == "ok" for v in checks.values())
    return JSONResponse(
        {
            "status": "ok" if healthy else "degraded",
            "checks": checks,
            "redis_latency_ms": redis_latency_ms,
        },
        status_code=status.HTTP_200_OK
        if healthy
        else status.HTTP_503_SERVICE_UNAVAILABLE,
    )


@router.get("/metrics", include_in_schema=False)
async def metrics(request: Request) -> Response:
    if not settings.METRICS_ENABLED:
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    if settings.METRICS_TOKEN:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not secrets.compare_digest(
            token.strip().encode(), settings.METRICS_TOKEN.encode()
        ):
            return Response(
                status_code=status.HTTP_401_UNAUTHORIZED,
                headers={"WWW-Authenticate": "Bearer"},
            )
    await dependency_checks()
    body, content_type = render()
    return Response(body, media_type=content_type)
