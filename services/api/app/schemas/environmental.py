"""Environmental data coverage response schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from ml.data_processing.models import (
    AeroTraceModel,
    DataCoverage,
    DataFreshness,
    UtcTimestamp,
)


class SourceCoverageSummary(AeroTraceModel):
    source: str
    status: Literal["available", "unavailable"]
    store_count: int = 0
    record_count: int = 0
    station_count: int = 0
    available_start: UtcTimestamp | None = None
    available_end: UtcTimestamp | None = None
    variables: list[str] = Field(default_factory=list)
    products: list[str] = Field(default_factory=list)
    coverage: DataCoverage | None = None
    notes: list[str] = Field(default_factory=list)


class EnvironmentalCoverageResponse(AeroTraceModel):
    region: str
    bbox: list[float]
    start_time: UtcTimestamp | None = None
    end_time: UtcTimestamp | None = None
    generated_at: UtcTimestamp
    sources: dict[str, SourceCoverageSummary]
    data_coverage: dict[str, DataCoverage]
    data_freshness: DataFreshness
    limitations: list[str] = Field(default_factory=list)
