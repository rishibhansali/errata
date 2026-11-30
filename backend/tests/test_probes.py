import socket
import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from fastapi.testclient import TestClient

from errata.api.app import create_app
from errata.settings import Settings
from errata.probes import check_database, check_queue


@pytest.mark.parametrize("row", [("0.8.7",), None])
def test_database_requires_installed_vector_extension(row):
    # Only the external driver connection is replaced; query and result checks
    # remain production behavior. Real success is verified by the service smoke.
    async def run():
        connection = AsyncMock()
        connection.__aenter__.return_value = connection
        connection.execute.return_value.fetchone.return_value = row
        with patch("psycopg.AsyncConnection.connect", return_value=connection):
            settings = Settings(database_url="postgresql://u:p@localhost/errata")
            if row is None:
                with pytest.raises(RuntimeError):
                    await check_database(settings)
            else:
                await check_database(settings)
            connection.execute.assert_awaited_once_with(
                "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
            )
            connection.__aexit__.assert_awaited_once()
    asyncio.run(run())


@pytest.mark.parametrize("pong", [True, False])
def test_queue_requires_positive_ping_and_closes_connection(pong):
    async def run():
        client = AsyncMock()
        client.ping.return_value = pong
        with patch("redis.asyncio.Redis.from_url", return_value=client):
            settings = Settings(queue_url="redis://localhost:6379/0")
            if pong:
                await check_queue(settings)
            else:
                with pytest.raises(RuntimeError):
                    await check_queue(settings)
            client.aclose.assert_awaited_once()
    asyncio.run(run())


def test_real_drivers_report_connection_refusal_without_leaking_credentials():
    # Reserve a local port without listening: no external services or mocks.
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        port = reserved.getsockname()[1]
        settings = Settings(
            database_url=f"postgresql://owner:secret@127.0.0.1:{port}/errata",
            queue_url=f"redis://:secret@127.0.0.1:{port}/0",
            probe_timeout_seconds=0.1,
        )
        with TestClient(create_app(settings)) as client:
            response = client.get("/health/ready")
            assert response.status_code == 503
            assert response.json() == {
                "status": "not_ready", "checks": {"database": "error", "queue": "error"}
            }
            assert client.get("/health/live").json() == {"status": "ok"}
