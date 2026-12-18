"""Station, sensor and observation endpoints."""

from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Query, Request

from ml.data_processing.coverage import (
    compute_coverage,
    compute_freshness,
    summarise_station_coverage,
)
from ml.data_processing.models import Observation, ObservationStoreFile, Station, format_utc
from ml.data_processing.normalisation import normalise_pollutant_name, parse_utc_datetime
from ml.data_processing.storage import DataPaths

from ..config import Settings
from ..errors import BadRequest, InvalidCursor, NotFound, ValidationFailed
from ..pagination import decode_cursor, encode_cursor
from ..repositories import CatalogRepository, ObservationRepository
from ..schemas.common import PaginationInfo
from ..schemas.station import (
    ObservationQueryResponse,
    SensorListResponse,
    StationListResponse,
)

logger = logging.getLogger("aerotrace.api.stations")

router = APIRouter(prefix="/stations", tags=["stations"])


def _paths(request: Request) -> DataPaths:
    return request.app.state.paths


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _parse_query_time(value: str, name: str) -> datetime:
    try:
        return parse_utc_datetime(value)
    except ValueError as exc:
        raise ValidationFailed(
            f"Query parameter '{name}' must be a UTC ISO 8601 timestamp ending in Z.",
            details={"parameter": name},
        ) from exc


def _find_station(catalogue, station_id: str) -> Station:  # type: ignore[no-untyped-def]
    if catalogue is not None:
        for station in catalogue.stations:
            if station.station_id == station_id:
                return station
    raise NotFound(f"Unknown station: {station_id}")


@router.get("", response_model=StationListResponse, summary="List monitoring stations")
def list_stations(
    request: Request,
    region: str | None = Query(default=None),
    station_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    cursor: str | None = Query(default=None),
) -> StationListResponse:
    paths = _paths(request)
    settings = _settings(request)
    catalogue = CatalogRepository(paths).load()
    stations = list(catalogue.stations) if catalogue else []

    if region:
        stations = [station for station in stations if station.region.lower() == region.lower()]
    if station_id:
        stations = [station for station in stations if station.station_id == station_id]

    stations.sort(key=lambda station: station.station_id)
    if cursor:
        payload = decode_cursor(cursor, ("station_id",))
        last_station_id = str(payload["station_id"])
        stations = [station for station in stations if station.station_id > last_station_id]

    page = stations[:limit]
    has_more = len(stations) > limit
    next_cursor = (
        encode_cursor({"station_id": page[-1].station_id}) if has_more and page else None
    )

    observation_repository = ObservationRepository(paths)
    items = [
        _station_with_metadata(station, observation_repository, settings) for station in page
    ]
    return StationListResponse(
        items=items,
        pagination=PaginationInfo(limit=limit, next_cursor=next_cursor, has_more=has_more),
    )


def _station_with_metadata(
    station: Station,
    repository: ObservationRepository,
    settings: Settings,
) -> Station:
    store = repository.load(station.station_id)
    observations = store.observations if store else []
    coverage = summarise_station_coverage(observations)
    freshness = compute_freshness(
        observations=observations,
        last_ingested_at=store.updated_at if store else None,
        tolerance_seconds=settings.freshness_tolerance_seconds,
    )
    return station.model_copy(
        update={"data_coverage": coverage, "data_freshness": freshness}
    )


@router.get(
    "/{station_id}/sensors",
    response_model=SensorListResponse,
    summary="List sensors for a station",
)
def list_sensors(
    station_id: str,
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    cursor: str | None = Query(default=None),
) -> SensorListResponse:
    paths = _paths(request)
    catalogue = CatalogRepository(paths).load()
    station = _find_station(catalogue, station_id)

    sensors = sorted(
        (sensor for sensor in catalogue.sensors if sensor.station_id == station.station_id),  # type: ignore[union-attr]
        key=lambda sensor: sensor.sensor_id,
    )
    if cursor:
        payload = decode_cursor(cursor, ("sensor_id",))
        last_sensor_id = str(payload["sensor_id"])
        sensors = [sensor for sensor in sensors if sensor.sensor_id > last_sensor_id]

    page = sensors[:limit]
    has_more = len(sensors) > limit
    next_cursor = (
        encode_cursor({"sensor_id": page[-1].sensor_id}) if has_more and page else None
    )
    return SensorListResponse(
        station_id=station.station_id,
        items=page,
        pagination=PaginationInfo(limit=limit, next_cursor=next_cursor, has_more=has_more),
    )


@router.get(
    "/{station_id}/observations",
    response_model=ObservationQueryResponse,
    summary="Retrieve validated observations for a station",
)
def get_observations(
    station_id: str,
    request: Request,
    start_time: str = Query(description="Inclusive start, UTC ISO 8601 with Z"),
    end_time: str = Query(description="Exclusive end, UTC ISO 8601 with Z"),
    pollutant: str | None = Query(default=None),
    interval: str = Query(default="hourly"),
    limit: int = Query(default=100, ge=1, le=500),
    cursor: str | None = Query(default=None),
) -> ObservationQueryResponse:
    paths = _paths(request)
    settings = _settings(request)

    start = _parse_query_time(start_time, "start_time")
    end = _parse_query_time(end_time, "end_time")
    if end <= start:
        raise BadRequest(
            "end_time must be after start_time.",
            details={"start_time": format_utc(start), "end_time": format_utc(end)},
        )
    if interval not in {"hourly", "daily"}:
        raise ValidationFailed(
            "Query parameter 'interval' must be 'hourly' or 'daily'.",
            details={"parameter": "interval"},
        )
    if interval == "daily":
        raise BadRequest(
            "interval=daily is not implemented in this milestone; use interval=hourly.",
            details={"parameter": "interval", "supported_values": ["hourly"]},
        )

    store = ObservationRepository(paths).load(station_id)
    catalogue = CatalogRepository(paths).load()
    station = None
    if catalogue is not None:
        station = next(
            (item for item in catalogue.stations if item.station_id == station_id), None
        )
    if station is None and store is None:
        raise NotFound(f"Unknown station: {station_id}")

    all_observations: list[Observation] = store.observations if store else []

    canonical_pollutant: str | None = None
    if pollutant is not None:
        canonical_pollutant, _known = normalise_pollutant_name(pollutant)
        if not canonical_pollutant:
            raise ValidationFailed(
                "Query parameter 'pollutant' must not be blank.",
                details={"parameter": "pollutant"},
            )

    window = [
        observation for observation in all_observations if start <= observation.timestamp < end
    ]
    if canonical_pollutant:
        window = [
            observation
            for observation in window
            if observation.variable.lower() == canonical_pollutant.lower()
        ]

    timestamps = [observation.timestamp for observation in all_observations]
    coverage = compute_coverage(
        observations=all_observations,
        start=start,
        end=end,
        pollutant=canonical_pollutant,
        available_start=min(timestamps) if timestamps else None,
        available_end=max(timestamps) if timestamps else None,
    )

    ordered = sorted(window, key=lambda observation: (observation.timestamp, observation.observation_id))
    if cursor:
        payload = decode_cursor(cursor, ("t", "id"))
        try:
            cursor_time = parse_utc_datetime(str(payload["t"]))
        except ValueError as exc:
            raise InvalidCursor("Pagination cursor is malformed or expired.") from exc
        cursor_id = str(payload["id"])
        ordered = [
            observation
            for observation in ordered
            if (observation.timestamp, observation.observation_id) > (cursor_time, cursor_id)
        ]

    page = ordered[:limit]
    has_more = len(ordered) > limit
    next_cursor = (
        encode_cursor({"t": format_utc(page[-1].timestamp), "id": page[-1].observation_id})
        if has_more and page
        else None
    )

    freshness = compute_freshness(
        observations=all_observations,
        last_ingested_at=store.updated_at if store else None,
        tolerance_seconds=settings.freshness_tolerance_seconds,
    )

    return ObservationQueryResponse(
        station_id=station_id,
        items=page,
        pagination=PaginationInfo(limit=limit, next_cursor=next_cursor, has_more=has_more),
        data_coverage=coverage,
        data_freshness=freshness,
    )
