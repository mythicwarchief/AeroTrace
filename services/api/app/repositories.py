"""Filesystem repositories for catalogue, observation and job records."""

from __future__ import annotations

import re
from typing import Any

from ml.data_processing.models import (
    IngestionJob,
    InvestigationJob,
    ObservationStoreFile,
    StationCatalogue,
)
from ml.data_processing.storage import DataPaths, read_json, write_json_atomic

from .errors import DataUnavailable, NotFound

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


def _safe_identifier(value: str, *, kind: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID_RE.match(value):
        raise NotFound(f"Unknown {kind}: {value!r}")
    return value


class CatalogRepository:
    """Read access to the persisted station/sensor catalogue."""

    def __init__(self, paths: DataPaths) -> None:
        self.paths = paths

    def load(self) -> StationCatalogue | None:
        payload = read_json(self.paths.catalogue_file)
        if payload is None:
            return None
        try:
            return StationCatalogue.model_validate(payload)
        except Exception as exc:  # noqa: BLE001 - surface a clear API error
            raise DataUnavailable(
                "The monitoring station catalogue could not be read.",
                details={"reason": type(exc).__name__},
            ) from exc


class ObservationRepository:
    """Read access to normalised observation stores partitioned by station."""

    def __init__(self, paths: DataPaths) -> None:
        self.paths = paths

    def load(self, station_id: str) -> ObservationStoreFile | None:
        safe_id = _safe_identifier(station_id, kind="station")
        payload = read_json(self.paths.observation_file(safe_id))
        if payload is None:
            return None
        try:
            return ObservationStoreFile.model_validate(payload)
        except Exception as exc:  # noqa: BLE001 - surface a clear API error
            raise DataUnavailable(
                "Stored observations for this station could not be read.",
                details={"station_id": safe_id, "reason": type(exc).__name__},
            ) from exc


class JobRepository:
    """Persistence for ingestion job state."""

    def __init__(self, paths: DataPaths) -> None:
        self.paths = paths

    def save(self, job: IngestionJob) -> None:
        write_json_atomic(self.paths.job_file(job.job_id), job)

    def load(self, job_id: str) -> IngestionJob | None:
        safe_id = _safe_identifier(job_id, kind="ingestion job")
        payload = read_json(self.paths.job_file(safe_id))
        if payload is None:
            return None
        try:
            return IngestionJob.model_validate(payload)
        except Exception as exc:  # noqa: BLE001 - surface a clear API error
            raise DataUnavailable(
                "The ingestion job record could not be read.",
                details={"job_id": safe_id, "reason": type(exc).__name__},
            ) from exc


class InvestigationJobRepository:
    """Persistence for investigation job state and approved reports."""

    def __init__(self, paths: DataPaths) -> None:
        self.paths = paths

    def save(self, job: InvestigationJob) -> None:
        write_json_atomic(self.paths.investigation_job_file(job.investigation_id), job)

    def load(self, investigation_id: str) -> InvestigationJob | None:
        safe_id = _safe_identifier(investigation_id, kind="investigation")
        payload = read_json(self.paths.investigation_job_file(safe_id))
        if payload is None:
            return None
        try:
            return InvestigationJob.model_validate(payload)
        except Exception as exc:  # noqa: BLE001 - surface a clear API error
            raise DataUnavailable(
                "The investigation job record could not be read.",
                details={"investigation_id": safe_id, "reason": type(exc).__name__},
            ) from exc

    def save_report(self, investigation_id: str, report: dict[str, Any]) -> None:
        safe_id = _safe_identifier(investigation_id, kind="investigation")
        write_json_atomic(self.paths.investigation_report_file(safe_id), report)

    def load_report(self, investigation_id: str) -> dict[str, Any] | None:
        safe_id = _safe_identifier(investigation_id, kind="investigation")
        payload = read_json(self.paths.investigation_report_file(safe_id))
        if payload is None:
            return None
        if not isinstance(payload, dict):
            raise DataUnavailable(
                "The persisted investigation report could not be read.",
                details={"investigation_id": safe_id, "reason": "invalid_payload"},
            )
        return payload
