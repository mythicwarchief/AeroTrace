"""Normalisation of source records into the canonical observation schema.

Timestamp, pollutant-name and unit handling is deliberately conservative:
unknown units are preserved verbatim and never silently converted.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import (
    Location,
    Observation,
    Provenance,
    Sensor,
    Station,
    format_utc,
)
from .validation import (
    DEFAULT_MIN_COVERAGE_PERCENT,
    RecordValidationError,
    assess_quality,
)

POLLUTANT_ALIASES: dict[str, str] = {
    "pm25": "PM2.5",
    "pm2.5": "PM2.5",
    "pm2_5": "PM2.5",
    "pm10": "PM10",
    "no2": "NO2",
    "so2": "SO2",
    "co": "CO",
    "o3": "O3",
    "nox": "NOx",
    "no": "NO",
    "bc": "BC",
    "co2": "CO2",
}

# Notation-only unit aliases. Values are never rescaled by this table.
_UNIT_NOTATION: dict[str, str] = {
    "ug/m3": "ug/m3",
    "mg/m3": "mg/m3",
    "ng/m3": "ng/m3",
    "ppm": "ppm",
    "ppb": "ppb",
    "percent": "percent",
}

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)
_CLOCK_DURATION_RE = re.compile(r"^(?P<hours>\d+):(?P<minutes>\d{2}):(?P<seconds>\d{2})$")


@dataclass(frozen=True)
class TimestampInfo:
    utc: datetime | None
    local: str | None
    ambiguous: bool


def normalise_pollutant_name(source_name: str | None) -> tuple[str, bool]:
    """Map a source parameter name to a canonical variable name.

    Unknown names are returned unchanged (whitespace-stripped) so that no
    parameter is silently renamed into a different variable.
    """
    if source_name is None:
        return "", False
    cleaned = source_name.strip()
    if not cleaned:
        return "", False
    key = cleaned.lower().replace(" ", "")
    canonical = POLLUTANT_ALIASES.get(key)
    if canonical is None:
        return cleaned, False
    return canonical, True


def _unit_key(unit: str) -> str:
    key = unit.strip().lower()
    key = key.replace("\u03bc", "\u00b5")  # Greek mu -> micro sign
    key = key.replace("\u00b5g", "ug")
    key = key.replace("\u00b3", "3")
    return key.replace(" ", "")


def normalise_unit(original_unit: str | None) -> tuple[str | None, bool]:
    """Return ``(canonical_unit, recognised)`` without numeric conversion."""
    if original_unit is None:
        return None, False
    cleaned = original_unit.strip()
    if not cleaned:
        return None, False
    canonical = _UNIT_NOTATION.get(_unit_key(cleaned))
    if canonical is None:
        return cleaned, False
    return canonical, True


def parse_utc_datetime(text: str) -> datetime:
    """Parse an ISO 8601 timestamp into an aware UTC datetime."""
    candidate = text.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    parsed = datetime.fromisoformat(candidate)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"timestamp is not timezone-aware: {text!r}")
    return parsed.astimezone(timezone.utc)


def parse_optional_datetime(value: Any) -> datetime | None:
    """Parse a timestamp when possible, returning ``None`` otherwise.

    Accepts either a UTC ISO 8601 string or an OpenAQ ``{"utc": ...}`` object.
    """
    if isinstance(value, Mapping):
        value = value.get("utc")
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return parse_utc_datetime(value)
    except ValueError:
        return None


def parse_duration_seconds(value: Any) -> int | None:
    """Parse ISO 8601 or ``HH:MM:SS`` durations into whole seconds."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    match = _CLOCK_DURATION_RE.match(text)
    if match:
        hours, minutes, seconds = (int(match.group(part)) for part in ("hours", "minutes", "seconds"))
        return hours * 3600 + minutes * 60 + seconds
    match = _ISO_DURATION_RE.match(text.upper())
    if match:
        parts = {name: int(raw or 0) for name, raw in match.groupdict().items()}
        total = (
            parts["days"] * 86400
            + parts["hours"] * 3600
            + parts["minutes"] * 60
            + parts["seconds"]
        )
        return total or None
    return None


def normalise_source_timestamp(
    source_datetime: Mapping[str, Any] | None,
    source_timezone: str | None,
) -> TimestampInfo:
    """Normalise an OpenAQ ``datetime`` object to UTC.

    The original local timestamp is preserved separately. If only a local
    timestamp is available and its timezone is unknown, the record is marked
    ambiguous rather than guessed.
    """
    if not isinstance(source_datetime, Mapping):
        return TimestampInfo(utc=None, local=None, ambiguous=True)

    local_value = source_datetime.get("local")
    local_text = local_value if isinstance(local_value, str) else None
    utc_value = source_datetime.get("utc")
    if isinstance(utc_value, str) and utc_value.strip():
        try:
            return TimestampInfo(utc=parse_utc_datetime(utc_value), local=local_text, ambiguous=False)
        except ValueError:
            return TimestampInfo(utc=None, local=local_text, ambiguous=True)

    if local_text and source_timezone:
        try:
            zone = ZoneInfo(source_timezone)
        except (ZoneInfoNotFoundError, ValueError):
            return TimestampInfo(utc=None, local=local_text, ambiguous=True)
        try:
            parsed = datetime.fromisoformat(local_text)
        except ValueError:
            return TimestampInfo(utc=None, local=local_text, ambiguous=True)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=zone)
        return TimestampInfo(utc=parsed.astimezone(timezone.utc), local=local_text, ambiguous=False)

    return TimestampInfo(utc=None, local=local_text, ambiguous=True)


def make_observation_id(provider: str, location_id: str, sensor_id: str, timestamp: datetime) -> str:
    """Build a deterministic canonical observation identifier."""
    digest = hashlib.sha256(
        f"{provider}|{location_id}|{sensor_id}|{format_utc(timestamp)}".encode("utf-8")
    ).hexdigest()[:16]
    return f"obs_{digest}"


def make_source_record_id(location_id: str, sensor_id: str, timestamp: datetime) -> str:
    """Build a deterministic composite source record identifier."""
    return f"{location_id}:{sensor_id}:{format_utc(timestamp)}"


def _coerce_float(raw_value: Any) -> float | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, bool):
        raise RecordValidationError("measurement value is boolean")
    if isinstance(raw_value, (int, float)):
        value = float(raw_value)
    elif isinstance(raw_value, str):
        try:
            value = float(raw_value.strip())
        except ValueError as exc:
            raise RecordValidationError("measurement value is not numeric") from exc
    else:
        raise RecordValidationError("measurement value has an unsupported type")
    if not math.isfinite(value):
        raise RecordValidationError("measurement value is not a finite number")
    return value


def _measurement_coordinates(raw_measurement: Mapping[str, Any], fallback: Location) -> Location:
    coordinates = raw_measurement.get("coordinates")
    if isinstance(coordinates, Mapping):
        latitude = coordinates.get("latitude")
        longitude = coordinates.get("longitude")
        if isinstance(latitude, (int, float)) and isinstance(longitude, (int, float)):
            return Location(latitude=float(latitude), longitude=float(longitude))
    return fallback


def build_observation(
    *,
    raw_measurement: Mapping[str, Any],
    sensor: Sensor,
    station: Station,
    run_id: str,
    retrieved_at: datetime,
    endpoint: str,
    min_coverage_percent: float = DEFAULT_MIN_COVERAGE_PERCENT,
    dataset: str = "openaq-v3",
) -> Observation:
    """Convert one raw OpenAQ measurement or hourly aggregate into an observation.

    The ``dataset`` provenance value distinguishes raw measurements from
    hourly aggregates (``openaq-v3-hours``) and sets the explicit
    ``aggregation`` label.  Timestamp semantics and averaging duration are
    derived from ``period.datetimeFrom`` and ``period.datetimeTo``; missing or
    ambiguous timestamps are never guessed.  The canonical ``value`` is the
    OpenAQ record's ``value`` field; ``summary.avg`` is preserved separately in
    ``source_summary`` and is not substituted for it.
    """
    source_timezone = station.metadata.get("timezone")
    if not isinstance(source_timezone, str):
        source_timezone = None

    raw_datetime = raw_measurement.get("datetime")
    timestamp_info = normalise_source_timestamp(
        raw_datetime if isinstance(raw_datetime, Mapping) else None,
        source_timezone,
    )

    period = raw_measurement.get("period")
    period = period if isinstance(period, Mapping) else {}
    period_start_raw = period.get("datetimeFrom")
    period_end_raw = period.get("datetimeTo")
    period_start = parse_optional_datetime(period_start_raw)
    period_end = parse_optional_datetime(period_end_raw)

    local_timestamp = timestamp_info.local
    if local_timestamp is None and isinstance(period_end_raw, Mapping):
        local_value = period_end_raw.get("local")
        if isinstance(local_value, str):
            local_timestamp = local_value

    timestamp = timestamp_info.utc
    semantics = "unknown"
    averaging_seconds = parse_duration_seconds(period.get("interval"))
    period_time_used = False

    if period_start is not None and period_end is not None and period_end > period_start:
        timestamp = period_end
        semantics = "period_end"
        averaging_seconds = int((period_end - period_start).total_seconds())
        period_time_used = True

    if timestamp is None:
        raise RecordValidationError("measurement has no usable UTC timestamp")

    if not averaging_seconds or averaging_seconds <= 0:
        averaging_seconds = sensor.averaging_duration_seconds

    value = _coerce_float(raw_measurement.get("value"))
    canonical_unit, _recognised_unit = normalise_unit(sensor.original_unit)
    unit_present = bool(sensor.original_unit and sensor.original_unit.strip())

    coverage = raw_measurement.get("coverage")
    coverage_percent: float | None = None
    source_coverage: dict[str, Any] | None = None
    if isinstance(coverage, Mapping):
        source_coverage = dict(coverage)
        for key in ("percentComplete", "percentCoverage"):
            raw_percent = coverage.get(key)
            if isinstance(raw_percent, (int, float)) and not isinstance(raw_percent, bool):
                coverage_percent = float(raw_percent)
                break

    summary = raw_measurement.get("summary")
    source_summary = dict(summary) if isinstance(summary, Mapping) else None

    source_quality_flags: list[str] = []
    flag_info = raw_measurement.get("flagInfo")
    if isinstance(flag_info, Mapping) and flag_info.get("hasFlags"):
        source_quality_flags.append("openaq_has_flags")

    quality = assess_quality(
        variable=sensor.parameter,
        value=value,
        unit_present=unit_present,
        timestamp_ambiguous=timestamp_info.ambiguous and not period_time_used,
        source_quality_flags=source_quality_flags,
        coverage_percent=coverage_percent,
        min_coverage_percent=min_coverage_percent,
    )

    location_id = station.source_station_id
    sensor_source_id = sensor.source_sensor_id
    provenance = Provenance(
        dataset=dataset,
        source_record_id=make_source_record_id(location_id, sensor_source_id, timestamp),
        ingestion_run_id=run_id,
        retrieved_at=retrieved_at,
        source_url=endpoint,
        licence="recorded_in_manifest",
        source_parameter_name=sensor.metadata.get("source_parameter_name"),
        source_local_timestamp=local_timestamp,
        source_timezone=source_timezone,
    )
    aggregation: str | None
    if dataset == "openaq-v3-hours":
        aggregation = "hourly"
    elif dataset == "openaq-v3-measurements":
        aggregation = "raw"
    else:
        aggregation = None

    return Observation(
        observation_id=make_observation_id("OpenAQ", location_id, sensor_source_id, timestamp),
        source=station.source,
        provider=station.provider,
        source_station_id=location_id,
        station_id=station.station_id,
        timestamp=timestamp,
        timestamp_semantics=semantics,
        location=_measurement_coordinates(raw_measurement, station.location),
        variable=sensor.parameter,
        value=value,
        unit=canonical_unit,
        original_value=value,
        original_unit=sensor.original_unit,
        averaging_duration_seconds=averaging_seconds,
        aggregation=aggregation,
        quality=quality,
        provenance=provenance,
        source_coverage=source_coverage,
        source_summary=source_summary,
    )


def build_time_window(start_time: datetime, end_time: datetime) -> tuple[datetime, datetime]:
    """Validate an ingestion window and return it in UTC."""
    if start_time.tzinfo is None or end_time.tzinfo is None:
        raise ValueError("start_time and end_time must be timezone-aware")
    start = start_time.astimezone(timezone.utc)
    end = end_time.astimezone(timezone.utc)
    if end <= start:
        raise ValueError("end_time must be after start_time")
    return start, end


def add_seconds(timestamp: datetime, seconds: int) -> datetime:
    """Return ``timestamp + seconds`` in UTC."""
    return (timestamp + timedelta(seconds=seconds)).astimezone(timezone.utc)
