"""Explicit internal-to-canonical publication mapping with truthful diagnostics.

The internal report is always preserved. Canonical publication is attempted only
when the caller supplies the reviewed public pieces that the internal report does
not own: canonical evidence records, reviewed hypotheses, coverage/freshness and
an approved evidence-strength methodology. Missing or inconsistent pieces produce
structured diagnostics; they are never filled in or inferred.
"""

import re
from typing import Literal

from pydantic import Field, JsonValue, ValidationError

from .common import (
    ClaimId, Contract, Coverage, EpisodeId, Freshness, HypothesisId,
    InvestigationId, Text, Timestamp,
)
from .contracts import (
    Claim, ClaimVerification, Evidence, Hypothesis, InvestigationReport, NumericFact,
    VerificationChecks, VerificationResult,
)
from .reporting import InvestigationReportDraft


class PublicationIssue(Contract):
    code: Text
    message: Text
    field: Text | None = None
    reference: Text | None = None


class CanonicalInputs(Contract):
    """Public pieces owned by the backend or by documented scientific review."""

    investigation_id: InvestigationId
    episode_id: EpisodeId
    coverage: Coverage
    freshness: Freshness
    evidence: list[Evidence]
    hypotheses: list[Hypothesis]
    generated_at: Timestamp
    data_sources: list[JsonValue] = Field(default_factory=list)
    observed_conditions: list[JsonValue] = Field(default_factory=list)
    # Exact facts may be used as context by a reviewed hypothesis. The association
    # is supplied, never inferred from shared sources or narrative similarity.
    claim_links: dict[ClaimId, HypothesisId] = Field(default_factory=dict)
    rubric_approved: bool = False


class CanonicalPublication(Contract):
    schema_version: Literal["canonical-publication-v1"] = "canonical-publication-v1"
    status: Literal["ready", "blocked"]
    report: InvestigationReport | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    diagnostics: list[PublicationIssue] = Field(default_factory=list)
    internal_schema_version: Literal["internal-report-v1"] = "internal-report-v1"


def _issue(code: str, message: str, *, field: str | None = None, reference: str | None = None):
    return PublicationIssue(code=code, message=message, field=field, reference=reference)


def _blocked(internal: InvestigationReportDraft, issues: list[PublicationIssue]) -> CanonicalPublication:
    """Return diagnostics only; the caller keeps ``internal`` unchanged."""
    if not issues:
        issues = [_issue("canonical_publication_unavailable", "Canonical publication is not available.")]
    return CanonicalPublication(status="blocked", diagnostics=issues)


def _missing_inputs(internal: InvestigationReportDraft) -> list[PublicationIssue]:
    issues = []
    if internal.episode_id is None:
        issues.append(_issue("episode_id_missing", "Canonical publication requires an episode ID.", field="episode_id"))
    elif not re.fullmatch(r"episode_\S+", internal.episode_id):
        issues.append(_issue("episode_id_not_canonical", "The supplied episode ID is not canonical.", field="episode_id"))
    if not re.fullmatch(r"inv_\S+", internal.investigation_id):
        issues.append(_issue("investigation_id_not_canonical",
                             "The supplied investigation ID is not canonical.", field="investigation_id"))
    if any(not re.fullmatch(r"evidence_\S+", item.evidence_id) for item in internal.evidence):
        issues.append(_issue("evidence_ids_not_canonical",
                             "Canonical evidence records and IDs were not supplied.", field="evidence"))
    issues.append(_issue("canonical_evidence_missing",
                         "Reviewed canonical evidence records are required.", field="evidence"))
    issues.append(_issue("canonical_hypotheses_missing",
                         "Reviewed canonical hypotheses are required.", field="hypotheses"))
    issues.append(_issue("data_coverage_missing",
                         "Backend data_coverage was not supplied.", field="data_coverage"))
    issues.append(_issue("data_freshness_missing",
                         "Backend data_freshness was not supplied.", field="data_freshness"))
    issues.append(_issue("evidence_strength_rubric_unapproved",
                         "An approved operational evidence-strength rubric is required.", field="evidence_strength"))
    if internal.verification.review_required_claim_ids:
        issues.append(_issue("review_required_claims",
                             "Review-required interpretations remain in the internal audit.",
                             field="verification.review_required_claim_ids"))
    if internal.verification.status == "failed":
        issues.append(_issue("verification_failed", "A failed verification cannot be published.", field="verification"))
    if internal.verification.status == "review_required":
        issues.append(_issue("verification_requires_review",
                             "Internal verification remains review-required.", field="verification"))
    if internal.execution_status != "completed":
        issues.append(_issue("workflow_not_completed",
                             "Only a completed workflow can produce a canonical report.", field="execution_status"))
    return issues


def build_canonical_report(
    internal: InvestigationReportDraft,
    *,
    inputs: CanonicalInputs | dict | None = None,
) -> CanonicalPublication:
    """Map verified internal facts to ``InvestigationReport`` when every public field exists.

    The mapping preserves the original investigation, episode, evidence and claim
    identifiers. It does not rename IDs, fabricate coverage/freshness, assign
    confidence, or add evidence-strength labels. Rejected claims remain excluded;
    review-required interpretations block publication until scientific review
    resolves them. A blocked result is not an error: the internal report remains
    the useful artifact.
    """
    if inputs is None:
        return _blocked(internal, _missing_inputs(internal))
    try:
        data = inputs if isinstance(inputs, CanonicalInputs) else CanonicalInputs.model_validate(inputs)
    except ValidationError as exc:
        return _blocked(internal, [
            _issue("canonical_inputs_invalid", error["msg"],
                   field=".".join(str(part) for part in error["loc"]) or None)
            for error in exc.errors(include_url=False, include_input=False, include_context=False)
        ])

    issues: list[PublicationIssue] = []
    if data.investigation_id != internal.investigation_id:
        issues.append(_issue("investigation_identity_mismatch",
                             "Canonical investigation identity differs from the internal report.",
                             field="investigation_id"))
    if internal.episode_id is None or data.episode_id != internal.episode_id:
        issues.append(_issue("episode_identity_mismatch",
                             "Canonical episode identity differs from the internal report.",
                             field="episode_id"))
    if internal.execution_status != "completed":
        issues.append(_issue("workflow_not_completed",
                             "Only a completed workflow can produce a canonical report.",
                             field="execution_status"))
    if internal.verification.status == "failed":
        issues.append(_issue("verification_failed", "A failed verification cannot be published.",
                             field="verification"))
    if internal.verification.status == "review_required":
        issues.append(_issue("verification_requires_review",
                             "Internal verification remains review-required.", field="verification"))
    if internal.verification.review_required_claim_ids:
        issues.append(_issue("review_required_claims",
                             "Review-required interpretations must be resolved before publication.",
                             field="verification.review_required_claim_ids"))
    if not data.rubric_approved:
        issues.append(_issue("evidence_strength_rubric_unapproved",
                             "Set rubric_approved only after team review of the operational rubric.",
                             field="evidence_strength"))

    evidence_by_id: dict[str, Evidence] = {}
    for item in data.evidence:
        if item.evidence_id in evidence_by_id:
            issues.append(_issue("duplicate_canonical_evidence", "Duplicate canonical evidence ID.",
                                 reference=item.evidence_id))
        evidence_by_id[item.evidence_id] = item
    internal_ids = {item.evidence_id for item in internal.evidence}
    if internal_ids - evidence_by_id.keys():
        issues.append(_issue("canonical_evidence_missing",
                             "Internal evidence references have no canonical record.",
                             reference=", ".join(sorted(internal_ids - evidence_by_id.keys()))))
    if set(internal.contradictory_evidence) - evidence_by_id.keys():
        issues.append(_issue("canonical_evidence_missing",
                             "Internal contradictory references have no canonical record.",
                             reference=", ".join(sorted(set(internal.contradictory_evidence) - evidence_by_id.keys()))))

    hypothesis_by_id: dict[str, Hypothesis] = {}
    for hypothesis in data.hypotheses:
        if hypothesis.hypothesis_id in hypothesis_by_id:
            issues.append(_issue("duplicate_canonical_hypothesis", "Duplicate canonical hypothesis ID.",
                                 reference=hypothesis.hypothesis_id))
        hypothesis_by_id[hypothesis.hypothesis_id] = hypothesis
        if hypothesis.evidence_strength_methodology == "heuristic_rubric_v1":
            issues.append(_issue("evidence_strength_rubric_placeholder",
                                 "heuristic_rubric_v1 is a placeholder, not an approved rubric.",
                                 reference=hypothesis.hypothesis_id))
        if not set(hypothesis.supporting_evidence_ids + hypothesis.contradictory_evidence_ids) <= evidence_by_id.keys():
            issues.append(_issue("unknown_hypothesis_evidence",
                                 "A canonical hypothesis cites evidence that is not supplied.",
                                 reference=hypothesis.hypothesis_id))

    claims: list[Claim] = []
    cited: dict[str, set[str]] = {eid: set() for eid in internal_ids}
    linked_claims: dict[str, set[str]] = {hid: set() for hid in hypothesis_by_id}
    for check in internal.claims:
        metric = check.metric
        if check.status != "verified" or metric is None:
            issues.append(_issue("unverified_internal_claim",
                                 "Only verified internal facts may be mapped.", reference=check.claim_id))
            continue
        evidence = evidence_by_id.get(metric.evidence_id)
        if evidence is None:
            issues.append(_issue("canonical_evidence_missing",
                                 "A verified fact has no canonical evidence record.",
                                 reference=metric.evidence_id))
            continue
        numeric = type(metric.value) in (int, float)
        if not numeric:
            issues.append(_issue("non_numeric_fact_not_canonical",
                                 "Canonical structured_values cannot represent this fact.",
                                 reference=metric.evidence_id))
            continue
        matches = [value for value in evidence.structured_values
                   if value.field == metric.field and value.value == float(metric.value)
                   and value.unit == metric.unit]
        if not matches:
            issues.append(_issue("canonical_numeric_fact_missing",
                                 "The canonical evidence record has no exact matching structured value.",
                                 reference=metric.evidence_id))
            continue
        hypothesis_id = data.claim_links.get(check.claim_id)
        if hypothesis_id is not None and hypothesis_id not in hypothesis_by_id:
            issues.append(_issue("unknown_claim_hypothesis", "A claim link names an unknown hypothesis.",
                                 reference=check.claim_id))
            hypothesis_id = None
        if hypothesis_id is not None:
            linked_claims[hypothesis_id].add(check.claim_id)
        claims.append(Claim(
            claim_id=check.claim_id,
            text=check.statement,
            claim_type=check.claim_type,
            hypothesis_id=hypothesis_id,
            relation_to_hypothesis="context" if hypothesis_id else "none",
            evidence_ids=[metric.evidence_id],
            numeric_facts=[NumericFact(value=float(metric.value), unit=metric.unit,
                                       evidence_id=metric.evidence_id, field=metric.field)],
            verification=ClaimVerification(
                status="verified",
                verifier_version=internal.verification.verifier_version,
                checked_at=internal.verification.checked_at,
                checks=VerificationChecks(
                    references_exist=True, numeric_fidelity=True, time_scope_aligned=True,
                    evidence_type_valid=True, outcome_rule_consistent=True,
                    contradictory_evidence_complete=True, language_guardrails=True,
                    provenance_complete=True),
                violations=[], repair_attempts=0),
        ))
        cited[metric.evidence_id].add(check.claim_id)

    for hypothesis in data.hypotheses:
        expected = linked_claims.get(hypothesis.hypothesis_id, set())
        if set(hypothesis.claim_ids) != expected:
            issues.append(_issue("reciprocal_hypothesis_claim_links",
                                 "Hypothesis claim_ids must match supplied claim_links.",
                                 reference=hypothesis.hypothesis_id))
    if set(data.claim_links) - {claim.claim_id for claim in claims}:
        issues.append(_issue("unknown_claim_link", "A claim link names an unmapped claim.",
                             reference=", ".join(sorted(set(data.claim_links) - {c.claim_id for c in claims}))))

    if issues:
        return _blocked(internal, issues)

    evidence_out = [
        item.model_copy(update={"claim_ids": sorted(cited.get(item.evidence_id, set()))})
        for item in data.evidence
    ]
    supporting = sorted({eid for hypothesis in data.hypotheses for eid in hypothesis.supporting_evidence_ids})
    contradictory = sorted({eid for hypothesis in data.hypotheses for eid in hypothesis.contradictory_evidence_ids}
                           | set(internal.contradictory_evidence))
    try:
        report = InvestigationReport(
            investigation_id=data.investigation_id,
            episode_id=data.episode_id,
            status="completed",
            summary=internal.summary,
            hypotheses=data.hypotheses,
            observed_conditions=data.observed_conditions,
            claims=claims,
            supporting_evidence=supporting,
            contradictory_evidence=contradictory,
            uncertainties=internal.uncertainties,
            limitations=internal.limitations,
            data_sources=data.data_sources,
            data_coverage=data.coverage,
            data_freshness=data.freshness,
            verification=VerificationResult(
                status="passed_with_rejections" if internal.verification.rejected_claim_ids else "passed",
                verifier_version=internal.verification.verifier_version,
                checked_at=internal.verification.checked_at,
                rejected_claim_ids=internal.verification.rejected_claim_ids,
            ),
            generated_at=data.generated_at,
        )
    except ValidationError as exc:
        return _blocked(internal, [
            _issue("canonical_report_validation_failed", error["msg"],
                   field=".".join(str(part) for part in error["loc"]) or None)
            for error in exc.errors(include_url=False, include_input=False, include_context=False)
        ])
    return CanonicalPublication(status="ready", report=report, evidence=evidence_out)
