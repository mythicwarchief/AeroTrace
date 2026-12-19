"""Deterministic internal publication view and Markdown rendering."""

from html import escape
import re
from typing import Literal

from pydantic import JsonValue, model_validator

from .chief import Backend, ROLES
from .backend import CHANNELS
from .common import ClaimId, Contract, Identifier, Timestamp
from .evidence_states import EvidenceStates
from .orchestrator import InvestigationDraft
from .verifier import CHIEF, ClaimCheck, EvidenceReference, VerificationReport, verify_investigation

LABELS = {ROLES[0]: "Atmospheric Dynamics", ROLES[1]: "Regional Transport", CHIEF: "Chief Forensics"}


class ReportHypothesis(Contract):
    name: str
    outcome: Literal["inconclusive"] = "inconclusive"
    confidence: None = None
    confidence_calibration: None = None
    evidence_strength: None = None
    review_status: Literal["review_required"] = "review_required"
    supporting_evidence_ids: list[Identifier]
    contradictory_evidence_ids: list[Identifier]
    context_evidence_ids: list[Identifier]


class StageReport(Contract):
    agent_id: str
    status: Literal["completed", "failed", "skipped"]
    error: str | None
    latency_ms: int | None
    model_calls: int | None
    repairs: int | None
    tool_calls: list[dict[str, JsonValue]]
    usage: list[dict[str, JsonValue]]
    qualified_claim_ids: list[ClaimId]
    rejected_claim_ids: list[ClaimId]


class ReportVerification(Contract):
    status: Literal["passed", "passed_with_rejections", "review_required", "failed"]
    verifier_version: str
    checked_at: Timestamp
    accepted_claim_ids: list[ClaimId]
    rejected_claim_ids: list[ClaimId]
    review_required_claim_ids: list[ClaimId]
    issues: dict[str, list[str]]


class InvestigationReportDraft(Contract):
    """Frontend-facing local report; deliberately separate from canonical publication."""
    schema_version: Literal["internal-report-v1"] = "internal-report-v1"
    publication_status: Literal["internal_only"] = "internal_only"
    investigation_id: Identifier
    episode_id: Identifier | None
    synthetic: bool
    mode: Literal["verified_facts", "qualified", "deterministic_fallback"]
    execution_status: str
    execution_error: str | None
    scope: dict[str, JsonValue]
    summary: str
    conclusion: str
    integrity: dict[str, JsonValue]
    findings: list[StageReport]
    hypotheses: dict[str, ReportHypothesis]
    claims: list[ClaimCheck]
    evidence: list[EvidenceReference]
    supporting_evidence: list[Identifier]
    contradictory_evidence: list[Identifier]
    shared_dependencies: dict[str, list[str]]
    missing_evidence: list[str]
    evidence_states: EvidenceStates
    uncertainties: list[str]
    limitations: list[str]
    verification: ReportVerification
    execution_metadata: dict[str, JsonValue]

    @model_validator(mode="after")
    def eligible_claims_only(self):
        ids = [claim.claim_id for claim in self.claims]
        evidence_ids = {item.evidence_id for item in self.evidence}
        if ids != self.verification.accepted_claim_ids or len(set(ids)) != len(ids) or (
            set(ids) & set(self.verification.rejected_claim_ids + self.verification.review_required_claim_ids)
        ):
            raise ValueError("report claim IDs must match the accepted publication view")
        for claim in self.claims:
            if (claim.status != "verified" or claim.metric is None
                or claim.evidence_ids != [claim.metric.evidence_id] or claim.metric.evidence_id not in evidence_ids):
                raise ValueError("only exact, evidence-linked facts are reportable")
        return self


def generate_report(
    draft: InvestigationDraft, verification: VerificationReport, backend: Backend, *, synthetic: bool = False,
) -> InvestigationReportDraft:
    """Render a stored verification only after matching it to the draft and snapshot."""
    current = verify_investigation(draft, backend, claims=verification.requested_claims,
                                   checked_at=verification.checked_at)
    if current != verification:
        raise ValueError("verification_does_not_match_draft_and_snapshot")
    return _assemble_report(draft, current, backend, synthetic=synthetic)


def _assemble_report(draft, verification, backend, *, synthetic=False):
    """Internal fast path for a verification just computed in this process."""
    context = backend.context().details
    accepted = [c for c in verification.claims if c.status == "verified" and c.metric is not None]
    # Alias repeated submitted bindings to their original backend fact in the audit, not in the rendered report.
    unique = {}
    for claim in accepted:
        unique.setdefault((claim.metric.evidence_id, claim.metric.field), claim)
    states = verification.evidence_states
    quality = backend.quality(set(CHANNELS)).details
    channels = quality["channels"]
    gates = {name: row.get("observation_gate") for name, row in channels.items()}
    missing = []
    if states.firms == "unknown":
        missing.append("FIRMS detection count unknown.")
    if states.overlap is None:
        missing.append("Temporal overlap not established by the supplied assessment.")
    if not states.trajectory_available:
        missing.append("No eligible trajectory supplied.")
    if states.pm25_trend is None:
        missing.append("No eligible directional PM2.5 trend supplied.")
    missing.extend(f"{name}: {row['status']}." for name, row in channels.items()
                   if row["status"] not in ("available", "partial"))
    narratives = [c for c in verification.claims if c.origin in LABELS]
    mode = ("deterministic_fallback" if draft.execution_status != "completed" or not accepted
            or (narratives and all(c.status == "failed" for c in narratives))
            else "qualified" if verification.status != "passed" else "verified_facts")
    summary = {
        "deterministic_fallback": "Application fallback: only eligible backend facts and stage status are shown.",
        "qualified": "Backend facts passed exact matching. Model interpretations are withheld pending scientific review.",
        "verified_facts": "The displayed backend fact bindings were verified.",
    }[mode]
    if not accepted:
        summary = "Application fallback: no eligible exact backend facts could be verified."
    stages = []
    hypotheses = {}
    evidence_ids = {e.evidence_id for e in verification.evidence}
    for role, result in [*((r, draft.specialists.get(r)) for r in ROLES), (CHIEF, draft.chief)]:
        meta = (result or {}).get("metadata", {})
        error = (result or {}).get("error")
        by_stage = [c for c in verification.claims if c.origin == role]
        stages.append(StageReport(
            agent_id=role, status="skipped" if result is None else "failed" if error else "completed",
            error=error, latency_ms=meta.get("latency_ms"), model_calls=meta.get("model_calls"),
            repairs=meta.get("repairs"),
            tool_calls=[{k: call[k] for k in ("name", "origin", "status", "evidence_ids") if k in call}
                        for call in meta.get("tool_calls", [])],
            usage=meta.get("usage", []),
            qualified_claim_ids=[c.claim_id for c in by_stage if c.status == "not_verified"],
            rejected_claim_ids=[c.claim_id for c in by_stage if c.status == "failed"]))
        if role in ROLES and (result or {}).get("finding"):
            hypotheses[role] = ReportHypothesis(
                name="Restricted dispersion" if role == ROLES[0] else "Regional transport",
                supporting_evidence_ids=[], contradictory_evidence_ids=verification.opposing_evidence[role],
                context_evidence_ids=sorted({e for c in by_stage if c.status == "not_verified"
                                             for e in c.evidence_ids} & evidence_ids))
    native = backend.report_metadata() if hasattr(backend, "report_metadata") else None
    return InvestigationReportDraft(
        investigation_id=draft.investigation_id, episode_id=draft.episode_id,
        synthetic=synthetic or context.get("analysis_metadata", {}).get("synthetic") is True,
        mode=mode, execution_status=draft.execution_status, execution_error=draft.error,
        scope={k: context[k] for k in ("region", "time_window", "interval") if k in context},
        summary=summary, conclusion="Attribution remains unresolved; the displayed facts do not establish a contribution.",
        integrity={"channels": channels, "observation_gates": gates,
                   **({"backend_analysis": native} if native is not None else {}),
                   "raw_observations_assessed": any(g is not None for g in gates.values())},
        findings=stages, hypotheses=hypotheses, claims=list(unique.values()), evidence=verification.evidence,
        supporting_evidence=[], contradictory_evidence=sorted({
            ref for refs in verification.opposing_evidence.values() for ref in refs}),
        shared_dependencies=verification.shared_dependencies, missing_evidence=missing, evidence_states=states,
        uncertainties=["Missing or opposing evidence does not establish source attribution."],
        limitations=[*verification.limitations, *(native["limitations"] if native is not None else []),
                     "No operational evidence-strength rubric has been approved.",
                     "Internal report only; public coverage, freshness and publication requirements still apply."],
        verification=ReportVerification(
            status=verification.status, verifier_version=verification.verifier_version, checked_at=verification.checked_at,
            accepted_claim_ids=[c.claim_id for c in unique.values()], rejected_claim_ids=verification.rejected_claim_ids,
            review_required_claim_ids=verification.review_required_claim_ids,
            issues={**{c.claim_id: c.reasons for c in verification.claims if c.reasons},
                    **({"execution_provenance": verification.reasons} if verification.reasons else {})}),
        execution_metadata={k: draft.metadata[k] for k in (
            "latency_ms", "model_calls", "tool_calls", "repairs", "usage", "limits", "started_at", "completed_at",
            "model_selected_tool_attempts", "application_required_tool_attempts") if k in draft.metadata},
    )


def _safe(value) -> str:
    text = " ".join(str(value).split())
    # Disable links, code, inline HTML, lists and autolinks from data fields.
    return "".join(f"&#{ord(c)};" if c in r"\`*_{}[]<>()#+-.!|~&:@"
                   or ord(c) < 32 or 0x202A <= ord(c) <= 0x202E else escape(c) for c in text)


def _reference(value: str) -> str:
    return f"`{value}`" if re.fullmatch(r"[A-Za-z0-9_.-]+", value) else _safe(value)


def render_markdown(report: InvestigationReportDraft) -> str:
    """Render only fields in the publication view; no model prose or HTML injection."""
    safe = _safe
    lines = ["# AeroTrace investigation", "", f"**Investigation:** {safe(report.investigation_id)}",
             f"**Episode:** {safe(report.episode_id) if report.episode_id else 'not linked'}",
             f"**Execution:** {safe(report.execution_status)} · **Verification:** {safe(report.verification.status)}"]
    if report.synthetic:
        lines += ["", "**Synthetic environmental evidence — demonstration only.**"]
    lines += ["", "## Executive summary", safe(report.summary), "", "## Scope"]
    lines += [f"- {safe(key)}: {safe(value)}" for key, value in report.scope.items()]
    lines += ["", "## Data quality and availability"]
    lines += [f"- {safe(name)}: {safe(row['status'])}" for name, row in report.integrity["channels"].items()]
    lines += ["- Raw observations assessed: " + ("yes" if report.integrity["raw_observations_assessed"] else "no"),
              f"- FIRMS count: {safe(report.evidence_states.detection_count) if report.evidence_states.detection_count is not None else 'unknown'}",
              f"- Temporal overlap: {str(report.evidence_states.overlap).lower() if report.evidence_states.overlap is not None else 'unknown'}",
              "", "## Verified backend facts"]
    lines += [f"- {safe(c.statement)} — {', '.join(map(_reference, c.evidence_ids))}" for c in report.claims]
    if not report.claims:
        lines.append("- None.")
    lines += ["", "## Agent execution and hypotheses"]
    for stage in report.findings:
        lines.append(f"- **{LABELS[stage.agent_id]}:** {safe(stage.status)}"
                     f"{' — ' + _reference(stage.error) if stage.error else ''}; "
                     f"{len(stage.qualified_claim_ids)} require review; {len(stage.rejected_claim_ids)} rejected.")
    lines += [f"- {safe(h.name)}: {h.outcome} (confidence not calibrated)."
              for h in report.hypotheses.values()]
    lines += ["", "## Contradictions and shared dependencies"]
    lines += ["- Opposing evidence: " + (", ".join(map(_reference, report.contradictory_evidence)) or "none recorded.")]
    lines += [f"- {_reference(ref)}: {', '.join(map(safe, tools))}" for ref, tools in report.shared_dependencies.items()]
    lines += ["", "## Evidence provenance"]
    lines += [f"- {_reference(e.evidence_id)} ({safe(e.source_category)}): "
              + (", ".join(map(_reference, e.provenance_ids)) or "embedded provenance")
              for e in report.evidence]
    lines += ["", "## Missing evidence and limitations"]
    lines += [f"- {safe(item)}" for item in [*report.missing_evidence, *report.uncertainties, *report.limitations]]
    lines += ["", "## Conclusion", safe(report.conclusion)]
    native = report.integrity.get("backend_analysis")
    if native is not None:
        lines += ["", "## Original backend assessments (separate from agent interpretation)",
                  f"- Dataset: {_reference(native['dataset_id'])}",
                  f"- Analysis: {_reference(native['analysis_id'])}"]
        lines += [f"- {safe(h['name'])}: {safe(h['outcome'])}; confidence not calibrated; "
                  f"{len(h['supporting_evidence_ids'])} supporting, "
                  f"{len(h['contradictory_evidence_ids'])} contradictory references."
                  for h in native["hypotheses"]]
        lines += [f"- {safe(name)}: {safe(status)}" for name, status in native["source_status"].items()]
    return "\n".join(lines) + "\n"
