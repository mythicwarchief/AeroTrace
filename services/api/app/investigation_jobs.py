"""Background execution and persisted-input loading for investigations.

Investigation work runs as an in-process FastAPI background task. The job and
approved report are persisted on disk, but work that is ``queued`` or
``running`` when the application process stops is not durable across restarts.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import ValidationError

from ml.data_processing.environmental import InvestigationDataset
from ml.data_processing.evidence import AnalysisResult
from ml.data_processing.models import (
    InvestigationJob,
    InvestigationJobError,
    utc_now,
)
from ml.data_processing.storage import DataPaths, read_json
from ml.feature_engineering.analysis import load_analysis_result

from .config import Settings
from .errors import DataUnavailable, NotFound, ValidationFailed
from .repositories import InvestigationJobRepository, _safe_identifier

logger = logging.getLogger("aerotrace.api.investigations")

# Optional module-level patch point. When left as ``None`` the public agent
# adapter function is imported lazily at execution time so the API can start
# without the optional agent runtime dependencies installed.
investigate_analysis: Callable[..., Awaitable[Any]] | None = None


class _InvestigationNotCompleted(Exception):
    """Internal signal that an agent result is not a completed investigation."""


def _resolve_investigate_analysis() -> Callable[..., Awaitable[Any]]:
    if investigate_analysis is not None:
        return investigate_analysis
    from agents import analysis_adapter

    return analysis_adapter.investigate_analysis


def _local_agent_config() -> Any:
    from agents.provider import LocalConfig

    return LocalConfig(max_tokens=1024)


def load_analysis_for_investigation(paths: DataPaths, analysis_id: str) -> AnalysisResult:
    """Load an existing persisted analysis result without rerunning analysis."""
    safe_id = _safe_identifier(analysis_id, kind="analysis run")
    try:
        analysis = load_analysis_result(paths, safe_id)
    except ValidationError as exc:
        raise DataUnavailable(
            "The persisted analysis result could not be read.",
            details={"analysis_id": safe_id, "reason": type(exc).__name__},
        ) from exc
    if analysis is None:
        raise NotFound(f"Unknown analysis run: {analysis_id}")
    return analysis


def load_dataset_for_investigation(
    paths: DataPaths, dataset_id: str, *, analysis_id: str
) -> InvestigationDataset:
    """Load an existing persisted investigation dataset."""
    safe_id = _safe_identifier(dataset_id, kind="investigation dataset")
    payload = read_json(paths.investigation_dataset_file(safe_id))
    if payload is None:
        raise DataUnavailable(
            "The persisted investigation dataset linked to this analysis is not available.",
            details={"analysis_id": analysis_id, "dataset_id": safe_id},
        )
    try:
        return InvestigationDataset.model_validate(payload)
    except Exception as exc:  # noqa: BLE001 - surface a clear API error
        raise DataUnavailable(
            "The persisted investigation dataset could not be read.",
            details={
                "analysis_id": analysis_id,
                "dataset_id": safe_id,
                "reason": type(exc).__name__,
            },
        ) from exc


def validate_investigation_inputs(
    dataset: InvestigationDataset,
    analysis: AnalysisResult,
    episode_id: str,
) -> None:
    """Validate that the analysis/dataset pairing and episode binding are valid."""
    mismatch: str | None = None
    if analysis.dataset_id != dataset.dataset_id:
        mismatch = "dataset_id"
    elif analysis.region != dataset.region:
        mismatch = "region"
    elif analysis.bbox != dataset.bbox:
        mismatch = "bbox"
    elif (analysis.start_time, analysis.end_time) != (
        dataset.start_time,
        dataset.end_time,
    ):
        mismatch = "time_window"
    elif dataset.start_time >= dataset.end_time:
        mismatch = "dataset_time_window"
    if mismatch is not None:
        raise ValidationFailed(
            "The persisted analysis result does not match its investigation dataset.",
            details={
                "analysis_id": analysis.analysis_id,
                "dataset_id": dataset.dataset_id,
                "reason": mismatch,
            },
        )

    episode_ids = sorted(episode.episode_id for episode in analysis.episodes)
    if episode_id not in episode_ids:
        raise ValidationFailed(
            "episode_id does not belong to the specified analysis.",
            details={
                "analysis_id": analysis.analysis_id,
                "episode_id": episode_id,
                "available_episode_ids": episode_ids,
            },
        )


def load_persisted_investigation_inputs(
    paths: DataPaths,
    analysis_id: str,
    episode_id: str,
) -> tuple[InvestigationDataset, AnalysisResult]:
    """Load and validate the persisted dataset and analysis for a request."""
    analysis = load_analysis_for_investigation(paths, analysis_id)
    dataset = load_dataset_for_investigation(
        paths, analysis.dataset_id, analysis_id=analysis.analysis_id
    )
    validate_investigation_inputs(dataset, analysis, episode_id)
    return dataset, analysis


async def run_investigation_job(
    settings: Settings,
    paths: DataPaths,
    investigation_id: str,
    request_id: str | None,
) -> None:
    """Execute one queued investigation and persist its final state/report."""
    repository = InvestigationJobRepository(paths)
    job = await asyncio.to_thread(repository.load, investigation_id)
    if job is None:
        logger.error(
            "investigation job record is missing before execution",
            extra={"investigation_id": investigation_id},
        )
        return

    started = utc_now()
    job = job.model_copy(
        update={
            "status": "running",
            "started_at": started,
            "updated_at": started,
            "error": None,
        }
    )
    await asyncio.to_thread(repository.save, job)
    logger.info(
        "investigation job started",
        extra={
            "investigation_id": investigation_id,
            "analysis_id": job.analysis_id,
            "episode_id": job.episode_id,
        },
    )

    try:
        dataset, analysis = await asyncio.to_thread(
            load_persisted_investigation_inputs,
            paths,
            job.analysis_id,
            job.episode_id,
        )
        call = _resolve_investigate_analysis()
        result = call(
            dataset,
            analysis,
            config=_local_agent_config(),
            synthetic=False,
            investigation_id=job.investigation_id,
            episode_id=job.episode_id,
        )
        if inspect.isawaitable(result):
            result = await result
        report_payload = result.report.model_dump(mode="json")
        if not isinstance(report_payload, dict):
            raise TypeError("report serialization did not produce a JSON object")
        if report_payload.get("execution_status") != "completed":
            raise _InvestigationNotCompleted()
        verification = report_payload.get("verification")
        if isinstance(verification, dict) and verification.get("status") == "failed":
            raise _InvestigationNotCompleted()
        await asyncio.to_thread(
            repository.save_report, job.investigation_id, report_payload
        )
    except Exception as exc:  # noqa: BLE001 - persist a safe failure state
        completed = utc_now()
        reason = (
            "investigation_not_completed"
            if isinstance(exc, _InvestigationNotCompleted)
            else type(exc).__name__
        )
        failed_job = job.model_copy(
            update={
                "status": "failed",
                "completed_at": completed,
                "updated_at": completed,
                "error": InvestigationJobError(
                    code="INVESTIGATION_FAILED",
                    message="The investigation failed to complete.",
                    details={"reason": reason},
                    request_id=request_id,
                ),
            }
        )
        await asyncio.to_thread(repository.save, failed_job)
        logger.warning(
            "investigation job failed",
            extra={
                "investigation_id": investigation_id,
                "error_type": type(exc).__name__,
            },
        )
        return

    completed = utc_now()
    completed_job = job.model_copy(
        update={
            "status": "completed",
            "completed_at": completed,
            "updated_at": completed,
            "error": None,
        }
    )
    await asyncio.to_thread(repository.save, completed_job)
    logger.info(
        "investigation job completed", extra={"investigation_id": investigation_id}
    )
