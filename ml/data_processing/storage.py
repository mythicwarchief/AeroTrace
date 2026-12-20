"""Filesystem layout and atomic JSON persistence for AeroTrace data.

All generated data lives outside Git under the configured data root
(``data/`` by default): raw API responses in ``data/raw/``, normalised
datasets in ``data/processed/`` and run/job manifests in ``data/metadata/``.
"""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any

from pydantic import BaseModel

_STORAGE_MODEL_TYPES = (BaseModel,)


class DataPaths:
    """Resolved paths for raw, processed and metadata artefacts."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"DataPaths(root={self.root!r})"

    @property
    def raw_dir(self) -> Path:
        return self.root / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.root / "processed"

    @property
    def metadata_dir(self) -> Path:
        return self.root / "metadata"

    @property
    def raw_openaq_dir(self) -> Path:
        return self.raw_dir / "openaq"

    @property
    def catalogue_dir(self) -> Path:
        return self.processed_dir / "catalogue"

    @property
    def catalogue_file(self) -> Path:
        return self.catalogue_dir / "catalogue.json"

    @property
    def observations_dir(self) -> Path:
        return self.processed_dir / "observations"

    @property
    def runs_dir(self) -> Path:
        return self.metadata_dir / "openaq" / "runs"

    @property
    def jobs_dir(self) -> Path:
        return self.metadata_dir / "ingestion_jobs"

    # -- ERA5 / reanalysis --------------------------------------------------
    @property
    def raw_era5_dir(self) -> Path:
        return self.raw_dir / "era5"

    @property
    def processed_era5_dir(self) -> Path:
        return self.processed_dir / "era5"

    @property
    def era5_index_file(self) -> Path:
        return self.processed_era5_dir / "index.json"

    @property
    def era5_runs_dir(self) -> Path:
        return self.metadata_dir / "era5" / "runs"

    # -- NASA FIRMS ---------------------------------------------------------
    @property
    def raw_firms_dir(self) -> Path:
        return self.raw_dir / "firms"

    @property
    def processed_firms_dir(self) -> Path:
        return self.processed_dir / "firms"

    @property
    def firms_store_file(self) -> Path:
        return self.processed_firms_dir / "detections.json"

    @property
    def firms_runs_dir(self) -> Path:
        return self.metadata_dir / "firms" / "runs"

    # -- Investigation datasets and deterministic analysis ------------------
    @property
    def investigation_datasets_dir(self) -> Path:
        return self.processed_dir / "investigation_datasets"

    @property
    def investigation_dataset_metadata_dir(self) -> Path:
        return self.metadata_dir / "investigation_datasets"

    @property
    def analysis_dir(self) -> Path:
        return self.processed_dir / "analysis"

    @property
    def analysis_runs_dir(self) -> Path:
        return self.metadata_dir / "analysis" / "runs"

    # -- Asynchronous investigations ---------------------------------------
    @property
    def investigation_jobs_dir(self) -> Path:
        return self.metadata_dir / "investigation_jobs"

    @property
    def investigation_reports_dir(self) -> Path:
        return self.processed_dir / "investigation_reports"

    def observation_file(self, station_id: str) -> Path:
        return self.observations_dir / f"{station_id}.json"

    def job_file(self, job_id: str) -> Path:
        return self.jobs_dir / f"{job_id}.json"

    def run_manifest_file(self, run_id: str) -> Path:
        return self.runs_dir / f"{run_id}.json"

    def era5_run_file(self, run_id: str) -> Path:
        return self.processed_era5_dir / f"era5_{run_id}.json"

    def era5_manifest_file(self, run_id: str) -> Path:
        return self.era5_runs_dir / f"{run_id}.json"

    def firms_manifest_file(self, run_id: str) -> Path:
        return self.firms_runs_dir / f"{run_id}.json"

    def investigation_dataset_file(self, dataset_id: str) -> Path:
        return self.investigation_datasets_dir / f"{dataset_id}.json"

    def investigation_dataset_metadata_file(self, dataset_id: str) -> Path:
        return self.investigation_dataset_metadata_dir / f"{dataset_id}.json"

    def analysis_file(self, analysis_id: str) -> Path:
        return self.analysis_dir / f"{analysis_id}.json"

    def analysis_manifest_file(self, analysis_id: str) -> Path:
        return self.analysis_runs_dir / f"{analysis_id}.json"

    def investigation_job_file(self, investigation_id: str) -> Path:
        return self.investigation_jobs_dir / f"{investigation_id}.json"

    def investigation_report_file(self, investigation_id: str) -> Path:
        return self.investigation_reports_dir / f"{investigation_id}.json"

    def relative(self, path: Path) -> str:
        """Return a POSIX-style path relative to the data root."""
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def ensure_directories(self) -> None:
        for directory in (
            self.raw_openaq_dir,
            self.catalogue_dir,
            self.observations_dir,
            self.runs_dir,
            self.jobs_dir,
            self.raw_era5_dir,
            self.processed_era5_dir,
            self.era5_runs_dir,
            self.raw_firms_dir,
            self.processed_firms_dir,
            self.firms_runs_dir,
            self.investigation_datasets_dir,
            self.investigation_dataset_metadata_dir,
            self.analysis_dir,
            self.analysis_runs_dir,
            self.investigation_jobs_dir,
            self.investigation_reports_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


def write_json_atomic(path: Path, payload: Any) -> None:
    """Write JSON atomically so interrupted runs never leave partial files."""
    if isinstance(payload, BaseModel):
        payload = payload.model_dump(mode="json")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}")
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    try:
        temp_path.write_text(text, encoding="utf-8")
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)


def write_text_atomic(path: Path, text: str) -> None:
    """Write text atomically so raw responses are never left partial."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}")
    try:
        temp_path.write_text(text, encoding="utf-8", newline="")
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)


def read_json(path: Path, default: Any = None) -> Any:
    """Read a JSON file, returning ``default`` when it does not exist."""
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))
