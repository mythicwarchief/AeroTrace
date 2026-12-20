"""FastAPI application factory and entry point."""

from __future__ import annotations

import logging

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ml.data_processing.storage import DataPaths

from .config import Settings, load_settings
from .errors import register_error_handlers
from .logging_config import configure_logging
from .middleware import register_request_middleware
from .routers import analysis, environmental, health, ingestion, investigations, stations

logger = logging.getLogger("aerotrace.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application.

    A settings object can be injected for tests; otherwise configuration is
    loaded from the environment and an optional ``.env`` file.
    """
    resolved = settings or load_settings()
    configure_logging(resolved.log_level)

    paths = DataPaths(resolved.data_dir)
    paths.ensure_directories()

    app = FastAPI(
        title="AeroTrace API",
        version=resolved.app_version,
        description=(
            "Backend for AeroTrace atmospheric investigations. "
            "Payloads follow docs/API_CONTRACT.md and docs/DATA_SCHEMA.md."
        ),
    )
    app.state.settings = resolved
    app.state.paths = paths

    register_request_middleware(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "Location"],
    )
    register_error_handlers(app)

    app.include_router(health.router)

    api = APIRouter(prefix="/api/v1")
    api.include_router(health.version_router)
    api.include_router(stations.router)
    api.include_router(ingestion.router)
    api.include_router(environmental.router)
    api.include_router(analysis.router)
    api.include_router(investigations.router)
    app.include_router(api)

    logger.info(
        "application configured",
        extra={"path": f"data_root={paths.root}"},
    )
    return app


app = create_app()


if __name__ == "__main__":  # pragma: no cover - manual entry point
    import uvicorn

    _settings = load_settings()
    uvicorn.run(
        "services.api.app.main:app",
        host=_settings.host,
        port=_settings.port,
        reload=False,
    )
