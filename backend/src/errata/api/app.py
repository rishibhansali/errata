import asyncio
from collections.abc import Awaitable, Callable

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from errata.probes import check_database, check_queue
from errata.settings import Settings

Probe = Callable[[Settings], Awaitable[None]]


def create_app(
    settings: Settings | None = None,
    *,
    database_probe: Probe = check_database,
    queue_probe: Probe = check_queue,
) -> FastAPI:
    settings = settings if settings is not None else Settings()
    app = FastAPI(title="Errata", version="0.1.0")
    from errata.api.ingestion import install
    install(app, settings)

    @app.get("/health/live")
    async def live():
        return {"status": "ok"}

    async def check(probe: Probe, configured: bool) -> str:
        if not configured:
            return "error"
        try:
            async with asyncio.timeout(settings.probe_timeout_seconds):
                await probe(settings)
            return "ok"
        except Exception:
            # Dependency failures must never expose credentials or driver details.
            # CancelledError remains uncaught so server shutdown can cancel work.
            return "error"

    @app.get("/health/ready")
    async def ready():
        database, queue = await asyncio.gather(
            check(database_probe, settings.database_url is not None),
            check(queue_probe, settings.queue_url is not None),
        )
        is_ready = database == queue == "ok"
        return JSONResponse(
            status_code=200 if is_ready else 503,
            content={
                "status": "ready" if is_ready else "not_ready",
                "checks": {"database": database, "queue": queue},
            },
        )

    return app
