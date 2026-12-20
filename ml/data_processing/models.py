"""Canonical Pydantic data models for AeroTrace data processing.

These models mirror ``docs/DATA_SCHEMA.md`` (version 1.1) and are shared by the
ingestion pipeline and the FastAPI backend so that persisted data and API
responses use a single representation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer

PROCESSING_VERSION = "1.1"
API_VERSION = "v1"
CONTRACT_VERSION = "1.1"


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    """Validate that a datetime is timezone-aware and convert it to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware (UTC)")
    return value.astimezone(timezone.utc)


def format_utc(value: datetime) -> str:
    """Format a datetime as UTC ISO 8601 with a trailing ``Z``."""
    value = value.astimezone(timezone.utc)
    if value.microsecond:
        return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


UtcTimestamp = Annotated[
    datetime,
    AfterValidator(ensure_utc),
    PlainSerializer(format_utc, return_type=str),
]


class AeroTraceModel(BaseModel):
    """Base model with strict field handling."""

    model_config = ConfigDict(extra="forbid")


QualityStatus = Literal["valid", "missing", "suspect", "invalid", "unverified"]
TimestampSemantics = Literal[
    "instantaneous", "period_start", "period_end", "period_mean", "unknown"
]
# Distinguishes direct measurements, reanalysis/model outputs, derived
# calculations and interpretations. Never collapse these categories.
ValueNature = Literal["observed", "reanalysed", "derived", "inferred"]
AggregationMode = Literal["raw", "hourly"]
JobType = Literal["discover", "measurements", "era5", "firms", "atmospheric"]
JobStatus = Literal["queued", "running", "completed", "failed"]
InvestigationStatus = Literal["queued", "running", "completed", "failed"]
FreshnessStatus = Literal["fresh", "stale", "unknown", "not_applicable"]
GapReason = Literal["source_missing", "quality_rejected", "not_ingested", "unknown"]


class Quality(AeroTraceModel):
    status: QualityStatus
    flags: list[str] = Field(default_factory=list)
    source_quality_flags: list[str] = Field(default_factory=list)


class Provenance(AeroTraceModel):
    dataset: str
    source_record_id: str | None
    ingestion_run_id: str
    retrieved_at: UtcTimestamp
    processing_version: str = PROCESSING_VERSION
    source_url: str | None = None
    licence: str | None = None
    source_parameter_name: str | None = None
    source_local_timestamp: str | None = None
    source_timezone: str | None = None


class Location(AeroTraceModel):
    latitude: float
    longitude: float


class Observation(AeroTraceModel):
    observation_id: str
    data_nature: ValueNature = "observed"
    source: str
    provider: str
    source_station_id: str | None
    station_id: str
    timestamp: UtcTimestamp
    timestamp_semantics: TimestampSemantics
    location: Location | None = None
    variable: str
    value: float | None
    unit: str | None
    original_value: float | None
    original_unit: str | None
    averaging_duration_seconds: int | None
    # Explicit source aggregation label: ``hourly`` for OpenAQ ``/hours``
    # aggregates, ``raw`` for individual ``/measurements`` records and
    # ``null`` when unknown or not applicable.  This complements rather than
    # replaces ``timestamp_semantics`` and ``averaging_duration_seconds``.
    aggregation: AggregationMode | None = None
    quality: Quality
    provenance: Provenance
    # Full source coverage/summary objects are retained when the upstream
    # record supplies them (for example OpenAQ hourly aggregates).  The
    # canonical quality status still uses the derived coverage percentage.
    source_coverage: dict[str, Any] | None = None
    source_summary: dict[str, Any] | None = None


class Sensor(AeroTraceModel):
    sensor_id: str
    station_id: str
    source_sensor_id: str
    provider: str
    parameter: str
    original_unit: str | None = None
    unit: str | None = None
    averaging_duration_seconds: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CoverageGap(AeroTraceModel):
    start_time: UtcTimestamp
    end_time: UtcTimestamp
    missing_records: int
    reason: GapReason


class VariableCoverage(AeroTraceModel):
    expected_records: int | None = None
    observed_records: int = 0
    missing_records: int | None = None
    completeness: float | None = None


class DataCoverage(AeroTraceModel):
    requested_start: UtcTimestamp | None = None
    requested_end: UtcTimestamp | None = None
    available_start: UtcTimestamp | None = None
    available_end: UtcTimestamp | None = None
    expected_records: int | None = None
    observed_records: int = 0
    missing_records: int | None = None
    completeness: float | None = None
    gaps: list[CoverageGap] = Field(default_factory=list)
    variables: dict[str, VariableCoverage] = Field(default_factory=dict)


class DataFreshness(AeroTraceModel):
    source_latest_observation_at: UtcTimestamp | None = None
    last_ingested_at: UtcTimestamp | None = None
    last_verified_at: UtcTimestamp | None = None
    freshness_status: FreshnessStatus = "unknown"
    staleness_seconds: int | None = None
    notes: list[str] = Field(default_factory=list)


class Station(AeroTraceModel):
    station_id: str
    name: str
    region: str
    source: str
    provider: str
    source_station_id: str
    location: Location
    variables: list[str] = Field(default_factory=list)
    data_coverage: DataCoverage = Field(default_factory=DataCoverage)
    data_freshness: DataFreshness = Field(default_factory=DataFreshness)
    metadata: dict[str, Any] = Field(default_factory=dict)


class StationCatalogue(AeroTraceModel):
    region: str
    updated_at: UtcTimestamp
    run_id: str
    stations: list[Station]
    sensors: list[Sensor]


class ObservationStoreFile(AeroTraceModel):
    station_id: str
    updated_at: UtcTimestamp
    ingestion_run_ids: list[str] = Field(default_factory=list)
    observations: list[Observation]


class IngestionJobError(AeroTraceModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None


class IngestionJob(AeroTraceModel):
    job_id: str
    job_type: JobType
    status: JobStatus
    created_at: UtcTimestamp
    started_at: UtcTimestamp | None = None
    completed_at: UtcTimestamp | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: IngestionJobError | None = None


class InvestigationJobError(AeroTraceModel):
    """Structured failure detail persisted with an investigation job."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None


class InvestigationJob(AeroTraceModel):
    """Persisted orchestration state for one asynchronous investigation.

    Deliberately separate from :class:`IngestionJob`: investigations run the
    agent pipeline against an existing persisted analysis result and store an
    approved report separately from this job resource.
    """

    investigation_id: str
    analysis_id: str
    dataset_id: str
    episode_id: str
    status: InvestigationStatus
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
    started_at: UtcTimestamp | None = None
    completed_at: UtcTimestamp | None = None
    investigation_scope: dict[str, Any] | None = None
    error: InvestigationJobError | None = None
