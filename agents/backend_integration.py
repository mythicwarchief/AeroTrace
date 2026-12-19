"""One backend-facing entry point: validate a Task 02 payload, then run the existing pipeline.

No HTTP routes, persistence or new orchestration. The caller supplies one trusted
investigation snapshot and receives the same draft/verification/report bundle that
``run_complete_investigation`` already produces, plus structured validation diagnostics.
"""

import asyncio
from collections.abc import Callable
from typing import Literal

from pydantic import ValidationError

from .chief import Backend
from .common import Contract, Identifier, Text
from .execution import InvestigationLimits
from .orchestrator import InvestigationDraft
from .pipeline import CompleteInvestigation, run_complete_investigation
from .provider import LocalConfig, build_model
from .task02_adapter import (
    InvestigationAnalysis, ReferenceError, adapt_task02,
)


class IntegrationIssue(Contract):
    """A safe, structured rejection reason. Never includes raw payload values."""

    code: Text
    message: Text
    reference: Text | None = None
    path: Text | None = None


class BackendInvestigationResult(Contract):
    """Validated integration envelope. ``result`` is present only after a pipeline run."""

    schema_version: Literal["backend-integration-v1"] = "backend-integration-v1"
    accepted: bool
    investigation_id: Identifier | None
    episode_id: Identifier | None
    execution_status: Literal[
        "completed", "incomplete", "failed", "blocked", "cancelled", "rejected"
    ]
    synthetic: bool
    result: CompleteInvestigation | None = None
    draft: InvestigationDraft | None = None
    diagnostics: list[IntegrationIssue] = []


def _validation_issues(exc: ValidationError) -> list[IntegrationIssue]:
    issues = []
    for error in exc.errors(include_url=False, include_input=False, include_context=False):
        path = ".".join(str(part) for part in error["loc"]) or None
        issues.append(IntegrationIssue(
            code="payload_schema_error", message=error["msg"], path=path))
    return issues or [IntegrationIssue(code="payload_schema_error", message="Payload validation failed.")]


def _rejected(exc: Exception) -> BackendInvestigationResult:
    if isinstance(exc, ValidationError):
        issues = _validation_issues(exc)
    elif isinstance(exc, ReferenceError):
        issues = [IntegrationIssue(
            code=f"task02_{diagnostic.code}",
            message="A supplied Task 02 reference could not be resolved.",
            reference=diagnostic.reference,
            path=diagnostic.channel,
        ) for diagnostic in exc.diagnostics]
    else:
        # Adapter messages are developer-authored and contain no payload values.
        issues = [IntegrationIssue(code="payload_rejected", message=str(exc))]
    return BackendInvestigationResult(
        accepted=False, investigation_id=None, episode_id=None,
        execution_status="rejected", synthetic=False, diagnostics=issues)


async def investigate_backend_payload(
    payload: InvestigationAnalysis | dict,
    *,
    question: str | None = None,
    config: LocalConfig | None = None,
    factory: Callable = build_model,
    limits: InvestigationLimits | None = None,
    synthetic: bool = False,
    investigation_id: str | None = None,
    episode_id: str | None = None,
) -> BackendInvestigationResult:
    """Validate one Task 02 payload and run the complete investigation exactly once.

    ``investigation_id`` and ``episode_id`` are optional trusted bindings for
    payloads whose identity was supplied out of band. They never replace or
    rewrite backend-issued evidence IDs. Invalid payloads return
    ``accepted=False`` with structured diagnostics and invoke no model.
    Cancellation propagates from the underlying workflow with the partial
    ``InvestigationDraft`` attached to the exception.
    """
    try:
        backend: Backend = adapt_task02(
            payload, strict=True, episode_id=episode_id, investigation_id=investigation_id)
    except (ValidationError, ReferenceError, ValueError) as exc:
        return _rejected(exc)
    metadata = backend.context().details.get("analysis_metadata", {})
    labelled = synthetic or metadata.get("synthetic") is True

    try:
        complete = await run_complete_investigation(
            backend, question, config=config, factory=factory, limits=limits, synthetic=synthetic)
    except asyncio.CancelledError as exc:
        draft = getattr(exc, "investigation_draft", None)
        if draft is not None:
            exc.backend_investigation = BackendInvestigationResult(
                accepted=True, investigation_id=draft.investigation_id,
                episode_id=draft.episode_id, execution_status="cancelled",
                synthetic=labelled, draft=draft,
                diagnostics=[IntegrationIssue(
                    code="cancelled", message="Investigation cancelled; partial draft retained.")])
        raise

    return BackendInvestigationResult(
        accepted=True,
        investigation_id=complete.report.investigation_id,
        episode_id=complete.report.episode_id,
        execution_status=complete.draft.execution_status,
        synthetic=complete.report.synthetic,
        result=complete,
    )
