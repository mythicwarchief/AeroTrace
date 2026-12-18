"""Health and version endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

router = APIRouter(tags=["health"])
version_router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    service: str
    version: str


class VersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service: str
    api_version: str
    contract_version: str
    version: str


@router.get("/health", response_model=HealthResponse, summary="Operational health check")
def health(request: Request) -> HealthResponse:
    settings = request.app.state.settings
    return HealthResponse(status="ok", service=settings.app_name, version=settings.app_version)


@version_router.get("/version", response_model=VersionResponse, summary="API and contract version")
def api_version(request: Request) -> VersionResponse:
    settings = request.app.state.settings
    return VersionResponse(
        service=settings.app_name,
        api_version=settings.api_version,
        contract_version=settings.contract_version,
        version=settings.app_version,
    )
