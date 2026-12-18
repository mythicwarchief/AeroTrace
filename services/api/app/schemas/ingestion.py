"""Ingestion request schemas."""

from __future__ import annotations

import re
from typing import Literal

from ml.data_processing.models import UtcTimestamp
from pydantic import BaseModel, ConfigDict, Field, field_validator

_UTC_Z_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")


class IngestionJobCreate(BaseModel):
    """Request body for ``POST /api/v1/ingestion/jobs``."""

    model_config = ConfigDict(extra="forbid")

    job_type: Literal["discover", "measurements", "era5", "firms", "atmospheric"]
    start_time: UtcTimestamp | None = None
    end_time: UtcTimestamp | None = None
    sensor_ids: list[str] = Field(default_factory=list, max_length=500)
    location_ids: list[str] = Field(default_factory=list, max_length=500)
    max_pages_per_sensor: int | None = Field(default=None, ge=1, le=100)
    # Additive Task 02 options
    variables: list[str] | None = Field(default=None, max_length=100)
    products: list[str] | None = Field(default=None, max_length=50)
    sources: list[Literal["openaq", "era5", "firms"]] | None = Field(
        default=None, max_length=10
    )
    check_availability: bool | None = None
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def _require_utc_z(cls, value: object) -> object:
        if value is None:
            return value
        if isinstance(value, str) and not _UTC_Z_RE.match(value.strip()):
            raise ValueError(
                "must be a UTC ISO 8601 timestamp ending in Z, for example 2026-12-15T00:00:00Z"
            )
        return value

    @field_validator("sensor_ids", "location_ids")
    @classmethod
    def _clean_identifiers(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if isinstance(value, str) and value.strip()]
        return list(dict.fromkeys(cleaned))

    @field_validator("variables", "products")
    @classmethod
    def _clean_optional_list(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned = [value.strip() for value in values if isinstance(value, str) and value.strip()]
        if not cleaned:
            raise ValueError("must contain at least one non-empty entry when provided")
        return list(dict.fromkeys(cleaned))

    @field_validator("sources")
    @classmethod
    def _dedupe_sources(
        cls, values: list[Literal["openaq", "era5", "firms"]] | None
    ) -> list[Literal["openaq", "era5", "firms"]] | None:
        if values is None:
            return None
        cleaned = list(dict.fromkeys(values))
        if not cleaned:
            raise ValueError("must contain at least one source when provided")
        return cleaned
