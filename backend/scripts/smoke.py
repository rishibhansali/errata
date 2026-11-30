"""Assert the real HTTP contract against an already running API (no mocks)."""

import argparse
import json
import time
from urllib.error import HTTPError
from urllib.request import urlopen


def request(url):
    try:
        response = urlopen(url, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--database", choices=["ok", "error"], default="ok")
    parser.add_argument("--queue", choices=["ok", "error"], default="ok")
    args = parser.parse_args()
    assert request(args.base_url + "/health/live") == (200, {"status": "ok"})
    ready = args.database == args.queue == "ok"
    start = time.monotonic()
    actual = request(args.base_url + "/health/ready")
    elapsed = time.monotonic() - start
    assert actual == (200 if ready else 503, {
        "status": "ready" if ready else "not_ready",
        "checks": {"database": args.database, "queue": args.queue},
    }), actual
    assert elapsed < 12, f"Readiness exceeded bounded timeout: {elapsed:.3f}s"
    assert request(args.base_url + "/health/live") == (200, {"status": "ok"})
    print(f"PASS live=200 ready={actual[0]} checks={actual[1]['checks']} elapsed={elapsed:.3f}s")


if __name__ == "__main__":
    main()
