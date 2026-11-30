import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from errata.api.app import create_app
from errata.settings import Settings


async def healthy(settings):
    pass


async def broken(settings):
    raise RuntimeError("postgresql://owner:secret@example.invalid/private")


async def stalled(settings):
    await asyncio.sleep(60)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in ("ERRATA_DATABASE_URL", "ERRATA_QUEUE_URL", "ERRATA_PROBE_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)


def configured(**kwargs):
    return Settings(
        database_url="postgresql://errata:local@127.0.0.1:5432/errata",
        queue_url="redis://127.0.0.1:6379/0",
        **kwargs,
    )


def test_liveness_never_contacts_dependencies():
    async def forbidden(settings):
        pytest.fail("liveness contacted a dependency")

    with TestClient(create_app(Settings(), database_probe=forbidden, queue_probe=forbidden)) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "database,queue,status,checks",
    [
        (healthy, healthy, 200, {"database": "ok", "queue": "ok"}),
        (broken, healthy, 503, {"database": "error", "queue": "ok"}),
        (healthy, broken, 503, {"database": "ok", "queue": "error"}),
        (broken, broken, 503, {"database": "error", "queue": "error"}),
    ],
)
def test_readiness_contract_and_secret_redaction(database, queue, status, checks):
    with TestClient(create_app(configured(), database_probe=database, queue_probe=queue)) as client:
        response = client.get("/health/ready")
    assert response.status_code == status
    assert response.json() == {
        "status": "ready" if status == 200 else "not_ready", "checks": checks
    }
    assert "secret" not in response.text


def test_missing_configuration_cannot_be_reported_as_ready():
    with TestClient(create_app(Settings(), database_probe=healthy, queue_probe=healthy)) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready", "checks": {"database": "error", "queue": "error"}
    }


def test_probe_timeout_is_bounded_and_liveness_survives():
    with TestClient(create_app(configured(probe_timeout_seconds=0.05),
                               database_probe=stalled, queue_probe=healthy)) as client:
        start = time.monotonic()
        response = client.get("/health/ready")
        assert time.monotonic() - start < 1
        assert response.status_code == 503
        assert response.json()["checks"] == {"database": "error", "queue": "ok"}
        assert client.get("/health/live").status_code == 200


def test_readiness_recovers_without_restarting_api():
    state = {"up": False}

    async def queue(settings):
        if not state["up"]:
            raise ConnectionError("offline")

    with TestClient(create_app(configured(), database_probe=healthy, queue_probe=queue)) as client:
        assert client.get("/health/ready").status_code == 503
        state["up"] = True
        assert client.get("/health/ready").status_code == 200
