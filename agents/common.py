"""Shared v1.1 wire types and environmental input records."""

import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, JsonValue, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


def _utc(value: object) -> datetime:
    if isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?Z", value
    ):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError("expected a UTC datetime or ISO 8601 timestamp ending in Z")
    return value.astimezone(UTC)


Timestamp = Annotated[datetime, BeforeValidator(_utc)]
Text = Annotated[str, Field(pattern=r"\S")]
Identifier = Annotated[str, Field(pattern=r"^\S+$")]
StationId = Annotated[str, Field(pattern=r"^station_\S+$")]
ObservationId = Annotated[str, Field(pattern=r"^obs_\S+$")]
EpisodeId = Annotated[str, Field(pattern=r"^episode_\S+$")]
InvestigationId = Annotated[str, Field(pattern=r"^inv_\S+$")]
ClaimId = Annotated[str, Field(pattern=r"^claim_\S+$")]
EvidenceId = Annotated[str, Field(pattern=r"^evidence_\S+$")]
HypothesisId = Annotated[str, Field(pattern=r"^hyp_\S+$")]
Count = Annotated[int, Field(ge=0)]
Fraction = Annotated[float, Field(ge=0, le=1)]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
WorkflowStatus = Literal["queued", "running", "completed", "failed"]


class TimeRange(Contract):
    start_time: Timestamp
    end_time: Timestamp

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.start_time >= self.end_time:
            raise ValueError("expected a nonempty [start_time, end_time) interval")
        return self


class Location(Contract):
    latitude: Latitude
    longitude: Longitude


class BoundingBox(Contract):
    type: Literal["bounding_box"]
    west: Longitude
    south: Latitude
    east: Longitude
    north: Latitude

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.south > self.north:
            raise ValueError("south must not exceed north")
        return self


class Quality(Contract):
    status: Literal["valid", "missing", "suspect", "invalid", "unverified"]
    flags: list[Literal[
        "missing_source_record", "missing_value", "negative_value", "impossible_value",
        "out_of_range", "repeated_value", "duplicate_record", "incomplete_averaging_window",
        "timestamp_ambiguous", "timestamp_out_of_order", "unit_missing", "unit_inconsistent",
        "unit_converted", "below_detection_limit", "above_measurement_range",
        "station_metadata_mismatch", "source_flagged",
    ]]


class ObservationQuality(Quality):
    source_quality_flags: list[JsonValue]


class SourceProvenance(Contract):
    dataset: Text
    source_record_id: Identifier | None
    ingestion_run_id: Identifier
    retrieved_at: Timestamp
    processing_version: Text
    source_url: Text | None = None
    licence: Text


class Observation(Contract):
    """Canonical input; preserve absent records separately from received nulls."""

    observation_id: ObservationId
    source: Text
    provider: Text
    source_station_id: Identifier | None
    station_id: StationId | None = None
    timestamp: Timestamp
    timestamp_semantics: Literal["instantaneous", "period_start", "period_end", "period_mean", "unknown"]
    location: Location | None = None
    variable: Text
    value: float | None
    unit: Text | None
    original_value: float | None
    original_unit: Text | None
    averaging_duration_seconds: Annotated[int, Field(gt=0)] | None
    quality: ObservationQuality
    provenance: SourceProvenance

    @model_validator(mode="after")
    def consistent_measurement(self) -> Self:
        if self.source_station_id is not None and self.station_id is None:
            raise ValueError("source station requires a canonical station ID")
        if self.station_id is not None and self.location is None:
            raise ValueError("station location required")
        missing = self.quality.status == "missing"
        absent = self.provenance.source_record_id is None
        flags = set(self.quality.flags)
        if (self.value is None) != missing or (self.original_value is None) != missing:
            raise ValueError("both values must be null exactly when missing")
        if absent and not missing:
            raise ValueError("received records require a source record ID")
        if ("missing_source_record" in flags) != absent or (
            "missing_value" in flags
        ) != (missing and not absent):
            raise ValueError("missing flags disagree with source record identity")
        if self.unit is None or self.original_unit is None:
            if "unit_missing" not in flags or self.quality.status == "valid":
                raise ValueError("unavailable units must be flagged and cannot be valid")
        return self


class CoverageCounts(Contract):
    expected_records: Count | None
    observed_records: Count | None
    missing_records: Count | None
    completeness: Fraction | None

    @model_validator(mode="after")
    def consistent_counts(self) -> Self:
        expected, observed = self.expected_records, self.observed_records
        if expected is not None and observed is not None:
            if observed > expected or self.missing_records not in (None, expected - observed):
                raise ValueError("inconsistent record counts")
        if not expected or observed is None:
            if self.completeness is not None:
                raise ValueError("completeness unknown without counts and positive denominator")
        elif self.completeness != observed / expected:
            raise ValueError("completeness must equal observed / expected")
        return self


class Gap(TimeRange):
    missing_records: Count | None
    reason: Literal["source_missing", "quality_rejected", "not_ingested", "unknown"]


class Coverage(CoverageCounts):
    requested_start: Timestamp
    requested_end: Timestamp
    available_start: Timestamp | None
    available_end: Timestamp | None
    gaps: list[Gap]
    variables: dict[Text, CoverageCounts]

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.requested_start >= self.requested_end:
            raise ValueError("invalid requested interval")
        if self.available_start and self.available_end and self.available_start > self.available_end:
            raise ValueError("invalid available interval")
        return self


class Freshness(Contract):
    source_latest_observation_at: Timestamp | None
    last_ingested_at: Timestamp | None
    last_verified_at: Timestamp | None
    freshness_status: Literal["fresh", "stale", "unknown", "not_applicable"]
    staleness_seconds: Count | None
    notes: list[Text]
