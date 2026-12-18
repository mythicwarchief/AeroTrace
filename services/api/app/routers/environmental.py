"""Environmental data availability and coverage endpoints (local stored data)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Query, Request

from ml.data_processing.investigation import (
    compute_era5_region_coverage,
    compute_firms_coverage,
    compute_pm25_region_coverage,
    load_era5_stores,
    load_firms_store,
    load_observation_stores,
)
from ml.data_processing.models import DataCoverage, DataFreshness, format_utc, utc_now
from ml.data_processing.normalisation import parse_utc_datetime
from ml.data_processing.spatial import BoundingBox

from ..config import Settings
from ..errors import BadRequest, ValidationFailed
from ..schemas.environmental import EnvironmentalCoverageResponse, SourceCoverageSummary

router = APIRouter(prefix="/environmental", tags=["environmental"])


def _parse_query_time(value: str, name: str) -> datetime:
    try:
        return parse_utc_datetime(value)
    except ValueError as exc:
        raise ValidationFailed(
            f"Query parameter '{name}' must be a UTC ISO 8601 timestamp ending in Z.",
            details={"parameter": name},
        ) from exc


def _resolve_bbox(raw: str | None, settings: Settings) -> BoundingBox:
    if raw is None:
        values = list(settings.region_bbox)
    else:
        try:
            values = [float(item.strip()) for item in raw.split(",")]
        except ValueError as exc:
            raise ValidationFailed(
                "bbox must contain four comma-separated numbers: west,south,east,north.",
                details={"parameter": "bbox"},
            ) from exc
    try:
        return BoundingBox.from_settings_tuple(values)
    except Exception as exc:  # noqa: BLE001
        raise ValidationFailed(
            "bbox must contain west,south,east,north WGS84 coordinates with west<east and south<north.",
            details={"parameter": "bbox", "provided": values},
        ) from exc


@router.get(
    "/coverage",
    response_model=EnvironmentalCoverageResponse,
    summary="Inspect locally available environmental data and coverage",
)
def get_environmental_coverage(
    request: Request,
    start_time: str | None = Query(
        default=None, description="Optional inclusive start, UTC ISO 8601 with Z"
    ),
    end_time: str | None = Query(
        default=None, description="Optional exclusive end, UTC ISO 8601 with Z"
    ),
    bbox: str | None = Query(
        default=None,
        description="Optional WGS84 bbox as west,south,east,north; defaults to configured region",
    ),
) -> EnvironmentalCoverageResponse:
    settings: Settings = request.app.state.settings
    paths = request.app.state.paths
    region_bbox = _resolve_bbox(bbox, settings)

    start: datetime | None = None
    end: datetime | None = None
    if (start_time is None) != (end_time is None):
        raise ValidationFailed(
            "start_time and end_time must be provided together.",
            details={"parameters": ["start_time", "end_time"]},
        )
    if start_time is not None and end_time is not None:
        start = _parse_query_time(start_time, "start_time")
        end = _parse_query_time(end_time, "end_time")
        if end <= start:
            raise BadRequest(
                "end_time must be after start_time.",
                details={"start_time": format_utc(start), "end_time": format_utc(end)},
            )

    notes: dict[str, list[str]] = {"openaq": [], "era5": [], "firms": []}
    sources: dict[str, SourceCoverageSummary] = {}
    coverage_map: dict[str, DataCoverage] = {}
    latest_candidates: list[datetime] = []
    ingested_candidates: list[datetime] = []

    # --- OpenAQ / station PM2.5 ------------------------------------------
    aq_stores = load_observation_stores(paths)
    aq_observations = []
    seen_aq: set[str] = set()
    for store in aq_stores:
        for observation in store.observations:
            if observation.observation_id in seen_aq:
                continue
            seen_aq.add(observation.observation_id)
            if observation.location is not None and not region_bbox.contains(
                observation.location.latitude, observation.location.longitude
            ):
                continue
            aq_observations.append(observation)
            if store.updated_at is not None:
                ingested_candidates.append(store.updated_at)
    aq_pm25 = [
        item
        for item in aq_observations
        if item.variable.strip().lower() in {"pm2.5", "pm25"}
    ]
    aq_timestamps = [item.timestamp for item in aq_pm25]
    aq_coverage: DataCoverage | None = None
    if start is not None and end is not None:
        aq_coverage = compute_pm25_region_coverage(aq_pm25, start_time=start, end_time=end)
        coverage_map["openaq_pm25"] = aq_coverage
        if not aq_pm25:
            notes["openaq"].append(
                "No local PM2.5 observations are stored for the requested bounding box."
            )
    if aq_timestamps:
        latest_candidates.append(max(aq_timestamps))
    if aq_observations:
        notes["openaq"].append(
            "OpenAQ/CPCB observations are direct measurements where source quality flags allow."
        )
    sources["openaq"] = SourceCoverageSummary(
        source="openaq",
        status="available" if (aq_stores or paths.catalogue_file.exists()) else "unavailable",
        store_count=len(aq_stores),
        record_count=len(aq_observations),
        station_count=len({item.station_id for item in aq_pm25}),
        available_start=min(aq_timestamps) if aq_timestamps else None,
        available_end=max(aq_timestamps) if aq_timestamps else None,
        variables=sorted({item.variable for item in aq_observations}),
        coverage=aq_coverage,
        notes=notes["openaq"],
    )

    # --- ERA5 reanalysis --------------------------------------------------
    era5_stores = load_era5_stores(paths)
    era5_observations = []
    seen_met: set[str] = set()
    era5_warnings: list[str] = []
    for store in era5_stores:
        ingested_candidates.append(store.retrieved_at)
        for warning in store.warnings:
            if warning not in era5_warnings:
                era5_warnings.append(warning)
        for observation in store.observations:
            if observation.meteorological_observation_id in seen_met:
                continue
            seen_met.add(observation.meteorological_observation_id)
            if not region_bbox.contains(
                observation.grid_cell.latitude, observation.grid_cell.longitude
            ):
                continue
            era5_observations.append(observation)
    era5_timestamps = [item.timestamp for item in era5_observations]
    era5_coverage: DataCoverage | None = None
    if start is not None and end is not None:
        era5_coverage = compute_era5_region_coverage(
            era5_observations, start_time=start, end_time=end
        )
        coverage_map["era5"] = era5_coverage
        if not era5_observations:
            notes["era5"].append(
                "No local ERA5 grid values are stored for the requested bounding box."
            )
    if era5_timestamps:
        latest_candidates.append(max(era5_timestamps))
    if era5_observations:
        notes["era5"].append(
            "ERA5 values are reanalysis model/data-assimilation outputs, not direct station observations."
        )
    for warning in era5_warnings[:5]:
        notes["era5"].append(warning)
    if len(era5_warnings) > 5:
        notes["era5"].append(f"{len(era5_warnings) - 5} additional ERA5 ingestion warning(s) are recorded in run manifests.")
    sources["era5"] = SourceCoverageSummary(
        source="era5",
        status="available" if era5_stores else "unavailable",
        store_count=len(era5_stores),
        record_count=len(era5_observations),
        station_count=0,
        available_start=min(era5_timestamps) if era5_timestamps else None,
        available_end=max(era5_timestamps) if era5_timestamps else None,
        variables=sorted({item.variable for item in era5_observations}),
        coverage=era5_coverage,
        notes=notes["era5"],
    )

    # --- NASA FIRMS fire detections --------------------------------------
    firms_store = load_firms_store(paths)
    firms_detections = []
    if firms_store is not None:
        ingested_candidates.append(firms_store.updated_at)
        for detection in firms_store.detections:
            if region_bbox.contains(detection.location.latitude, detection.location.longitude):
                firms_detections.append(detection)
    firms_timestamps = [item.timestamp for item in firms_detections]
    firms_coverage: DataCoverage | None = None
    if start is not None and end is not None:
        firms_coverage = compute_firms_coverage(
            firms_detections, start_time=start, end_time=end
        )
        coverage_map["firms"] = firms_coverage
    if firms_timestamps:
        latest_candidates.append(max(firms_timestamps))
    if firms_store is not None:
        notes["firms"].append(
            "NASA FIRMS detections indicate satellite-observed thermal anomalies; they are not proof of PM2.5 contribution."
        )
        if not firms_detections:
            notes["firms"].append(
                "The local FIRMS store contains no detections inside the requested bounding box; this is not proof that no fires occurred."
            )
    else:
        notes["firms"].append(
            "No local NASA FIRMS store is available; absence of detections must not be interpreted as zero fires."
        )
    sources["firms"] = SourceCoverageSummary(
        source="firms",
        status="available" if firms_store is not None else "unavailable",
        store_count=1 if firms_store is not None else 0,
        record_count=len(firms_detections),
        station_count=0,
        available_start=min(firms_timestamps) if firms_timestamps else None,
        available_end=max(firms_timestamps) if firms_timestamps else None,
        products=sorted({item.product for item in firms_detections}),
        coverage=firms_coverage,
        notes=notes["firms"],
    )

    if start is not None and end is not None:
        if "openaq_pm25" not in coverage_map:
            coverage_map["openaq_pm25"] = DataCoverage(requested_start=start, requested_end=end)
    freshness = DataFreshness(
        source_latest_observation_at=max(latest_candidates, default=None),
        last_ingested_at=max(ingested_candidates, default=None),
        last_verified_at=None,
        freshness_status="unknown",
        staleness_seconds=None,
        notes=[
            "Coverage reflects locally stored datasets; no live upstream check was performed.",
            "Ingestion timestamps are preserved in source manifests and record provenance.",
        ],
    )
    limitations = [
        "Missing local source data is reported as unavailable or empty coverage, never as zero values.",
        "ERA5 values are reanalysis outputs and NASA FIRMS detections are observed thermal anomalies; neither establishes PM2.5 source contribution or causation.",
    ]
    return EnvironmentalCoverageResponse(
        region=settings.region,
        bbox=list(region_bbox.as_tuple()),
        start_time=start,
        end_time=end,
        generated_at=utc_now(),
        sources=sources,
        data_coverage=coverage_map,
        data_freshness=freshness,
        limitations=limitations,
    )
