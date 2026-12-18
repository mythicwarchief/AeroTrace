"""Investigation evidence records and deterministic metric result schemas.

Structured values remain separate from interpretation.  Every evidence record
and computed metric carries input references, time window, spatial scope,
calculation method, limitations and provenance.
"""

from __future__ import annotations

from typing import Any, Literal, Union

from pydantic import Field, model_validator

from .models import (
    AeroTraceModel,
    DataCoverage,
    DataFreshness,
    QualityStatus,
    UtcTimestamp,
    ValueNature,
)
from .spatial import BoundingBox
from .temporal import TimeWindow


class TimeInterval(AeroTraceModel):
    start_time: UtcTimestamp | None = None
    end_time: UtcTimestamp | None = None


class SpatialScope(AeroTraceModel):
    """Geographic scope of an evidence record or metric."""

    scope_type: Literal["bounding_box", "grid_cell", "station", "region", "point"]
    west: float | None = None
    south: float | None = None
    east: float | None = None
    north: float | None = None
    station_ids: list[str] = Field(default_factory=list)
    grid_cell_ids: list[str] = Field(default_factory=list)
    description: str | None = None


class EvidenceQuality(AeroTraceModel):
    status: QualityStatus = "valid"
    flags: list[str] = Field(default_factory=list)


class StructuredValue(AeroTraceModel):
    """One computed numeric value referenced by an :class:`EvidenceRecord`."""

    field: str
    value: float | int | None
    unit: str | None
    value_nature: ValueNature = "derived"
    computation_method: str
    computation_version: str = "1.1"
    time_interval: TimeInterval | None = None
    source_observation_ids: list[str] = Field(default_factory=list)
    source_meteorological_observation_ids: list[str] = Field(default_factory=list)
    source_model_run_ids: list[str] = Field(default_factory=list)
    source_trajectory_ids: list[str] = Field(default_factory=list)
    source_fire_detection_ids: list[str] = Field(default_factory=list)
    source_satellite_product_ids: list[str] = Field(default_factory=list)
    source_metadata_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _require_source_reference(self) -> "StructuredValue":
        references = (
            self.source_observation_ids
            or self.source_meteorological_observation_ids
            or self.source_model_run_ids
            or self.source_trajectory_ids
            or self.source_fire_detection_ids
            or self.source_satellite_product_ids
            or self.source_metadata_refs
        )
        if not references:
            raise ValueError("a structured value requires at least one source reference")
        if self.unit is None and self.value is not None:
            raise ValueError("non-null structured values must state units explicitly")
        return self


class EvidenceProvenance(AeroTraceModel):
    tool_name: str
    tool_version: str = "1.1"
    computed_at: UtcTimestamp
    ingestion_run_ids: list[str] = Field(default_factory=list)
    processing_version: str = "1.1"
    source_datasets: list[str] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)


class EvidenceRecord(AeroTraceModel):
    """Canonical evidence record following DATA_SCHEMA section 6."""

    evidence_id: str
    evidence_type: str
    source: str
    description: str
    timestamp_start: UtcTimestamp
    timestamp_end: UtcTimestamp
    geographic_scope: SpatialScope
    observation_ids: list[str] = Field(default_factory=list)
    meteorological_observation_ids: list[str] = Field(default_factory=list)
    trajectory_ids: list[str] = Field(default_factory=list)
    fire_detection_ids: list[str] = Field(default_factory=list)
    satellite_product_ids: list[str] = Field(default_factory=list)
    model_run_ids: list[str] = Field(default_factory=list)
    structured_values: list[StructuredValue] = Field(default_factory=list)
    interpretation: str
    quality: EvidenceQuality = Field(default_factory=EvidenceQuality)
    limitations: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    provenance: EvidenceProvenance


MetricScalar = Union[float, int, str, bool, None]


class TimeSeriesPoint(AeroTraceModel):
    timestamp: UtcTimestamp
    value: float | int | None
    input_references: list[str] = Field(default_factory=list)


class AnalysisMetric(AeroTraceModel):
    """One deterministic analysis result with full evidentiary metadata."""

    metric_id: str
    metric_name: str
    value: MetricScalar = None
    unit: str | None = None
    time_window: TimeWindow
    spatial_scope: SpatialScope
    input_references: list[str] = Field(default_factory=list)
    calculation_method: str
    method_version: str = "1.1"
    missing_data_limitations: list[str] = Field(default_factory=list)
    provenance: EvidenceProvenance
    evidence_id: str
    series: list[TimeSeriesPoint] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


class DetectedEpisode(AeroTraceModel):
    """One contiguous PM2.5 screening episode defined by a documented rule."""

    episode_id: str
    pollutant: str = "PM2.5"
    start_time: UtcTimestamp
    end_time: UtcTimestamp
    duration_hours: int
    threshold_value: float
    threshold_unit: str
    minimum_affected_stations: int
    affected_station_ids: list[str] = Field(default_factory=list)
    observation_ids: list[str] = Field(default_factory=list)
    peak_hourly_station_count: int
    peak_hourly_mean_ugm3: float | None = None
    severity: None = None
    evidence_id: str


class HypothesisEvidenceSummary(AeroTraceModel):
    """Deterministic summary of available evidence for a competing source.

    No calibrated confidence or unapproved scoring rubric is invented; source
    attribution remains ``inconclusive`` unless supported by complete evidence.
    """

    hypothesis_id: str
    name: str
    outcome: Literal["supported", "partially_supported", "unsupported", "inconclusive"] = "inconclusive"
    confidence: None = None
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradictory_evidence_ids: list[str] = Field(default_factory=list)
    context_evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    rationale: str
    limitations: list[str] = Field(default_factory=list)


class AnalysisResult(AeroTraceModel):
    """Persisted deterministic forensic analysis result."""

    analysis_id: str
    dataset_id: str
    region: str
    bbox: BoundingBox
    start_time: UtcTimestamp
    end_time: UtcTimestamp
    generated_at: UtcTimestamp
    analysis_version: str = "1.1"
    source_references: list[str] = Field(default_factory=list)
    metrics: list[AnalysisMetric] = Field(default_factory=list)
    episodes: list[DetectedEpisode] = Field(default_factory=list)
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    hypothesis_evidence_summaries: list[HypothesisEvidenceSummary] = Field(default_factory=list)
    data_coverage: dict[str, DataCoverage] = Field(default_factory=dict)
    data_freshness: DataFreshness
    limitations: list[str] = Field(default_factory=list)
    provenance: EvidenceProvenance
