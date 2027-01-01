"""Fawkes DevEx Service: one FastAPI app, one router per migrated module (ADR-039)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fawkes_common.config import ServiceSettings
from fawkes_common.logging import configure_logging
from fawkes_common.metrics import add_metrics_route

from app.vsm.main import app as vsm_app


class Settings(ServiceSettings):
    """This monolith's settings."""

    service_name: str = "fawkes-devex-service"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Start each mounted module: Starlette does not run a mounted app's own startup."""
    async with vsm_app.router.lifespan_context(vsm_app):
        yield


configure_logging()
settings = Settings()
app = FastAPI(title="Fawkes DevEx Service", version=settings.version, lifespan=lifespan)
add_metrics_route(app)
app.mount("/vsm", vsm_app)


@app.get("/health")
def health() -> dict[str, str]:
    """Report that the process is serving requests.

    Returns:
        Status, service name and version.
    """
    return {"status": "healthy", "service": settings.service_name, "version": settings.version}
