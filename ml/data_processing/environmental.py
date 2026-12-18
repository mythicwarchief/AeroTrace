"""Unified environmental data schemas.

These models cover meteorological reanalysis records, satellite fire
detections, source stores and the structured investigation dataset.  They
extend the canonical models in ``models.py`` without collapsing direct
observations, reanalysis, derived values and interpretations.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from .models import (
    AeroTraceModel,
    DataCoverage,
    DataFreshness,
    Location,
    Observation,
    Provenance,
    Quality,
    TimestampSemantics,
    UtcTimestamp,
    ValueNature,
)
from .spatial import BoundingBox, SpatialGridCell


class MeteorologicalObservation(AeroTraceModel):
    """One reanalysis value for one variable, grid cell and UTC hour.

    ``data_nature`` is always ``reanalysed`` for ERA5 and must not be
    presented as a direct ground-station measurement.
    """

    meteorological_observation_id: str
    data_nature: ValueNature = "reanalysed"
    dataset: str
    provider: str
    variable: str
    source_variable_name: str
    timestamp: UtcTimestamp
    timestamp_semantics: TimestampSemantics = "instantaneous"
    source_timestamp_numeric: float | None = None
    source_time_units: str | None = None
    grid_cell: SpatialGridCell
    value: float | None
    unit: str | None
    original_value: float | None
    original_unit: str | None
    averaging_duration_seconds: int | None = None
    quality: Quality
    provenance: Provenance


class MeteorologicalObservationStoreFile(AeroTraceModel):
    """Standardised ERA5 output for one ingestion run."""

    run_id: str
    dataset: str
    product_type: str
    region: str
    bbox: BoundingBox
    requested_start: UtcTimestamp
    requested_end: UtcTimestamp
    retrieved_at: UtcTimestamp
    data_nature: ValueNature = "reanalysed"
    grid_resolution_degrees: float | None = None
    latitudes: list[float]
    longitudes: list[float]
    variables: list[str]
    units: dict[str, str | None]
    source_metadata: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    coverage: DataCoverage
    observations: list[MeteorologicalObservation]


FireConfidenceCategory = Literal["low", "nominal", "high"]


class FireDetection(AeroTraceModel):
    """One NASA FIRMS active-fire detection (thermal anomaly).

    A detection is an observed thermal anomaly, not proof that the fire
    contributed to surface PM2.5 at any receptor location.
    """

    fire_detection_id: str
    data_nature: ValueNature = "observed"
    source: str = "NASA FIRMS"
    provider: str = "NASA FIRMS"
    product: str
    satellite: str | None = None
    instrument: str | None = None
    timestamp: UtcTimestamp
    timestamp_semantics: TimestampSemantics = "instantaneous"
    source_acquisition_date: str
    source_acquisition_time: str
    source_timestamp_text: str
    source_timestamp_timezone: str = "UTC"
    location: Location
    confidence_raw: str | None = None
    confidence_numeric: float | None = None
    confidence_category: FireConfidenceCategory | None = None
    fire_radiative_power_mw: float | None = None
    brightness_temperature_k: float | None = None
    daynight: str | None = None
    scan: float | None = None
    track: float | None = None
    units: dict[str, str] = Field(default_factory=dict)
    source_fields: dict[str, Any] = Field(default_factory=dict)
    quality: Quality
    provenance: Provenance


class FireDetectionStoreFile(AeroTraceModel):
    """All normalised FIRMS detections known to this local data store."""

    updated_at: UtcTimestamp
    ingestion_run_ids: list[str] = Field(default_factory=list)
    detections: list[FireDetection]


class TemporalAlignmentSlot(AeroTraceModel):
    """One hourly alignment bin with explicit presence/absence counts.

    Missing values are represented by empty lists and counts, never by
    invented numeric placeholders.
    """

    timestamp: UtcTimestamp
    station_ids_with_valid_pm25: list[str] = Field(default_factory=list)
    pm25_observation_ids: list[str] = Field(default_factory=list)
    pm25_invalid_or_missing_observation_ids: list[str] = Field(default_factory=list)
    pm25_valid_station_count: int = 0
    era5_grid_cells_with_any_valid_variable: int = 0
    era5_expected_grid_cells: int = 0
    fire_detection_ids: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class InvestigationDataset(AeroTraceModel):
    """Structured, reproducible input dataset for deterministic analysis."""

    dataset_id: str
    region: str
    bbox: BoundingBox
    start_time: UtcTimestamp
    end_time: UtcTimestamp
    generated_at: UtcTimestamp
    sources_requested: list[str]
    source_status: dict[str, str] = Field(default_factory=dict)
    source_notes: dict[str, list[str]] = Field(default_factory=dict)
    ingestion_run_ids: list[str] = Field(default_factory=list)
    station_ids: list[str] = Field(default_factory=list)
    air_quality_observations: list[Observation] = Field(default_factory=list)
    meteorological_observations: list[MeteorologicalObservation] = Field(default_factory=list)
    fire_detections: list[FireDetection] = Field(default_factory=list)
    coverage: dict[str, DataCoverage] = Field(default_factory=dict)
    data_freshness: DataFreshness
    temporal_alignment: list[TemporalAlignmentSlot] = Field(default_factory=list)
    provenance: Provenance
    limitations: list[str] = Field(default_factory=list)
