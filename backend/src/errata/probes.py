"""Read-only service probes. Every call owns and closes its connections."""

import asyncio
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
        # Do not propagate cancellation into Psycopg while its connection is
        # ACTIVE: it can spend another 10s negotiating query cancellation with
        # a stalled server. This disposable probe can close its socket instead.
        query = asyncio.create_task(connection.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        ))
        try:
            cursor = await asyncio.shield(query)
            if await cursor.fetchone() is None:
                raise RuntimeError("vector extension is not installed")
        except asyncio.CancelledError:
            await connection.close()
            query.cancel()
            await asyncio.gather(query, return_exceptions=True)
            raise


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
