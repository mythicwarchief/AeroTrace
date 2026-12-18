"""Reproducible atmospheric investigation pipeline CLI.

Example (using local stored data only; no live API calls)::

    .venv\\Scripts\\python.exe scripts/run_atmospheric_pipeline.py \
        --region Delhi-NCR --bbox 76.5,28.0,78.0,29.0 \
        --start 2026-12-15T00:00:00Z --end 2026-12-17T00:00:00Z \
        --sources openaq,era5,firms --no-ingest

Example (live ingestion of selected sources when credentials are configured)::

    .venv\\Scripts\\python.exe scripts/run_atmospheric_pipeline.py \
        --start 2026-12-15T00:00:00Z --end 2026-12-17T00:00:00Z \
        --sources era5,firms

The pipeline writes:
- raw source responses under ``data/raw/`` (via the source adapters),
- the structured investigation dataset under ``data/processed/investigation_datasets/``
  and its metadata under ``data/metadata/investigation_datasets/``,
- deterministic analysis output under ``data/processed/analysis/`` and its
  run metadata under ``data/metadata/analysis/runs/``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.data_processing.era5 import (  # noqa: E402
    ERA5Client,
    ERA5Error,
    ERA5Ingestion,
    ERA5RequestConfig,
    normalise_variable_names,
)
from ml.data_processing.firms import (  # noqa: E402
    FIRMSClient,
    FIRMSError,
    FIRMSIngestion,
    FIRMSIngestionConfig,
    resolve_products,
)
from ml.data_processing.investigation import (  # noqa: E402
    build_investigation_dataset,
    load_era5_stores,
    load_observation_stores,
    save_investigation_dataset,
)
from ml.data_processing.models import StationCatalogue, format_utc  # noqa: E402
from ml.data_processing.normalisation import parse_utc_datetime  # noqa: E402
from ml.data_processing.openaq import (  # noqa: E402
    IngestionError,
    OpenAQClient,
    OpenAQError,
    OpenAQIngestion,
)
from ml.data_processing.openaq.ingestion import (  # noqa: E402
    DiscoveryConfig,
    MeasurementConfig,
)
from ml.data_processing.spatial import BoundingBox  # noqa: E402
from ml.data_processing.storage import DataPaths, read_json  # noqa: E402
from ml.feature_engineering.analysis import (  # noqa: E402
    AnalysisConfig,
    run_deterministic_analysis,
    save_analysis_result,
)
from services.api.app.config import load_settings  # noqa: E402

SUPPORTED_SOURCES = ("openaq", "era5", "firms")


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run_atmospheric_pipeline",
        description=(
            "Ingest selected atmospheric/environmental sources, assemble a structured "
            "investigation dataset and run deterministic forensic analysis."
        ),
    )
    parser.add_argument("--region", default=None, help="Region label (defaults to settings)")
    parser.add_argument(
        "--bbox",
        default=None,
        help="WGS84 bounding box west,south,east,north (defaults to settings)",
    )
    parser.add_argument("--start", required=True, help="UTC ISO 8601 start, e.g. 2026-12-15T00:00:00Z")
    parser.add_argument("--end", required=True, help="UTC ISO 8601 end (exclusive)")
    parser.add_argument(
        "--sources",
        default="openaq,era5,firms",
        help="Comma-separated sources from openaq,era5,firms (default: openaq,era5,firms)",
    )
    parser.add_argument(
        "--no-ingest",
        action="store_true",
        help="Do not call live APIs; build the dataset and analysis from locally stored data only",
    )
    parser.add_argument(
        "--skip-analysis",
        action="store_true",
        help="Build and save the investigation dataset without running deterministic analysis",
    )
    parser.add_argument(
        "--variables",
        default=None,
        help="Comma-separated ERA5 canonical or CDS variable names (defaults to settings)",
    )
    parser.add_argument(
        "--era5-file",
        default=None,
        metavar="PATH",
        help=(
            "Ingest a previously downloaded ERA5 NetCDF file instead of contacting CDS. "
            "Requires era5 in --sources and cannot be combined with --no-ingest."
        ),
    )
    parser.add_argument(
        "--products",
        default=None,
        help="Comma-separated NASA FIRMS products (defaults to settings)",
    )
    parser.add_argument(
        "--check-firms-availability",
        action="store_true",
        help="Query the FIRMS data availability endpoint before requesting detections",
    )
    parser.add_argument(
        "--openaq-max-sensors",
        type=int,
        default=None,
        help="Optionally limit the number of catalogue PM2.5 sensors ingested for OpenAQ",
    )
    parser.add_argument("--pm25-episode-threshold-ugm3", type=float, default=None)
    parser.add_argument("--min-affected-stations", type=int, default=None)
    parser.add_argument("--low-wind-threshold-ms", type=float, default=None)
    parser.add_argument("--shallow-boundary-layer-threshold-m", type=float, default=None)
    parser.add_argument("--fire-proximity-radius-km", type=float, default=None)
    return parser


def _parse_bbox(raw: str | None, default: Sequence[float]) -> BoundingBox:
    if raw is None:
        values = list(default)
    else:
        try:
            values = [float(item.strip()) for item in raw.split(",")]
        except ValueError as exc:
            raise ValueError("--bbox must contain four comma-separated numbers") from exc
    return BoundingBox.from_settings_tuple(values)


def _has_local_source(paths: DataPaths, source: str) -> bool:
    if source == "openaq":
        return bool(load_observation_stores(paths)) or paths.catalogue_file.exists()
    if source == "era5":
        return bool(load_era5_stores(paths))
    if source == "firms":
        return paths.firms_store_file.exists()
    return False


def _ingest_openaq(
    settings,
    paths: DataPaths,
    *,
    start,
    end,
    max_sensors: int | None,
    source_notes: list[str],
) -> dict[str, Any]:
    if not settings.openaq_api_key:
        raise OpenAQError(
            "OPENAQ_API_KEY is not configured; OpenAQ ingestion is unavailable.",
            code="OPENAQ_NOT_CONFIGURED",
            details={"required_environment_variable": "OPENAQ_API_KEY"},
        )
    with OpenAQClient(
        settings.openaq_api_key,
        base_url=settings.openaq_base_url,
        timeout_seconds=settings.openaq_timeout_seconds,
        max_retries=settings.openaq_max_retries,
        min_interval_seconds=settings.openaq_min_interval_seconds,
    ) as client:
        ingestion = OpenAQIngestion(client, paths)
        results: list[dict[str, Any]] = []
        if not paths.catalogue_file.exists():
            discovery = ingestion.discover(
                DiscoveryConfig(
                    region=settings.region,
                    bbox=settings.region_bbox,
                    search_center=settings.region_center,
                    search_radius_m=settings.openaq_search_radius_m,
                    max_pages_locations=settings.openaq_max_pages_locations,
                    max_pages_sensors=settings.openaq_max_pages_sensors,
                    page_limit=settings.openaq_sensors_page_limit,
                )
            )
            results.append({"stage": "discover", **discovery.to_dict()})
            source_notes.append(
                "OpenAQ station catalogue was absent and was discovered before measurement ingestion."
            )
        payload = read_json(paths.catalogue_file)
        if payload is None:
            raise IngestionError(
                "OpenAQ station catalogue is unavailable after discovery.",
                code="OPENAQ_CATALOGUE_UNAVAILABLE",
            )
        catalogue = StationCatalogue.model_validate(payload)
        sensor_ids = [
            sensor.sensor_id for sensor in catalogue.sensors if sensor.parameter == "PM2.5"
        ]
        if max_sensors is not None:
            sensor_ids = sensor_ids[: max(0, int(max_sensors))]
        if not sensor_ids:
            raise IngestionError(
                "No PM2.5 sensors are available in the local OpenAQ catalogue.",
                code="OPENAQ_NO_PM25_SENSORS",
            )
        measurements = ingestion.ingest_measurements(
            MeasurementConfig(
                start_time=start,
                end_time=end,
                sensor_ids=sensor_ids,
                max_pages_per_sensor=settings.openaq_max_pages_measurements,
                page_limit=settings.openaq_measurements_page_limit,
                min_coverage_percent=settings.ingestion_min_coverage_percent,
            )
        )
        results.append({"stage": "measurements", **measurements.to_dict()})
        return {
            "run_id": measurements.run_id,
            "stages": results,
            "counts": {
                "measurement_observations_created": measurements.counts.get(
                    "observations_created", 0
                )
            },
        }


def _pipeline_config(settings, args: argparse.Namespace) -> AnalysisConfig:
    def pick(arg_value, setting_value):
        return arg_value if arg_value is not None else setting_value

    config = AnalysisConfig(
        pm25_episode_threshold_ugm3=pick(
            args.pm25_episode_threshold_ugm3, settings.analysis_pm25_episode_threshold_ugm3
        ),
        min_affected_stations=pick(
            args.min_affected_stations, settings.analysis_min_affected_stations
        ),
        low_wind_threshold_ms=pick(
            args.low_wind_threshold_ms, settings.analysis_low_wind_threshold_ms
        ),
        shallow_boundary_layer_threshold_m=pick(
            args.shallow_boundary_layer_threshold_m,
            settings.analysis_shallow_boundary_layer_threshold_m,
        ),
        fire_proximity_radius_km=pick(
            args.fire_proximity_radius_km, settings.analysis_fire_proximity_radius_km
        ),
    )
    config.validate()
    return config


def run_pipeline(argv: list[str] | None = None) -> dict[str, Any]:
    args = _build_parser().parse_args(argv)
    settings = load_settings()
    paths = DataPaths(settings.data_dir)
    paths.ensure_directories()

    region = (args.region or settings.region).strip() or settings.region
    bbox = _parse_bbox(args.bbox, settings.region_bbox)
    start = parse_utc_datetime(args.start)
    end = parse_utc_datetime(args.end)
    if end <= start:
        raise ValueError("--end must be after --start")

    sources: list[str] = []
    for source in _split_csv(args.sources):
        key = source.lower()
        if key not in SUPPORTED_SOURCES:
            raise ValueError(
                f"Unsupported source {source!r}; supported sources: {', '.join(SUPPORTED_SOURCES)}"
            )
        if key not in sources:
            sources.append(key)
    if not sources:
        raise ValueError("At least one source must be selected.")

    era5_file: Path | None = None
    if args.era5_file is not None:
        if not str(args.era5_file).strip():
            raise ValueError("--era5-file requires a non-empty file path.")
        if "era5" not in sources:
            raise ValueError("--era5-file requires --sources to include era5.")
        if args.no_ingest:
            raise ValueError("--era5-file cannot be combined with --no-ingest.")
        era5_file = Path(args.era5_file).expanduser()
        if not era5_file.is_file():
            raise ValueError(f"--era5-file does not exist or is not a file: {era5_file}")

    variables = normalise_variable_names(
        _split_csv(args.variables) if args.variables is not None else list(settings.era5_variables)
    ) if "era5" in sources else []
    products = resolve_products(
        _split_csv(args.products) if args.products is not None else list(settings.firms_products)
    ) if "firms" in sources else []

    analysis_config = _pipeline_config(settings, args) if not args.skip_analysis else None

    source_notes: dict[str, list[str]] = {source: [] for source in sources}
    ingestion_results: dict[str, Any] = {}
    ingestion_errors: dict[str, Any] = {}
    source_status_override: dict[str, str] = {}

    if not args.no_ingest:
        for source in sources:
            try:
                if source == "openaq":
                    ingestion_results[source] = _ingest_openaq(
                        settings,
                        paths,
                        start=start,
                        end=end,
                        max_sensors=args.openaq_max_sensors,
                        source_notes=source_notes[source],
                    )
                elif source == "era5":
                    request_config = ERA5RequestConfig(
                        region=region,
                        bbox=bbox,
                        start_time=start,
                        end_time=end,
                        variables=tuple(variables),
                        dataset=settings.era5_dataset,
                    )
                    if era5_file is not None:
                        outcome = ERA5Ingestion(None, paths).ingest(
                            request_config, local_file=era5_file
                        )
                    else:
                        if not settings.cdsapi_key and not settings.cdsapi_url and not settings.cdsapi_rc:
                            # Let the client resolve environment/CDSAPI_RC/~/.cdsapirc.
                            pass
                        with ERA5Client(
                            api_key=settings.cdsapi_key,
                            api_url=settings.cdsapi_url,
                            rc_path=settings.cdsapi_rc,
                            timeout_seconds=settings.era5_timeout_seconds,
                            max_retries=settings.era5_max_retries,
                        ) as client:
                            outcome = ERA5Ingestion(client, paths).ingest(request_config)
                    ingestion_results[source] = outcome.to_dict()
                elif source == "firms":
                    with FIRMSClient(
                        settings.firms_map_key,
                        base_url=settings.firms_base_url,
                        timeout_seconds=settings.firms_timeout_seconds,
                        max_retries=settings.firms_max_retries,
                        min_interval_seconds=settings.firms_min_interval_seconds,
                    ) as client:
                        outcome = FIRMSIngestion(client, paths).ingest(
                            FIRMSIngestionConfig(
                                region=region,
                                bbox=bbox,
                                start_time=start,
                                end_time=end,
                                products=tuple(products),
                                check_availability=args.check_firms_availability,
                            )
                        )
                    ingestion_results[source] = outcome.to_dict()
            except (OpenAQError, IngestionError, ERA5Error, FIRMSError, ValueError) as exc:
                code = getattr(exc, "code", "INVALID_ARGUMENT")
                message = getattr(exc, "message", str(exc))
                details = getattr(exc, "details", {})
                ingestion_errors[source] = {
                    "code": code,
                    "message": message,
                    "details": details,
                }
                local_available = _has_local_source(paths, source)
                if local_available:
                    source_status_override[source] = "available"
                    source_notes[source].append(
                        f"Live {source} ingestion failed ({code}); existing local data was used."
                    )
                else:
                    source_status_override[source] = "failed"
                    source_notes[source].append(
                        f"Live {source} ingestion failed ({code}); no local source data is available."
                    )
            except Exception as exc:  # noqa: BLE001 - keep pipeline reproducible with explicit failure notes
                ingestion_errors[source] = {
                    "code": "INTERNAL_ERROR",
                    "message": "Source ingestion failed unexpectedly.",
                    "details": {"reason": type(exc).__name__},
                }
                local_available = _has_local_source(paths, source)
                source_status_override[source] = "available" if local_available else "failed"
                if local_available:
                    source_notes[source].append(
                        "Live source ingestion failed unexpectedly; existing local data was used."
                    )
                else:
                    source_notes[source].append(
                        "Live source ingestion failed unexpectedly; no local source data is available."
                    )
            else:
                source_status_override[source] = "available"

    dataset = build_investigation_dataset(
        paths,
        region=region,
        bbox=bbox,
        start_time=start,
        end_time=end,
        sources=sources,
        source_status=source_status_override if not args.no_ingest else None,
        source_notes=source_notes,
    )
    dataset_path, dataset_metadata_path = save_investigation_dataset(paths, dataset)
    output: dict[str, Any] = {
        "status": "completed",
        "region": region,
        "bbox": list(bbox.as_tuple()),
        "start_time": format_utc(start),
        "end_time": format_utc(end),
        "sources_requested": sources,
        "source_status": dataset.source_status,
        "dataset": {
            "dataset_id": dataset.dataset_id,
            "path": paths.relative(dataset_path),
            "metadata_path": paths.relative(dataset_metadata_path),
            "counts": {
                "air_quality_observations": len(dataset.air_quality_observations),
                "meteorological_observations": len(dataset.meteorological_observations),
                "fire_detections": len(dataset.fire_detections),
                "temporal_alignment_hours": len(dataset.temporal_alignment),
            },
            "limitations": dataset.limitations,
        },
        "ingestion": ingestion_results,
        "ingestion_errors": ingestion_errors,
        "source_notes": dataset.source_notes,
    }
    if not args.skip_analysis:
        assert analysis_config is not None
        result = run_deterministic_analysis(dataset, config=analysis_config)
        result_path, result_metadata_path = save_analysis_result(paths, result)
        output["analysis"] = {
            "analysis_id": result.analysis_id,
            "path": paths.relative(result_path),
            "metadata_path": paths.relative(result_metadata_path),
            "metric_count": len(result.metrics),
            "episode_count": len(result.episodes),
            "evidence_count": len(result.evidence),
            "metric_names": sorted({metric.metric_name for metric in result.metrics}),
            "hypotheses": [
                {
                    "hypothesis_id": summary.hypothesis_id,
                    "name": summary.name,
                    "outcome": summary.outcome,
                    "confidence": summary.confidence,
                }
                for summary in result.hypothesis_evidence_summaries
            ],
        }
    return output


def main(argv: list[str] | None = None) -> int:
    try:
        output = run_pipeline(argv)
    except Exception as exc:  # noqa: BLE001 - CLI reports structured errors
        code = getattr(exc, "code", "INVALID_ARGUMENT")
        details = getattr(exc, "details", {})
        message = getattr(exc, "message", str(exc))
        print(
            json.dumps(
                {"status": "error", "error": {"code": code, "message": message, "details": details}},
                indent=2,
            )
        )
        return 1
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
