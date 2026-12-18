"""ERA5 hourly reanalysis ingestion and standardisation.

Raw NetCDF downloads are preserved under ``data/raw/era5/`` and converted into
canonical :class:`MeteorologicalObservation` records that keep source units,
grid coordinates, timestamps and retrieval provenance.  ERA5 records are always
labelled ``data_nature="reanalysed"`` and are never presented as direct station
observations. Missing grid values remain ``null`` and are flagged.
"""

from __future__ import annotations

import hashlib
import math
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from ..environmental import (
    MeteorologicalObservation,
    MeteorologicalObservationStoreFile,
)
from ..models import (
    CoverageGap,
    DataCoverage,
    Provenance,
    Quality,
    VariableCoverage,
    format_utc,
    utc_now,
)
from ..provenance import new_run_id
from ..spatial import BoundingBox, make_grid_cell
from ..storage import DataPaths, read_json, write_json_atomic
from ..temporal import date_range_inclusive, floor_to_hour, iter_hours
from .client import (
    ERA5Client,
    ERA5ConfigurationError,
    ERA5Error,
    ERA5IncompleteDownloadError,
    ERA5ResponseError,
)

PROCESSING_VERSION = "1.1"

# canonical variable -> CDS requested variable name
CANONICAL_ERA5_VARIABLES: dict[str, str] = {
    "wind_u_10m": "10m_u_component_of_wind",
    "wind_v_10m": "10m_v_component_of_wind",
    "temperature_2m": "2m_temperature",
    "boundary_layer_height": "boundary_layer_height",
    "surface_pressure": "surface_pressure",
}
DEFAULT_ERA5_VARIABLES: tuple[str, ...] = tuple(CANONICAL_ERA5_VARIABLES.keys())

_LONG_NAME_TO_CANONICAL = {value: key for key, value in CANONICAL_ERA5_VARIABLES.items()}
_SHORT_NAME_ALIASES: dict[str, tuple[str, ...]] = {
    "wind_u_10m": ("u10", "10u", "u10m"),
    "wind_v_10m": ("v10", "10v", "v10m"),
    "temperature_2m": ("t2m", "2t", "t2"),
    "boundary_layer_height": ("blh",),
    "surface_pressure": ("sp",),
}
_EXPECTED_UNITS: dict[str, str] = {
    "wind_u_10m": "m/s",
    "wind_v_10m": "m/s",
    "temperature_2m": "K",
    "boundary_layer_height": "m",
    "surface_pressure": "Pa",
}
_UNIT_ALIASES: dict[str, set[str]] = {
    "m/s": {"m/s", "m s**-1", "m s-1", "m s^-1", "ms-1", "ms**-1"},
    "K": {"k"},
    "m": {"m", "meter", "metre", "meters", "metres"},
    "Pa": {"pa", "pascal", "pascals"},
}


class ERA5IngestionError(ERA5Error):
    code = "ERA5_INGESTION_ERROR"


class ERA5LocalFileError(ERA5IngestionError):
    """A supplied local ERA5 NetCDF file cannot be used for ingestion."""

    code = "ERA5_LOCAL_FILE_ERROR"


@dataclass(frozen=True)
class ERA5RequestConfig:
    region: str
    bbox: BoundingBox
    start_time: datetime
    end_time: datetime
    variables: Sequence[str] = DEFAULT_ERA5_VARIABLES
    dataset: str = "reanalysis-era5-single-levels"
    product_type: str = "reanalysis"


@dataclass(frozen=True)
class ERA5IngestionOutcome:
    run_id: str
    job_type: str
    counts: dict[str, int]
    warnings: list[str]
    manifest: str
    outputs: list[str]
    raw_files: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "job_type": self.job_type,
            "counts": dict(self.counts),
            "warnings": list(self.warnings),
            "manifest": self.manifest,
            "outputs": list(self.outputs),
            "raw_files": list(self.raw_files),
        }


def normalise_variable_names(variables: Sequence[str] | None) -> list[str]:
    """Validate and canonicalise requested ERA5 variable names."""
    if variables is None:
        requested = list(DEFAULT_ERA5_VARIABLES)
    else:
        requested = [str(item).strip() for item in variables if str(item).strip()]
    if not requested:
        raise ERA5IngestionError(
            "At least one ERA5 variable must be requested.",
            code="ERA5_NO_VARIABLES_REQUESTED",
        )
    canonical: list[str] = []
    unknown: list[str] = []
    for item in requested:
        if item in CANONICAL_ERA5_VARIABLES:
            key = item
        elif item in _LONG_NAME_TO_CANONICAL:
            key = _LONG_NAME_TO_CANONICAL[item]
        else:
            key = next(
                (
                    canonical_name
                    for canonical_name, aliases in _SHORT_NAME_ALIASES.items()
                    if item.lower() in aliases
                ),
                "",
            )
        if not key:
            unknown.append(item)
        elif key not in canonical:
            canonical.append(key)
    if unknown:
        raise ERA5IngestionError(
            "One or more requested ERA5 variables are not supported by this adapter.",
            code="ERA5_UNKNOWN_VARIABLE",
            details={"unknown_variables": sorted(unknown), "supported": sorted(CANONICAL_ERA5_VARIABLES)},
        )
    return canonical


def _validate_window(start_time: datetime, end_time: datetime) -> tuple[datetime, datetime]:
    if start_time.tzinfo is None or end_time.tzinfo is None:
        raise ERA5IngestionError(
            "ERA5 start_time and end_time must be timezone-aware UTC timestamps.",
            code="ERA5_INVALID_WINDOW",
        )
    start = start_time.astimezone(timezone.utc)
    end = end_time.astimezone(timezone.utc)
    if end <= start:
        raise ERA5IngestionError(
            "ERA5 end_time must be after start_time.",
            code="ERA5_INVALID_WINDOW",
        )
    return start, end


def requested_hours(start_time: datetime, end_time: datetime) -> list[datetime]:
    """UTC hours covered by a request using half-open window semantics."""
    return iter_hours(floor_to_hour(start_time), end_time)


def build_era5_requests(
    *,
    start_time: datetime,
    end_time: datetime,
    bbox: BoundingBox,
    variables: Sequence[str] | None = None,
    dataset: str = "reanalysis-era5-single-levels",
    product_type: str = "reanalysis",
) -> list[dict[str, Any]]:
    """Build exact CDS requests without Cartesian-product extra dates.

    CDS accepts lists of years/months/days/times whose Cartesian product is
    requested. Hours are therefore grouped by identical month and time-of-day
    sets so only requested UTC hours are downloaded. Windows spanning multiple
    months or partial days can produce multiple requests.
    """
    start, end = _validate_window(start_time, end_time)
    canonical = normalise_variable_names(variables)
    cds_variables = [CANONICAL_ERA5_VARIABLES[name] for name in canonical]
    hours = requested_hours(start, end)
    if not hours:
        raise ERA5IngestionError(
            "The requested ERA5 window contains no UTC hours.",
            code="ERA5_INVALID_WINDOW",
        )

    day_times: dict[tuple[int, int, int], set[str]] = {}
    for hour in hours:
        day_times.setdefault((hour.year, hour.month, hour.day), set()).add(f"{hour.hour:02d}:00")

    groups: dict[tuple[int, int, tuple[str, ...]], set[str]] = {}
    for (year, month, day), times in day_times.items():
        key = (year, month, tuple(sorted(times)))
        groups.setdefault(key, set()).add(f"{day:02d}")

    requests: list[dict[str, Any]] = []
    ordered_groups = sorted(
        groups.items(),
        key=lambda item: (
            item[0][0],
            item[0][1],
            min(item[1]),
            item[0][2],
        ),
    )
    for (year, month, times), days in ordered_groups:
        requests.append(
            {
                "product_type": [product_type],
                "variable": list(cds_variables),
                "year": [f"{year:04d}"],
                "month": [f"{month:02d}"],
                "day": sorted(days),
                "time": list(times),
                "area": list(bbox.as_cds_area()),
                "data_format": "netcdf",
                "download_format": "unarchived",
            }
        )
    # Include the requested window metadata in a deterministic wrapper via
    # caller context; the request dictionaries themselves use only CDS fields.
    return requests


def build_era5_request(
    *,
    start_time: datetime,
    end_time: datetime,
    bbox: BoundingBox,
    variables: Sequence[str] | None = None,
    dataset: str = "reanalysis-era5-single-levels",
    product_type: str = "reanalysis",
) -> dict[str, Any]:
    """Return a single exact CDS request or raise if the window needs splitting."""
    requests = build_era5_requests(
        start_time=start_time,
        end_time=end_time,
        bbox=bbox,
        variables=variables,
        dataset=dataset,
        product_type=product_type,
    )
    if len(requests) != 1:
        raise ERA5IngestionError(
            "The requested ERA5 window requires multiple CDS requests; use build_era5_requests().",
            code="ERA5_WINDOW_REQUIRES_SPLITTING",
            details={"request_count": len(requests)},
        )
    return requests[0]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_local_file(path: Path) -> None:
    """Fail fast when a caller-supplied ERA5 NetCDF file is unusable."""
    if not path.exists():
        raise ERA5LocalFileError(
            "The supplied ERA5 NetCDF file does not exist.",
            code="ERA5_LOCAL_FILE_NOT_FOUND",
            details={"source_file_name": path.name},
        )
    if not path.is_file():
        raise ERA5LocalFileError(
            "The supplied ERA5 path is not a file.",
            code="ERA5_LOCAL_FILE_NOT_FOUND",
            details={"source_file_name": path.name},
        )
    if path.stat().st_size == 0:
        raise ERA5LocalFileError(
            "The supplied ERA5 NetCDF file is empty.",
            code="ERA5_LOCAL_FILE_INVALID",
            details={"source_file_name": path.name, "bytes": 0},
        )
    try:
        import netCDF4
    except ImportError as exc:  # pragma: no cover
        raise ERA5IngestionError(
            "netCDF4 is required to standardise ERA5 files.",
            code="ERA5_DEPENDENCY_MISSING",
            details={"required_package": "netCDF4"},
        ) from exc
    try:
        with netCDF4.Dataset(path, "r"):
            pass
    except Exception as exc:  # noqa: BLE001 - malformed/non-NetCDF local file
        raise ERA5LocalFileError(
            "The supplied ERA5 file is not a readable NetCDF file.",
            code="ERA5_LOCAL_FILE_INVALID",
            details={
                "source_file_name": path.name,
                "upstream_error_type": type(exc).__name__,
            },
        ) from exc


def make_meteorological_observation_id(
    dataset: str, variable: str, timestamp: datetime, latitude: float, longitude: float
) -> str:
    digest = hashlib.sha256(
        f"ERA5|{dataset}|{variable}|{format_utc(timestamp)}|{latitude:.4f}|{longitude:.4f}".encode(
            "utf-8"
        )
    ).hexdigest()[:16]
    return f"met_{digest}"


def _canonical_unit(raw_unit: str | None, canonical_variable: str) -> tuple[str | None, bool | None]:
    """Return ``(canonical_unit, matches_expected)`` without rescaling values."""
    if raw_unit is None or not str(raw_unit).strip():
        return None, None
    text = str(raw_unit).strip()
    expected = _EXPECTED_UNITS[canonical_variable]
    key = " ".join(text.lower().split())
    if key in _UNIT_ALIASES[expected]:
        return expected, True
    return text, False


def _is_missing_scalar(value: Any, mask: Any = None) -> bool:
    if mask is True or mask is np.bool_(True):
        return True
    if value is None:
        return True
    try:
        number = float(value)
    except (TypeError, ValueError):
        return True
    return not math.isfinite(number)


def _convert_time_values(time_variable: Any) -> tuple[list[datetime], list[float], str | None]:
    raw_values = np.asarray(time_variable[:])
    numeric_values = [float(item) for item in raw_values.reshape(-1)]
    units = getattr(time_variable, "units", None)
    if not units:
        raise ERA5ResponseError(
            "ERA5 NetCDF time coordinate has no CF time units.",
            details={"reason": "time_units_missing"},
        )
    calendar = str(getattr(time_variable, "calendar", "standard") or "standard")
    try:
        import netCDF4

        converted = netCDF4.num2date(
            numeric_values,
            units=str(units),
            calendar=calendar,
            only_use_cftime_datetimes=False,
            only_use_python_datetimes=True,
        )
    except Exception as exc:  # noqa: BLE001 - surface a clean response error
        raise ERA5ResponseError(
            "ERA5 NetCDF time coordinate could not be decoded.",
            details={"reason": "time_decode_failed", "upstream_error_type": type(exc).__name__},
        ) from exc
    if isinstance(converted, np.ndarray):
        items = [item for item in converted.reshape(-1)]
    elif isinstance(converted, (list, tuple)):
        items = list(converted)
    else:
        items = [converted]
    timestamps: list[datetime] = []
    for item in items:
        if hasattr(item, "to_datetime"):
            try:
                item = item.to_datetime()
            except Exception:  # pragma: no cover - calendar-specific fallback
                pass
        if not isinstance(item, datetime):
            try:
                item = datetime(
                    item.year,
                    item.month,
                    item.day,
                    getattr(item, "hour", 0),
                    getattr(item, "minute", 0),
                    getattr(item, "second", 0),
                    getattr(item, "microsecond", 0),
                    tzinfo=timezone.utc,
                )
            except Exception as exc:  # noqa: BLE001
                raise ERA5ResponseError(
                    "ERA5 NetCDF time coordinate returned an unsupported calendar value.",
                    details={"reason": "time_value_unsupported", "calendar": calendar},
                ) from exc
        if item.tzinfo is None or item.utcoffset() is None:
            item = item.replace(tzinfo=timezone.utc)
        else:
            item = item.astimezone(timezone.utc)
        timestamps.append(item)
    return timestamps, numeric_values, str(units)


def _coordinate_name(dataset: Any, standard_names: set[str], fallback: set[str], axis: str) -> str:
    for name, variable in dataset.variables.items():
        std = str(getattr(variable, "standard_name", "") or "").lower()
        axis_attr = str(getattr(variable, "axis", "") or "").upper()
        if std in standard_names or axis_attr == axis:
            return name
    for name in dataset.variables:
        if name.lower() in fallback:
            return name
    raise ERA5ResponseError(
        "ERA5 NetCDF file is missing a required coordinate.",
        details={"missing_coordinate": sorted(fallback)[0]},
    )


def _find_data_variable(dataset: Any, canonical_variable: str) -> str | None:
    aliases = set(_SHORT_NAME_ALIASES[canonical_variable])
    long_name = CANONICAL_ERA5_VARIABLES[canonical_variable]
    for name, variable in dataset.variables.items():
        if name in aliases or name == long_name:
            return name
        for attr in ("long_name", "standard_name", "short_name"):
            value = str(getattr(variable, attr, "") or "").strip()
            if value == long_name or value in aliases:
                return name
    return None


def _extract_variable_cube(
    dataset: Any,
    variable_name: str,
    coordinate_dimensions: dict[str, str],
) -> tuple[np.ma.MaskedArray, list[str]]:
    variable = dataset.variables[variable_name]
    arr = variable[...]
    dims = list(variable.dimensions)
    target_dims = [coordinate_dimensions[key] for key in ("time", "latitude", "longitude")]
    warnings: list[str] = []
    for axis in reversed(range(len(dims))):
        if dims[axis] not in target_dims:
            if arr.shape[axis] != 1:
                raise ERA5ResponseError(
                    "ERA5 NetCDF variable has an unsupported extra dimension.",
                    details={
                        "variable": variable_name,
                        "dimension": dims[axis],
                        "size": int(arr.shape[axis]),
                    },
                )
            arr = np.take(arr, 0, axis=axis)
            dims.pop(axis)
            warnings.append(
                f"ERA5 variable {variable_name} had a single-length extra dimension that was squeezed."
            )
    if sorted(dims) != sorted(target_dims):
        raise ERA5ResponseError(
            "ERA5 NetCDF variable does not cover time, latitude and longitude.",
            details={"variable": variable_name, "dimensions": dims},
        )
    order = [dims.index(dim) for dim in target_dims]
    if order != [0, 1, 2]:
        arr = np.transpose(arr, order)
    return arr, warnings


def _load_netcdf(
    path: Path,
    *,
    requested_variables: Sequence[str],
) -> dict[str, Any]:
    if not path.exists() or path.stat().st_size == 0:
        raise ERA5IncompleteDownloadError(
            "ERA5 raw download is missing or empty.",
            details={"target": path.name},
        )
    try:
        import netCDF4
    except ImportError as exc:  # pragma: no cover
        raise ERA5IngestionError(
            "netCDF4 is required to standardise ERA5 files.",
            code="ERA5_DEPENDENCY_MISSING",
            details={"required_package": "netCDF4"},
        ) from exc

    try:
        with netCDF4.Dataset(path, "r") as dataset:
            lat_name = _coordinate_name(dataset, {"latitude"}, {"latitude", "lat"}, "Y")
            lon_name = _coordinate_name(dataset, {"longitude"}, {"longitude", "lon"}, "X")
            time_name = _coordinate_name(dataset, {"time"}, {"valid_time", "time"}, "T")
            latitude_var = dataset.variables[lat_name]
            longitude_var = dataset.variables[lon_name]
            time_var = dataset.variables[time_name]
            latitudes = [float(item) for item in np.asarray(latitude_var[:]).reshape(-1)]
            longitudes = [float(item) for item in np.asarray(longitude_var[:]).reshape(-1)]
            timestamps, numeric_times, time_units = _convert_time_values(time_var)
            coordinate_dimensions = {
                "time": time_var.dimensions[0] if time_var.dimensions else time_name,
                "latitude": latitude_var.dimensions[0] if latitude_var.dimensions else lat_name,
                "longitude": longitude_var.dimensions[0] if longitude_var.dimensions else lon_name,
            }

            found: dict[str, dict[str, Any]] = {}
            warnings: list[str] = []
            for canonical_variable in requested_variables:
                variable_name = _find_data_variable(dataset, canonical_variable)
                if variable_name is None:
                    warnings.append(
                        f"Requested ERA5 variable {CANONICAL_ERA5_VARIABLES[canonical_variable]} "
                        f"({canonical_variable}) is unavailable in the downloaded NetCDF file; "
                        "no values were invented for it."
                    )
                    continue
                variable = dataset.variables[variable_name]
                cube, cube_warnings = _extract_variable_cube(
                    dataset, variable_name, coordinate_dimensions
                )
                warnings.extend(cube_warnings)
                raw_units = getattr(variable, "units", None)
                found[canonical_variable] = {
                    "netcdf_variable": variable_name,
                    "array": cube,
                    "original_unit": str(raw_units) if raw_units is not None else None,
                    "long_name": getattr(variable, "long_name", None),
                }
            global_attrs = {
                str(key): str(getattr(dataset, key))
                for key in getattr(dataset, "ncattrs", lambda: [])()
            }
            return {
                "latitudes": latitudes,
                "longitudes": longitudes,
                "timestamps": timestamps,
                "numeric_times": numeric_times,
                "time_units": time_units,
                "variables": found,
                "warnings": warnings,
                "global_attributes": global_attrs,
            }
    except ERA5Error:
        raise
    except Exception as exc:  # noqa: BLE001 - malformed/incomplete NetCDF
        raise ERA5ResponseError(
            "The ERA5 NetCDF download could not be parsed.",
            details={"reason": "netcdf_parse_failed", "upstream_error_type": type(exc).__name__},
        ) from exc


def _grid_resolution(values: Sequence[float]) -> float | None:
    ordered = sorted(set(float(item) for item in values))
    if len(ordered) < 2:
        return None
    spacings = [abs(b - a) for a, b in zip(ordered, ordered[1:]) if abs(b - a) > 0]
    if not spacings:
        return None
    return float(sorted(spacings)[len(spacings) // 2])


@dataclass
class _ERA5Run:
    paths: DataPaths
    config: ERA5RequestConfig
    variables: list[str]
    run_id: str = field(default_factory=lambda: new_run_id("era5"))
    started_at: datetime = field(default_factory=utc_now)
    raw_files: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    outputs: list[str] = field(default_factory=list)
    acquisition: dict[str, Any] = field(
        default_factory=lambda: {"acquisition_mode": "live_cds"}
    )

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    def add_output(self, path: Path) -> None:
        relative = self.paths.relative(path)
        if relative not in self.outputs:
            self.outputs.append(relative)

    def finish(
        self,
        *,
        status: str = "completed",
        error: ERA5Error | None = None,
    ) -> ERA5IngestionOutcome:
        completed_at = utc_now()
        manifest = {
            "run_id": self.run_id,
            "job_type": "era5",
            "status": status,
            "source": "ERA5 (Copernicus Climate Change Service)",
            "dataset": self.config.dataset,
            "data_nature": "reanalysed",
            "started_at": format_utc(self.started_at),
            "completed_at": format_utc(completed_at),
            "parameters": {
                "region": self.config.region,
                "bbox": list(self.config.bbox.as_tuple()),
                "cds_area": self.config.bbox.as_cds_area(),
                "start_time": format_utc(self.config.start_time),
                "end_time": format_utc(self.config.end_time),
                "requested_time_range_utc": [
                    format_utc(self.config.start_time),
                    format_utc(self.config.end_time),
                ],
                "variables": list(self.variables),
                "dataset": self.config.dataset,
                "product_type": self.config.product_type,
                "acquisition_mode": self.acquisition.get("acquisition_mode", "live_cds"),
            },
            "acquisition": dict(self.acquisition),
            "counts": dict(self.counts),
            "warnings": list(self.warnings),
            "raw_files": list(self.raw_files),
            "outputs": list(self.outputs),
            "error": (
                {"code": error.code, "message": error.message, "details": error.details}
                if error is not None
                else None
            ),
        }
        manifest_path = self.paths.era5_manifest_file(self.run_id)
        write_json_atomic(manifest_path, manifest)
        return ERA5IngestionOutcome(
            run_id=self.run_id,
            job_type="era5",
            counts=dict(self.counts),
            warnings=list(self.warnings),
            manifest=self.paths.relative(manifest_path),
            outputs=list(self.outputs),
            raw_files=[str(item["path"]) for item in self.raw_files],
        )


class ERA5Ingestion:
    """Coordinate ERA5 retrieval, NetCDF standardisation and persistence."""

    def __init__(self, client: ERA5Client | None, paths: DataPaths) -> None:
        self.client = client
        self.paths = paths

    def ingest(
        self,
        config: ERA5RequestConfig,
        *,
        local_file: Path | None = None,
    ) -> ERA5IngestionOutcome:
        start, end = _validate_window(config.start_time, config.end_time)
        resolved_config = ERA5RequestConfig(
            region=config.region,
            bbox=config.bbox,
            start_time=start,
            end_time=end,
            variables=tuple(normalise_variable_names(config.variables)),
            dataset=config.dataset,
            product_type=config.product_type,
        )
        run = _ERA5Run(paths=self.paths, config=resolved_config, variables=list(resolved_config.variables))
        local_source = Path(local_file) if local_file is not None else None
        try:
            if local_source is not None:
                run.acquisition = {
                    "acquisition_mode": "local_file",
                    "source_file_name": local_source.name,
                }
            requests = build_era5_requests(
                start_time=start,
                end_time=end,
                bbox=config.bbox,
                variables=resolved_config.variables,
                dataset=resolved_config.dataset,
                product_type=resolved_config.product_type,
            )
            run.counts["cds_requests"] = len(requests)
            run.counts["cds_requests_completed"] = 0
            run.counts["local_files_ingested"] = 0
            if local_source is not None and len(requests) != 1:
                raise ERA5LocalFileError(
                    "The requested ERA5 window requires multiple CDS requests; "
                    "a single local NetCDF file cannot be matched to them.",
                    code="ERA5_LOCAL_FILE_REQUEST_MISMATCH",
                    details={"request_count": len(requests)},
                )

            local_sha256: str | None = None
            local_processing_time: datetime | None = None
            if local_source is not None:
                _validate_local_file(local_source)
                source_stat = local_source.stat()
                source_modified = datetime.fromtimestamp(source_stat.st_mtime, tz=timezone.utc)
                local_processing_time = utc_now()
                local_sha256 = _sha256_file(local_source)
                run.acquisition = {
                    "acquisition_mode": "local_file",
                    "source_file_name": local_source.name,
                    "sha256": local_sha256,
                    "bytes": source_stat.st_size,
                    "source_file_modified_at": format_utc(source_modified),
                    "local_processing_at": format_utc(local_processing_time),
                }
                run.warn(
                    "ERA5 data were supplied as a local NetCDF file; retrieved_at records "
                    "the local processing time, not the original CDS download time."
                )

            raw_paths: list[Path] = []
            for index, request in enumerate(requests, start=1):
                target = (
                    self.paths.raw_era5_dir
                    / run.run_id
                    / f"era5_request_{index:04d}.nc"
                )
                if local_source is not None:
                    assert local_sha256 is not None and local_processing_time is not None
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(local_source, target)
                    copied_sha256 = _sha256_file(target)
                    if copied_sha256 != local_sha256:
                        raise ERA5LocalFileError(
                            "The local ERA5 file copy failed integrity verification.",
                            code="ERA5_LOCAL_FILE_COPY_FAILED",
                            details={"source_file_name": local_source.name},
                        )
                    raw_entry = {
                        "path": self.paths.relative(target),
                        "dataset": resolved_config.dataset,
                        "request": request,
                        "retrieved_at": format_utc(local_processing_time),
                        "retrieved_at_semantics": "local_file_processing_time",
                        "bytes": target.stat().st_size,
                        "sha256": copied_sha256,
                        "acquisition": "local_file",
                        "source_file_name": local_source.name,
                        "source_file_modified_at": run.acquisition.get(
                            "source_file_modified_at"
                        ),
                    }
                    run.counts["local_files_ingested"] += 1
                else:
                    if self.client is None:
                        raise ERA5ConfigurationError(
                            "A CDS client is required for live ERA5 ingestion.",
                            details={"required_component": "ERA5Client"},
                        )
                    metadata = self.client.retrieve(
                        request, target, dataset=resolved_config.dataset
                    )
                    retrieved_at = metadata.get("retrieved_at")
                    if isinstance(retrieved_at, datetime):
                        retrieval_time = format_utc(retrieved_at)
                    else:
                        retrieval_time = format_utc(utc_now())
                    raw_entry = {
                        "path": self.paths.relative(target),
                        "dataset": resolved_config.dataset,
                        "request": request,
                        "retrieved_at": retrieval_time,
                        "retrieved_at_semantics": "cds_retrieval_time",
                        "bytes": int(metadata.get("bytes", target.stat().st_size)),
                        "sha256": str(metadata.get("sha256") or _sha256_file(target)),
                    }
                    run.counts["cds_requests_completed"] += 1
                run.raw_files.append(raw_entry)
                raw_paths.append(target)

            all_latitudes: list[float] = []
            all_longitudes: list[float] = []
            parsed_files: list[dict[str, Any]] = []
            for raw_path in raw_paths:
                parsed = _load_netcdf(raw_path, requested_variables=resolved_config.variables)
                parsed_files.append(parsed)
                for message in parsed["warnings"]:
                    run.warn(message)
                all_latitudes.extend(parsed["latitudes"])
                all_longitudes.extend(parsed["longitudes"])

            latitudes = sorted(set(all_latitudes), reverse=True)
            longitudes = sorted(set(all_longitudes))
            lat_resolution = _grid_resolution(latitudes) or 0.0
            lon_resolution = _grid_resolution(longitudes) or lat_resolution
            grid_resolution = lat_resolution if lat_resolution > 0 else lon_resolution
            if grid_resolution <= 0:
                run.warn(
                    "ERA5 grid resolution could not be derived from coordinate spacing; "
                    "grid cell labels use 0.0 degrees and must be interpreted with caution."
                )

            hours_expected = requested_hours(start, end)
            expected_hours_set = set(hours_expected)
            observations: list[MeteorologicalObservation] = []
            variables_present: set[str] = set()
            returned_time_sets: dict[str, set[datetime]] = {}
            units_map: dict[str, str | None] = {}
            source_metadata: dict[str, Any] = {
                "requested_variables": list(resolved_config.variables),
                "cds_variables": {
                    canonical: CANONICAL_ERA5_VARIABLES[canonical]
                    for canonical in resolved_config.variables
                },
                "global_attributes": [
                    parsed.get("global_attributes", {}) for parsed in parsed_files
                ],
                "files": [
                    {
                        "raw_path": self.paths.relative(path),
                        "time_units": parsed.get("time_units"),
                    }
                    for path, parsed in zip(raw_paths, parsed_files)
                ],
                "acquisition": dict(run.acquisition),
                "note": (
                    "ERA5 is a reanalysis (model/data-assimilation) dataset, not a direct "
                    "ground-station observation. Values are preserved in source units."
                ),
            }

            for parsed, raw_path, raw_entry in zip(parsed_files, raw_paths, run.raw_files):
                timestamps = parsed["timestamps"]
                numeric_times = parsed["numeric_times"]
                time_units = parsed["time_units"]
                file_latitudes = parsed["latitudes"]
                file_longitudes = parsed["longitudes"]
                for canonical_variable, info in parsed["variables"].items():
                    variables_present.add(canonical_variable)
                    array = info["array"]
                    original_unit = info["original_unit"]
                    canonical_unit, unit_matches = _canonical_unit(original_unit, canonical_variable)
                    units_map[canonical_variable] = canonical_unit
                    if unit_matches is False:
                        run.warn(
                            f"ERA5 variable {canonical_variable} has unexpected unit {original_unit!r}; "
                            "values were not rescaled and records are flagged suspect."
                        )
                    elif canonical_unit is None:
                        run.warn(
                            f"ERA5 variable {canonical_variable} has no unit metadata; "
                            "records are flagged unit_missing."
                        )
                    data = np.ma.getdata(array)
                    mask = np.ma.getmaskarray(array)
                    returned_time_sets.setdefault(canonical_variable, set())
                    for time_index, timestamp in enumerate(timestamps):
                        if timestamp not in expected_hours_set:
                            run.warn(
                                "ERA5 NetCDF contained a timestamp outside the requested UTC window; "
                                "the extra value was not included in the standardised output."
                            )
                            continue
                        returned_time_sets[canonical_variable].add(timestamp)
                        numeric_time = (
                            numeric_times[time_index] if time_index < len(numeric_times) else None
                        )
                        for lat_index, latitude in enumerate(file_latitudes):
                            for lon_index, longitude in enumerate(file_longitudes):
                                raw_value = data[time_index, lat_index, lon_index]
                                masked = bool(mask[time_index, lat_index, lon_index])
                                value_none = _is_missing_scalar(raw_value, masked)
                                value = None if value_none else float(raw_value)
                                preserved_original: float | None = None
                                if not value_none:
                                    try:
                                        candidate = float(raw_value)
                                    except (TypeError, ValueError):
                                        candidate = float("nan")
                                    preserved_original = candidate if math.isfinite(candidate) else None
                                flags: list[str] = []
                                invalid = False
                                suspect = False
                                if value is None:
                                    flags.append("missing_value")
                                else:
                                    if not math.isfinite(value):
                                        flags.append("impossible_value")
                                        invalid = True
                                        value = None
                                    elif canonical_variable == "boundary_layer_height" and value < 0:
                                        flags.append("negative_value")
                                        invalid = True
                                        value = None
                                    elif canonical_variable == "surface_pressure" and value <= 0:
                                        flags.append("impossible_value")
                                        invalid = True
                                        value = None
                                if canonical_unit is None:
                                    flags.append("unit_missing")
                                    suspect = True
                                elif unit_matches is False:
                                    flags.append("unit_inconsistent")
                                    suspect = True
                                if invalid:
                                    status = "invalid"
                                elif value is None:
                                    status = "missing"
                                elif suspect:
                                    status = "suspect"
                                else:
                                    status = "valid"
                                grid_cell = make_grid_cell(
                                    latitude=latitude,
                                    longitude=longitude,
                                    resolution_degrees=grid_resolution,
                                )
                                source_record_id = (
                                    f"{info['netcdf_variable']}:{format_utc(timestamp)}:"
                                    f"{latitude:.4f}:{longitude:.4f}"
                                )
                                provenance = Provenance(
                                    dataset=resolved_config.dataset,
                                    source_record_id=source_record_id,
                                    ingestion_run_id=run.run_id,
                                    retrieved_at=raw_entry["retrieved_at"],
                                    processing_version=PROCESSING_VERSION,
                                    source_url=(
                                        "https://cds.climate.copernicus.eu/datasets/"
                                        "reanalysis-era5-single-levels"
                                    ),
                                    licence="Copernicus Climate Change Service licence (recorded_in_manifest)",
                                    source_parameter_name=CANONICAL_ERA5_VARIABLES[canonical_variable],
                                )
                                observations.append(
                                    MeteorologicalObservation(
                                        meteorological_observation_id=make_meteorological_observation_id(
                                            resolved_config.dataset,
                                            canonical_variable,
                                            timestamp,
                                            latitude,
                                            longitude,
                                        ),
                                        data_nature="reanalysed",
                                        dataset=resolved_config.dataset,
                                        provider="Copernicus Climate Data Store (ERA5)",
                                        variable=canonical_variable,
                                        source_variable_name=CANONICAL_ERA5_VARIABLES[canonical_variable],
                                        timestamp=timestamp,
                                        timestamp_semantics="instantaneous",
                                        source_timestamp_numeric=numeric_time,
                                        source_time_units=time_units,
                                        grid_cell=grid_cell,
                                        value=value,
                                        unit=canonical_unit,
                                        original_value=preserved_original,
                                        original_unit=original_unit,
                                        averaging_duration_seconds=None,
                                        quality=Quality(
                                            status=status,
                                            flags=list(dict.fromkeys(flags)),
                                        ),
                                        provenance=provenance,
                                    )
                                )

            if not variables_present:
                raise ERA5ResponseError(
                    "The downloaded ERA5 NetCDF file(s) contained none of the requested variables.",
                    details={
                        "requested_variables": list(resolved_config.variables),
                    },
                )

            missing_variables = [
                variable
                for variable in resolved_config.variables
                if variable not in variables_present
            ]
            for variable in missing_variables:
                run.warn(
                    f"Requested ERA5 variable {variable} was unavailable and has no observations."
                )

            expected_time_set = set(hours_expected)
            for variable in sorted(variables_present):
                absent = expected_time_set - returned_time_sets.get(variable, set())
                if absent:
                    run.warn(
                        f"ERA5 variable {variable} did not contain {len(absent)} requested UTC hour(s); "
                        "missing hours were not fabricated."
                    )

            # De-duplicate deterministically in case overlapping requests were made.
            deduped = {item.meteorological_observation_id: item for item in observations}
            ordered_observations = sorted(
                deduped.values(),
                key=lambda item: (
                    item.timestamp,
                    item.variable,
                    item.grid_cell.latitude,
                    item.grid_cell.longitude,
                ),
            )

            data_coverage = _build_coverage(
                observations=ordered_observations,
                expected_hour_count=len(hours_expected),
                grid_cell_count=max(len(latitudes) * len(longitudes), 0),
                variables=list(resolved_config.variables),
                start=start,
                end=end,
                expected_hours=hours_expected,
            )
            counts = {
                "observations_created": len(ordered_observations),
                "valid_observations": sum(
                    1 for item in ordered_observations if item.quality.status == "valid"
                ),
                "missing_value_observations": sum(
                    1
                    for item in ordered_observations
                    if "missing_value" in item.quality.flags
                ),
                "variables_requested": len(resolved_config.variables),
                "variables_available": len(variables_present),
                "grid_cells": len(latitudes) * len(longitudes),
                "hours_requested": len(hours_expected),
            }
            run.counts.update(counts)

            # Use the earliest raw retrieval timestamp for store-level provenance.
            first_retrieval = (
                self._parse_manifest_time(run.raw_files[0]["retrieved_at"])
                if run.raw_files
                else utc_now()
            )
            store = MeteorologicalObservationStoreFile(
                run_id=run.run_id,
                dataset=resolved_config.dataset,
                product_type=resolved_config.product_type,
                region=resolved_config.region,
                bbox=resolved_config.bbox,
                requested_start=start,
                requested_end=end,
                retrieved_at=first_retrieval,
                data_nature="reanalysed",
                grid_resolution_degrees=grid_resolution if grid_resolution > 0 else None,
                latitudes=latitudes,
                longitudes=longitudes,
                variables=sorted(variables_present),
                units={key: units_map.get(key) for key in sorted(variables_present)},
                source_metadata=source_metadata,
                warnings=list(run.warnings),
                coverage=data_coverage,
                observations=ordered_observations,
            )
            store_path = self.paths.era5_run_file(run.run_id)
            write_json_atomic(store_path, store)
            run.add_output(store_path)
            self._update_index(
                run_id=run.run_id,
                store_path=store_path,
                store=store,
                raw_files=run.raw_files,
                warnings=run.warnings,
            )
            run.add_output(self.paths.era5_index_file)
            return run.finish()
        except ERA5Error as exc:
            run.finish(status="failed", error=exc)
            raise
        except Exception as exc:  # noqa: BLE001
            wrapped = ERA5IngestionError(
                "ERA5 ingestion failed unexpectedly.",
                details={"reason": type(exc).__name__},
            )
            run.finish(status="failed", error=wrapped)
            raise wrapped from exc

    @staticmethod
    def _parse_manifest_time(value: str) -> datetime:
        from ..normalisation import parse_utc_datetime

        return parse_utc_datetime(value)

    def _update_index(
        self,
        *,
        run_id: str,
        store_path: Path,
        store: MeteorologicalObservationStoreFile,
        raw_files: Sequence[Mapping[str, Any]],
        warnings: Sequence[str],
    ) -> None:
        existing = read_json(self.paths.era5_index_file)
        entries: list[dict[str, Any]] = []
        if isinstance(existing, dict) and isinstance(existing.get("runs"), list):
            entries = [item for item in existing["runs"] if isinstance(item, dict)]
        entry = {
            "run_id": run_id,
            "dataset": store.dataset,
            "region": store.region,
            "bbox": list(store.bbox.as_tuple()),
            "requested_start": format_utc(store.requested_start),
            "requested_end": format_utc(store.requested_end),
            "retrieved_at": format_utc(store.retrieved_at),
            "store_path": self.paths.relative(store_path),
            "raw_files": [str(item["path"]) for item in raw_files],
            "variables": list(store.variables),
            "observation_count": len(store.observations),
            "warnings": list(warnings),
        }
        entries = [item for item in entries if item.get("run_id") != run_id]
        entries.append(entry)
        entries.sort(key=lambda item: str(item.get("run_id", "")))
        write_json_atomic(
            self.paths.era5_index_file,
            {
                "updated_at": format_utc(utc_now()),
                "runs": entries,
            },
        )


def _build_coverage(
    *,
    observations: Sequence[MeteorologicalObservation],
    expected_hour_count: int,
    grid_cell_count: int,
    variables: Sequence[str],
    start: datetime,
    end: datetime,
    expected_hours: Sequence[datetime],
) -> DataCoverage:
    variable_coverage: dict[str, VariableCoverage] = {}
    total_expected: int | None = 0
    total_observed = 0
    cells = max(grid_cell_count, 0)
    for variable in sorted(variables):
        variable_observations = [item for item in observations if item.variable == variable]
        expected = expected_hour_count * cells if cells > 0 else None
        observed = sum(1 for item in variable_observations if item.quality.status == "valid")
        missing = max(expected - observed, 0) if expected is not None else None
        completeness = min(observed / expected, 1.0) if expected else None
        variable_coverage[variable] = VariableCoverage(
            expected_records=expected,
            observed_records=observed,
            missing_records=missing,
            completeness=completeness,
        )
        total_observed += observed
        if total_expected is not None:
            if expected is None:
                total_expected = None
            else:
                total_expected += expected
    if not variables:
        total_expected = None
    overall_completeness = (
        min(total_observed / total_expected, 1.0)
        if total_expected and total_expected > 0
        else None
    )
    timestamps = [item.timestamp for item in observations]
    gaps: list[CoverageGap] = []
    if variables and cells > 0:
        valid_by_hour: dict[datetime, int] = {}
        for item in observations:
            if item.quality.status == "valid":
                valid_by_hour[item.timestamp] = valid_by_hour.get(item.timestamp, 0) + 1
        expected_per_hour = len(variables) * cells
        groups: list[tuple[datetime, datetime, int]] = []
        for hour in expected_hours:
            missing = max(expected_per_hour - valid_by_hour.get(hour, 0), 0)
            if missing <= 0:
                continue
            if groups and groups[-1][1] == hour:
                groups[-1] = (groups[-1][0], hour + timedelta(hours=1), groups[-1][2] + missing)
            else:
                groups.append((hour, hour + timedelta(hours=1), missing))
        for gap_start, gap_end, missing_records in groups:
            gaps.append(
                CoverageGap(
                    start_time=gap_start,
                    end_time=gap_end,
                    missing_records=missing_records,
                    reason="source_missing",
                )
            )
    return DataCoverage(
        requested_start=start,
        requested_end=end,
        available_start=min(timestamps) if timestamps else None,
        available_end=max(timestamps) if timestamps else None,
        expected_records=total_expected,
        observed_records=total_observed,
        missing_records=(
            max(total_expected - total_observed, 0) if total_expected is not None else None
        ),
        completeness=overall_completeness,
        gaps=gaps,
        variables=variable_coverage,
    )
