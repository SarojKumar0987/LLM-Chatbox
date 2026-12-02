import asyncio
import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import pool, text
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_engine_from_config

config = context.config
provided_connection = config.attributes.get("connection")

if provided_connection is None:
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    if config.config_file_name is not None:
        fileConfig(config.config_file_name)
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        sys.exit("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

from app.models import Base

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    try:
        async with connectable.connect() as connection:
            locked = await connection.scalar(
                text("SELECT pg_try_advisory_lock(61208740109527)")
            )
            await connection.commit()
            if not locked:
                raise RuntimeError("Another deployment is running Alembic migrations")
            await connection.run_sync(do_run_migrations)
    finally:
        await connectable.dispose()


_KNOWN_ERRORS = [
    (
        "password authentication failed",
        (
            "Postgres rejected the username/password in DATABASE_URL.\n"
            "  Fix: put a valid user and password in backend/.env (write '@' in the password as %40),\n"
            "  or create that user in psql:  CREATE USER <name> WITH PASSWORD '<password>';"
        ),
    ),
    (
        "does not exist",
        (
            "The database (or user) named in DATABASE_URL doesn't exist.\n"
            "  Fix: create it in psql:  CREATE DATABASE llm_chatbox;"
        ),
    ),
    (
        'extension "vector" is not available',
        (
            "This Postgres server doesn't have the pgvector extension installed.\n"
            "  Fix: install pgvector for your local PostgreSQL instance, or set\n"
            "  PGVECTOR_ENABLED=false in backend/.env to store embeddings as plain arrays."
        ),
    ),
    (
        "permission denied to create extension",
        (
            "The database user isn't allowed to create the pgvector extension.\n"
            "  Fix: as the postgres user, run:  CREATE EXTENSION vector;  in this database."
        ),
    ),
    (
        "connect call failed",
        (
            "Nothing is accepting connections at the host/port in DATABASE_URL.\n"
            "  Fix: start PostgreSQL, or check the host and port."
        ),
    ),
]


def run_migrations_online() -> None:
    if provided_connection is not None:
        do_run_migrations(provided_connection)
        return
    try:
        asyncio.run(run_async_migrations())
    except (DBAPIError, OSError) as exc:
        message = str(exc).lower()
        for needle, explanation in _KNOWN_ERRORS:
            if needle in message:
                url = make_url(
                    config.get_main_option("sqlalchemy.url")
                ).render_as_string(hide_password=True)
                sys.exit(
                    f"\nDatabase error while connecting to {url}\n  {explanation}\n"
                )
        raise


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
