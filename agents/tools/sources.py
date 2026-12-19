"""Trusted, pre-ingested inputs. These are never model-callable arguments."""

from datetime import timedelta
from typing import Annotated, Literal, Self

from pydantic import Field, JsonValue, model_validator

from ..common import (
    BoundingBox, Contract, Count, Identifier, Location, Observation, SourceProvenance,
    StationId, Text, TimeRange, Timestamp,
)
from ..sensor_integrity_gate import GatePolicy
from ..workflow import InvestigationContext


class Series(Contract):
    """One preselected stream. Invalid raw rows are assessed by the gate."""

    window: TimeRange
    observations: list[Observation | dict[str, object]]
    expected_records: Count | None = None
    policy: GatePolicy = Field(default_factory=GatePolicy)
    model_run_id: Identifier | None = None
    speed_series: Identifier | None = None


class FireDetection(Location):
    detection_id: Identifier
    source_record_id: Identifier
    instrument: Text
    product: Text
    timestamp: Timestamp
    confidence: Text | float | None
    quality_indicator: Text | None = None
    fire_radiative_power_mw: Annotated[float, Field(ge=0)] | None = None

    @model_validator(mode="after")
    def quality_available(self) -> Self:
        if self.confidence is None and self.quality_indicator is None:
            raise ValueError("FIRMS confidence or quality indicator required")
        return self


class FireBatch(Contract):
    """Coverage is supplied for the trusted investigation window and bounds."""

    coverage: Literal["complete", "partial", "missing", "unavailable"]
    detections: list[FireDetection] = Field(default_factory=list)
    provenance: SourceProvenance | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.coverage in ("complete", "partial"):
            if "detections" not in self.model_fields_set:
                raise ValueError("covered queries must supply an explicit detection list")
            if not self.provenance or not self.provenance.source_record_id:
                raise ValueError("a covered query requires a source manifest reference")
        elif self.detections:
            raise ValueError("no detections allowed without coverage")
        for field in ("detection_id", "source_record_id"):
            if len({getattr(d, field) for d in self.detections}) != len(self.detections):
                raise ValueError("duplicate detection reference")
        return self


class Receptor(Location):
    station_id: StationId | None = None
    start_time: Timestamp
    height_agl_m: Annotated[float, Field(ge=0)]
    height_reference: Literal["AGL"]


class Point(Location):
    timestamp: Timestamp
    height_agl_m: Annotated[float, Field(ge=0)]
    pressure_hpa: Annotated[float, Field(gt=0)] | None


class Model(Contract):
    name: Literal["NOAA HYSPLIT"]
    version: Text


class Meteorology(Contract):
    dataset: Text
    source: Text
    spatial_resolution: Text
    temporal_resolution: Text
    archive_or_forecast: Literal["archive", "forecast"]
    model_run_time: Timestamp | None


class Configuration(Contract):
    control_file: Text
    setup_cfg: Text
    options: dict[str, JsonValue]


class Request(Contract):
    method: Text
    endpoint: Text
    api_version: Text
    request_id: Identifier
    submitted_at: Timestamp
    completed_at: Timestamp


class Artifact(Contract):
    name: Text
    storage_ref: Text
    checksum_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")


class TrajectoryProvenance(Contract):
    ingestion_run_id: Identifier
    retrieved_at: Timestamp
    processing_version: Text
    use_agreement: Text
    raw_artifacts: list[Artifact] = Field(min_length=1)


class Trajectory(Contract):
    """Supported subset of DATA_SCHEMA §3.5: AGL coordinates only."""

    trajectory_id: str = Field(pattern=r"^traj_\S+$")
    model: Model
    direction: Literal["forward", "backward"]
    start: Receptor
    duration_hours: int = Field(gt=0)
    output_interval_minutes: int = Field(gt=0)
    vertical_motion_method: Text
    meteorology: Meteorology
    configuration: Configuration
    request: Request
    provenance: TrajectoryProvenance
    points: list[Point] = Field(min_length=1)
    limitations: list[Text]

    @model_validator(mode="after")
    def times(self) -> Self:
        if not self.request.submitted_at <= self.request.completed_at <= self.provenance.retrieved_at:
            raise ValueError("inconsistent HYSPLIT execution timestamps")
        sign = 1 if self.direction == "forward" else -1
        previous = None
        for point in self.points:
            offset = sign * (point.timestamp - self.start.start_time)
            if not 0 <= offset.total_seconds() <= self.duration_hours * 3600:
                raise ValueError("point outside trajectory")
            if previous is not None and offset <= previous:
                raise ValueError("unordered trajectory points")
            if offset == timedelta(0) and (
                point.latitude, point.longitude, point.height_agl_m
            ) != (self.start.latitude, self.start.longitude, self.start.height_agl_m):
                raise ValueError("trajectory start mismatch")
            previous = offset
        return self


class ToolContext(InvestigationContext):
    """Application-supplied snapshot; computed_at is the trusted run timestamp."""

    computed_at: Timestamp
    window: TimeRange
    bounds: BoundingBox
    series: dict[Identifier, Series] = Field(default_factory=dict)
    fires: FireBatch | None = None
    trajectories: list[Trajectory] | None = None

    @model_validator(mode="after")
    def scoped(self) -> Self:
        for batch in self.series.values():
            if (batch.window.start_time < self.window.start_time
                    or batch.window.end_time > self.window.end_time):
                raise ValueError("series outside investigation window")
        paths = self.trajectories or []
        if len({t.trajectory_id for t in paths}) != len(paths):
            raise ValueError("duplicate trajectory ID")
        return self

    def contains(self, location: Location) -> bool:
        box = self.bounds
        lon = location.longitude
        inside = (box.west <= lon <= box.east if box.west <= box.east
                  else lon >= box.west or lon <= box.east)
        return inside and box.south <= location.latitude <= box.north
