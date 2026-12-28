"""The app object. uvicorn loads it with: uvicorn sendlah_pg.app:app

If SENDLAH_DATABASE_URL is set, data lives in Postgres. If not, it lives in memory.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import Engine

from sendlah_pg.db import database_url_from_env, make_engine
from sendlah_pg.errors import ApiError, register_error_handlers
from sendlah_pg.pg_repository import PostgresRepository
from sendlah_pg.repository import InMemoryRepository, Repository
from sendlah_pg.routes import router
from sendlah_pg.schemas import HealthResponse

DESCRIPTION = """
sendlah is a fictional Singapore remittance start-up. Get a **quote** (SGD to MYR, INR, PHP,
IDR or USD), then create a **transfer** from it. Money is always a decimal string.
Every error looks like `{"error": {"code": "...", "message": "...", "field": null}}`.
"""


def create_app(database_url: str | None = None) -> FastAPI:
    """Build the app. With a database URL it uses Postgres, without one it uses memory.

    When no URL is passed in, SENDLAH_DATABASE_URL is read from the environment.
    """
    url = database_url if database_url is not None else database_url_from_env()
    engine: Engine | None = make_engine(url) if url is not None else None  # created once
    repository: Repository = (
        PostgresRepository(engine) if engine is not None else InMemoryRepository()
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        if engine is not None:
            engine.dispose()

    app = FastAPI(title="sendlah", version="2.0.0", description=DESCRIPTION, lifespan=lifespan)
    app.state.repository = repository
    register_error_handlers(app)
    app.include_router(router)

    @app.get("/healthz", tags=["Health"], summary="Liveness check", response_model=HealthResponse)
    def healthz() -> HealthResponse:
        try:
            repository.ping()
        except Exception as exc:
            raise ApiError(503, "DATABASE_UNAVAILABLE", "Cannot reach the database.") from exc
        return HealthResponse(status="ok")

    return app


app = create_app()
