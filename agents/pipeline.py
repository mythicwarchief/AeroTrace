"""Run the existing investigation once, then verify and render locally."""

from collections.abc import Callable
from time import perf_counter_ns
import asyncio
from pydantic import JsonValue

from .chief import Backend
from .common import Contract
from .execution import InvestigationLimits
from .orchestrator import InvestigationDraft, run_investigation
from .provider import LocalConfig, build_model
from .reporting import InvestigationReportDraft, _assemble_report
from .verifier import VerificationReport, verify_investigation


class PipelineTiming(Contract):
    investigation_ms: float
    verification_ms: float
    report_generation_ms: float
    total_ms: float


class CompleteInvestigation(Contract):
    draft: InvestigationDraft
    verification: VerificationReport
    report: InvestigationReportDraft
    timing: PipelineTiming
    backend_audit: dict[str, JsonValue] | None = None


async def run_complete_investigation(
    backend: Backend, question: str | None = None, *, config: LocalConfig | None = None,
    factory: Callable = build_model, limits: InvestigationLimits | None = None,
    synthetic: bool = False,
) -> CompleteInvestigation:
    start = perf_counter_ns()
    draft = await run_investigation(backend, question, config=config, factory=factory, limits=limits)
    after_draft = perf_counter_ns()
    verification = await asyncio.to_thread(verify_investigation, draft, backend)
    after_verification = perf_counter_ns()
    report = _assemble_report(draft, verification, backend, synthetic=synthetic)
    after_report = perf_counter_ns()
    audit = await asyncio.to_thread(backend.audit) if hasattr(backend, "audit") else None
    end = perf_counter_ns()
    return CompleteInvestigation(draft=draft, verification=verification, report=report,
                                backend_audit=audit,
                                timing=PipelineTiming(
        investigation_ms=(after_draft-start)/1_000_000, verification_ms=(after_verification-after_draft)/1_000_000,
        report_generation_ms=(after_report-after_verification)/1_000_000, total_ms=(end-start)/1_000_000))
