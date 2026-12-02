"""Performance benchmark against a disposable database filled with synthetic data.

    $env:BENCH_DATABASE_URL = "postgresql+asyncpg://user:pass@127.0.0.1:5434/llm_chatbox_test"
    python scripts/benchmark.py --out bench.json

The benchmark DROPS AND RECREATES the public schema of BENCH_DATABASE_URL (refused when it
equals DATABASE_URL, or its name doesn't contain "test" or "bench"). It measures:

- startup: import time, lifespan time and memory (in a fresh process);
- latency (p50/p95, in-process ASGI, no network) of representative operations;
- the SQL each operation runs: query count (N+1 check) and EXPLAIN ANALYZE time,
  flagging sequential scans of large tables;
- event-loop responsiveness: /health latency while logins (Argon2) run concurrently.
"""

import argparse
import asyncio
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def _env_file_value(name: str) -> str | None:
    env = BACKEND / ".env"
    if not env.exists():
        return None
    for line in env.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip().strip('"')
    return None


def _configure() -> str:
    url = os.environ.get("BENCH_DATABASE_URL", "")
    if not url:
        sys.exit("Set BENCH_DATABASE_URL to a disposable database")
    if url == _env_file_value("DATABASE_URL") or url == os.environ.get("DATABASE_URL"):
        sys.exit("BENCH_DATABASE_URL must differ from DATABASE_URL")
    name = url.rsplit("/", 1)[-1].split("?")[0]
    if "test" not in name and "bench" not in name:
        sys.exit("The benchmark database's name must contain 'test' or 'bench'")
    os.environ["DATABASE_URL"] = url
    os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/15")
    os.environ["REDIS_KEY_PREFIX"] = "bench:"
    os.environ["LOG_LEVEL"] = "WARNING"
    os.environ["API_LOG_TO_DB"] = "false"
    os.environ["TITLE_GENERATION_ENABLED"] = "false"
    for limit in (
        "RATE_LIMIT_DEFAULT_PER_MINUTE",
        "RATE_LIMIT_IP_PER_MINUTE",
        "RATE_LIMIT_AUTH_PER_MINUTE",
        "RATE_LIMIT_LOGIN_PER_MINUTE",
        "RATE_LIMIT_LOGIN_PER_ACCOUNT_PER_HOUR",
    ):
        os.environ[limit] = "1000000"
    return url


STARTUP_PROBE = """
import asyncio, json, time
t0 = time.perf_counter()
from app.main import create_app
app = create_app()
t1 = time.perf_counter()
async def main():
    async with app.router.lifespan_context(app):
        t2 = time.perf_counter()
    return t2
t2 = asyncio.run(main())
import psutil
print(json.dumps({"import_and_build_ms": round((t1 - t0) * 1000),
                  "lifespan_startup_ms": round((t2 - t1) * 1000),
                  "rss_mb": round(psutil.Process().memory_info().rss / 2**20, 1)}))
"""


def measure_startup(runs: int = 3) -> dict:
    results = []
    for _ in range(runs):
        out = subprocess.run(
            [sys.executable, "-c", STARTUP_PROBE],
            cwd=BACKEND,
            capture_output=True,
            text=True,
            env=os.environ.copy(),
            check=True,
        )
        results.append(json.loads(out.stdout.strip().splitlines()[-1]))
    return {k: statistics.median(r[k] for r in results) for k in results[0]}


USERS = 1000
CONVERSATIONS_PER_USER = 10
MESSAGES_PER_CONVERSATION = 4

SEED_SQL = [
    """INSERT INTO users (id, email, password_hash, full_name, role_id, is_active,
        is_verified, created_at, updated_at, last_login_at)
       SELECT gen_random_uuid(), 'bench' || g || '@example.com', :hash, 'User ' || g,
              (SELECT id FROM roles WHERE name = 'user'), true, g % 2 = 0,
              now() - (g || ' hours')::interval, now(), now() - (g || ' minutes')::interval
       FROM generate_series(1, :users) g""",
    """UPDATE users SET role_id = (SELECT id FROM roles WHERE name = 'super_admin')
       WHERE email = 'bench1@example.com'""",
    """INSERT INTO subscriptions (id, user_id, plan_id, status, auto_renew,
        cancel_at_period_end, current_period_start, created_at, updated_at)
       SELECT gen_random_uuid(), u.id, (SELECT id FROM plans WHERE code = 'free'),
              'active', false, false, u.created_at, u.created_at, now()
       FROM users u""",
    """INSERT INTO conversations (id, user_id, title, is_archived, is_pinned,
        created_at, updated_at, last_message_at)
       SELECT gen_random_uuid(), u.id, 'Conversation ' || g, g % 7 = 0, g = 1,
              now() - (g || ' days')::interval, now(), now() - (g || ' hours')::interval
       FROM users u CROSS JOIN generate_series(1, :conversations) g""",
    """INSERT INTO messages (id, conversation_id, role, status, content, model_id,
        input_tokens, output_tokens, created_at, updated_at)
       SELECT gen_random_uuid(), c.id,
              CASE WHEN g % 2 = 1 THEN 'user' ELSE 'assistant' END, 'completed',
              'Synthetic message ' || g || ' about invoices, refunds and documents',
              CASE WHEN g % 2 = 0 THEN (SELECT id FROM llm_models WHERE is_default LIMIT 1) END,
              CASE WHEN g % 2 = 0 THEN 900 END, CASE WHEN g % 2 = 0 THEN 300 END,
              c.created_at + (g || ' minutes')::interval, now()
       FROM conversations c CROSS JOIN generate_series(1, :messages) g""",
    """INSERT INTO token_usage (id, user_id, conversation_id, message_id, model_id,
        usage_type, input_tokens, output_tokens, total_tokens, cost, created_at)
       SELECT gen_random_uuid(), c.user_id, c.id, m.id, m.model_id, 'reply', 900, 300,
              1200, 0.0123, m.created_at
       FROM messages m JOIN conversations c ON c.id = m.conversation_id
       WHERE m.role = 'assistant'""",
    """INSERT INTO notifications (id, user_id, type, title, body, created_at, read_at)
       SELECT gen_random_uuid(), u.id, 'info', 'Notice ' || g, 'Body',
              now() - (g || ' hours')::interval,
              CASE WHEN g % 3 = 0 THEN now() END
       FROM users u CROSS JOIN generate_series(1, 10) g""",
    """INSERT INTO audit_logs (id, user_id, action, entity_type, entity_id, new_values,
        created_at)
       SELECT gen_random_uuid(), (SELECT id FROM users WHERE email = 'bench1@example.com'),
              (ARRAY['update', 'verify', 'change_role', 'refund_requested'])[g % 4 + 1],
              'user', g::text, '{"x": 1}'::jsonb, now() - (g || ' minutes')::interval
       FROM generate_series(1, 20000) g""",
    """INSERT INTO api_logs (id, user_id, request_id, method, path, status_code,
        duration_ms, created_at)
       SELECT gen_random_uuid(), NULL, md5(g::text), 'POST', '/graphql',
              CASE WHEN g % 50 = 0 THEN 500 WHEN g % 10 = 0 THEN 401 ELSE 200 END,
              g % 300, now() - (g || ' seconds')::interval
       FROM generate_series(1, 50000) g""",
    """INSERT INTO payments (id, user_id, provider, purpose, amount, tax_amount,
        tax_rate, amount_refunded, currency, status, environment, created_at,
        updated_at, paid_at)
       SELECT gen_random_uuid(), u.id, 'razorpay', 'new', 499, 76.12, 18, 0, 'INR',
              'success', 'test', u.created_at, now(), u.created_at
       FROM users u WHERE u.is_verified""",
]


async def seed(engine, password_hash: str) -> dict[str, int]:
    from sqlalchemy import text

    from app.models import Base
    from app.seeders.run import SEEDERS

    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.run_sync(Base.metadata.create_all)
    from app.core.database import SessionLocal

    async with SessionLocal() as session, session.begin():
        for _, seeder in SEEDERS:
            await seeder(session)
    params = {
        "hash": password_hash,
        "users": USERS,
        "conversations": CONVERSATIONS_PER_USER,
        "messages": MESSAGES_PER_CONVERSATION,
    }
    async with engine.begin() as conn:
        for sql in SEED_SQL:
            used = {k: v for k, v in params.items() if f":{k}" in sql}
            await conn.execute(text(sql), used)
    async with engine.connect() as conn:
        await conn.execution_options(isolation_level="AUTOCOMMIT")
        await conn.execute(text("ANALYZE"))
        counts = {}
        for table in (
            "users",
            "conversations",
            "messages",
            "token_usage",
            "notifications",
            "audit_logs",
            "api_logs",
            "payments",
        ):
            counts[table] = (
                await conn.execute(text(f"SELECT count(*) FROM {table}"))
            ).scalar_one()
    return counts


LARGE_TABLES = {
    "messages",
    "conversations",
    "token_usage",
    "notifications",
    "audit_logs",
    "api_logs",
    "users",
}


def _percentiles(samples: list[float]) -> dict[str, float]:
    ordered = sorted(samples)
    return {
        "p50_ms": round(statistics.median(ordered), 2),
        "p95_ms": round(ordered[max(0, int(len(ordered) * 0.95) - 1)], 2),
    }


async def run(args: argparse.Namespace) -> dict:
    import httpx
    from sqlalchemy import event, select

    from app.core.database import engine
    from app.core.security import create_access_token, hash_password
    from app.main import create_app
    from app.models import Conversation, User

    report: dict = {"startup": measure_startup()}
    report["rows"] = await seed(engine, hash_password("password123"))

    app = create_app()
    async with app.router.lifespan_context(app):
        from app.core.database import SessionLocal

        async with SessionLocal() as session:
            user = await session.scalar(
                select(User).where(User.email == "bench2@example.com")
            )
            admin = await session.scalar(
                select(User).where(User.email == "bench1@example.com")
            )
            conversation_id = await session.scalar(
                select(Conversation.id)
                .where(Conversation.user_id == user.id)
                .order_by(Conversation.created_at)
                .limit(1)
            )
        user_auth = {"Authorization": f"Bearer {create_access_token(user.id)[0]}"}
        admin_auth = {"Authorization": f"Bearer {create_access_token(admin.id)[0]}"}

        operations = {
            "health": ("GET", "/health", None, {}),
            "plans (anonymous)": (
                "POST",
                "/graphql",
                "{ plans { id code price } }",
                {},
            ),
            "me": ("POST", "/graphql", "{ me { id email permissions } }", user_auth),
            "conversations": (
                "POST",
                "/graphql",
                "{ conversations(limit: 20) { total items { id title model { name } } } }",
                user_auth,
            ),
            "messages": (
                "POST",
                "/graphql",
                f'{{ messages(conversationId: "{conversation_id}") {{ total items {{ id role content }} }} }}',
                user_auth,
            ),
            "notifications": (
                "POST",
                "/graphql",
                "{ notifications(limit: 20) { total items { id title } } }",
                user_auth,
            ),
            "users search (admin)": (
                "POST",
                "/graphql",
                '{ users(filter: {search: "bench12"}, limit: 20) { total items { id email role { name } } } }',
                admin_auth,
            ),
            "auditLogs (admin)": (
                "POST",
                "/graphql",
                "{ auditLogs(limit: 50) { total items { id action actor { email } } } }",
                admin_auth,
            ),
            "apiLogs errors (admin)": (
                "POST",
                "/graphql",
                "{ apiLogs(filter: {errorsOnly: true}, limit: 50) { total items { id statusCode } } }",
                admin_auth,
            ),
            "adminSubscriptions (admin)": (
                "POST",
                "/graphql",
                "{ adminSubscriptions(limit: 50) { total items { id user { email } plan { code } } } }",
                admin_auth,
            ),
            "adminDashboard cold (admin)": (
                "POST",
                "/graphql",
                "{ adminDashboard { users { total } revenue { gross } chat { messages } usage { cost } providers { provider } api { requests } } }",
                admin_auth,
            ),
        }

        captured: list[tuple[str, object]] = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            captured.append((statement, parameters))

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://bench"
        ) as client:

            async def call(method, path, query, headers):
                if method == "GET":
                    response = await client.get(path, headers=headers)
                else:
                    response = await client.post(
                        path, json={"query": query}, headers=headers
                    )
                body = response.json()
                if response.status_code != 200 or (
                    isinstance(body, dict) and body.get("errors")
                ):
                    raise RuntimeError(f"{path} {query}: {body}")

            async def clear_dashboard_cache():
                from app.core.redis import get_redis
                from app.services.cache_service import CacheService

                await CacheService(get_redis()).delete_by_pattern("dashboard:*")

            latency: dict[str, dict] = {}
            plans: dict[str, list[dict]] = {}
            for name, (method, path, query, headers) in operations.items():
                cold = "cold" in name
                await call(method, path, query, headers)
                if cold:
                    await clear_dashboard_cache()
                captured.clear()
                event.listen(engine.sync_engine, "before_cursor_execute", capture)
                await call(method, path, query, headers)
                event.remove(engine.sync_engine, "before_cursor_execute", capture)
                statements = list(captured)
                samples = []
                for _ in range(args.iterations):
                    if cold:
                        await clear_dashboard_cache()
                    t = time.perf_counter()
                    await call(method, path, query, headers)
                    samples.append((time.perf_counter() - t) * 1000)
                latency[name] = {**_percentiles(samples), "queries": len(statements)}
                plans[name] = await explain(engine, statements)

            login = """mutation($e: String!) { login(input: {email: $e,
                password: "password123"}) { accessToken } }"""

            async def do_login(i: int):
                response = await client.post(
                    "/graphql",
                    json={"query": login, "variables": {"e": f"bench{i}@example.com"}},
                )
                assert response.json().get("data"), response.text

            async def loop_lag_probe(samples: list[float], stop: asyncio.Event):
                while not stop.is_set():
                    t = time.perf_counter()
                    await asyncio.sleep(0.005)
                    samples.append(max(0.0, (time.perf_counter() - t) * 1000 - 5))

            async def measure_lag(work) -> tuple[list[float], float]:
                samples: list[float] = []
                stop = asyncio.Event()
                probe = asyncio.create_task(loop_lag_probe(samples, stop))
                t = time.perf_counter()
                await work()
                elapsed = (time.perf_counter() - t) * 1000
                stop.set()
                await probe
                return samples, elapsed

            idle, _ = await measure_lag(lambda: asyncio.sleep(0.5))
            busy, logins_ms = await measure_lag(
                lambda: asyncio.gather(
                    *(do_login(i) for i in range(2, 2 + args.logins))
                )
            )
            report["login_concurrency"] = {
                "logins": args.logins,
                "total_ms": round(logins_ms),
                "loop_lag_idle_max_ms": round(max(idle), 1),
                "loop_lag_during_logins": {
                    **_percentiles(busy),
                    "max_ms": round(max(busy), 1),
                },
            }

        import psutil

        report["latency"] = latency
        report["query_plans"] = plans
        report["rss_after_mb"] = round(psutil.Process().memory_info().rss / 2**20, 1)
    return report


async def explain(engine, statements) -> list[dict]:
    results = []
    async with engine.connect() as conn:
        for statement, parameters in statements:
            if not statement.lstrip().upper().startswith(("SELECT", "WITH")):
                continue
            raw = await conn.exec_driver_sql(
                "EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) " + statement, parameters
            )
            lines = [row[0] for row in raw]
            await conn.rollback()
            total = next(
                (
                    float(m.group(1))
                    for line in lines
                    if (m := re.search(r"Execution Time: ([\d.]+)", line))
                ),
                None,
            )
            seq = sorted(
                {
                    m.group(1)
                    for line in lines
                    if (m := re.search(r"Seq Scan on (\w+)", line))
                    and m.group(1) in LARGE_TABLES
                }
            )
            results.append(
                {
                    "sql": " ".join(statement.split())[:160],
                    "execution_ms": total,
                    "seq_scans_on_large_tables": seq,
                }
            )
    return results


def print_report(report: dict) -> None:
    print("startup:", report["startup"])
    print("rows:", report["rows"])
    print(
        f"{'operation':32} {'p50':>8} {'p95':>8} {'queries':>8} {'slowest SQL ms':>15}  seq scans"
    )
    for name, row in report["latency"].items():
        plans = report["query_plans"][name]
        slowest = max((p["execution_ms"] or 0 for p in plans), default=0)
        seqs = sorted({t for p in plans for t in p["seq_scans_on_large_tables"]})
        print(
            f"{name:32} {row['p50_ms']:8.1f} {row['p95_ms']:8.1f} {row['queries']:8} {slowest:15.2f}  {', '.join(seqs)}"
        )
    print("login concurrency:", report["login_concurrency"])
    print("rss after benchmark (MB):", report["rss_after_mb"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--iterations", type=int, default=30)
    parser.add_argument("--logins", type=int, default=10)
    parser.add_argument("--out", help="write the full report (JSON) here")
    args = parser.parse_args()
    _configure()
    report = asyncio.run(run(args))
    print_report(report)
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
