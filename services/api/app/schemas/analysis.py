"""Deterministic analysis request/response schemas."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ml.data_processing.evidence import EvidenceRecord
from ml.data_processing.models import AeroTraceModel, DataCoverage, DataFreshness, UtcTimestamp
from ml.data_processing.spatial import BoundingBox

from .common import PaginationInfo

_UTC_Z_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")


class AnalysisConfigRequest(BaseModel):
    """Optional overrides for documented deterministic screening parameters."""

    model_config = ConfigDict(extra="forbid")

    pm25_episode_threshold_ugm3: float | None = Field(default=None, gt=0)
    min_affected_stations: int | None = Field(default=None, ge=1)
    low_wind_threshold_ms: float | None = Field(default=None, ge=0)
    shallow_boundary_layer_threshold_m: float | None = Field(default=None, ge=0)
    fire_proximity_radius_km: float | None = Field(default=None, ge=0)


class AnalysisRunCreate(BaseModel):
    """Request body for ``POST /api/v1/analysis/runs``."""

    model_config = ConfigDict(extra="forbid")

    start_time: UtcTimestamp
    end_time: UtcTimestamp
    region: str | None = None
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)
    sources: list[Literal["openaq", "era5", "firms"]] = Field(
        default_factory=lambda: ["openaq", "era5", "firms"]
    )
    config: AnalysisConfigRequest | None = None

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def _require_utc_z(cls, value: object) -> object:
        if isinstance(value, str) and not _UTC_Z_RE.match(value.strip()):
            raise ValueError(
                "must be a UTC ISO 8601 timestamp ending in Z, for example 2026-12-15T00:00:00Z"
            )
        return value

    @field_validator("sources")
    @classmethod
    def _dedupe_sources(
        cls, values: list[Literal["openaq", "era5", "firms"]]
    ) -> list[Literal["openaq", "era5", "firms"]]:
        cleaned = list(dict.fromkeys(values))
        if not cleaned:
            raise ValueError("at least one data source is required")
        return cleaned


class EvidenceListResponse(AeroTraceModel):
    analysis_id: str
    dataset_id: str
    items: list[EvidenceRecord]
    pagination: PaginationInfo


class AnalysisRunSummary(AeroTraceModel):
    """Compact discovery metadata, without observations or generated findings."""

    analysis_id: str
    dataset_id: str
    region: str
    bbox: BoundingBox
    start_time: UtcTimestamp
    end_time: UtcTimestamp
    generated_at: UtcTimestamp
    analysis_version: str
    metric_count: int
    episode_count: int
    evidence_count: int
    source_references: list[str]
    limitations: list[str]
    data_coverage: dict[str, DataCoverage]
    data_freshness: DataFreshness


class AnalysisRunListResponse(AeroTraceModel):
    items: list[AnalysisRunSummary]
    pagination: PaginationInfo
