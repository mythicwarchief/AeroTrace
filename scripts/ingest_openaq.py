"""Command-line OpenAQ ingestion runner.

Examples
--------
Discover Delhi-NCR stations and sensors::

    .venv\\Scripts\\python.exe scripts/ingest_openaq.py discover

Retrieve historical PM2.5 measurements::

    .venv\\Scripts\\python.exe scripts/ingest_openaq.py measurements \
        --start 2026-12-01T00:00:00Z --end 2026-12-08T00:00:00Z --limit-sensors 3
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.data_processing.models import StationCatalogue  # noqa: E402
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
from ml.data_processing.storage import DataPaths, read_json  # noqa: E402
from services.api.app.config import load_settings  # noqa: E402


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest_openaq",
        description="Run OpenAQ discovery or measurement ingestion outside the API server.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    discover = subparsers.add_parser("discover", help="Discover Delhi-NCR stations and sensors")
    discover.add_argument("--radius-m", type=int, default=None, help="Search radius in metres")
    discover.add_argument("--max-pages", type=int, default=None, help="Maximum location pages")

    measurements = subparsers.add_parser(
        "measurements", help="Retrieve historical measurements for PM2.5 sensors"
    )
    measurements.add_argument("--start", required=True, help="UTC ISO 8601 start, e.g. 2026-12-01T00:00:00Z")
    measurements.add_argument("--end", required=True, help="UTC ISO 8601 end (exclusive)")
    measurements.add_argument(
        "--sensor-id",
        action="append",
        default=[],
        help="Canonical or source sensor identifier (repeatable)",
    )
    measurements.add_argument(
        "--location-id",
        action="append",
        default=[],
        help="Restrict default PM2.5 selection to these OpenAQ location IDs",
    )
    measurements.add_argument(
        "--max-pages-per-sensor", type=int, default=None, help="Page cap per sensor"
    )
    measurements.add_argument(
        "--limit-sensors",
        type=int,
        default=None,
        help="Limit the number of catalogue PM2.5 sensors when no --sensor-id is given",
    )
    return parser


def _limited_sensor_ids(paths: DataPaths, limit: int | None) -> list[str] | None:
    if not limit:
        return None
    payload = read_json(paths.catalogue_file)
    if payload is None:
        return None
    catalogue = StationCatalogue.model_validate(payload)
    pm25 = [sensor.sensor_id for sensor in catalogue.sensors if sensor.parameter == "PM2.5"]
    return pm25[:limit]


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    settings = load_settings()
    paths = DataPaths(settings.data_dir)
    paths.ensure_directories()

    if not settings.openaq_api_key:
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": {
                        "code": "OPENAQ_NOT_CONFIGURED",
                        "message": "OPENAQ_API_KEY is not configured; set it in .env or the environment.",
                    },
                }
            )
        )
        return 2

    try:
        with OpenAQClient(
            settings.openaq_api_key,
            base_url=settings.openaq_base_url,
            timeout_seconds=settings.openaq_timeout_seconds,
            max_retries=settings.openaq_max_retries,
            min_interval_seconds=settings.openaq_min_interval_seconds,
        ) as client:
            ingestion = OpenAQIngestion(client, paths)
            if args.command == "discover":
                outcome = ingestion.discover(
                    DiscoveryConfig(
                        region=settings.region,
                        bbox=settings.region_bbox,
                        search_center=settings.region_center,
                        search_radius_m=args.radius_m or settings.openaq_search_radius_m,
                        max_pages_locations=args.max_pages or settings.openaq_max_pages_locations,
                        max_pages_sensors=settings.openaq_max_pages_sensors,
                        page_limit=settings.openaq_sensors_page_limit,
                    )
                )
            else:
                sensor_ids = list(args.sensor_id) or _limited_sensor_ids(
                    paths, args.limit_sensors
                )
                outcome = ingestion.ingest_measurements(
                    MeasurementConfig(
                        start_time=parse_utc_datetime(args.start),
                        end_time=parse_utc_datetime(args.end),
                        sensor_ids=sensor_ids,
                        location_ids=list(args.location_id) or None,
                        max_pages_per_sensor=(
                            args.max_pages_per_sensor
                            or settings.openaq_max_pages_measurements
                        ),
                        page_limit=settings.openaq_measurements_page_limit,
                        min_coverage_percent=settings.ingestion_min_coverage_percent,
                    )
                )
    except (OpenAQError, IngestionError, ValueError) as exc:
        code = getattr(exc, "code", "INVALID_ARGUMENT")
        details = getattr(exc, "details", {})
        print(
            json.dumps(
                {"status": "error", "error": {"code": code, "message": str(exc), "details": details}},
                indent=2,
            )
        )
        return 1

    print(json.dumps({"status": "completed", **outcome.to_dict()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
