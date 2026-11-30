"""Read-only service probes. Every call owns and closes its connections."""

import math

import psycopg
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from errata.settings import Settings


async def check_database(settings: Settings) -> None:
    if settings.database_url is None:
        raise RuntimeError("database is not configured")
    async with await psycopg.AsyncConnection.connect(
        settings.database_url.get_secret_value(),
        connect_timeout=max(1, math.ceil(settings.probe_timeout_seconds)),
        autocommit=True,
    ) as connection:
        cursor = await connection.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        )
        if await cursor.fetchone() is None:
            raise RuntimeError("vector extension is not installed")


async def check_queue(settings: Settings) -> None:
    if settings.queue_url is None:
        raise RuntimeError("queue is not configured")
    client = Redis.from_url(
        settings.queue_url.get_secret_value(),
        socket_connect_timeout=settings.probe_timeout_seconds,
        socket_timeout=settings.probe_timeout_seconds,
        retry=Retry(NoBackoff(), 0),
    )
    try:
        if await client.ping() is not True:
            raise RuntimeError("queue did not acknowledge ping")
    finally:
        await client.aclose()
