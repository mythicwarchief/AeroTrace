"""AeroTrace data-processing package.

Owned by the backend and data-engineering lead. Contains the canonical data
models, validation and normalisation helpers, coverage computation and the
OpenAQ ingestion adapters.
"""

from .coverage import compute_coverage, compute_freshness, summarise_station_coverage
from .models import (
    CONTRACT_VERSION,
    PROCESSING_VERSION,
    DataCoverage,
    DataFreshness,
    IngestionJob,
    Observation,
    Quality,
    Sensor,
    Station,
    StationCatalogue,
)
from .normalisation import (
    build_observation,
    normalise_pollutant_name,
    normalise_unit,
    parse_utc_datetime,
)
from .storage import DataPaths, read_json, write_json_atomic
from .validation import RecordValidationError, assess_quality, validate_required_fields

__all__ = [
    "CONTRACT_VERSION",
    "PROCESSING_VERSION",
    "DataCoverage",
    "DataFreshness",
    "DataPaths",
    "IngestionJob",
    "Observation",
    "Quality",
    "RecordValidationError",
    "Sensor",
    "Station",
    "StationCatalogue",
    "assess_quality",
    "build_observation",
    "compute_coverage",
    "compute_freshness",
    "normalise_pollutant_name",
    "normalise_unit",
    "parse_utc_datetime",
    "read_json",
    "summarise_station_coverage",
    "validate_required_fields",
    "write_json_atomic",
]
