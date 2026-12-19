"""Sequential, in-process draft investigation workflow. No persistence or report rendering."""

import asyncio
from collections.abc import Callable
from datetime import datetime, timezone
from time import perf_counter
from typing import Literal

from pydantic import Field, JsonValue

from .atmospheric import investigate_atmosphere
from .backend import BackendEvidence, READABLE, CHANNELS
from .chief import Backend, ROLES, synthesize_findings
from .common import Contract, Identifier, Text
from .execution import ExecutionBudget, InvestigationLimits, current_budget
from .provider import LocalConfig, build_model
from .task02_adapter import Task02Evidence
from .transport import investigate_transport


class ProgressEvent(Contract):
    stage: Literal["context", "atmospheric_dynamics", "regional_transport_source_evidence", "chief_forensics"]
    state: Literal["started", "completed", "failed", "skipped"]
    timestamp: str
    detail: str | None = None


class InvestigationDraft(Contract):
    investigation_id: Identifier
    episode_id: Identifier | None
    draft: Literal[True] = True
    verification_status: Literal["not_verified"] = "not_verified"
    execution_status: Literal["completed", "incomplete", "failed", "blocked", "cancelled"]
    error: str | None
    question: Text
    context: dict[str, JsonValue]
    integrity: dict[str, JsonValue]
    specialists: dict[str, dict | None]
    chief: dict | None
    progress: list[ProgressEvent] = Field(default_factory=list)
    metadata: dict[str, JsonValue]
    summary_origin: Literal["application_status"] = "application_status"


async def run_investigation(
    backend: Backend, question: str | None = None, *, config: LocalConfig | None = None,
    factory: Callable = build_model, limits: InvestigationLimits | None = None,
) -> InvestigationDraft:
    """Return a typed, unverified draft. External cancellation is re-raised with its partial draft."""
    if not isinstance(backend, (BackendEvidence, Task02Evidence)):
        raise TypeError("a trusted, bound backend snapshot is required")
    start = perf_counter()
    config = config or LocalConfig()
    limits = limits or InvestigationLimits()
    context = backend.context()
    if context.details.get("investigation_id") != backend.investigation_id:
        raise ValueError("investigation context mismatch")
    integrity = backend.quality(set(CHANNELS))
    # BackendEvidence already ran the observation gate at snapshot construction.
    # Task02Evidence exposes aggregates only. Never rerun scientific preparation.
    gates = {key: backend.channel(key).details.get("observation_gate") for key in CHANNELS}
    budget = ExecutionBudget(limits)
    result = InvestigationDraft(
        investigation_id=backend.investigation_id, episode_id=context.details["episode_id"],
        execution_status="incomplete", error=None,
        question=question or "Investigate atmospheric dispersion and regional transport contributions to pollution.",
        context=context.model_dump(mode="json"),
        integrity=dict(quality=integrity.model_dump(mode="json"), observation_gates=gates,
                       raw_observations_assessed=any(gate is not None for gate in gates.values())),
        specialists={role: None for role in ROLES}, chief=None,
        metadata=dict(started_at=datetime.now(timezone.utc).isoformat(), limits=limits.model_dump(),
                      usage=[], model_calls=0, tool_calls=0, repairs=0),
    )

    def progress(stage, state, detail=None):
        result.progress.append(ProgressEvent(stage=stage, state=state,
                                             timestamp=datetime.now(timezone.utc).isoformat(), detail=detail))

    def finalize():
        result.metadata.update(completed_at=datetime.now(timezone.utc).isoformat(),
                               latency_ms=round((perf_counter() - start) * 1000), **budget.used)
        executions = [r for r in [*result.specialists.values(), result.chief] if r]
        result.metadata["usage"] = [u for r in executions for u in r["metadata"].get("usage", [])]
        calls = [c for r in executions for c in r["metadata"].get("tool_calls", [])]
        result.metadata["model_selected_tool_attempts"] = sum(c["origin"] == "model" for c in calls)
        result.metadata["application_required_tool_attempts"] = sum(c["origin"] == "application" for c in calls)

    def stage_failed(role, error):
        return dict(metadata=dict(investigation_id=backend.investigation_id, episode_id=result.episode_id,
                                  agent_id=role, validated=False, model_calls=0, tool_calls=[], repairs=0,
                                  usage=[], latency_ms=0), error=error, finding=None, evidence=[])

    active_role = None
    token = current_budget.set(budget)
    try:
        progress("context", "started")
        if context.status not in READABLE or integrity.status not in READABLE:
            result.execution_status = "blocked"
            result.error = "blocked_investigation_evidence"
            progress("context", "failed", result.error)
            for role in (*ROLES, "chief_forensics"):
                progress(role, "skipped", result.error)
            return result
        progress("context", "completed", "Existing integrity assessment retained; no aggregate sensor validation claimed.")
        async with asyncio.timeout(limits.deadline_seconds):
            for role, execute in zip(ROLES, (investigate_atmosphere, investigate_transport)):
                active_role = role
                if budget.exhausted:
                    result.specialists[role] = stage_failed(role, "investigation_budget_exhausted")
                    progress(role, "skipped", "investigation_budget_exhausted")
                    continue
                progress(role, "started")
                budget.active_result = None
                try:
                    # The broad question is synthesis scope. Fixed domain objectives keep
                    # one specialist from rejecting another specialist's domain.
                    domain_question = (
                        "Could atmospheric conditions have contributed to the observed pollution accumulation?"
                        if role == ROLES[0] else "Could regional transport have contributed to this pollution episode?")
                    execution = await execute(backend, domain_question, config=config, factory=factory)
                except Exception as exc:
                    execution = stage_failed(role, "stage_exception")
                    execution["metadata"]["exception_type"] = type(exc).__name__
                result.specialists[role] = execution
                progress(role, "failed" if execution["error"] else "completed", execution["error"])
            active_role = "chief_forensics"
            usable = any(r and r["finding"] and not r["error"] for r in result.specialists.values())
            if not usable or budget.exhausted:
                result.error = "investigation_budget_exhausted" if budget.exhausted else "insufficient_specialist_findings"
                result.execution_status = "incomplete" if usable else "failed"
                progress(active_role, "skipped", result.error)
            else:
                progress(active_role, "started")
                budget.active_result = None
                try:
                    result.chief = await synthesize_findings(
                        backend, *[result.specialists[r] for r in ROLES], config=config, factory=factory,
                        question=result.question)
                except Exception as exc:
                    result.chief = stage_failed(active_role, "stage_exception")
                    result.chief["metadata"]["exception_type"] = type(exc).__name__
                progress(active_role, "failed" if result.chief["error"] else "completed", result.chief["error"])
                partial = any(r["error"] for r in result.specialists.values()) or any(
                    result.chief["metadata"].get("specialist_input_errors", {}).values())
                result.error = result.chief["error"] or ("partial_specialist_failure" if partial else None)
                result.execution_status = (
                    "incomplete" if result.error else "completed")
    except (TimeoutError, asyncio.CancelledError) as exc:
        timed_out = isinstance(exc, TimeoutError)
        result.error = "investigation_deadline_exhausted" if timed_out else "cancelled"
        result.execution_status = "incomplete" if timed_out else "cancelled"
        if active_role:
            interrupted = budget.active_result or stage_failed(active_role, result.error)
            interrupted["error"] = result.error
            if active_role in ROLES:
                result.specialists[active_role] = interrupted
            else:
                result.chief = interrupted
            progress(active_role, "failed", result.error)
        for role in (*ROLES, "chief_forensics"):
            if not any(p.stage == role for p in result.progress):
                progress(role, "skipped", result.error)
        if not timed_out:
            finalize()
            exc.investigation_draft = result
            raise
    finally:
        finalize()
        current_budget.reset(token)
    return result
