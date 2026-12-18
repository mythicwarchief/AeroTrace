"""Observation validation helpers and quality classification.

Quality statuses and flag names follow section 10 of ``docs/DATA_SCHEMA.md``.
Screening limits are engineering plausibility bounds only; they are not
regulatory limits or scientific thresholds and are configurable per deployment.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from .models import Quality

# Variables whose physical concentration cannot be negative.
NON_NEGATIVE_VARIABLES = frozenset(
    {"PM2.5", "PM10", "NO2", "SO2", "CO", "O3", "NOx", "NO", "BC", "CO2"}
)

# Configurable upper screening bounds for concentrations in ug/m3. Values above
# these bounds are flagged ``out_of_range`` (status ``suspect``) and retained.
DEFAULT_PLAUSIBLE_MAX_UGM3: dict[str, float] = {
    "PM2.5": 2000.0,
    "PM10": 5000.0,
    "NO2": 2000.0,
    "SO2": 2000.0,
    "CO": 50000.0,
    "O3": 2000.0,
    "NOx": 5000.0,
    "NO": 2000.0,
    "BC": 100.0,
}

DEFAULT_MIN_COVERAGE_PERCENT = 100.0


class RecordValidationError(ValueError):
    """Raised when a source record cannot be converted to a canonical record."""


def validate_required_fields(record: Mapping[str, Any], required: Sequence[str]) -> list[str]:
    """Return the required field names that are absent or ``None``."""
    missing: list[str] = []
    for field_name in required:
        if field_name not in record or record[field_name] is None:
            missing.append(field_name)
    return missing


def assess_quality(
    *,
    variable: str,
    value: float | None,
    unit_present: bool,
    timestamp_ambiguous: bool = False,
    source_quality_flags: Sequence[str] = (),
    coverage_percent: float | None = None,
    plausible_max_ugm3: Mapping[str, float] | None = None,
    min_coverage_percent: float = DEFAULT_MIN_COVERAGE_PERCENT,
) -> Quality:
    """Classify observation quality without deleting or altering the value.

    Precedence: ``invalid`` > ``missing`` > ``suspect`` > ``valid``.
    """
    flags: list[str] = []
    source_flags = list(source_quality_flags)

    if source_flags:
        flags.append("source_flagged")

    invalid = False
    suspect = False

    if value is None:
        flags.append("missing_value")
    else:
        if not math.isfinite(value):
            flags.append("impossible_value")
            invalid = True
        else:
            if variable in NON_NEGATIVE_VARIABLES and value < 0:
                flags.append("negative_value")
                invalid = True
            limits = plausible_max_ugm3 if plausible_max_ugm3 is not None else DEFAULT_PLAUSIBLE_MAX_UGM3
            upper = limits.get(variable)
            if upper is not None and value > upper:
                flags.append("out_of_range")
                suspect = True
            if (
                coverage_percent is not None
                and coverage_percent < min_coverage_percent
            ):
                flags.append("incomplete_averaging_window")
                suspect = True

    if not unit_present:
        flags.append("unit_missing")
        suspect = True

    if timestamp_ambiguous:
        flags.append("timestamp_ambiguous")
        suspect = True

    if invalid:
        status = "invalid"
    elif value is None:
        status = "missing"
    elif suspect:
        status = "suspect"
    else:
        status = "valid"

    return Quality(status=status, flags=_dedupe(flags), source_quality_flags=source_flags)


def _dedupe(values: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in values:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered
