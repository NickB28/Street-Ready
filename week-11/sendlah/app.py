"""The app object. uvicorn loads it with: uvicorn sendlah.app:app"""

from fastapi import FastAPI

from sendlah.errors import register_error_handlers
from sendlah.repository import InMemoryRepository
from sendlah.routes import router
from sendlah.schemas import HealthResponse

DESCRIPTION = """
sendlah is a fictional Singapore remittance start-up. Get a **quote** (SGD to MYR, INR, PHP,
IDR or USD), then create a **transfer** from it. Money is always a decimal string.
Every error looks like `{"error": {"code": "...", "message": "...", "field": null}}`.
"""


def create_app() -> FastAPI:
    app = FastAPI(title="sendlah", version="1.0.0", description=DESCRIPTION)
    app.state.repository = InMemoryRepository()
    register_error_handlers(app)
    app.include_router(router)

    @app.get("/healthz", tags=["Health"], summary="Liveness check", response_model=HealthResponse)
    def healthz() -> HealthResponse:
        return HealthResponse(status="ok")

    return app


app = create_app()
