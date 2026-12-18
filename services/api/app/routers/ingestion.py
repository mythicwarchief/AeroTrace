"""Ingestion job endpoints."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request, Response, status

from ml.data_processing.era5 import ERA5Error, resolve_cds_config
from ml.data_processing.era5.ingestion import normalise_variable_names
from ml.data_processing.firms import FIRMSError, FIRMS_PRODUCT_METADATA, resolve_products
from ml.data_processing.models import IngestionJob, StationCatalogue, format_utc, utc_now
from ml.data_processing.provenance import new_job_id
from ml.data_processing.spatial import BoundingBox
from ml.data_processing.storage import DataPaths

from ..config import Settings
from ..errors import BadRequest, DataUnavailable, NotFound, ValidationFailed
from ..jobs import run_ingestion_job
from ..repositories import CatalogRepository, JobRepository
from ..schemas.ingestion import IngestionJobCreate

logger = logging.getLogger("aerotrace.api.ingestion")

router = APIRouter(prefix="/ingestion", tags=["ingestion"])


@router.post(
    "/jobs",
    response_model=IngestionJob,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start an ingestion job",
)
def create_ingestion_job(
    payload: IngestionJobCreate,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
) -> IngestionJob:
    settings: Settings = request.app.state.settings
    paths: DataPaths = request.app.state.paths

    if payload.job_type in {"discover", "measurements"}:
        _require_openaq_key(settings)

    parameters = _build_parameters(payload, settings, paths)
    if payload.job_type not in {"discover", "measurements"}:
        _ensure_source_credentials(payload.job_type, parameters, settings, paths)

    job = IngestionJob(
        job_id=new_job_id(),
        job_type=payload.job_type,
        status="queued",
        created_at=utc_now(),
        parameters=parameters,
    )
    JobRepository(paths).save(job)

    response.headers["Location"] = f"/api/v1/ingestion/jobs/{job.job_id}"
    background_tasks.add_task(
        run_ingestion_job,
        settings,
        paths,
        job.job_id,
        getattr(request.state, "request_id", None),
    )
    logger.info("ingestion job queued", extra={"job_id": job.job_id})
    return job


@router.get(
    "/jobs/{job_id}",
    response_model=IngestionJob,
    summary="Retrieve ingestion job status",
)
def get_ingestion_job(job_id: str, request: Request) -> IngestionJob:
    paths: DataPaths = request.app.state.paths
    job = JobRepository(paths).load(job_id)
    if job is None:
        raise NotFound(f"Unknown ingestion job: {job_id}")
    return job


def _require_openaq_key(settings: Settings) -> None:
    if not settings.openaq_api_key:
        raise DataUnavailable(
            "OPENAQ_API_KEY is not configured; OpenAQ ingestion is unavailable.",
            details={"required_environment_variable": "OPENAQ_API_KEY"},
        )


def _cds_configured(settings: Settings) -> bool:
    return (
        resolve_cds_config(
            api_key=settings.cdsapi_key,
            api_url=settings.cdsapi_url,
            rc_path=settings.cdsapi_rc,
        )
        is not None
    )


def _ensure_source_credentials(
    job_type: str,
    parameters: dict[str, Any],
    settings: Settings,
    paths: DataPaths,
) -> None:
    if job_type == "era5":
        if not _cds_configured(settings):
            raise DataUnavailable(
                "Copernicus CDS credentials are not configured; set CDSAPI_KEY and CDSAPI_URL "
                "in .env/environment or configure CDSAPI_RC/~/.cdsapirc.",
                details={
                    "required_environment_variables": ["CDSAPI_KEY"],
                    "optional_environment_variables": ["CDSAPI_URL", "CDSAPI_RC"],
                },
            )
        return
    if job_type == "firms":
        if not settings.firms_map_key:
            raise DataUnavailable(
                "FIRMS_MAP_KEY is not configured; NASA FIRMS ingestion is unavailable.",
                details={"required_environment_variable": "FIRMS_MAP_KEY"},
            )
        return
    if job_type == "atmospheric":
        sources = [str(item) for item in parameters.get("sources", [])]
        missing: list[dict[str, Any]] = []
        if "openaq" in sources:
            if not settings.openaq_api_key:
                missing.append(
                    {
                        "source": "openaq",
                        "required_environment_variable": "OPENAQ_API_KEY",
                    }
                )
            elif CatalogRepository(paths).load() is None:
                missing.append(
                    {
                        "source": "openaq",
                        "requirement": "station_catalogue",
                        "message": "Run an OpenAQ discover job before atmospheric ingestion.",
                    }
                )
        if "era5" in sources and not _cds_configured(settings):
            missing.append(
                {
                    "source": "era5",
                    "required_environment_variables": ["CDSAPI_KEY"],
                    "optional_environment_variables": ["CDSAPI_URL", "CDSAPI_RC"],
                }
            )
        if "firms" in sources and not settings.firms_map_key:
            missing.append(
                {
                    "source": "firms",
                    "required_environment_variable": "FIRMS_MAP_KEY",
                }
            )
        if missing:
            raise DataUnavailable(
                "One or more requested atmospheric data sources are not configured.",
                details={"missing": missing, "sources": sources},
            )


def _window(payload: IngestionJobCreate) -> tuple[str, str]:
    if payload.start_time is None or payload.end_time is None:
        raise ValidationFailed(
            "Atmospheric ingestion requires start_time and end_time.",
            details={"required": ["start_time", "end_time"], "job_type": payload.job_type},
        )
    if payload.end_time <= payload.start_time:
        raise BadRequest(
            "end_time must be after start_time.",
            details={
                "start_time": format_utc(payload.start_time),
                "end_time": format_utc(payload.end_time),
            },
        )
    return format_utc(payload.start_time), format_utc(payload.end_time)


def _resolve_bbox(payload: IngestionJobCreate, settings: Settings) -> list[float]:
    values = payload.bbox if payload.bbox is not None else list(settings.region_bbox)
    try:
        box = BoundingBox.from_settings_tuple(values)
    except Exception as exc:  # noqa: BLE001 - surface a clean validation error
        raise ValidationFailed(
            "bbox must contain west,south,east,north WGS84 coordinates with west<east and south<north.",
            details={"parameter": "bbox", "provided": values},
        ) from exc
    return list(box.as_tuple())


def _reject_fields(
    payload: IngestionJobCreate, fields: dict[str, Any], *, job_type: str
) -> None:
    present: list[str] = []
    for name, value in fields.items():
        if value is None:
            continue
        if isinstance(value, (list, tuple)) and not value:
            continue
        if value is False:
            # Boolean options explicitly set to false are harmless defaults only
            # when the field supports them; callers pass expected defaults too.
            continue
        present.append(name)
    if present:
        raise ValidationFailed(
            f"Fields not supported for job_type={job_type!r}: {', '.join(sorted(present))}.",
            details={"job_type": job_type, "unexpected_fields": sorted(present)},
        )


def _build_parameters(
    payload: IngestionJobCreate,
    settings: Settings,
    paths: DataPaths,
) -> dict[str, Any]:
    if payload.job_type == "discover":
        if payload.start_time is not None or payload.end_time is not None:
            raise ValidationFailed(
                "start_time and end_time are only valid for measurement ingestion jobs.",
                details={"job_type": "discover"},
            )
        if payload.sensor_ids or payload.location_ids:
            raise ValidationFailed(
                "sensor_ids and location_ids are only valid for measurement ingestion jobs.",
                details={"job_type": "discover"},
            )
        _reject_fields(
            payload,
            {
                "variables": payload.variables,
                "products": payload.products,
                "sources": payload.sources,
                "check_availability": payload.check_availability,
                "bbox": payload.bbox,
                "max_pages_per_sensor": payload.max_pages_per_sensor,
            },
            job_type="discover",
        )
        return {
            "region": settings.region,
            "region_bbox": list(settings.region_bbox),
            "search_center": list(settings.region_center),
            "search_radius_m": settings.openaq_search_radius_m,
            "max_pages_locations": settings.openaq_max_pages_locations,
            "max_pages_sensors": settings.openaq_max_pages_sensors,
        }

    if payload.job_type == "measurements":
        if payload.start_time is None or payload.end_time is None:
            raise ValidationFailed(
                "Measurement ingestion requires start_time and end_time.",
                details={"required": ["start_time", "end_time"]},
            )
        if payload.end_time <= payload.start_time:
            raise BadRequest(
                "end_time must be after start_time.",
                details={
                    "start_time": format_utc(payload.start_time),
                    "end_time": format_utc(payload.end_time),
                },
            )
        _reject_fields(
            payload,
            {
                "variables": payload.variables,
                "products": payload.products,
                "sources": payload.sources,
                "check_availability": payload.check_availability,
                "bbox": payload.bbox,
            },
            job_type="measurements",
        )
        catalogue = CatalogRepository(paths).load()
        if catalogue is None:
            raise DataUnavailable(
                "Monitoring station catalogue is not available; run a discover ingestion job first.",
                details={"catalogue_path": paths.relative(paths.catalogue_file)},
            )
        return {
            "start_time": format_utc(payload.start_time),
            "end_time": format_utc(payload.end_time),
            "sensor_ids": _resolve_sensor_ids(payload, catalogue),
            "location_ids": list(payload.location_ids),
            "max_pages_per_sensor": (
                payload.max_pages_per_sensor
                if payload.max_pages_per_sensor is not None
                else settings.openaq_max_pages_measurements
            ),
        }

    if payload.job_type == "era5":
        _reject_fields(
            payload,
            {
                "sensor_ids": payload.sensor_ids,
                "location_ids": payload.location_ids,
                "max_pages_per_sensor": payload.max_pages_per_sensor,
                "products": payload.products,
                "sources": payload.sources,
                "check_availability": payload.check_availability,
            },
            job_type="era5",
        )
        start_time, end_time = _window(payload)
        bbox = _resolve_bbox(payload, settings)
        requested_variables = (
            payload.variables
            if payload.variables is not None
            else list(settings.era5_variables)
        )
        try:
            variables = normalise_variable_names(requested_variables)
        except ERA5Error as exc:
            raise ValidationFailed(
                exc.message,
                details=exc.details,
            ) from exc
        return {
            "region": settings.region,
            "bbox": bbox,
            "start_time": start_time,
            "end_time": end_time,
            "variables": variables,
            "dataset": settings.era5_dataset,
        }

    if payload.job_type == "firms":
        _reject_fields(
            payload,
            {
                "sensor_ids": payload.sensor_ids,
                "location_ids": payload.location_ids,
                "max_pages_per_sensor": payload.max_pages_per_sensor,
                "variables": payload.variables,
                "sources": payload.sources,
            },
            job_type="firms",
        )
        start_time, end_time = _window(payload)
        bbox = _resolve_bbox(payload, settings)
        requested_products = (
            payload.products
            if payload.products is not None
            else list(settings.firms_products)
        )
        try:
            products = resolve_products(requested_products)
        except FIRMSError as exc:
            raise ValidationFailed(exc.message, details=exc.details) from exc
        return {
            "region": settings.region,
            "bbox": bbox,
            "start_time": start_time,
            "end_time": end_time,
            "products": products,
            "product_metadata": {
                product: FIRMS_PRODUCT_METADATA[product] for product in products
            },
            "check_availability": bool(payload.check_availability)
            if payload.check_availability is not None
            else False,
        }

    # atmospheric: composite ingestion across locally configured sources
    _reject_fields(
        payload,
        {
            "sensor_ids": payload.sensor_ids,
            "location_ids": payload.location_ids,
            "max_pages_per_sensor": payload.max_pages_per_sensor,
        },
        job_type="atmospheric",
    )
    start_time, end_time = _window(payload)
    bbox = _resolve_bbox(payload, settings)
    sources = (
        list(payload.sources)
        if payload.sources is not None
        else ["era5", "firms"]
    )
    if not sources:
        raise ValidationFailed(
            "Atmospheric ingestion requires at least one data source.",
            details={"supported_sources": ["openaq", "era5", "firms"]},
        )
    parameters: dict[str, Any] = {
        "region": settings.region,
        "bbox": bbox,
        "start_time": start_time,
        "end_time": end_time,
        "sources": sources,
        "check_availability": bool(payload.check_availability)
        if payload.check_availability is not None
        else False,
    }
    if "era5" in sources:
        requested_variables = (
            payload.variables
            if payload.variables is not None
            else list(settings.era5_variables)
        )
        try:
            parameters["era5_variables"] = normalise_variable_names(requested_variables)
        except ERA5Error as exc:
            raise ValidationFailed(exc.message, details=exc.details) from exc
        parameters["era5_dataset"] = settings.era5_dataset
    elif payload.variables is not None:
        raise ValidationFailed(
            "variables is only valid when the era5 source is selected.",
            details={"job_type": "atmospheric"},
        )
    if "firms" in sources:
        requested_products = (
            payload.products
            if payload.products is not None
            else list(settings.firms_products)
        )
        try:
            parameters["firms_products"] = resolve_products(requested_products)
        except FIRMSError as exc:
            raise ValidationFailed(exc.message, details=exc.details) from exc
    elif payload.products is not None:
        raise ValidationFailed(
            "products is only valid when the firms source is selected.",
            details={"job_type": "atmospheric"},
        )
    if "openaq" in sources:
        parameters["openaq_max_pages_per_sensor"] = settings.openaq_max_pages_measurements
    return parameters


def _resolve_sensor_ids(
    payload: IngestionJobCreate,
    catalogue: StationCatalogue,
) -> list[str]:
    if payload.sensor_ids:
        resolved: list[str] = []
        unknown: list[str] = []
        for requested in payload.sensor_ids:
            match = next(
                (
                    sensor
                    for sensor in catalogue.sensors
                    if sensor.sensor_id == requested or sensor.source_sensor_id == requested
                ),
                None,
            )
            if match is None:
                unknown.append(requested)
            else:
                resolved.append(match.sensor_id)
        if unknown:
            raise ValidationFailed(
                "One or more sensor identifiers are not present in the local catalogue.",
                details={"unknown_sensor_ids": sorted(set(unknown))},
            )
        return list(dict.fromkeys(resolved))

    selected = [sensor for sensor in catalogue.sensors if sensor.parameter == "PM2.5"]
    if payload.location_ids:
        allowed: set[str] = set()
        for location_id in payload.location_ids:
            allowed.add(location_id)
            allowed.add(f"station_openaq_{location_id}")
        selected = [
            sensor
            for sensor in selected
            if sensor.station_id in allowed
            or sensor.station_id.removeprefix("station_openaq_") in allowed
        ]

    if not selected:
        raise ValidationFailed(
            "No PM2.5 sensors are available in the local catalogue for the requested selection. "
            "Run a discover job first or provide explicit sensor identifiers.",
            details={"reason": "no_sensors_available"},
        )
    return list(dict.fromkeys(sensor.sensor_id for sensor in selected))
