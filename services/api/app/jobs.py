"""Background execution of ingestion jobs.

Jobs run in-process after the HTTP response is returned (a FastAPI background
task). As documented in ``docs/API_CONTRACT.md`` section 2.4, this execution is
not durable across application restarts; persisted job state lives on disk so
clients can still observe the last recorded status.
"""

from __future__ import annotations

import logging
from typing import Any

from ml.data_processing.era5 import (
    ERA5Client,
    ERA5Error,
    ERA5Ingestion,
    ERA5RequestConfig,
)
from ml.data_processing.firms import (
    FIRMSClient,
    FIRMSError,
    FIRMSIngestion,
    FIRMSIngestionConfig,
)
from ml.data_processing.models import (
    IngestionJob,
    IngestionJobError,
    StationCatalogue,
    format_utc,
    utc_now,
)
from ml.data_processing.normalisation import parse_utc_datetime
from ml.data_processing.openaq import (
    IngestionError,
    OpenAQClient,
    OpenAQError,
    OpenAQIngestion,
)
from ml.data_processing.openaq.ingestion import DiscoveryConfig, MeasurementConfig
from ml.data_processing.spatial import BoundingBox
from ml.data_processing.storage import DataPaths, read_json

from .config import Settings
from .repositories import JobRepository

logger = logging.getLogger("aerotrace.api.jobs")


def run_ingestion_job(
    settings: Settings,
    paths: DataPaths,
    job_id: str,
    request_id: str | None,
) -> None:
    """Execute one queued ingestion job and persist its final state."""
    repository = JobRepository(paths)
    job = repository.load(job_id)
    if job is None:
        logger.error("ingestion job record is missing before execution", extra={"job_id": job_id})
        return

    job = job.model_copy(update={"status": "running", "started_at": utc_now(), "error": None})
    repository.save(job)
    logger.info("ingestion job started", extra={"job_id": job_id, "job_type": job.job_type})

    if job.job_type == "atmospheric":
        result = _run_atmospheric_job(settings, paths, job)
        if result.get("status") == "failed":
            error_info = result.get("error") or {}
            repository.save(
                job.model_copy(
                    update={
                        "status": "failed",
                        "completed_at": utc_now(),
                        "result": result,
                        "error": IngestionJobError(
                            code=str(error_info.get("code", "INGESTION_FAILED")),
                            message=str(error_info.get("message", "Atmospheric ingestion failed.")),
                            details=dict(error_info.get("details") or {}),
                            request_id=request_id,
                        ),
                    }
                )
            )
            return
        repository.save(
            job.model_copy(
                update={"status": "completed", "completed_at": utc_now(), "result": result}
            )
        )
        logger.info("atmospheric ingestion job completed", extra={"job_id": job_id})
        return

    try:
        if job.job_type in {"discover", "measurements"}:
            result = _run_openaq_job(settings, paths, job)
        elif job.job_type == "era5":
            result = _run_era5_job(settings, paths, job).to_dict()
        elif job.job_type == "firms":
            result = _run_firms_job(settings, paths, job).to_dict()
        else:  # pragma: no cover - schema validation prevents unknown job types
            raise ValueError(f"Unsupported job type: {job.job_type}")
    except (OpenAQError, IngestionError, ERA5Error, FIRMSError) as exc:
        logger.warning(
            "ingestion job failed",
            extra={"job_id": job_id, "job_type": job.job_type, "error_code": exc.code},
        )
        _mark_failed(repository, job, exc.code, exc.message, exc.details, request_id)
        return
    except Exception:
        logger.exception("ingestion job crashed", extra={"job_id": job_id})
        _mark_failed(
            repository,
            job,
            "INTERNAL_ERROR",
            "The ingestion job failed unexpectedly.",
            {},
            request_id,
        )
        return

    repository.save(
        job.model_copy(
            update={
                "status": "completed",
                "completed_at": utc_now(),
                "result": result,
            }
        )
    )
    logger.info(
        "ingestion job completed",
        extra={"job_id": job_id, "run_id": result.get("run_id")},
    )


def _run_openaq_job(settings: Settings, paths: DataPaths, job: IngestionJob) -> dict[str, Any]:
    client = OpenAQClient(
        settings.openaq_api_key,
        base_url=settings.openaq_base_url,
        timeout_seconds=settings.openaq_timeout_seconds,
        max_retries=settings.openaq_max_retries,
        min_interval_seconds=settings.openaq_min_interval_seconds,
    )
    try:
        ingestion = OpenAQIngestion(client, paths)
        if job.job_type == "discover":
            outcome = ingestion.discover(_discovery_config(settings, job))
        else:
            outcome = ingestion.ingest_measurements(_measurement_config(settings, job))
        return outcome.to_dict()
    finally:
        client.close()


def _run_era5_job(settings: Settings, paths: DataPaths, job: IngestionJob):
    parameters = job.parameters
    bbox = BoundingBox.from_settings_tuple(
        _as_tuple(parameters.get("bbox"), settings.region_bbox)
    )
    config = ERA5RequestConfig(
        region=str(parameters.get("region") or settings.region),
        bbox=bbox,
        start_time=parse_utc_datetime(str(parameters["start_time"])),
        end_time=parse_utc_datetime(str(parameters["end_time"])),
        variables=tuple(
            str(item) for item in parameters.get("variables", settings.era5_variables)
        ),
        dataset=str(parameters.get("dataset") or settings.era5_dataset),
    )
    with ERA5Client(
        api_key=settings.cdsapi_key,
        api_url=settings.cdsapi_url,
        rc_path=settings.cdsapi_rc,
        timeout_seconds=settings.era5_timeout_seconds,
        max_retries=settings.era5_max_retries,
    ) as client:
        return ERA5Ingestion(client, paths).ingest(config)


def _run_firms_job(settings: Settings, paths: DataPaths, job: IngestionJob):
    parameters = job.parameters
    bbox = BoundingBox.from_settings_tuple(
        _as_tuple(parameters.get("bbox"), settings.region_bbox)
    )
    config = FIRMSIngestionConfig(
        region=str(parameters.get("region") or settings.region),
        bbox=bbox,
        start_time=parse_utc_datetime(str(parameters["start_time"])),
        end_time=parse_utc_datetime(str(parameters["end_time"])),
        products=tuple(
            str(item) for item in parameters.get("products", settings.firms_products)
        ),
        check_availability=bool(parameters.get("check_availability", False)),
    )
    with FIRMSClient(
        settings.firms_map_key,
        base_url=settings.firms_base_url,
        timeout_seconds=settings.firms_timeout_seconds,
        max_retries=settings.firms_max_retries,
        min_interval_seconds=settings.firms_min_interval_seconds,
    ) as client:
        return FIRMSIngestion(client, paths).ingest(config)


def _error_dict(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, (OpenAQError, IngestionError, ERA5Error, FIRMSError)):
        return {"code": exc.code, "message": exc.message, "details": dict(exc.details)}
    return {
        "code": "INTERNAL_ERROR",
        "message": "The source ingestion failed unexpectedly.",
        "details": {},
    }


def _run_atmospheric_job(
    settings: Settings, paths: DataPaths, job: IngestionJob
) -> dict[str, Any]:
    parameters = job.parameters
    sources = [str(item) for item in parameters.get("sources", [])]
    source_results: dict[str, Any] = {}
    source_status: dict[str, str] = {}
    partial_failures: dict[str, Any] = {}

    for source in sources:
        try:
            if source == "era5":
                outcome = _run_era5_job(settings, paths, _sub_job(job, "era5", parameters))
                source_results[source] = {"status": "completed", **outcome.to_dict()}
            elif source == "firms":
                outcome = _run_firms_job(settings, paths, _sub_job(job, "firms", parameters))
                source_results[source] = {"status": "completed", **outcome.to_dict()}
            elif source == "openaq":
                source_results[source] = {
                    "status": "completed",
                    **_run_atmospheric_openaq(settings, paths, parameters),
                }
            else:
                raise ValueError(f"Unsupported source: {source}")
        except (OpenAQError, IngestionError, ERA5Error, FIRMSError, ValueError) as exc:
            error = _error_dict(exc)
            source_status[source] = "failed"
            source_results[source] = {"status": "failed", "error": error}
            partial_failures[source] = error
            logger.warning(
                "atmospheric source failed",
                extra={"job_id": job.job_id, "source": source, "error_code": error["code"]},
            )
        except Exception:
            logger.exception(
                "atmospheric source crashed",
                extra={"job_id": job.job_id, "source": source},
            )
            error = _error_dict(Exception("unexpected"))
            source_status[source] = "failed"
            source_results[source] = {"status": "failed", "error": error}
            partial_failures[source] = error
        else:
            source_status[source] = "completed"

    completed = [source for source in sources if source_status.get(source) == "completed"]
    failed = [source for source in sources if source_status.get(source) == "failed"]
    result: dict[str, Any] = {
        "job_type": "atmospheric",
        "sources_requested": sources,
        "source_status": source_status,
        "sources": source_results,
        "partial_failures": partial_failures,
        "status": "completed" if completed else "failed",
    }
    if not completed:
        first_source = failed[0] if failed else "atmospheric"
        first_error = partial_failures.get(first_source, {})
        result["error"] = {
            "code": str(first_error.get("code", "INGESTION_FAILED")),
            "message": "All requested atmospheric ingestion sources failed.",
            "details": {
                "failed_sources": failed,
                "source_errors": partial_failures,
            },
        }
    elif failed:
        logger.warning(
            "atmospheric ingestion completed with partial failures",
            extra={"job_id": job.job_id, "failed_sources": failed},
        )
    return result


def _sub_job(job: IngestionJob, job_type: str, parameters: dict[str, Any]) -> IngestionJob:
    if job_type == "era5":
        sub_parameters = {
            "region": parameters.get("region"),
            "bbox": parameters.get("bbox"),
            "start_time": parameters.get("start_time"),
            "end_time": parameters.get("end_time"),
            "variables": parameters.get("era5_variables"),
            "dataset": parameters.get("era5_dataset"),
        }
    else:
        sub_parameters = {
            "region": parameters.get("region"),
            "bbox": parameters.get("bbox"),
            "start_time": parameters.get("start_time"),
            "end_time": parameters.get("end_time"),
            "products": parameters.get("firms_products"),
            "check_availability": parameters.get("check_availability", False),
        }
    return IngestionJob(
        job_id=job.job_id,
        job_type=job_type,  # type: ignore[arg-type]
        status="running",
        created_at=job.created_at,
        parameters=sub_parameters,
    )


def _run_atmospheric_openaq(
    settings: Settings, paths: DataPaths, parameters: dict[str, Any]
) -> dict[str, Any]:
    payload = read_json(paths.catalogue_file)
    if payload is None:
        raise ValueError("Monitoring station catalogue is not available.")
    catalogue = StationCatalogue.model_validate(payload)
    selected = [sensor for sensor in catalogue.sensors if sensor.parameter == "PM2.5"]
    if not selected:
        raise ValueError("No PM2.5 sensors are available in the local catalogue.")
    config = MeasurementConfig(
        start_time=parse_utc_datetime(str(parameters["start_time"])),
        end_time=parse_utc_datetime(str(parameters["end_time"])),
        sensor_ids=[sensor.sensor_id for sensor in selected],
        location_ids=None,
        max_pages_per_sensor=int(
            parameters.get("openaq_max_pages_per_sensor")
            or settings.openaq_max_pages_measurements
        ),
        page_limit=settings.openaq_measurements_page_limit,
        min_coverage_percent=settings.ingestion_min_coverage_percent,
    )
    client = OpenAQClient(
        settings.openaq_api_key,
        base_url=settings.openaq_base_url,
        timeout_seconds=settings.openaq_timeout_seconds,
        max_retries=settings.openaq_max_retries,
        min_interval_seconds=settings.openaq_min_interval_seconds,
    )
    try:
        outcome = OpenAQIngestion(client, paths).ingest_measurements(config)
        return outcome.to_dict()
    finally:
        client.close()


def _mark_failed(
    repository: JobRepository,
    job: IngestionJob,
    code: str,
    message: str,
    details: dict[str, Any] | None,
    request_id: str | None,
) -> None:
    repository.save(
        job.model_copy(
            update={
                "status": "failed",
                "completed_at": utc_now(),
                "error": IngestionJobError(
                    code=code,
                    message=message,
                    details=dict(details or {}),
                    request_id=request_id,
                ),
            }
        )
    )


def _discovery_config(settings: Settings, job: IngestionJob) -> DiscoveryConfig:
    parameters = job.parameters
    bbox = _as_tuple(parameters.get("region_bbox"), settings.region_bbox)
    center = _as_tuple(parameters.get("search_center"), settings.region_center)
    return DiscoveryConfig(
        region=str(parameters.get("region") or settings.region),
        bbox=(bbox[0], bbox[1], bbox[2], bbox[3]),
        search_center=(center[0], center[1]),
        search_radius_m=int(parameters.get("search_radius_m") or settings.openaq_search_radius_m),
        max_pages_locations=int(
            parameters.get("max_pages_locations") or settings.openaq_max_pages_locations
        ),
        max_pages_sensors=int(
            parameters.get("max_pages_sensors") or settings.openaq_max_pages_sensors
        ),
        page_limit=settings.openaq_sensors_page_limit,
    )


def _measurement_config(settings: Settings, job: IngestionJob) -> MeasurementConfig:
    parameters = job.parameters
    start_time = parse_utc_datetime(str(parameters["start_time"]))
    end_time = parse_utc_datetime(str(parameters["end_time"]))
    sensor_ids = [str(value) for value in parameters.get("sensor_ids", [])]
    location_ids = [str(value) for value in parameters.get("location_ids", [])]
    return MeasurementConfig(
        start_time=start_time,
        end_time=end_time,
        sensor_ids=sensor_ids or None,
        location_ids=location_ids or None,
        max_pages_per_sensor=int(
            parameters.get("max_pages_per_sensor") or settings.openaq_max_pages_measurements
        ),
        page_limit=settings.openaq_measurements_page_limit,
        min_coverage_percent=settings.ingestion_min_coverage_percent,
    )


def _as_tuple(value: Any, default: tuple[float, ...]) -> tuple[float, ...]:
    if not isinstance(value, (list, tuple)) or len(value) != len(default):
        return default
    try:
        return tuple(float(item) for item in value)
    except (TypeError, ValueError):
        return default
