"""Backend configuration loaded from environment variables.

Values are read from the process environment first, then from an optional
``.env`` file at the repository root. Real credentials are never committed;
``.env.example`` documents the supported variables.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_DIR = REPO_ROOT / "data"
DEFAULT_DOTENV_PATH = REPO_ROOT / ".env"


def parse_dotenv(path: Path) -> dict[str, str]:
    """Parse a simple ``KEY=VALUE`` dotenv file without external dependencies."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def _read(source: Mapping[str, str], name: str) -> str | None:
    value = source.get(name)
    if value is None:
        return None
    value = value.strip()
    return value or None


def _as_int(value: str | None, default: int) -> int:
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _as_float(value: str | None, default: float) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _as_tuple(value: str | None, default: tuple[float, ...]) -> tuple[float, ...]:
    if not value:
        return default
    try:
        parts = tuple(float(item.strip()) for item in value.split(","))
    except ValueError:
        return default
    return parts if len(parts) == len(default) else default


def _as_list(value: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    if not value:
        return default
    items = tuple(item.strip() for item in value.split(",") if item.strip())
    return items or default


@dataclass(frozen=True)
class Settings:
    """Resolved runtime settings for the API and ingestion pipeline."""

    app_name: str = "aerotrace-api"
    app_version: str = "1.1.0"
    api_version: str = "v1"
    contract_version: str = "1.1"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    data_dir: Path = DEFAULT_DATA_DIR
    region: str = "Delhi-NCR"
    region_bbox: tuple[float, float, float, float] = (76.5, 28.0, 78.0, 29.0)
    region_center: tuple[float, float] = (28.6139, 77.2090)
    openaq_api_key: str | None = None
    openaq_base_url: str = "https://api.openaq.org/v3"
    openaq_timeout_seconds: float = 30.0
    openaq_max_retries: int = 3
    openaq_min_interval_seconds: float = 1.0
    openaq_search_radius_m: int = 25_000
    openaq_max_pages_locations: int = 5
    openaq_max_pages_sensors: int = 10
    openaq_max_pages_measurements: int = 20
    openaq_measurements_page_limit: int = 1000
    openaq_sensors_page_limit: int = 100
    ingestion_min_coverage_percent: float = 100.0
    freshness_tolerance_seconds: int | None = None
    # NASA FIRMS
    firms_map_key: str | None = None
    firms_base_url: str = "https://firms.modaps.eosdis.nasa.gov/api"
    firms_timeout_seconds: float = 30.0
    firms_max_retries: int = 3
    firms_min_interval_seconds: float = 1.0
    firms_products: tuple[str, ...] = ("VIIRS_SNPP_NRT", "MODIS_NRT")
    # Copernicus CDS / ERA5
    cdsapi_key: str | None = None
    cdsapi_url: str | None = None
    cdsapi_rc: str | None = None
    era5_dataset: str = "reanalysis-era5-single-levels"
    era5_variables: tuple[str, ...] = (
        "wind_u_10m",
        "wind_v_10m",
        "temperature_2m",
        "boundary_layer_height",
        "surface_pressure",
    )
    era5_timeout_seconds: float = 120.0
    era5_max_retries: int = 5
    # Deterministic analysis screening defaults (see ml/feature_engineering/analysis.py)
    analysis_pm25_episode_threshold_ugm3: float = 60.0
    analysis_min_affected_stations: int = 1
    analysis_low_wind_threshold_ms: float = 2.0
    analysis_shallow_boundary_layer_threshold_m: float = 500.0
    analysis_fire_proximity_radius_km: float = 100.0


def load_settings(
    env: Mapping[str, str] | None = None,
    *,
    dotenv_path: Path | None = DEFAULT_DOTENV_PATH,
) -> Settings:
    """Build :class:`Settings` from the environment and an optional ``.env`` file."""
    environment = dict(os.environ if env is None else env)
    dotenv = parse_dotenv(dotenv_path) if dotenv_path is not None else {}
    source: dict[str, str] = {**dotenv, **environment}

    data_dir_raw = _read(source, "AEROTRACE_DATA_DIR")
    data_dir = Path(data_dir_raw).expanduser().resolve() if data_dir_raw else DEFAULT_DATA_DIR

    bbox = _as_tuple(_read(source, "AEROTRACE_REGION_BBOX"), (76.5, 28.0, 78.0, 29.0))
    center = _as_tuple(_read(source, "AEROTRACE_REGION_CENTER"), (28.6139, 77.2090))

    tolerance_raw = _read(source, "DATA_FRESHNESS_TOLERANCE_SECONDS")
    tolerance = _as_int(tolerance_raw, -1) if tolerance_raw is not None else None
    if tolerance is not None and tolerance < 0:
        tolerance = None

    return Settings(
        app_name=_read(source, "APP_NAME") or "aerotrace-api",
        app_version=_read(source, "APP_VERSION") or "1.1.0",
        host=_read(source, "API_HOST") or "127.0.0.1",
        port=_as_int(_read(source, "API_PORT"), 8000),
        log_level=(_read(source, "LOG_LEVEL") or "INFO").upper(),
        cors_origins=_as_list(
            _read(source, "CORS_ALLOW_ORIGINS"),
            ("http://localhost:5173", "http://127.0.0.1:5173"),
        ),
        data_dir=data_dir,
        region=_read(source, "AEROTRACE_REGION") or "Delhi-NCR",
        region_bbox=(bbox[0], bbox[1], bbox[2], bbox[3]),  # type: ignore[arg-type]
        region_center=(center[0], center[1]),  # type: ignore[arg-type]
        openaq_api_key=_read(source, "OPENAQ_API_KEY"),
        openaq_base_url=_read(source, "OPENAQ_BASE_URL") or "https://api.openaq.org/v3",
        openaq_timeout_seconds=_as_float(_read(source, "OPENAQ_TIMEOUT_SECONDS"), 30.0),
        openaq_max_retries=_as_int(_read(source, "OPENAQ_MAX_RETRIES"), 3),
        openaq_min_interval_seconds=_as_float(_read(source, "OPENAQ_MIN_INTERVAL_SECONDS"), 1.0),
        openaq_search_radius_m=_as_int(_read(source, "OPENAQ_SEARCH_RADIUS_M"), 25_000),
        openaq_max_pages_locations=_as_int(_read(source, "OPENAQ_MAX_PAGES_LOCATIONS"), 5),
        openaq_max_pages_sensors=_as_int(_read(source, "OPENAQ_MAX_PAGES_SENSORS"), 10),
        openaq_max_pages_measurements=_as_int(_read(source, "OPENAQ_MAX_PAGES_MEASUREMENTS"), 20),
        openaq_measurements_page_limit=_as_int(_read(source, "OPENAQ_MEASUREMENTS_PAGE_LIMIT"), 1000),
        openaq_sensors_page_limit=_as_int(_read(source, "OPENAQ_SENSORS_PAGE_LIMIT"), 100),
        ingestion_min_coverage_percent=_as_float(_read(source, "INGESTION_MIN_COVERAGE_PERCENT"), 100.0),
        freshness_tolerance_seconds=tolerance,
        firms_map_key=_read(source, "FIRMS_MAP_KEY"),
        firms_base_url=_read(source, "FIRMS_BASE_URL")
        or "https://firms.modaps.eosdis.nasa.gov/api",
        firms_timeout_seconds=_as_float(_read(source, "FIRMS_TIMEOUT_SECONDS"), 30.0),
        firms_max_retries=_as_int(_read(source, "FIRMS_MAX_RETRIES"), 3),
        firms_min_interval_seconds=_as_float(
            _read(source, "FIRMS_MIN_INTERVAL_SECONDS"), 1.0
        ),
        firms_products=_as_list(
            _read(source, "FIRMS_PRODUCTS"), ("VIIRS_SNPP_NRT", "MODIS_NRT")
        ),
        cdsapi_key=_read(source, "CDSAPI_KEY"),
        cdsapi_url=_read(source, "CDSAPI_URL"),
        cdsapi_rc=_read(source, "CDSAPI_RC"),
        era5_dataset=_read(source, "ERA5_DATASET")
        or "reanalysis-era5-single-levels",
        era5_variables=_as_list(
            _read(source, "ERA5_VARIABLES"),
            (
                "wind_u_10m",
                "wind_v_10m",
                "temperature_2m",
                "boundary_layer_height",
                "surface_pressure",
            ),
        ),
        era5_timeout_seconds=_as_float(_read(source, "ERA5_TIMEOUT_SECONDS"), 120.0),
        era5_max_retries=_as_int(_read(source, "ERA5_MAX_RETRIES"), 5),
        analysis_pm25_episode_threshold_ugm3=_as_float(
            _read(source, "ANALYSIS_PM25_EPISODE_THRESHOLD_UGM3"), 60.0
        ),
        analysis_min_affected_stations=_as_int(
            _read(source, "ANALYSIS_MIN_AFFECTED_STATIONS"), 1
        ),
        analysis_low_wind_threshold_ms=_as_float(
            _read(source, "ANALYSIS_LOW_WIND_THRESHOLD_MS"), 2.0
        ),
        analysis_shallow_boundary_layer_threshold_m=_as_float(
            _read(source, "ANALYSIS_SHALLOW_BOUNDARY_LAYER_THRESHOLD_M"), 500.0
        ),
        analysis_fire_proximity_radius_km=_as_float(
            _read(source, "ANALYSIS_FIRE_PROXIMITY_RADIUS_KM"), 100.0
        ),
    )
