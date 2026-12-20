"""Deterministic forensic analysis endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request, Response, status

from ml.data_processing.evidence import AnalysisResult
from ml.data_processing.normalisation import parse_utc_datetime
from ml.data_processing.investigation import (
    build_investigation_dataset,
    save_investigation_dataset,
)
from ml.data_processing.spatial import BoundingBox
from ml.feature_engineering.analysis import (
    AnalysisConfig,
    load_analysis_result,
    run_deterministic_analysis,
    save_analysis_result,
)

from ..errors import BadRequest, DataUnavailable, InvalidCursor, NotFound, ValidationFailed
from ..pagination import decode_cursor, encode_cursor
from ..repositories import _safe_identifier
from ..schemas.analysis import (
    AnalysisRunCreate,
    AnalysisRunListResponse,
    AnalysisRunSummary,
    EvidenceListResponse,
)
from ..schemas.common import PaginationInfo

router = APIRouter(prefix="/analysis", tags=["analysis"])


def _resolve_bbox(payload: AnalysisRunCreate, settings) -> BoundingBox:  # type: ignore[no-untyped-def]
    values = payload.bbox if payload.bbox is not None else list(settings.region_bbox)
    try:
        return BoundingBox.from_settings_tuple(values)
    except Exception as exc:  # noqa: BLE001
        raise ValidationFailed(
            "bbox must contain west,south,east,north WGS84 coordinates with west<east and south<north.",
            details={"parameter": "bbox", "provided": values},
        ) from exc


def _analysis_config(payload: AnalysisRunCreate, settings) -> AnalysisConfig:  # type: ignore[no-untyped-def]
    overrides = payload.config
    config = AnalysisConfig(
        pm25_episode_threshold_ugm3=(
            overrides.pm25_episode_threshold_ugm3
            if overrides is not None and overrides.pm25_episode_threshold_ugm3 is not None
            else settings.analysis_pm25_episode_threshold_ugm3
        ),
        min_affected_stations=(
            overrides.min_affected_stations
            if overrides is not None and overrides.min_affected_stations is not None
            else settings.analysis_min_affected_stations
        ),
        low_wind_threshold_ms=(
            overrides.low_wind_threshold_ms
            if overrides is not None and overrides.low_wind_threshold_ms is not None
            else settings.analysis_low_wind_threshold_ms
        ),
        shallow_boundary_layer_threshold_m=(
            overrides.shallow_boundary_layer_threshold_m
            if overrides is not None
            and overrides.shallow_boundary_layer_threshold_m is not None
            else settings.analysis_shallow_boundary_layer_threshold_m
        ),
        fire_proximity_radius_km=(
            overrides.fire_proximity_radius_km
            if overrides is not None and overrides.fire_proximity_radius_km is not None
            else settings.analysis_fire_proximity_radius_km
        ),
    )
    try:
        config.validate()
    except ValueError as exc:
        raise ValidationFailed(str(exc)) from exc
    return config


@router.post(
    "/runs",
    response_model=AnalysisResult,
    status_code=status.HTTP_201_CREATED,
    summary="Run deterministic forensic analysis for a selected investigation window",
)
def create_analysis_run(
    payload: AnalysisRunCreate,
    request: Request,
    response: Response,
) -> AnalysisResult:
    settings = request.app.state.settings
    paths = request.app.state.paths

    if payload.end_time <= payload.start_time:
        raise BadRequest(
            "end_time must be after start_time.",
            details={
                "start_time": payload.start_time.isoformat(),
                "end_time": payload.end_time.isoformat(),
            },
        )
    bbox = _resolve_bbox(payload, settings)
    config = _analysis_config(payload, settings)
    region = (payload.region or settings.region).strip() or settings.region
    try:
        dataset = build_investigation_dataset(
            paths,
            region=region,
            bbox=bbox,
            start_time=payload.start_time,
            end_time=payload.end_time,
            sources=list(payload.sources),
        )
    except ValueError as exc:
        raise ValidationFailed(str(exc)) from exc
    save_investigation_dataset(paths, dataset)
    result = run_deterministic_analysis(dataset, config=config)
    save_analysis_result(paths, result)
    response.headers["Location"] = f"/api/v1/analysis/runs/{result.analysis_id}"
    return result


def _load_result(paths, analysis_id: str) -> AnalysisResult:  # type: ignore[no-untyped-def]
    safe_id = _safe_identifier(analysis_id, kind="analysis run")
    try:
        result = load_analysis_result(paths, safe_id)
    except (ValueError, OSError) as exc:
        raise DataUnavailable(
            "The persisted analysis result could not be read.",
            details={"analysis_id": safe_id, "reason": type(exc).__name__},
        ) from exc
    if result is None:
        raise NotFound(f"Unknown analysis run: {analysis_id}")
    return result


@router.get(
    "/runs",
    response_model=AnalysisRunListResponse,
    summary="Discover persisted deterministic analysis runs",
)
def list_analysis_runs(
    request: Request,
    region: str | None = Query(default=None),
    dataset_id: str | None = Query(default=None),
    start_time: str | None = Query(default=None),
    end_time: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    cursor: str | None = Query(default=None),
) -> AnalysisRunListResponse:
    """List existing runs by ID; time filters select overlapping [start, end) windows."""
    try:
        if any(value is not None and not value.endswith("Z") for value in (start_time, end_time)):
            raise ValueError("UTC Z suffix required")
        start = parse_utc_datetime(start_time) if start_time is not None else None
        end = parse_utc_datetime(end_time) if end_time is not None else None
    except ValueError as exc:
        raise ValidationFailed("Time filters must be UTC ISO 8601 timestamps ending in Z.") from exc
    if start is not None and end is not None and end <= start:
        raise BadRequest("end_time must be after start_time.")
    last_id = None
    if cursor is not None:
        payload = decode_cursor(cursor, ("analysis_id",))
        if not isinstance(payload["analysis_id"], str):
            raise InvalidCursor("Pagination cursor has an invalid analysis ID.")
        last_id = payload["analysis_id"]

    paths = request.app.state.paths
    items = []
    for path in sorted(paths.analysis_dir.glob("analysis_*.json")):
        if last_id is not None and path.stem <= last_id:
            continue
        result = _load_result(paths, path.stem)
        if result.analysis_id != path.stem:
            raise DataUnavailable("The persisted analysis identity does not match its filename.")
        if region is not None and result.region.casefold() != region.casefold():
            continue
        if dataset_id is not None and result.dataset_id != dataset_id:
            continue
        if start is not None and result.end_time <= start:
            continue
        if end is not None and result.start_time >= end:
            continue
        items.append(AnalysisRunSummary(
            **{key: getattr(result, key) for key in (
                "analysis_id", "dataset_id", "region", "bbox", "start_time", "end_time",
                "generated_at", "analysis_version", "source_references", "limitations",
                "data_coverage", "data_freshness",
            )},
            metric_count=len(result.metrics),
            episode_count=len(result.episodes),
            evidence_count=len(result.evidence),
        ))
        if len(items) > limit:
            break
    has_more = len(items) > limit
    page = items[:limit]
    return AnalysisRunListResponse(
        items=page,
        pagination=PaginationInfo(
            limit=limit, has_more=has_more,
            next_cursor=encode_cursor({"analysis_id": page[-1].analysis_id}) if has_more else None,
        ),
    )


@router.get(
    "/runs/{analysis_id}",
    response_model=AnalysisResult,
    summary="Retrieve a deterministic analysis result",
)
def get_analysis_run(analysis_id: str, request: Request) -> AnalysisResult:
    return _load_result(request.app.state.paths, analysis_id)


@router.get(
    "/runs/{analysis_id}/evidence",
    response_model=EvidenceListResponse,
    summary="Retrieve evidence records referenced by an analysis result",
)
def get_analysis_evidence(
    analysis_id: str,
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    cursor: str | None = Query(default=None),
) -> EvidenceListResponse:
    result = _load_result(request.app.state.paths, analysis_id)
    evidence = sorted(result.evidence, key=lambda item: item.evidence_id)
    if cursor:
        cursor_payload = decode_cursor(cursor, ("evidence_id",))
        last_id = str(cursor_payload["evidence_id"])
        evidence = [item for item in evidence if item.evidence_id > last_id]
    page = evidence[:limit]
    has_more = len(evidence) > limit
    next_cursor = (
        encode_cursor({"evidence_id": page[-1].evidence_id}) if has_more and page else None
    )
    return EvidenceListResponse(
        analysis_id=result.analysis_id,
        dataset_id=result.dataset_id,
        items=page,
        pagination=PaginationInfo(limit=limit, next_cursor=next_cursor, has_more=has_more),
    )
