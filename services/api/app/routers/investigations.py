"""Investigation job endpoints."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request, Response, status

from ml.data_processing.models import InvestigationJob, utc_now
from ml.data_processing.provenance import new_investigation_id
from ml.data_processing.storage import DataPaths

from ..config import Settings
from ..errors import (
    DataUnavailable,
    InvestigationFailed,
    InvestigationNotComplete,
    NotFound,
)
from ..investigation_jobs import (
    load_persisted_investigation_inputs,
    run_investigation_job,
)
from ..repositories import InvestigationJobRepository
from ..schemas.investigation import InvestigationCreate

logger = logging.getLogger("aerotrace.api.investigations")

router = APIRouter(prefix="/investigations", tags=["investigations"])


@router.post(
    "",
    response_model=InvestigationJob,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Create an asynchronous investigation from a persisted analysis",
)
async def create_investigation(
    payload: InvestigationCreate,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
) -> InvestigationJob:
    settings: Settings = request.app.state.settings
    paths: DataPaths = request.app.state.paths

    dataset, analysis = await asyncio.to_thread(
        load_persisted_investigation_inputs,
        paths,
        payload.analysis_id,
        payload.episode_id,
    )

    now = utc_now()
    job = InvestigationJob(
        investigation_id=new_investigation_id(),
        analysis_id=analysis.analysis_id,
        dataset_id=dataset.dataset_id,
        episode_id=payload.episode_id,
        status="queued",
        created_at=now,
        updated_at=now,
        investigation_scope=(
            payload.investigation_scope.model_dump(mode="json")
            if payload.investigation_scope is not None
            else None
        ),
    )
    repository = InvestigationJobRepository(paths)
    await asyncio.to_thread(repository.save, job)

    response.headers["Location"] = f"/api/v1/investigations/{job.investigation_id}"
    background_tasks.add_task(
        run_investigation_job,
        settings,
        paths,
        job.investigation_id,
        getattr(request.state, "request_id", None),
    )
    logger.info(
        "investigation job queued",
        extra={
            "investigation_id": job.investigation_id,
            "analysis_id": job.analysis_id,
            "episode_id": job.episode_id,
        },
    )
    return job


def _load_job(paths: DataPaths, investigation_id: str) -> InvestigationJob:
    job = InvestigationJobRepository(paths).load(investigation_id)
    if job is None:
        raise NotFound(f"Unknown investigation: {investigation_id}")
    return job


@router.get(
    "/{investigation_id}",
    response_model=InvestigationJob,
    summary="Retrieve investigation status",
)
def get_investigation(investigation_id: str, request: Request) -> InvestigationJob:
    return _load_job(request.app.state.paths, investigation_id)


def _completed_report(paths: DataPaths, investigation_id: str) -> dict[str, Any]:
    repository = InvestigationJobRepository(paths)
    job = repository.load(investigation_id)
    if job is None:
        raise NotFound(f"Unknown investigation: {investigation_id}")
    if job.status in {"queued", "running"}:
        raise InvestigationNotComplete(
            "The investigation has not completed yet.",
            details={"investigation_id": job.investigation_id, "status": job.status},
        )
    if job.status == "failed":
        details: dict[str, Any] = {
            "investigation_id": job.investigation_id,
            "status": job.status,
        }
        if job.error is not None:
            details["error"] = job.error.model_dump(mode="json")
        raise InvestigationFailed(
            "The investigation failed and has no available report.",
            details=details,
        )
    report = repository.load_report(investigation_id)
    if report is None:
        raise DataUnavailable(
            "The persisted investigation report is not available.",
            details={"investigation_id": job.investigation_id},
        )
    if report.get("execution_status") != "completed":
        raise InvestigationFailed(
            "The investigation did not complete successfully.",
            details={"investigation_id": job.investigation_id, "status": job.status},
        )
    return report


@router.get(
    "/{investigation_id}/results",
    summary="Retrieve the approved results for a completed investigation",
)
def get_investigation_results(
    investigation_id: str, request: Request
) -> dict[str, Any]:
    return _completed_report(request.app.state.paths, investigation_id)


@router.get(
    "/{investigation_id}/report",
    summary="Retrieve the approved report for a completed investigation",
)
def get_investigation_report(
    investigation_id: str, request: Request
) -> dict[str, Any]:
    return _completed_report(request.app.state.paths, investigation_id)
