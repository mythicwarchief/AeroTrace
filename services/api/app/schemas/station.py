"""Station, sensor and observation response schemas."""

from __future__ import annotations

from ml.data_processing.models import (
    DataCoverage,
    DataFreshness,
    Observation,
    Sensor,
    Station,
)

from .common import PaginationInfo
from pydantic import BaseModel, ConfigDict


class StationListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[Station]
    pagination: PaginationInfo


class SensorListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    station_id: str
    items: list[Sensor]
    pagination: PaginationInfo


class ObservationQueryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    station_id: str
    items: list[Observation]
    pagination: PaginationInfo
    data_coverage: DataCoverage
    data_freshness: DataFreshness
