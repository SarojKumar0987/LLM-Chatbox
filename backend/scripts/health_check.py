"""Check an HTTP endpoint without logging URLs, credentials or response bodies."""

import argparse
import os
from urllib.error import URLError
from urllib.request import Request, urlopen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000/health")
    parser.add_argument("--timeout", type=float, default=4)
    args = parser.parse_args()
    host = os.getenv("HEALTH_HOST") or next(
        (
            value.strip()
            for value in os.getenv("ALLOWED_HOSTS", "").split(",")
            if value.strip() and "*" not in value
        ),
        "localhost",
    )
    request = Request(args.url, headers={"Host": host})
    try:
        with urlopen(request, timeout=args.timeout) as response:
            return int(response.status != 200)
    except URLError, OSError:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
