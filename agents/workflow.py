"""Internal workflow inputs and the v1.1 agent interface. No network calls."""

from typing import Literal, Self

from pydantic import Field, JsonValue, model_validator

from .common import (
    Contract, Count, EvidenceId, Fraction, InvestigationId, ObservationId,
    Text, TimeRange, Timestamp, WorkflowStatus,
)
from .contracts import Claim, Evidence, InvestigationRequest


class InvestigationContext(InvestigationRequest):
    """Backend-supplied identity and scope, separate from the creation request."""

    investigation_id: InvestigationId
    status: WorkflowStatus


class ToolInput(TimeRange):
    observation_ids: list[ObservationId]


class ToolOutput(Contract):
    evidence: list[Evidence]
    limitations: list[Text]


Availability = Literal["available", "partial", "blocked", "missing", "unavailable", "incompatible"]


class Analysis(ToolOutput):
    """Internal tool envelope, distinct from scientific and execution outcomes."""

    status: Availability
    details: dict[str, JsonValue] = Field(default_factory=dict)


class SpecialistFinding(Contract):
    """Draft only. Bind references using BackendEvidence.validate_finding."""

    investigation_id: InvestigationId
    agent_id: Literal["atmospheric_dynamics", "regional_transport_source_evidence"]
    hypothesis: Text
    supporting_evidence_ids: list[EvidenceId]
    contradictory_evidence_ids: list[EvidenceId]
    reasoning: Text
    uncertainty: Text
    missing_evidence: list[Text]
    conclusion: Text
    outcome: Literal["supported", "partially_supported", "unsupported", "inconclusive"]

    @model_validator(mode="after")
    def reference_shape(self) -> Self:
        if self.outcome in ("supported", "partially_supported") and not self.supporting_evidence_ids:
            raise ValueError("positive findings require supporting evidence")
        ids = self.supporting_evidence_ids + self.contradictory_evidence_ids
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate or overlapping evidence references")
        if self.outcome != "inconclusive" and not ids:
            raise ValueError("a conclusive finding requires evidence")
        return self


class SensorIntegrityResult(Contract):
    decision: Literal["pass", "qualify", "block"]
    completeness: Fraction | None
    flags: list[Text]
    reasons: list[Text]
    limitations: list[Text] = Field(default_factory=list)


class ExecutionMetadata(Contract):
    model_id: Text | None
    prompt_template_version: Text | None
    started_at: Timestamp
    completed_at: Timestamp
    latency_ms: Count | None
    input_tokens: Count | None
    output_tokens: Count | None
    tool_calls: list[dict[str, JsonValue]]

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.completed_at < self.started_at:
            raise ValueError("agent completed before it started")
        return self


class AgentResult(Contract):
    agent_id: Literal["atmospheric_dynamics", "regional_transport_source_evidence", "chief_forensics"]
    execution_status: Literal["completed", "failed"]
    claims: list[Claim]
    evidence_ids: list[EvidenceId]
    uncertainties: list[Text]
    limitations: list[Text]
    execution_metadata: ExecutionMetadata

    @model_validator(mode="after")
    def referenced_evidence(self) -> Self:
        if len({c.claim_id for c in self.claims}) != len(self.claims):
            raise ValueError("duplicate claim ID")
        if any(not set(c.evidence_ids).issubset(self.evidence_ids) for c in self.claims):
            raise ValueError("claim cites undeclared agent evidence")
        return self
