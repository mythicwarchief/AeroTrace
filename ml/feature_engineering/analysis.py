"""Deterministic forensic analysis engine.

Every computed metric is derived reproducibly from validated input records and
is returned with units, UTC time window, spatial scope, input references,
calculation method, missing-data limitations and provenance.  Diagnostics never
convert co-occurrence, proximity or meteorological conditions into a causal or
source-contribution claim.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from ml.data_processing.environmental import (
    FireDetection,
    InvestigationDataset,
    MeteorologicalObservation,
)
from ml.data_processing.evidence import (
    AnalysisMetric,
    AnalysisResult,
    DetectedEpisode,
    EvidenceProvenance,
    EvidenceQuality,
    EvidenceRecord,
    HypothesisEvidenceSummary,
    SpatialScope,
    StructuredValue,
    TimeInterval,
    TimeSeriesPoint,
)
from ml.data_processing.models import Observation, format_utc, utc_now
from ml.data_processing.spatial import haversine_distance_km
from ml.data_processing.storage import DataPaths, read_json, write_json_atomic
from ml.data_processing.temporal import TimeWindow, floor_to_hour

ANALYSIS_VERSION = "1.1"
TOOL_VERSION = "1.1"
SOURCE_DATASET_NAMES: dict[str, str] = {
    "openaq": "openaq-v3",
    "era5": "reanalysis-era5-single-levels",
    "firms": "nasa-firms",
}
SOURCE_ORDER: tuple[str, ...] = ("openaq", "era5", "firms")


def _source_available(dataset: InvestigationDataset, source: str) -> bool:
    """Return whether ``source`` was requested and is available locally."""
    return (
        source in dataset.sources_requested
        and dataset.source_status.get(source) == "available"
    )


def _contributing_source_datasets(dataset: InvestigationDataset) -> list[str]:
    """List datasets that actually contributed requested and available records.

    A source that was not requested, or was requested but unavailable/failed,
    is not a contributing source and is therefore omitted.  Per-source status
    remains available in ``InvestigationDataset.source_status``.
    """
    return [
        SOURCE_DATASET_NAMES[source]
        for source in SOURCE_ORDER
        if _source_available(dataset, source)
    ]


def _source_availability_clause(dataset: InvestigationDataset, source: str) -> str:
    """Describe why a source is not available without implying observations exist."""
    label = {
        "openaq": "OpenAQ",
        "era5": "ERA5",
        "firms": "NASA FIRMS",
    }.get(source, source)
    status = dataset.source_status.get(source)
    if source not in dataset.sources_requested or status == "not_requested":
        return f"{label} was not requested for this investigation dataset"
    if status == "failed":
        return f"{label} ingestion failed for this investigation dataset"
    return f"{label} was unavailable locally for this investigation dataset"


def _not_requested_suffix(dataset: InvestigationDataset, source: str) -> str:
    """Return an explicit suffix only when ``source`` was not requested."""
    status = dataset.source_status.get(source)
    if source not in dataset.sources_requested or status == "not_requested":
        return " (source was not requested)"
    return ""



@dataclass(frozen=True)
class AnalysisConfig:
    """Documented, configurable screening parameters for deterministic diagnostics."""

    pm25_episode_threshold_ugm3: float = 60.0
    min_affected_stations: int = 1
    low_wind_threshold_ms: float = 2.0
    shallow_boundary_layer_threshold_m: float = 500.0
    fire_proximity_radius_km: float = 100.0

    def validate(self) -> None:
        if self.pm25_episode_threshold_ugm3 <= 0:
            raise ValueError("pm25_episode_threshold_ugm3 must be positive")
        if self.min_affected_stations < 1:
            raise ValueError("min_affected_stations must be at least 1")
        if self.low_wind_threshold_ms < 0:
            raise ValueError("low_wind_threshold_ms must be non-negative")
        if self.shallow_boundary_layer_threshold_m < 0:
            raise ValueError("shallow_boundary_layer_threshold_m must be non-negative")
        if self.fire_proximity_radius_km < 0:
            raise ValueError("fire_proximity_radius_km must be non-negative")

    def to_parameters(self) -> dict[str, Any]:
        return {
            "pm25_episode_threshold_ugm3": self.pm25_episode_threshold_ugm3,
            "pm25_episode_threshold_documentation": (
                "Default 60 ug/m3 is the CPCB 24-hour PM2.5 standard used here only as a "
                "configurable hourly screening threshold, not as a regulatory compliance "
                "determination or severity label."
            ),
            "min_affected_stations": self.min_affected_stations,
            "low_wind_threshold_ms": self.low_wind_threshold_ms,
            "low_wind_threshold_documentation": (
                "Configurable operational screening parameter for low wind conditions; "
                "not a universal scientific or regulatory threshold."
            ),
            "shallow_boundary_layer_threshold_m": self.shallow_boundary_layer_threshold_m,
            "shallow_boundary_layer_threshold_documentation": (
                "Configurable operational screening parameter for shallow boundary layers; "
                "not a universal scientific or regulatory threshold."
            ),
            "fire_proximity_radius_km": self.fire_proximity_radius_km,
            "fire_proximity_radius_documentation": (
                "Configurable screening radius only; it is not a smoke transport or "
                "dispersion model and does not establish source contribution."
            ),
        }


@dataclass(frozen=True)
class _MetricSpec:
    metric_name: str
    value: float | int | None
    unit: str
    method: str
    key: str
    spatial_scope: SpatialScope
    input_references: Sequence[str]
    limitations: Sequence[str]
    source: str
    evidence_type: str
    description: str
    interpretation: str
    observation_ids: Sequence[str] = ()
    meteorological_observation_ids: Sequence[str] = ()
    fire_detection_ids: Sequence[str] = ()
    source_metadata_refs: Sequence[str] = ()
    series: Sequence[TimeSeriesPoint] = ()
    details: Mapping[str, Any] | None = None


class _AnalysisBuilder:
    def __init__(self, dataset: InvestigationDataset, config: AnalysisConfig, analysis_id: str, generated_at: datetime) -> None:
        self.dataset = dataset
        self.config = config
        self.analysis_id = analysis_id
        self.generated_at = generated_at
        self.window = TimeWindow(start_time=dataset.start_time, end_time=dataset.end_time)
        self.metrics: list[AnalysisMetric] = []
        self.evidence: list[EvidenceRecord] = []
        self.evidence_ids_by_name: dict[str, list[str]] = {}

    def _ids(self, spec: _MetricSpec) -> tuple[str, str]:
        digest_source = f"{self.dataset.dataset_id}|{spec.metric_name}|{spec.key}|{','.join(spec.spatial_scope.station_ids)}"
        digest = hashlib.sha256(digest_source.encode("utf-8")).hexdigest()[:16]
        return f"metric_{digest}", f"evidence_{digest}"

    @staticmethod
    def _safe_value(value: Any) -> Any:
        if isinstance(value, bool) or value is None:
            return value
        if isinstance(value, (int, float)):
            number = float(value)
            if not math.isfinite(number):
                return None
            return value
        return value

    def add(self, spec: _MetricSpec) -> str:
        metric_id, evidence_id = self._ids(spec)
        safe_value = self._safe_value(spec.value)
        limitations = list(spec.limitations) or [
            "No missing-data limitations were identified for the available input records; "
            "results remain limited to the stated window and spatial scope."
        ]
        provenance = EvidenceProvenance(
            tool_name="aerotrace_deterministic_forensics",
            tool_version=TOOL_VERSION,
            computed_at=self.generated_at,
            ingestion_run_ids=list(self.dataset.ingestion_run_ids),
            processing_version=ANALYSIS_VERSION,
            source_datasets=self._source_datasets(spec.source),
            parameters=self.config.to_parameters(),
        )
        metric = AnalysisMetric(
            metric_id=metric_id,
            metric_name=spec.metric_name,
            value=safe_value,
            unit=spec.unit,
            time_window=self.window,
            spatial_scope=spec.spatial_scope,
            input_references=list(dict.fromkeys(spec.input_references)),
            calculation_method=spec.method,
            method_version=TOOL_VERSION,
            missing_data_limitations=limitations,
            provenance=provenance,
            evidence_id=evidence_id,
            series=list(spec.series),
            details=dict(spec.details or {}),
        )
        structured_values: list[StructuredValue] = []
        if safe_value is not None and isinstance(safe_value, (int, float)) and not isinstance(safe_value, bool):
            metadata_refs = list(spec.source_metadata_refs)
            if not (
                spec.observation_ids
                or spec.meteorological_observation_ids
                or spec.fire_detection_ids
                or metadata_refs
            ):
                metadata_refs = [f"dataset:{self.dataset.dataset_id}"]
            structured_values.append(
                StructuredValue(
                    field=spec.metric_name,
                    value=safe_value,
                    unit=spec.unit,
                    value_nature="derived",
                    computation_method=spec.method,
                    computation_version=TOOL_VERSION,
                    time_interval=TimeInterval(
                        start_time=self.window.start_time, end_time=self.window.end_time
                    ),
                    source_observation_ids=list(dict.fromkeys(spec.observation_ids)),
                    source_meteorological_observation_ids=list(
                        dict.fromkeys(spec.meteorological_observation_ids)
                    ),
                    source_fire_detection_ids=list(dict.fromkeys(spec.fire_detection_ids)),
                    source_metadata_refs=list(dict.fromkeys(metadata_refs)),
                )
            )
        evidence = EvidenceRecord(
            evidence_id=evidence_id,
            evidence_type=spec.evidence_type,
            source=spec.source,
            description=spec.description,
            timestamp_start=self.dataset.start_time,
            timestamp_end=self.dataset.end_time,
            geographic_scope=spec.spatial_scope,
            observation_ids=list(dict.fromkeys(spec.observation_ids)),
            meteorological_observation_ids=list(
                dict.fromkeys(spec.meteorological_observation_ids)
            ),
            fire_detection_ids=list(dict.fromkeys(spec.fire_detection_ids)),
            structured_values=structured_values,
            interpretation=spec.interpretation,
            quality=EvidenceQuality(
                status="missing" if safe_value is None else "valid",
                flags=[] if safe_value is not None else ["missing_source_data"],
            ),
            limitations=limitations,
            provenance=provenance,
        )
        self.metrics.append(metric)
        self.evidence.append(evidence)
        self.evidence_ids_by_name.setdefault(spec.metric_name, []).append(evidence_id)
        return evidence_id

    def evidence_ids_for(self, *metric_names: str) -> list[str]:
        ids: list[str] = []
        for metric_name in metric_names:
            for evidence_id in self.evidence_ids_by_name.get(metric_name, []):
                if evidence_id not in ids:
                    ids.append(evidence_id)
        return ids

    @staticmethod
    def _source_datasets(source: str) -> list[str]:
        mapping = {
            "OpenAQ": ["openaq-v3"],
            "ERA5": ["reanalysis-era5-single-levels"],
            "NASA FIRMS": ["nasa-firms"],
            "AeroTrace deterministic analysis": ["openaq-v3", "reanalysis-era5-single-levels", "nasa-firms"],
        }
        return mapping.get(source, [source])


def _linear_slope(points: Sequence[tuple[float, float]]) -> float | None:
    if len(points) < 2:
        return None
    x_mean = sum(item[0] for item in points) / len(points)
    y_mean = sum(item[1] for item in points) / len(points)
    denominator = sum((item[0] - x_mean) ** 2 for item in points)
    if denominator <= 0:
        return None
    numerator = sum((item[0] - x_mean) * (item[1] - y_mean) for item in points)
    return numerator / denominator


def _mean(values: Sequence[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def _direction_from_uv(u: float, v: float) -> float | None:
    """Meteorological direction FROM which wind blows, clockwise from north."""
    speed = math.hypot(u, v)
    if speed <= 0:
        return None
    return (math.degrees(math.atan2(u, v)) + 180.0) % 360.0


def _is_pm25_variable(name: str) -> bool:
    return name.strip().lower() in {"pm2.5", "pm25"}


def _valid_pm25(dataset: InvestigationDataset) -> tuple[list[Observation], int]:
    candidates = [
        item
        for item in dataset.air_quality_observations
        if _is_pm25_variable(item.variable)
    ]
    valid = [
        item
        for item in candidates
        if item.quality.status == "valid"
        and item.value is not None
        and math.isfinite(float(item.value))
    ]
    return valid, len(candidates) - len(valid)


def _station_hour_values(observations: Sequence[Observation]) -> dict[datetime, dict[str, list[Observation]]]:
    grouped: dict[datetime, dict[str, list[Observation]]] = {}
    for observation in observations:
        hour = floor_to_hour(observation.timestamp)
        grouped.setdefault(hour, {}).setdefault(observation.station_id, []).append(observation)
    return grouped


def _station_hour_mean(records: Sequence[Observation]) -> float:
    values = [float(item.value) for item in records if item.value is not None]
    return sum(values) / len(values)


def _pm25_scope(dataset: InvestigationDataset, station_ids: Sequence[str]) -> SpatialScope:
    return SpatialScope(
        scope_type="bounding_box",
        west=dataset.bbox.west,
        south=dataset.bbox.south,
        east=dataset.bbox.east,
        north=dataset.bbox.north,
        station_ids=list(station_ids),
    )


def _station_scope(dataset: InvestigationDataset, station_id: str, observations: Sequence[Observation]) -> SpatialScope:
    location = next(
        (item.location for item in observations if item.station_id == station_id and item.location is not None),
        None,
    )
    return SpatialScope(
        scope_type="station",
        west=location.longitude if location else None,
        south=location.latitude if location else None,
        east=location.longitude if location else None,
        north=location.latitude if location else None,
        station_ids=[station_id],
        description=f"Ground station {station_id}",
    )


def _met_scope(dataset: InvestigationDataset, grid_cell_ids: Sequence[str]) -> SpatialScope:
    return SpatialScope(
        scope_type="bounding_box",
        west=dataset.bbox.west,
        south=dataset.bbox.south,
        east=dataset.bbox.east,
        north=dataset.bbox.north,
        grid_cell_ids=list(grid_cell_ids),
    )


def _pm25_analysis(
    builder: _AnalysisBuilder,
    dataset: InvestigationDataset,
    config: AnalysisConfig,
) -> dict[str, Any]:
    valid_pm25, excluded_count = _valid_pm25(dataset)
    pm25_source_available = (
        "openaq" in dataset.sources_requested
        and dataset.source_status.get("openaq") == "available"
    )
    coverage = dataset.coverage.get("openaq_pm25")
    coverage_completeness = coverage.completeness if coverage is not None else None
    pm25_ids = [item.observation_id for item in valid_pm25]
    scope = _pm25_scope(dataset, sorted({item.station_id for item in valid_pm25}))
    limitations: list[str] = []
    if not pm25_source_available:
        limitations.append("OpenAQ/PM2.5 source is unavailable; PM2.5 diagnostics cannot be evaluated.")
    elif not valid_pm25:
        limitations.append("No valid PM2.5 observations are available in the requested window.")
    if excluded_count:
        limitations.append(
            f"{excluded_count} PM2.5 observation(s) in the window were missing, suspect or invalid "
            "and were excluded from deterministic calculations without imputation."
        )

    builder.add(
        _MetricSpec(
            metric_name="pm25_data_completeness",
            value=coverage_completeness,
            unit="fraction",
            method=(
                "Valid station-hour PM2.5 observations divided by expected station-hours "
                "(UTC hours in window multiplied by stations with records); missing hours are not imputed."
            ),
            key="region",
            spatial_scope=scope,
            input_references=pm25_ids,
            limitations=limitations
            + ["Expected station-hours count stations with at least one PM2.5 record in the window."],
            source="OpenAQ",
            evidence_type="coverage_report",
            description="PM2.5 station-hour completeness for the requested region and UTC window.",
            interpretation=(
                "Completeness describes data availability only; it is not an air-quality or "
                "source-attribution measure."
            ),
            observation_ids=pm25_ids,
            source_metadata_refs=[f"dataset:{dataset.dataset_id}"],
        )
    )

    by_hour = _station_hour_values(valid_pm25)
    hourly_regional: list[tuple[datetime, float, list[str]]] = []
    for hour in sorted(by_hour):
        station_means: list[float] = []
        hour_ids: list[str] = []
        for station_id in sorted(by_hour[hour]):
            records = by_hour[hour][station_id]
            station_means.append(_station_hour_mean(records))
            hour_ids.extend(item.observation_id for item in records)
        if station_means:
            hourly_regional.append((hour, sum(station_means) / len(station_means), hour_ids))

    # Episodes: contiguous hourly buckets with enough affected stations.
    affected_by_hour: dict[datetime, dict[str, list[Observation]]] = {}
    for hour, stations in by_hour.items():
        affected: dict[str, list[Observation]] = {}
        for station_id, records in stations.items():
            if _station_hour_mean(records) >= config.pm25_episode_threshold_ugm3:
                affected[station_id] = records
        if len(affected) >= config.min_affected_stations:
            affected_by_hour[hour] = affected

    episodes: list[DetectedEpisode] = []
    episode_runs: list[list[datetime]] = []
    for hour in sorted(affected_by_hour):
        if episode_runs and hour == episode_runs[-1][-1] + timedelta(hours=1):
            episode_runs[-1].append(hour)
        else:
            episode_runs.append([hour])
    for run in episode_runs:
        run_start = run[0]
        run_end = min(run[-1] + timedelta(hours=1), dataset.end_time)
        affected_station_ids: set[str] = set()
        observation_ids: list[str] = []
        peak_station_count = 0
        peak_mean: float | None = None
        for hour in run:
            affected = affected_by_hour[hour]
            affected_station_ids.update(affected)
            peak_station_count = max(peak_station_count, len(affected))
            station_means = [_station_hour_mean(records) for records in affected.values()]
            hour_mean = sum(station_means) / len(station_means)
            if peak_mean is None or hour_mean > peak_mean:
                peak_mean = hour_mean
            for station_id in sorted(affected):
                observation_ids.extend(
                    item.observation_id for item in affected[station_id]
                )
        episode_digest = hashlib.sha256(
            f"{dataset.dataset_id}|pm25_episode|{format_utc(run_start)}|{format_utc(run_end)}".encode("utf-8")
        ).hexdigest()[:16]
        episode_id = f"episode_{episode_digest}"
        # Create the metric/evidence pair first to obtain its canonical evidence ID.
        evidence_id = builder.add(
            _MetricSpec(
                metric_name="pm25_screening_episode",
                value=float(len(run)),
                unit="hours",
                method=(
                    "Contiguous UTC hourly buckets where the mean of valid PM2.5 observations per "
                    "station is >= the configured screening threshold at >= the configured minimum "
                    "number of stations; no gaps are bridged and no values are imputed."
                ),
                key=episode_id,
                spatial_scope=_pm25_scope(dataset, sorted(affected_station_ids)),
                input_references=list(dict.fromkeys(observation_ids)),
                limitations=[
                    f"Configured PM2.5 screening threshold: {config.pm25_episode_threshold_ugm3:g} ug/m3 "
                    f"at >= {config.min_affected_stations} station(s).",
                    "Hourly screening episodes are not regulatory compliance determinations or "
                    "severity classifications; severity is intentionally null.",
                ]
                + (
                    ["No valid PM2.5 observations were available for episode screening."]
                    if not valid_pm25
                    else []
                ),
                source="OpenAQ",
                evidence_type="pm25_episode_detection",
                description=f"Detected PM2.5 screening episode {episode_id}.",
                interpretation=(
                    "The episode identifies sustained threshold exceedance in available station "
                    "observations; it does not identify the pollution source."
                ),
                observation_ids=observation_ids,
                series=[
                    TimeSeriesPoint(
                        timestamp=hour,
                        value=_mean([_station_hour_mean(records) for records in affected_by_hour[hour].values()]),
                        input_references=[
                            item.observation_id
                            for records in affected_by_hour[hour].values()
                            for item in records
                        ],
                    )
                    for hour in run
                ],
                details={
                    "episode_id": episode_id,
                    "start_time": format_utc(run_start),
                    "end_time": format_utc(run_end),
                    "duration_hours": len(run),
                    "threshold_value": config.pm25_episode_threshold_ugm3,
                    "threshold_unit": "ug/m3",
                    "minimum_affected_stations": config.min_affected_stations,
                    "affected_station_ids": sorted(affected_station_ids),
                    "peak_hourly_station_count": peak_station_count,
                    "peak_hourly_mean_ugm3": peak_mean,
                },
            )
        )
        episodes.append(
            DetectedEpisode(
                episode_id=episode_id,
                pollutant="PM2.5",
                start_time=run_start,
                end_time=run_end,
                duration_hours=len(run),
                threshold_value=config.pm25_episode_threshold_ugm3,
                threshold_unit="ug/m3",
                minimum_affected_stations=config.min_affected_stations,
                affected_station_ids=sorted(affected_station_ids),
                observation_ids=list(dict.fromkeys(observation_ids)),
                peak_hourly_station_count=peak_station_count,
                peak_hourly_mean_ugm3=peak_mean,
                severity=None,
                evidence_id=evidence_id,
            )
        )

    episode_count_value: int | None
    if not valid_pm25:
        episode_count_value = None
    else:
        episode_count_value = len(episodes)
    builder.add(
        _MetricSpec(
            metric_name="pm25_episode_count",
            value=episode_count_value,
            unit="episodes",
            method=(
                "Count of contiguous PM2.5 screening episodes using the documented configurable "
                "threshold and minimum affected-station rule."
            ),
            key="region",
            spatial_scope=scope,
            input_references=pm25_ids,
            limitations=limitations,
            source="OpenAQ",
            evidence_type="pm25_episode_summary",
            description="Number of detected PM2.5 screening episodes in the window.",
            interpretation=(
                "Counts describe threshold screening under the stated rule and do not assign "
                "severity, source attribution or causation."
            ),
            observation_ids=[
                obs_id for episode in episodes for obs_id in episode.observation_ids
            ]
            or pm25_ids,
            details={
                "episode_ids": [episode.episode_id for episode in episodes],
                "threshold_value": config.pm25_episode_threshold_ugm3,
                "threshold_unit": "ug/m3",
                "minimum_affected_stations": config.min_affected_stations,
            },
        )
    )

    # Regional temporal trend and series.
    trend_points = [
        ((hour - floor_to_hour(dataset.start_time)).total_seconds() / 3600.0, value)
        for hour, value, _ids in hourly_regional
    ]
    slope = _linear_slope(trend_points)
    series = [
        TimeSeriesPoint(timestamp=hour, value=value, input_references=ids)
        for hour, value, ids in hourly_regional
    ]
    trend_limitations = list(limitations)
    if len(hourly_regional) < 2:
        trend_limitations.append(
            "Fewer than two hourly regional means are available; linear trend cannot be estimated."
        )
    builder.add(
        _MetricSpec(
            metric_name="pm25_regional_linear_trend",
            value=slope,
            unit="ug/m3/h",
            method=(
                "Ordinary least squares slope of available hourly regional means (unweighted mean "
                "of station-hour means) against elapsed UTC hours; missing hours are excluded, "
                "not interpolated."
            ),
            key="region",
            spatial_scope=scope,
            input_references=pm25_ids,
            limitations=trend_limitations,
            source="OpenAQ",
            evidence_type="pm25_temporal_trend",
            description="Linear temporal trend in regional hourly PM2.5 during the window.",
            interpretation=(
                "A descriptive trend summarises temporal co-variation in available observations; "
                "it is not a causal estimate."
            ),
            observation_ids=pm25_ids,
            series=series,
            details={"hourly_mean_count": len(hourly_regional)},
        )
    )

    regional_mean = _mean([value for _hour, value, _ids in hourly_regional])
    peak_point = max(hourly_regional, key=lambda item: (item[1], item[0]), default=None)
    builder.add(
        _MetricSpec(
            metric_name="pm25_regional_mean_hourly",
            value=regional_mean,
            unit="ug/m3",
            method=(
                "Unweighted arithmetic mean of available hourly regional means; hours without "
                "valid observations are excluded rather than imputed."
            ),
            key="region",
            spatial_scope=scope,
            input_references=pm25_ids,
            limitations=limitations,
            source="OpenAQ",
            evidence_type="pm25_summary",
            description="Mean regional hourly PM2.5 over available hours in the window.",
            interpretation="Descriptive summary of available observations; no source attribution.",
            observation_ids=pm25_ids,
            series=series,
            details={
                "available_hours": len(hourly_regional),
                "peak_hourly_mean_ugm3": peak_point[1] if peak_point else None,
                "peak_hour": format_utc(peak_point[0]) if peak_point else None,
            },
        )
    )

    # Per-station temporal trends.
    station_ids = sorted({item.station_id for item in valid_pm25})
    for station_id in station_ids:
        station_observations = [item for item in valid_pm25 if item.station_id == station_id]
        station_by_hour = _station_hour_values(station_observations)
        station_series = [
            (
                hour,
                _station_hour_mean(station_by_hour[hour][station_id]),
                [item.observation_id for item in station_by_hour[hour][station_id]],
            )
            for hour in sorted(station_by_hour)
        ]
        station_points = [
            ((hour - floor_to_hour(dataset.start_time)).total_seconds() / 3600.0, value)
            for hour, value, _ids in station_series
        ]
        station_slope = _linear_slope(station_points)
        station_limitations = [
            "Station trend requires at least two available hourly station means; missing hours are excluded."
        ]
        if len(station_points) < 2:
            station_limitations.append(
                f"Station {station_id} has fewer than two hourly means; trend is null."
            )
        builder.add(
            _MetricSpec(
                metric_name="station_pm25_linear_trend",
                value=station_slope,
                unit="ug/m3/h",
                method=(
                    "Ordinary least squares slope of mean valid PM2.5 per UTC hour for one "
                    "station against elapsed hours; missing hours excluded."
                ),
                key=station_id,
                spatial_scope=_station_scope(dataset, station_id, station_observations),
                input_references=[item.observation_id for item in station_observations],
                limitations=station_limitations,
                source="OpenAQ",
                evidence_type="pm25_temporal_trend",
                description=f"Linear temporal PM2.5 trend for station {station_id}.",
                interpretation="Descriptive station-level trend; not a causal or source-contribution estimate.",
                observation_ids=[item.observation_id for item in station_observations],
                series=[
                    TimeSeriesPoint(timestamp=hour, value=value, input_references=ids)
                    for hour, value, ids in station_series
                ],
                details={
                    "station_id": station_id,
                    "hourly_mean_count": len(station_points),
                },
            )
        )

    return {
        "valid_observations": valid_pm25,
        "episodes": episodes,
        "by_hour": by_hour,
        "excluded_count": excluded_count,
        "source_available": pm25_source_available,
    }


def _era5_analysis(
    builder: _AnalysisBuilder,
    dataset: InvestigationDataset,
    config: AnalysisConfig,
) -> dict[str, Any]:
    era5_available = (
        "era5" in dataset.sources_requested
        and dataset.source_status.get("era5") == "available"
    )
    meteorology = list(dataset.meteorological_observations)
    valid_met = [
        item
        for item in meteorology
        if item.quality.status == "valid"
        and item.value is not None
        and math.isfinite(float(item.value))
    ]
    met_ids = [item.meteorological_observation_id for item in valid_met]
    grid_cell_ids = sorted({item.grid_cell.grid_cell_id for item in valid_met})
    scope = _met_scope(dataset, grid_cell_ids)
    coverage = dataset.coverage.get("era5")
    completeness = coverage.completeness if coverage is not None else None
    base_limitations: list[str] = []
    if not era5_available:
        base_limitations.append("ERA5 source is unavailable; meteorological diagnostics cannot be evaluated.")
    elif not valid_met:
        base_limitations.append("No valid ERA5 observations are available in the requested window.")

    builder.add(
        _MetricSpec(
            metric_name="era5_data_completeness",
            value=completeness,
            unit="fraction",
            method=(
                "Valid ERA5 grid-cell-hour variable values divided by expected grid-cell-hours "
                "over the requested UTC window; missing grid values are excluded."
            ),
            key="region",
            spatial_scope=scope,
            input_references=met_ids,
            limitations=base_limitations
            + ["ERA5 completeness covers requested hourly grid values returned by CDS."],
            source="ERA5",
            evidence_type="coverage_report",
            description="ERA5 hourly grid completeness for the requested window.",
            interpretation=(
                "ERA5 is reanalysis output, not direct station observation; completeness describes "
                "grid availability only."
            ),
            meteorological_observation_ids=met_ids,
            source_metadata_refs=[f"dataset:{dataset.dataset_id}"],
        )
    )

    # Wind speed/direction from paired u10/v10 values.
    by_key: dict[tuple[datetime, float, float], dict[str, MeteorologicalObservation]] = {}
    wind_inputs = [
        item
        for item in valid_met
        if item.variable in {"wind_u_10m", "wind_v_10m"}
    ]
    for item in wind_inputs:
        key = (item.timestamp, item.grid_cell.latitude, item.grid_cell.longitude)
        by_key.setdefault(key, {})[item.variable] = item

    wind_pairs: dict[tuple[datetime, float, float], dict[str, Any]] = {}
    missing_uv_by_time: set[datetime] = set()
    for key, variables in by_key.items():
        u_obs = variables.get("wind_u_10m")
        v_obs = variables.get("wind_v_10m")
        if u_obs is None or v_obs is None or u_obs.value is None or v_obs.value is None:
            missing_uv_by_time.add(key[0])
            continue
        u_value = float(u_obs.value)
        v_value = float(v_obs.value)
        speed = math.hypot(u_value, v_value)
        wind_pairs[key] = {
            "u": u_value,
            "v": v_value,
            "speed": speed,
            "direction": _direction_from_uv(u_value, v_value),
            "ids": [u_obs.meteorological_observation_id, v_obs.meteorological_observation_id],
            "u_id": u_obs.meteorological_observation_id,
            "v_id": v_obs.meteorological_observation_id,
            "u_obs": u_obs,
            "v_obs": v_obs,
        }
    paired_ids = sorted(
        {obs_id for info in wind_pairs.values() for obs_id in info["ids"]}
    )
    wind_limitations = list(base_limitations)
    if not wind_pairs and valid_met:
        wind_limitations.append(
            "No complete valid ERA5 u10/v10 pair exists at the same grid cell and UTC time; "
            "wind metrics are null rather than inferred."
        )
    if missing_uv_by_time:
        wind_limitations.append(
            f"{len(missing_uv_by_time)} time/grid combination(s) lacked one or both valid wind components."
        )

    hourly_vectors: dict[datetime, list[dict[str, Any]]] = {}
    for (timestamp, _lat, _lon), info in wind_pairs.items():
        hourly_vectors.setdefault(timestamp, []).append(info)
    wind_speed_series: list[TimeSeriesPoint] = []
    wind_direction_series: list[TimeSeriesPoint] = []
    sum_u = 0.0
    sum_v = 0.0
    hourly_speeds: list[float] = []
    for timestamp in sorted(hourly_vectors):
        infos = hourly_vectors[timestamp]
        mean_u = sum(info["u"] for info in infos) / len(infos)
        mean_v = sum(info["v"] for info in infos) / len(infos)
        hourly_speed = math.hypot(mean_u, mean_v)
        hourly_direction = _direction_from_uv(mean_u, mean_v)
        sum_u += mean_u
        sum_v += mean_v
        hourly_speeds.append(hourly_speed)
        refs = sorted({obs_id for info in infos for obs_id in info["ids"]})
        wind_speed_series.append(
            TimeSeriesPoint(timestamp=timestamp, value=hourly_speed, input_references=refs)
        )
        wind_direction_series.append(
            TimeSeriesPoint(timestamp=timestamp, value=hourly_direction, input_references=refs)
        )
    mean_wind_speed = _mean(hourly_speeds)
    mean_wind_direction = _direction_from_uv(sum_u, sum_v) if hourly_vectors else None

    builder.add(
        _MetricSpec(
            metric_name="era5_mean_wind_speed",
            value=mean_wind_speed,
            unit="m/s",
            method=(
                "For each UTC hour, valid ERA5 10m u/v pairs are averaged across grid cells into a "
                "regional mean vector; hourly vector speed = sqrt(u_mean^2 + v_mean^2); reported "
                "value is the arithmetic mean of available hourly vector speeds."
            ),
            key="region",
            spatial_scope=scope,
            input_references=paired_ids,
            limitations=wind_limitations,
            source="ERA5",
            evidence_type="meteorological_diagnostic",
            description="Hourly regional mean ERA5 10m wind speed derived from u/v components.",
            interpretation=(
                "ERA5 reanalysis wind describes modelled near-surface flow, not a direct station "
                "observation or a source attribution."
            ),
            meteorological_observation_ids=paired_ids,
            series=wind_speed_series,
            details={
                "hourly_vector_count": len(hourly_speeds),
                "wind_pair_count": len(wind_pairs),
                "unit_vector_convention": "u eastward, v northward",
            },
        )
    )
    builder.add(
        _MetricSpec(
            metric_name="era5_mean_wind_direction",
            value=mean_wind_direction,
            unit="degrees_from_north",
            method=(
                "Vector sum of available hourly regional mean (u,v) vectors; meteorological "
                "direction FROM which wind blows = (atan2(u_sum, v_sum) in degrees + 180) mod 360."
            ),
            key="region",
            spatial_scope=scope,
            input_references=paired_ids,
            limitations=wind_limitations
            + ["Direction is undefined for a zero-speed vector and remains null in that case."],
            source="ERA5",
            evidence_type="meteorological_diagnostic",
            description="Mean ERA5 10m wind direction from u/v components.",
            interpretation=(
                "Direction describes modelled near-surface flow; it alone does not establish "
                "transport of pollution from any particular source region."
            ),
            meteorological_observation_ids=paired_ids,
            series=wind_direction_series,
            details={
                "hourly_vector_count": len(hourly_vectors),
                "wind_pair_count": len(wind_pairs),
                "direction_convention": "meteorological direction FROM, degrees clockwise from true north (0-360)",
            },
        )
    )

    # Boundary-layer height analysis.
    blh_observations = [
        item for item in valid_met if item.variable == "boundary_layer_height"
    ]
    blh_ids = [item.meteorological_observation_id for item in blh_observations]
    blh_values = [float(item.value) for item in blh_observations if item.value is not None]
    blh_limitations = list(base_limitations)
    if not blh_values and valid_met:
        blh_limitations.append(
            "No valid ERA5 boundary_layer_height values are available in the requested window."
        )
    hourly_blh: dict[datetime, list[float]] = {}
    for item in blh_observations:
        hourly_blh.setdefault(floor_to_hour(item.timestamp), []).append(float(item.value))
    blh_series = [
        TimeSeriesPoint(
            timestamp=hour,
            value=_mean(values),
            input_references=[
                item.meteorological_observation_id
                for item in blh_observations
                if floor_to_hour(item.timestamp) == hour
            ],
        )
        for hour, values in sorted(hourly_blh.items())
        if values
    ]
    builder.add(
        _MetricSpec(
            metric_name="boundary_layer_height_mean",
            value=_mean(blh_values),
            unit="m",
            method=(
                "Unweighted arithmetic mean of valid ERA5 boundary_layer_height grid values in "
                "the requested UTC window; missing grid values excluded."
            ),
            key="region",
            spatial_scope=scope,
            input_references=blh_ids,
            limitations=blh_limitations,
            source="ERA5",
            evidence_type="meteorological_diagnostic",
            description="Mean ERA5 boundary-layer height over the requested window.",
            interpretation=(
                "Boundary-layer height is a modelled reanalysis diagnostic of vertical mixing "
                "conditions; it does not by itself establish pollution accumulation or causation."
            ),
            meteorological_observation_ids=blh_ids,
            series=blh_series,
            details={"valid_grid_value_count": len(blh_values)},
        )
    )
    builder.add(
        _MetricSpec(
            metric_name="boundary_layer_height_min",
            value=min(blh_values) if blh_values else None,
            unit="m",
            method="Minimum of valid ERA5 boundary_layer_height grid values in the window.",
            key="region",
            spatial_scope=scope,
            input_references=blh_ids,
            limitations=blh_limitations,
            source="ERA5",
            evidence_type="meteorological_diagnostic",
            description="Minimum ERA5 boundary-layer height over the requested window.",
            interpretation="Descriptive minimum of modelled boundary-layer height; no causal claim.",
            meteorological_observation_ids=blh_ids,
            details={"valid_grid_value_count": len(blh_values)},
        )
    )
    builder.add(
        _MetricSpec(
            metric_name="boundary_layer_height_max",
            value=max(blh_values) if blh_values else None,
            unit="m",
            method="Maximum of valid ERA5 boundary_layer_height grid values in the window.",
            key="region",
            spatial_scope=scope,
            input_references=blh_ids,
            limitations=blh_limitations,
            source="ERA5",
            evidence_type="meteorological_diagnostic",
            description="Maximum ERA5 boundary-layer height over the requested window.",
            interpretation="Descriptive maximum of modelled boundary-layer height; no causal claim.",
            meteorological_observation_ids=blh_ids,
            details={"valid_grid_value_count": len(blh_values)},
        )
    )

    # Stagnation indicators: threshold-free ventilation plus documented screening fractions.
    blh_by_key: dict[tuple[datetime, float, float], MeteorologicalObservation] = {
        (item.timestamp, item.grid_cell.latitude, item.grid_cell.longitude): item
        for item in blh_observations
    }
    paired_cell_values: list[tuple[float, float, float, list[str]]] = []
    for key, info in sorted(wind_pairs.items()):
        blh_obs = blh_by_key.get(key)
        if blh_obs is None or blh_obs.value is None:
            continue
        blh_value = float(blh_obs.value)
        ventilation = float(info["speed"]) * blh_value
        paired_cell_values.append(
            (
                float(info["speed"]),
                blh_value,
                ventilation,
                [*info["ids"], blh_obs.meteorological_observation_id],
            )
        )
    all_paired_ids = sorted(
        {obs_id for _s, _b, _v, ids in paired_cell_values for obs_id in ids}
    )
    low_wind_fraction: float | None = None
    if wind_pairs:
        low_wind_fraction = sum(
            1
            for info in wind_pairs.values()
            if float(info["speed"]) < config.low_wind_threshold_ms
        ) / len(wind_pairs)
    shallow_blh_fraction: float | None = None
    if blh_observations:
        shallow_blh_fraction = sum(
            1
            for item in blh_observations
            if item.value is not None and float(item.value) < config.shallow_boundary_layer_threshold_m
        ) / len(blh_observations)
    cooccurrence_fraction: float | None = None
    if paired_cell_values:
        cooccurrence_fraction = sum(
            1
            for speed, blh_value, _vent, _ids in paired_cell_values
            if speed < config.low_wind_threshold_ms
            and blh_value < config.shallow_boundary_layer_threshold_m
        ) / len(paired_cell_values)
    ventilation_values = [item[2] for item in paired_cell_values]
    stagnation_limitations = list(base_limitations) + [
        "Stagnation indicators are deterministic meteorological screening diagnostics using "
        "configurable thresholds; they are not a formal stagnation index or source attribution."
    ]
    builder.add(
        _MetricSpec(
            metric_name="ventilation_coefficient_mean",
            value=_mean(ventilation_values),
            unit="m2/s",
            method=(
                "Mean of ERA5 cell-time ventilation coefficient = 10m wind speed (from u/v pair) "
                "multiplied by boundary-layer height at the same grid cell and UTC time."
            ),
            key="region",
            spatial_scope=scope,
            input_references=all_paired_ids,
            limitations=stagnation_limitations
            + (
                ["No matching valid wind and boundary-layer-height grid pairs were available."]
                if not paired_cell_values and valid_met
                else []
            ),
            source="ERA5",
            evidence_type="stagnation_indicator",
            description="Mean ventilation coefficient from ERA5 wind and boundary-layer height.",
            interpretation=(
                "Ventilation coefficient is a continuous meteorological indicator of dispersion "
                "potential; it is not a measurement of emissions or source contribution."
            ),
            meteorological_observation_ids=all_paired_ids,
            details={
                "paired_grid_time_count": len(paired_cell_values),
                "min_m2_per_s": min(ventilation_values) if ventilation_values else None,
                "max_m2_per_s": max(ventilation_values) if ventilation_values else None,
            },
        )
    )
    builder.add(
        _MetricSpec(
            metric_name="stagnation_low_wind_fraction",
            value=low_wind_fraction,
            unit="fraction",
            method=(
                f"Fraction of valid ERA5 wind grid-time pairs with speed < "
                f"{config.low_wind_threshold_ms:g} m/s (configurable screening threshold)."
            ),
            key="region",
            spatial_scope=scope,
            input_references=paired_ids,
            limitations=stagnation_limitations
            + (
                ["No valid ERA5 wind vector pairs were available."]
                if not wind_pairs and valid_met
                else []
            ),
            source="ERA5",
            evidence_type="stagnation_indicator",
            description="Fraction of ERA5 wind pairs below the configured low-wind threshold.",
            interpretation="Low-wind fraction is a meteorological screening indicator, not proof of stagnation or pollution accumulation.",
            meteorological_observation_ids=paired_ids,
            details={
                "threshold_ms": config.low_wind_threshold_ms,
                "numerator": sum(
                    1 for info in wind_pairs.values() if float(info["speed"]) < config.low_wind_threshold_ms
                )
                if wind_pairs
                else None,
                "denominator": len(wind_pairs) if wind_pairs else None,
            },
        )
    )
    builder.add(
        _MetricSpec(
            metric_name="stagnation_shallow_boundary_layer_fraction",
            value=shallow_blh_fraction,
            unit="fraction",
            method=(
                f"Fraction of valid ERA5 boundary-layer-height grid values < "
                f"{config.shallow_boundary_layer_threshold_m:g} m (configurable screening threshold)."
            ),
            key="region",
            spatial_scope=scope,
            input_references=blh_ids,
            limitations=stagnation_limitations
            + (
                ["No valid ERA5 boundary-layer-height values were available."]
                if not blh_observations and valid_met
                else []
            ),
            source="ERA5",
            evidence_type="stagnation_indicator",
            description="Fraction of ERA5 boundary-layer-height values below the configured shallow-layer threshold.",
            interpretation="Shallow boundary-layer fraction is a meteorological screening indicator, not proof of pollution accumulation.",
            meteorological_observation_ids=blh_ids,
            details={
                "threshold_m": config.shallow_boundary_layer_threshold_m,
                "numerator": sum(
                    1
                    for item in blh_observations
                    if item.value is not None
                    and float(item.value) < config.shallow_boundary_layer_threshold_m
                )
                if blh_observations
                else None,
                "denominator": len(blh_observations) if blh_observations else None,
            },
        )
    )
    builder.add(
        _MetricSpec(
            metric_name="stagnation_cooccurrence_fraction",
            value=cooccurrence_fraction,
            unit="fraction",
            method=(
                "Fraction of matched ERA5 grid-cell/time pairs where wind speed < "
                f"{config.low_wind_threshold_ms:g} m/s AND boundary-layer height < "
                f"{config.shallow_boundary_layer_threshold_m:g} m (configurable screening thresholds)."
            ),
            key="region",
            spatial_scope=scope,
            input_references=all_paired_ids,
            limitations=stagnation_limitations
            + (
                ["No matched valid wind and boundary-layer-height grid pairs were available."]
                if not paired_cell_values and valid_met
                else []
            ),
            source="ERA5",
            evidence_type="stagnation_indicator",
            description="Co-occurrence fraction of low modelled wind and shallow modelled boundary layer.",
            interpretation="Co-occurrence is a meteorological diagnostic only and does not attribute observed PM2.5 to a source.",
            meteorological_observation_ids=all_paired_ids,
            details={
                "low_wind_threshold_ms": config.low_wind_threshold_ms,
                "shallow_boundary_layer_threshold_m": config.shallow_boundary_layer_threshold_m,
                "numerator": sum(
                    1
                    for speed, blh_value, _vent, _ids in paired_cell_values
                    if speed < config.low_wind_threshold_ms
                    and blh_value < config.shallow_boundary_layer_threshold_m
                )
                if paired_cell_values
                else None,
                "denominator": len(paired_cell_values) if paired_cell_values else None,
            },
        )
    )

    return {
        "wind_pairs": wind_pairs,
        "blh_observations": blh_observations,
        "valid_met": valid_met,
        "source_available": era5_available,
    }


def _fire_analysis(
    builder: _AnalysisBuilder,
    dataset: InvestigationDataset,
    config: AnalysisConfig,
    pm25_context: Mapping[str, Any],
) -> None:
    firms_available = (
        "firms" in dataset.sources_requested
        and dataset.source_status.get("firms") == "available"
    )
    detections = list(dataset.fire_detections)
    detection_ids = [item.fire_detection_id for item in detections]
    scope = _pm25_scope(dataset, dataset.station_ids)
    base_limitations: list[str] = []
    if not firms_available:
        base_limitations.append(
            "NASA FIRMS source is unavailable; fire diagnostics are null and absence of detections "
            "cannot be inferred."
        )

    builder.add(
        _MetricSpec(
            metric_name="fire_detection_count",
            value=len(detections) if firms_available else None,
            unit="detections",
            method=(
                "Count of normalised NASA FIRMS active-fire detections in the requested UTC window "
                "and bounding box across requested products."
            ),
            key="region",
            spatial_scope=scope,
            input_references=detection_ids,
            limitations=base_limitations
            + [
                "FIRMS detections are satellite-observed thermal anomalies; product coverage, cloud, "
                "overpass timing and detection confidence vary."
            ],
            source="NASA FIRMS",
            evidence_type="fire_detection_summary",
            description="Number of NASA FIRMS active-fire detections in the window.",
            interpretation=(
                "A detection count describes observed thermal anomalies only; it does not establish "
                "smoke transport, PM2.5 contribution or causation."
            ),
            fire_detection_ids=detection_ids,
            source_metadata_refs=[f"dataset:{dataset.dataset_id}"],
            details={"products": sorted({item.product for item in detections})},
        )
    )

    # Station locations from valid PM2.5 observations (fallback to all PM observations).
    station_locations: dict[str, tuple[float, float]] = {}
    for observation in dataset.air_quality_observations:
        if not _is_pm25_variable(observation.variable) or observation.location is None:
            continue
        station_locations.setdefault(
            observation.station_id,
            (observation.location.latitude, observation.location.longitude),
        )
    station_ids = sorted(station_locations)

    per_detection_nearest: dict[str, tuple[float, str | None]] = {}
    for detection in detections:
        if detection.location is None:
            continue
        nearest_distance: float | None = None
        nearest_station: str | None = None
        for station_id in station_ids:
            lat, lon = station_locations[station_id]
            distance = haversine_distance_km(
                detection.location.latitude,
                detection.location.longitude,
                lat,
                lon,
            )
            if nearest_distance is None or distance < nearest_distance:
                nearest_distance = distance
                nearest_station = station_id
        if nearest_distance is not None:
            per_detection_nearest[detection.fire_detection_id] = (
                nearest_distance,
                nearest_station,
            )

    proximity_limitations = list(base_limitations)
    if firms_available and not station_locations:
        proximity_limitations.append(
            "No PM2.5 station coordinates are available; fire-to-station proximity cannot be computed."
        )
    elif firms_available and detections and not per_detection_nearest:
        proximity_limitations.append("No FIRMS detection had usable coordinates.")
    elif firms_available and not detections:
        proximity_limitations.append("No FIRMS detections were present in the window; nearest distance is null.")
    nearest: tuple[float, str, str] | None = None
    for detection_id, (distance, station_id) in per_detection_nearest.items():
        if nearest is None or (distance, detection_id) < (nearest[0], nearest[1]):
            nearest = (distance, detection_id, station_id)
    nearest_value = nearest[0] if nearest is not None else None
    nearest_detection_id = nearest[1] if nearest is not None else None
    nearest_station_id = nearest[2] if nearest is not None else None
    within_radius_ids = [
        detection_id
        for detection_id, (distance, _station) in per_detection_nearest.items()
        if distance <= config.fire_proximity_radius_km
    ]
    within_radius_count: int | None
    if not firms_available or not station_locations:
        within_radius_count = None
    else:
        within_radius_count = len(within_radius_ids)

    builder.add(
        _MetricSpec(
            metric_name="fire_detection_nearest_station_distance_km",
            value=nearest_value,
            unit="km",
            method=(
                "Minimum great-circle (haversine) distance between any valid FIRMS detection and "
                "any PM2.5 station coordinate in the dataset."
            ),
            key="region",
            spatial_scope=scope,
            input_references=[detection_id for detection_id in per_detection_nearest],
            limitations=proximity_limitations,
            source="NASA FIRMS",
            evidence_type="fire_proximity_diagnostic",
            description="Nearest haversine distance from a FIRMS detection to a PM2.5 station.",
            interpretation=(
                "Proximity is geographic co-location only; it does not demonstrate smoke transport "
                "or PM2.5 contribution."
            ),
            fire_detection_ids=[detection_id for detection_id in per_detection_nearest],
            details={
                "nearest_detection_id": nearest_detection_id,
                "nearest_station_id": nearest_station_id,
                "pair_count": len(per_detection_nearest) * len(station_ids),
                "station_count": len(station_ids),
            },
        )
    )
    builder.add(
        _MetricSpec(
            metric_name="fire_detections_within_proximity_radius",
            value=within_radius_count,
            unit="detections",
            method=(
                "Count of FIRMS detections whose nearest PM2.5 station haversine distance is <= "
                f"the configured screening radius ({config.fire_proximity_radius_km:g} km)."
            ),
            key="region",
            spatial_scope=scope,
            input_references=sorted(within_radius_ids),
            limitations=proximity_limitations
            + [
                "Proximity radius is a configurable screening parameter, not a dispersion or smoke "
                "transport model."
            ],
            source="NASA FIRMS",
            evidence_type="fire_proximity_diagnostic",
            description="FIRMS detections within the configured screening radius of a PM2.5 station.",
            interpretation=(
                "Spatial proximity does not establish that smoke reached a station or contributed "
                "to surface PM2.5."
            ),
            fire_detection_ids=sorted(within_radius_ids),
            details={
                "radius_km": config.fire_proximity_radius_km,
                "detection_count": len(within_radius_ids),
                "station_count": len(station_ids),
            },
        )
    )

    episodes: list[DetectedEpisode] = pm25_context.get("episodes", [])
    pm25_source_available = bool(pm25_context.get("source_available"))
    overlap_limitations = list(base_limitations)
    if not pm25_source_available:
        overlap_limitations.append(
            "PM2.5 source is unavailable; temporal overlap with detected episodes cannot be evaluated."
        )
    elif not pm25_context.get("valid_observations"):
        overlap_limitations.append(
            "No valid PM2.5 observations are available; episode overlap cannot be evaluated."
        )
    overlap_ids: list[str] = []
    overlapping_episode_ids: list[str] = []
    if firms_available and pm25_context.get("valid_observations"):
        for detection in detections:
            for episode in episodes:
                if episode.start_time <= detection.timestamp < episode.end_time:
                    overlap_ids.append(detection.fire_detection_id)
                    if episode.episode_id not in overlapping_episode_ids:
                        overlapping_episode_ids.append(episode.episode_id)
                    break
    overlap_count: int | None
    if not firms_available or not pm25_context.get("valid_observations"):
        overlap_count = None
    else:
        overlap_count = len(dict.fromkeys(overlap_ids))
    episode_obs_ids = [
        obs_id
        for episode in episodes
        for obs_id in episode.observation_ids
    ]
    builder.add(
        _MetricSpec(
            metric_name="fire_detection_episode_overlap_count",
            value=overlap_count,
            unit="detections",
            method=(
                "Count of FIRMS detections whose UTC acquisition timestamp falls within any "
                "detected PM2.5 screening episode interval."
            ),
            key="region",
            spatial_scope=scope,
            input_references=list(dict.fromkeys([*overlap_ids, *(ep.episode_id for ep in episodes)])),
            limitations=overlap_limitations
            + [
                "Temporal overlap does not establish that a fire emitted smoke reaching a station, "
                "that smoke was transported, or that it contributed to PM2.5."
            ],
            source="NASA FIRMS",
            evidence_type="fire_temporal_overlap_diagnostic",
            description="FIRMS detections overlapping detected PM2.5 screening episode intervals.",
            interpretation=(
                "Co-occurrence in time is reported as a diagnostic fact only and must not be read "
                "as causal attribution."
            ),
            observation_ids=episode_obs_ids,
            fire_detection_ids=sorted(dict.fromkeys(overlap_ids)),
            details={
                "overlapping_detection_ids": sorted(dict.fromkeys(overlap_ids)),
                "overlapping_episode_ids": overlapping_episode_ids,
                "episode_count": len(episodes),
                "note": "Temporal overlap is not evidence of source contribution.",
            },
        )
    )

    # Combined proximity and temporal overlap screening count.
    combined_count: int | None = None
    if firms_available and station_locations and pm25_context.get("valid_observations"):
        combined_ids = [
            detection_id
            for detection_id in overlap_ids
            if detection_id in per_detection_nearest
            and per_detection_nearest[detection_id][0] <= config.fire_proximity_radius_km
        ]
        combined_count = len(dict.fromkeys(combined_ids))
    else:
        combined_ids = []
    builder.add(
        _MetricSpec(
            metric_name="fire_detection_proximate_episode_overlap_count",
            value=combined_count,
            unit="detections",
            method=(
                "Count of FIRMS detections that both fall within a detected PM2.5 screening episode "
                "interval and lie within the configured screening radius of a PM2.5 station."
            ),
            key="region",
            spatial_scope=scope,
            input_references=sorted(dict.fromkeys(combined_ids)),
            limitations=overlap_limitations
            + proximity_limitations
            + [
                "Combined proximity/timing overlap is not a smoke transport model and does not "
                "establish PM2.5 source contribution."
            ],
            source="NASA FIRMS",
            evidence_type="fire_proximity_temporal_diagnostic",
            description="FIRMS detections that are both near a station and overlap a detected episode.",
            interpretation=(
                "This screening count only identifies spatio-temporal co-occurrence and cannot "
                "attribute PM2.5 to fires."
            ),
            observation_ids=episode_obs_ids,
            fire_detection_ids=sorted(dict.fromkeys(combined_ids)),
            details={
                "radius_km": config.fire_proximity_radius_km,
                "detection_ids": sorted(dict.fromkeys(combined_ids)),
                "note": "Spatio-temporal co-occurrence is not causal evidence.",
            },
        )
    )


def _hypothesis_summaries(
    builder: _AnalysisBuilder,
    dataset: InvestigationDataset,
) -> list[HypothesisEvidenceSummary]:
    def hypothesis_id(name: str) -> str:
        return "hyp_" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]

    accumulation_context = builder.evidence_ids_for(
        "pm25_data_completeness",
        "pm25_regional_mean_hourly",
        "pm25_screening_episode",
        "era5_mean_wind_speed",
        "boundary_layer_height_mean",
        "ventilation_coefficient_mean",
        "stagnation_low_wind_fraction",
        "stagnation_shallow_boundary_layer_fraction",
        "stagnation_cooccurrence_fraction",
    )
    transport_context = builder.evidence_ids_for(
        "era5_mean_wind_speed",
        "era5_mean_wind_direction",
        "ventilation_coefficient_mean",
        "pm25_regional_linear_trend",
    )
    fire_context = builder.evidence_ids_for(
        "fire_detection_count",
        "fire_detection_nearest_station_distance_km",
        "fire_detections_within_proximity_radius",
        "fire_detection_episode_overlap_count",
        "fire_detection_proximate_episode_overlap_count",
    )
    limitations = [
        "Outcome remains inconclusive because deterministic meteorology, PM2.5 and fire diagnostics "
        "do not by themselves establish source contribution.",
        "No calibrated probability is reported; confidence is null.",
    ]
    pm25_available = _source_available(dataset, "openaq")
    era5_available = _source_available(dataset, "era5")
    firms_available = _source_available(dataset, "firms")

    if pm25_available and era5_available:
        accumulation_rationale = (
            "PM2.5 metrics and ERA5 wind/boundary-layer/stagnation diagnostics are available as "
            "context where data exist, but deterministic co-occurrence with low ventilation does "
            "not establish that local emissions caused the observed episode."
        )
    elif pm25_available:
        accumulation_rationale = (
            "PM2.5 metrics are available as context where data exist, but "
            f"{_source_availability_clause(dataset, 'era5')}, so ERA5 wind, boundary-layer and "
            "stagnation diagnostics cannot be evaluated and local accumulation under stagnant "
            "meteorological conditions cannot be assessed from ERA5 evidence; deterministic "
            "PM2.5 patterns alone do not establish that local emissions caused the observed "
            "episode."
        )
    elif era5_available:
        accumulation_rationale = (
            f"{_source_availability_clause(dataset, 'openaq')}, so PM2.5 episode context is "
            "unavailable; ERA5 meteorological diagnostics alone cannot establish that local "
            "emissions caused an observed episode."
        )
    else:
        accumulation_rationale = (
            f"{_source_availability_clause(dataset, 'openaq')} and "
            f"{_source_availability_clause(dataset, 'era5')}; local accumulation under stagnant "
            "meteorological conditions cannot be evaluated from the available evidence."
        )

    if era5_available:
        transport_rationale = (
            "ERA5 wind speed and direction describe modelled near-surface flow, but without "
            "trajectory or upwind evidence they cannot establish that pollution was transported "
            "from a particular region."
        )
    else:
        transport_rationale = (
            f"{_source_availability_clause(dataset, 'era5')}, so ERA5 wind speed, direction and "
            "ventilation diagnostics cannot be evaluated; without trajectory or upwind evidence, "
            "regional advection or transport cannot be established from the available evidence."
        )

    if firms_available:
        fire_rationale = (
            "Where FIRMS detections are present, they indicate observed thermal anomalies; "
            "proximity and temporal overlap metrics describe co-occurrence only and do not "
            "establish smoke transport, surface PM2.5 contribution or causation."
        )
    else:
        fire_rationale = (
            f"{_source_availability_clause(dataset, 'firms')}, so fire detection evidence is "
            "unavailable and fire or biomass-burning smoke influence cannot be evaluated from "
            "FIRMS evidence. No fire detections are implied, and proximity or temporal overlap "
            "cannot be assessed."
        )
    return [
        HypothesisEvidenceSummary(
            hypothesis_id=hypothesis_id("local_accumulation_stagnation"),
            name="Local accumulation under stagnant meteorological conditions",
            outcome="inconclusive",
            confidence=None,
            context_evidence_ids=accumulation_context,
            missing_evidence=[
                "Local emissions inventory or activity data",
                "Source apportionment or chemical tracer measurements",
                "Complete station coverage for the window",
            ],
            rationale=accumulation_rationale,
            limitations=list(limitations),
        ),
        HypothesisEvidenceSummary(
            hypothesis_id=hypothesis_id("regional_advection_transport"),
            name="Regional advection or transport",
            outcome="inconclusive",
            confidence=None,
            context_evidence_ids=transport_context,
            missing_evidence=[
                "Modelled air-mass trajectories (for example approved HYSPLIT runs)",
                "Upwind/regional monitoring observations",
                "Source-region emissions and transport attribution analysis",
            ],
            rationale=transport_rationale,
            limitations=list(limitations)
            + ["Wind direction is a meteorological diagnostic, not a source attribution."],
        ),
        HypothesisEvidenceSummary(
            hypothesis_id=hypothesis_id("fire_smoke_influence"),
            name="Fire or biomass-burning smoke influence",
            outcome="inconclusive",
            confidence=None,
            context_evidence_ids=fire_context,
            missing_evidence=[
                "Smoke/aerosol transport modelling or trajectory analysis",
                "Independent aerosol or chemical tracer observations",
                "Fire emission inventory and injection-height information",
            ],
            rationale=fire_rationale,
            limitations=list(limitations)
            + ["Fire detection proximity or temporal overlap is not proof of PM2.5 contribution."],
        ),
    ]


def run_deterministic_analysis(
    dataset: InvestigationDataset,
    *,
    config: AnalysisConfig | None = None,
    analysis_id: str | None = None,
    generated_at: datetime | None = None,
) -> AnalysisResult:
    """Run all deterministic diagnostics on an investigation dataset."""
    resolved_config = config or AnalysisConfig()
    resolved_config.validate()
    generated = (generated_at or utc_now()).astimezone(timezone.utc)
    if analysis_id is None:
        stamp = generated.strftime("%Y%m%dT%H%M%SZ")
        digest = hashlib.sha256(
            f"{dataset.dataset_id}|{format_utc(generated)}".encode("utf-8")
        ).hexdigest()[:8]
        analysis_id = f"analysis_{stamp}_{digest}"
    builder = _AnalysisBuilder(dataset, resolved_config, analysis_id, generated)

    pm25_context = _pm25_analysis(builder, dataset, resolved_config)
    _era5_analysis(builder, dataset, resolved_config)
    _fire_analysis(builder, dataset, resolved_config, pm25_context)
    hypotheses = _hypothesis_summaries(builder, dataset)

    limitations = list(dataset.limitations)
    if not _source_available(dataset, "openaq"):
        limitations.append(
            "OpenAQ/PM2.5 evidence is unavailable for this analysis"
            + _not_requested_suffix(dataset, "openaq")
            + "."
        )
    if not _source_available(dataset, "era5"):
        limitations.append(
            "ERA5 meteorological evidence is unavailable for this analysis"
            + _not_requested_suffix(dataset, "era5")
            + "."
        )
    if not _source_available(dataset, "firms"):
        limitations.append(
            "NASA FIRMS evidence is unavailable; fire count and proximity cannot be distinguished "
            "from missing data"
            + _not_requested_suffix(dataset, "firms")
            + "."
        )
    limitations.append(
        "All analysis results are deterministic diagnostics computed from the cited dataset; "
        "source attribution remains inconclusive without additional evidence."
    )

    provenance = EvidenceProvenance(
        tool_name="aerotrace_deterministic_forensics",
        tool_version=TOOL_VERSION,
        computed_at=generated,
        ingestion_run_ids=list(dataset.ingestion_run_ids),
        processing_version=ANALYSIS_VERSION,
        source_datasets=_contributing_source_datasets(dataset),
        parameters=resolved_config.to_parameters(),
    )
    return AnalysisResult(
        analysis_id=analysis_id,
        dataset_id=dataset.dataset_id,
        region=dataset.region,
        bbox=dataset.bbox,
        start_time=dataset.start_time,
        end_time=dataset.end_time,
        generated_at=generated,
        analysis_version=ANALYSIS_VERSION,
        source_references=list(
            dict.fromkeys([f"dataset:{dataset.dataset_id}", *dataset.ingestion_run_ids])
        ),
        metrics=builder.metrics,
        episodes=pm25_context["episodes"],
        evidence=builder.evidence,
        hypothesis_evidence_summaries=hypotheses,
        data_coverage=dataset.coverage,
        data_freshness=dataset.data_freshness,
        limitations=limitations,
        provenance=provenance,
    )


def save_analysis_result(paths: DataPaths, result: AnalysisResult) -> tuple[Path, Path]:
    """Persist an analysis result and its run metadata under ``data/``."""
    result_path = paths.analysis_file(result.analysis_id)
    write_json_atomic(result_path, result)
    metadata = {
        "analysis_id": result.analysis_id,
        "dataset_id": result.dataset_id,
        "region": result.region,
        "bbox": list(result.bbox.as_tuple()),
        "start_time": format_utc(result.start_time),
        "end_time": format_utc(result.end_time),
        "generated_at": format_utc(result.generated_at),
        "analysis_version": result.analysis_version,
        "metric_count": len(result.metrics),
        "episode_count": len(result.episodes),
        "evidence_count": len(result.evidence),
        "metric_names": sorted({metric.metric_name for metric in result.metrics}),
        "source_references": result.source_references,
        "limitations": result.limitations,
        "provenance": result.provenance.model_dump(mode="json"),
        "result_path": paths.relative(result_path),
    }
    metadata_path = paths.analysis_manifest_file(result.analysis_id)
    write_json_atomic(metadata_path, metadata)
    return result_path, metadata_path


def load_analysis_result(paths: DataPaths, analysis_id: str) -> AnalysisResult | None:
    """Load a persisted analysis result, returning ``None`` if absent."""
    payload = read_json(paths.analysis_file(analysis_id))
    if payload is None:
        return None
    return AnalysisResult.model_validate(payload)
