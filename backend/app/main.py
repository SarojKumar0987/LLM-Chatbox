from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.router import api_router
from app.api.routes import health_routes
from app.core.config import settings
from app.core.lifespan import lifespan
from app.core.logger import setup_logging
from app.graphql.router import build_router
from app.middleware import (
    RateLimitMiddleware,
    RequestIDMiddleware,
    RequestLoggerMiddleware,
    SecurityHeadersMiddleware,
)
from app.responses.handlers import register_exception_handlers


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version="2.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "GraphQL-Require-Preflight",
            "Apollo-Require-Preflight",
        ],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestLoggerMiddleware)
    app.add_middleware(RequestIDMiddleware)
    if "*" not in settings.allowed_hosts:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    register_exception_handlers(app)
    app.include_router(health_routes.router)
    app.include_router(build_router(), prefix="/graphql")
    app.include_router(api_router, prefix=settings.API_PREFIX)
    return app


setup_logging(settings.LOG_LEVEL, settings.LOG_JSON)
app = create_app()


if __name__ == "__main__":
    import uvicorn

    from app.core.logger import uvicorn_log_config

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=settings.APP_ENV == "development",
        log_config=uvicorn_log_config(settings.LOG_LEVEL, settings.LOG_JSON),
    )
