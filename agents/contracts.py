"""Public investigation records from API_CONTRACT and DATA_SCHEMA v1.1."""

from typing import Literal, Self

from pydantic import Field, JsonValue, model_validator

from .common import (
    BoundingBox, ClaimId, Contract, Count, Coverage, EpisodeId, EvidenceId, Freshness,
    HypothesisId, Identifier, InvestigationId, ObservationId, Quality, Text, Timestamp,
)


class InvestigationScope(Contract):
    region: Text
    include_meteorology: bool = True
    include_transport: bool = True
    include_fire_evidence: bool = True
    include_satellite_evidence: bool = False


class InvestigationRequest(Contract):
    episode_id: EpisodeId
    investigation_scope: InvestigationScope


class ErrorDetail(Contract):
    code: Literal[
        "INVALID_REQUEST", "INVALID_CURSOR", "NOT_FOUND", "INVESTIGATION_NOT_COMPLETE",
        "INVESTIGATION_FAILED", "VALIDATION_ERROR", "RATE_LIMITED",
        "UPSTREAM_SOURCE_UNAVAILABLE", "DATA_UNAVAILABLE", "INTERNAL_ERROR",
    ]
    message: Text
    details: dict[str, JsonValue]
    request_id: str = Field(pattern=r"^req_\S+$")


class ErrorResponse(Contract):
    error: ErrorDetail


class ComputationInterval(Contract):
    start_time: Timestamp | None
    end_time: Timestamp | None

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError("provide both bounds or neither")
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValueError("invalid computation interval")
        return self


class StructuredValue(Contract):
    """A tool-computed number with its exact inputs and method."""

    field: Text
    value: float
    unit: Text | None
    computation_method: Text
    computation_version: Text
    time_interval: ComputationInterval
    source_observation_ids: list[ObservationId]
    source_model_run_ids: list[Identifier]
    source_trajectory_ids: list[Identifier]
    source_fire_detection_ids: list[Identifier]
    source_satellite_product_ids: list[Identifier]

    @model_validator(mode="after")
    def sourced(self) -> Self:
        if not any((self.source_observation_ids, self.source_model_run_ids,
                    self.source_trajectory_ids, self.source_fire_detection_ids,
                    self.source_satellite_product_ids)):
            raise ValueError("computed value requires a source reference")
        return self


class ToolProvenance(Contract):
    tool_name: Text
    tool_version: Text
    computed_at: Timestamp
    ingestion_run_id: Identifier
    processing_version: Text


class Evidence(Contract):
    """Keep deterministic values separate from narrative interpretation."""

    evidence_id: EvidenceId
    evidence_type: Text
    source: Text
    description: Text
    timestamp_start: Timestamp
    timestamp_end: Timestamp
    geographic_scope: BoundingBox
    observation_ids: list[ObservationId]
    trajectory_ids: list[Identifier]
    fire_detection_ids: list[Identifier]
    satellite_product_ids: list[Identifier]
    model_run_ids: list[Identifier]
    structured_values: list[StructuredValue]
    interpretation: str
    quality: Quality
    limitations: list[Text]
    claim_ids: list[ClaimId]
    provenance: ToolProvenance

    @model_validator(mode="after")
    def check_sources(self) -> Self:
        if self.timestamp_start >= self.timestamp_end:
            raise ValueError("invalid evidence interval")
        sources = ("observation_ids", "trajectory_ids", "fire_detection_ids",
                   "satellite_product_ids", "model_run_ids")
        if not any(getattr(self, key) for key in sources):
            raise ValueError("evidence requires source references")
        for entry in self.structured_values:
            for key in sources:
                if not set(getattr(entry, "source_" + key)).issubset(getattr(self, key)):
                    raise ValueError(f"computed value cites undeclared {key}")
            if entry.time_interval.start_time is None and not self.limitations:
                raise ValueError("document the unbounded computation interval")
        return self


class NumericFact(Contract):
    value: float
    unit: Text | None
    evidence_id: EvidenceId
    field: Text


class VerificationChecks(Contract):
    references_exist: bool
    numeric_fidelity: bool
    time_scope_aligned: bool
    evidence_type_valid: bool
    outcome_rule_consistent: bool
    contradictory_evidence_complete: bool
    language_guardrails: bool
    provenance_complete: bool


class ClaimVerification(Contract):
    status: Literal["verified", "failed", "not_verified"]
    verifier_version: Text
    checked_at: Timestamp | None
    checks: VerificationChecks
    violations: list[Text]
    repair_attempts: Count = Field(le=1)

    @model_validator(mode="after")
    def consistent_status(self) -> Self:
        if self.status != "not_verified" and not self.checked_at:
            raise ValueError("checked claims require a timestamp")
        if self.status == "verified" and (
            self.violations or not all(self.checks.model_dump().values())
        ):
            raise ValueError("verified claims require passing checks and no violations")
        return self


class Claim(Contract):
    claim_id: ClaimId
    text: Text
    claim_type: Literal["observation", "model_diagnostic", "interpretation", "hypothesis_assessment"]
    hypothesis_id: HypothesisId | None
    relation_to_hypothesis: Literal["supporting", "contradictory", "context", "none"]
    evidence_ids: list[EvidenceId] = Field(min_length=1)
    numeric_facts: list[NumericFact]
    verification: ClaimVerification

    @model_validator(mode="after")
    def check_references(self) -> Self:
        if self.hypothesis_id is None and self.relation_to_hypothesis in ("supporting", "contradictory"):
            raise ValueError("support or contradiction requires a hypothesis")
        if any(f.evidence_id not in self.evidence_ids for f in self.numeric_facts):
            raise ValueError("fact cites evidence outside the claim")
        return self


class _HypothesisFields(Contract):
    hypothesis_id: HypothesisId
    name: Text
    outcome: Literal["supported", "partially_supported", "unsupported", "inconclusive"]
    confidence: None
    confidence_calibration: None
    evidence_strength: Literal["low", "moderate", "high"]
    evidence_strength_methodology: Text
    evidence_strength_rationale: Text
    supporting_evidence_ids: list[EvidenceId]
    contradictory_evidence_ids: list[EvidenceId]
    claim_ids: list[ClaimId]
    missing_evidence: list[Text]
    limitations: list[Text]


class Hypothesis(_HypothesisFields):
    """DATA_SCHEMA §8, including hypotheses embedded in reports."""

    reasoning: str


class ApiHypothesis(_HypothesisFields):
    """API_CONTRACT §4 uses a different narrative key."""

    explanation: str

    def as_record(self) -> Hypothesis:
        return Hypothesis(**self.model_dump(exclude={"explanation"}), reasoning=self.explanation)


class VerificationResult(Contract):
    status: Literal["passed", "passed_with_rejections"]
    verifier_version: Text
    checked_at: Timestamp
    rejected_claim_ids: list[ClaimId]

    @model_validator(mode="after")
    def consistent_rejections(self) -> Self:
        if bool(self.rejected_claim_ids) != (self.status == "passed_with_rejections"):
            raise ValueError("verification status disagrees with rejected claims")
        return self


class _Published(Contract):
    investigation_id: InvestigationId
    episode_id: EpisodeId
    status: Literal["completed"]
    summary: str
    claims: list[Claim]
    uncertainties: list[Text]
    limitations: list[Text]
    data_coverage: Coverage
    data_freshness: Freshness
    verification: VerificationResult
    generated_at: Timestamp

    def _check_claims(self, hypotheses: list[Hypothesis] | list[ApiHypothesis]) -> None:
        claims = {c.claim_id: c for c in self.claims}
        by_id = {h.hypothesis_id: h for h in hypotheses}
        if len(claims) != len(self.claims) or len(by_id) != len(hypotheses):
            raise ValueError("duplicate claim or hypothesis ID")
        if claims.keys() & set(self.verification.rejected_claim_ids):
            raise ValueError("rejected claims cannot be published")
        for c in self.claims:
            if c.verification.status != "verified":
                raise ValueError("unverified claim in publication")
            if c.hypothesis_id is not None:
                h = by_id.get(c.hypothesis_id)
                if h is None or c.claim_id not in h.claim_ids:
                    raise ValueError("missing hypothesis link")
        for h in hypotheses:
            for cid in h.claim_ids:
                if cid not in claims or claims[cid].hypothesis_id != h.hypothesis_id:
                    raise ValueError("unknown or mismatched hypothesis claim")


class InvestigationResult(_Published):
    hypotheses: list[ApiHypothesis]
    evidence: list[Evidence]

    @model_validator(mode="after")
    def check_links(self) -> Self:
        self._check_claims(self.hypotheses)
        records = {e.evidence_id: e for e in self.evidence}
        if len(records) != len(self.evidence):
            raise ValueError("duplicate evidence ID")
        forward = {(c.claim_id, eid) for c in self.claims for eid in c.evidence_ids}
        reverse = {(cid, e.evidence_id) for e in self.evidence for cid in e.claim_ids}
        if forward != reverse:
            raise ValueError("claim and evidence links must be bidirectional")
        for h in self.hypotheses:
            if not set(h.supporting_evidence_ids + h.contradictory_evidence_ids) <= records.keys():
                raise ValueError("unknown hypothesis evidence")
        for c in self.claims:
            for fact in c.numeric_facts:
                if not any((v.field, v.value, v.unit) == (fact.field, fact.value, fact.unit)
                           for v in records[fact.evidence_id].structured_values):
                    raise ValueError("numeric fact must match a canonical tool value")
        return self


class InvestigationReport(_Published):
    hypotheses: list[Hypothesis]
    observed_conditions: list[JsonValue]
    supporting_evidence: list[EvidenceId]
    contradictory_evidence: list[EvidenceId]
    data_sources: list[JsonValue]

    @model_validator(mode="after")
    def check_claims(self) -> Self:
        self._check_claims(self.hypotheses)
        return self

    def validate_against(self, result: InvestigationResult) -> None:
        """Resolve external references against the canonical results collection."""
        if (self.investigation_id, self.episode_id) != (result.investigation_id, result.episode_id):
            raise ValueError("report belongs to another investigation")
        hypotheses = {h.hypothesis_id: h.as_record() for h in result.hypotheses}
        if hypotheses != {h.hypothesis_id: h for h in self.hypotheses}:
            raise ValueError("report hypotheses differ from canonical results")
        if self.verification != result.verification:
            raise ValueError("report verification differs from canonical results")
        ids = set(self.supporting_evidence + self.contradictory_evidence)
        for h in self.hypotheses:
            ids.update(h.supporting_evidence_ids + h.contradictory_evidence_ids)
        if not ids <= {e.evidence_id for e in result.evidence}:
            raise ValueError("report references unknown evidence")
        claims = {c.claim_id: c for c in result.claims}
        if claims != {c.claim_id: c for c in self.claims}:
            raise ValueError("report claims differ from canonical results")
