"""Profiles one GraphQL operation in-process (cProfile), using the benchmark's database.
Run scripts/benchmark.py first (it creates the data), then:

    python scripts/profile_request.py --query "{ me { id } }" --runs 50
"""

import argparse
import asyncio
import cProfile
import io
import pstats
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmark import _configure


async def main(args: argparse.Namespace) -> None:
    import httpx
    from sqlalchemy import select

    from app.core.database import SessionLocal
    from app.core.security import create_access_token
    from app.main import create_app
    from app.models import User

    app = create_app()
    async with app.router.lifespan_context(app):
        async with SessionLocal() as session:
            user = await session.scalar(
                select(User).where(User.email == "bench1@example.com")
            )
        headers = {"Authorization": f"Bearer {create_access_token(user.id)[0]}"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://bench"
        ) as client:

            async def once():
                r = await client.post(
                    "/graphql", json={"query": args.query}, headers=headers
                )
                assert not r.json().get("errors"), r.text

            for _ in range(5):
                await once()
            profiler = cProfile.Profile()
            profiler.enable()
            for _ in range(args.runs):
                await once()
            profiler.disable()
    out = io.StringIO()
    stats = pstats.Stats(profiler, stream=out).sort_stats("cumulative")
    stats.print_stats(args.top)
    if args.callers:
        stats.print_callers(args.callers)
    print(out.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", default="{ me { id email permissions } }")
    parser.add_argument("--runs", type=int, default=50)
    parser.add_argument("--top", type=int, default=45)
    parser.add_argument("--callers", help="also show who calls functions matching this")
    args = parser.parse_args()
    _configure()
    asyncio.run(main(args))
