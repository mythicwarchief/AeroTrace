"""Provisional, in-process Task 02 boundary. No ingestion or scientific calculations."""

from collections.abc import Iterable, Mapping
from typing import Literal, Self

from pydantic import Field, model_validator

from .common import (
    Contract, Coverage, EpisodeId, EvidenceId, HypothesisId, InvestigationId,
    Observation, SourceProvenance, Text, TimeRange,
)
from .contracts import Evidence, InvestigationResult
from .sensor_integrity_gate import GatePolicy, assess_observations
from .workflow import Analysis, Availability, InvestigationContext, SpecialistFinding

Channel = Literal["pollution", "meteorology", "stagnation", "fire", "overlap", "trajectory"]
CHANNELS: tuple[Channel, ...] = ("pollution", "meteorology", "stagnation", "fire", "overlap", "trajectory")
READABLE = {"available", "partial"}


class ConfirmedZero(Contract):
    """Coverage fact, not a fabricated FIRMS detection or citable evidence ID."""

    detection_count: int = Field(ge=0, le=0)
    provenance: SourceProvenance


class EvidenceChannel(Contract):
    """One backend-declared group; diagnostic fields stay in canonical Evidence."""

    status: Availability
    evidence: list[Evidence] = Field(default_factory=list)
    provider: Text | None = None
    data_coverage: Coverage | None = None
    limitations: list[Text] = Field(default_factory=list)
    confirmed_zero: ConfirmedZero | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.confirmed_zero is not None:
            if (self.status != "available" or self.evidence or not self.provider
                    or not self.confirmed_zero.provenance.source_record_id
                    or not self.data_coverage or self.data_coverage.completeness != 1
                    or self.data_coverage.gaps):
                raise ValueError("zero requires a covered, referenced, empty FIRMS result")
        elif self.status == "available" and not self.evidence:
            raise ValueError("available requires evidence or a confirmed zero")
        if self.status in {"missing", "unavailable"} and self.evidence:
            raise ValueError("absent channels cannot contain records")
        return self


class BackendSnapshot(Contract):
    """Trusted routing metadata outside the v1.1 wire records."""

    investigation_id: InvestigationId | None = None
    episode_id: EpisodeId | None = None
    channels: dict[Channel, EvidenceChannel] = Field(default_factory=dict)
    contradictions: dict[HypothesisId, list[EvidenceId]] = Field(default_factory=dict)


class BackendEvidence:
    """Read-only, one-investigation snapshot. Rebuild explicitly for new backend data."""

    def __init__(
        self, context: InvestigationContext, snapshot: BackendSnapshot | dict,
        *, observations: Mapping[Channel, Iterable[Observation | dict]] | None = None,
        gate_policy: GatePolicy | None = None, relationships: InvestigationResult | None = None,
    ):
        ctx = InvestigationContext.model_validate(context.model_dump(warnings=False))
        parsed = BackendSnapshot.model_validate(snapshot)
        data = BackendSnapshot.model_validate(parsed.model_dump(warnings=False))
        if (data.investigation_id not in (None, ctx.investigation_id)
                or data.episode_id not in (None, ctx.episode_id)):
            raise ValueError("backend scope does not match trusted investigation")
        self._id = ctx.investigation_id
        self._context = ctx
        self._channels: dict[Channel, Analysis] = {}
        self._index: dict[str, tuple[Channel, Evidence]] = {}
        self._duplicates: set[str] = set()
        scope = ctx.investigation_scope
        enabled = {
            "pollution": True, "meteorology": scope.include_meteorology,
            "stagnation": scope.include_meteorology, "fire": scope.include_fire_evidence,
            "trajectory": scope.include_transport,
            "overlap": scope.include_fire_evidence,
        }
        observations = observations or {}
        if set(observations) - set(CHANNELS):
            raise ValueError("unknown observation channel")
        for key in CHANNELS:
            group = data.channels.get(key)
            if group is None:
                group = EvidenceChannel(status="unavailable" if key == "trajectory" else "missing")
            if key == "trajectory":
                if not group.evidence and group.status in {"partial", "missing"}:
                    group.status = "unavailable"
                if group.status in READABLE and any(not e.trajectory_ids for e in group.evidence):
                    raise ValueError("trajectory evidence requires a supplied trajectory reference")
            if group.confirmed_zero and key != "fire":
                raise ValueError("confirmed zero is restricted to fire coverage")
            unique = []
            for item in group.evidence:
                previous = self._index.get(item.evidence_id)
                if previous is not None:
                    if previous != (key, item):
                        raise ValueError("conflicting backend evidence ID or channel")
                    self._duplicates.add(item.evidence_id)
                else:
                    self._index[item.evidence_id] = (key, item)
                    unique.append(item)
            if not enabled[key]:
                self._channels[key] = Analysis(status="unavailable", evidence=[],
                                               limitations=["Channel disabled by investigation scope."])
                continue
            self._channels[key] = self._assess(
                group, unique, observations.get(key), gate_policy
            )
        self._links = {hyp: set(ids) for hyp, ids in data.contradictions.items()}
        if relationships is not None:
            result = InvestigationResult.model_validate(relationships.model_dump(warnings=False))
            if (result.investigation_id, result.episode_id) != (self._id, ctx.episode_id):
                raise ValueError("foreign investigation relationships")
            for item in result.evidence:
                original = self._index.get(item.evidence_id)
                if not original or original[1].model_copy(update={"claim_ids": item.claim_ids}) != item:
                    raise ValueError("relationship references unknown or changed evidence")
            for h in result.hypotheses:
                self._links.setdefault(h.hypothesis_id, set()).update(h.contradictory_evidence_ids)
            for claim in result.claims:
                if claim.relation_to_hypothesis == "contradictory":
                    self._links.setdefault(claim.hypothesis_id, set()).update(claim.evidence_ids)
        if any(not ids <= self._index.keys() for ids in self._links.values()):
            raise ValueError("unknown contradictory evidence reference")

    @property
    def duplicate_ids(self) -> frozenset[str]:
        return frozenset(self._duplicates)

    def _assess(
        self, group: EvidenceChannel, records: list[Evidence],
        observations: Iterable[Observation | dict] | None, policy: GatePolicy | None,
    ) -> Analysis:
        status = group.status
        notes = list(group.limitations)
        coverage = group.data_coverage
        details = {
            "investigation_id": self._id, "provider": group.provider,
            "data_coverage": coverage.model_dump(mode="json") if coverage else None,
            "observation_gate": None,
            "quality": {e.evidence_id: e.quality.model_dump() for e in records},
        }
        if group.confirmed_zero:
            details["fire_coverage"] = group.confirmed_zero.model_dump(
                mode="json", exclude={"provenance": {"source_url"}}
            )
            notes.append("Confirmed zero is coverage metadata only; no detection ID exists.")
        if status in READABLE:
            if not coverage or coverage.completeness != 1 or coverage.gaps:
                status = "partial"
                notes.append("Coverage is incomplete or unknown.")
            if not group.provider:
                status = "partial"
                notes.append("Provider metadata unavailable.")
            minimum = policy.minimum_completeness if policy else None
            if minimum is not None and (
                not coverage or coverage.completeness is None or coverage.completeness < minimum
            ):
                status = "blocked"
                notes.append("Supplied coverage cannot establish the configured minimum.")
        for item in records:
            notes.extend(item.limitations)
            if item.quality.status != "valid":
                status = "blocked"
                notes.append(f"{item.evidence_id}: upstream quality is {item.quality.status}.")
            elif set(item.quality.flags) - {"unit_converted"} and status in READABLE:
                status = "partial"
                notes.append(f"{item.evidence_id}: review upstream flags.")
        if observations is not None:
            window = (TimeRange(start_time=coverage.requested_start, end_time=coverage.requested_end)
                      if coverage else None)
            assessment = assess_observations(
                observations, expected_records=coverage.expected_records if coverage else None,
                window=window, policy=policy,
            )
            gate = assessment.report
            details["observation_gate"] = gate.model_dump(mode="json")
            notes.extend(gate.limitations)
            eligible = {row.observation_id for row in assessment.eligible}
            if status in READABLE:
                if gate.decision == "block" or any(not set(e.observation_ids) <= eligible for e in records):
                    status = "blocked"
                    notes.append("Observation gate or cited source eligibility prevents use.")
                elif gate.decision == "qualify":
                    status = "partial"
        else:
            notes.append("No raw observations assessed; quality is backend-supplied.")
        if status not in READABLE:
            notes.append(f"Backend evidence is {status}.")
        return Analysis(status=status, evidence=records if status in READABLE else [],
                        limitations=list(dict.fromkeys(notes)), details=details)

    def channel(self, key: Channel) -> Analysis:
        return self._channels[key].model_copy(deep=True)

    @property
    def investigation_id(self) -> str:
        return self._id

    def context(self) -> Analysis:
        return Analysis(status="available", evidence=[], limitations=[], details={
            "investigation_id": self._id, "episode_id": self._context.episode_id,
            "region": self._context.investigation_scope.region,
        })

    def provenance(self, provenance_id: str, channels: set[str]) -> Analysis:
        return Analysis(status="unavailable", evidence=[],
                        limitations=["Canonical records have no separate provenance registry."])

    def by_id(self, evidence_id: str, channels: set[str] | None = None) -> Analysis:
        entry = self._index.get(evidence_id)
        if entry is None or (channels is not None and entry[0] not in channels):
            return Analysis(status="missing", evidence=[], limitations=["No such evidence in scope."])
        key, item = entry
        result = self._channels[key]
        if result.status not in READABLE:
            return result.model_copy(deep=True)
        return Analysis(
            status=result.status, evidence=[item.model_copy(deep=True)], limitations=result.limitations,
            details={**result.details, "quality": {evidence_id: item.quality.model_dump()}},
        )

    def quality(self, allowed: set[str] | None = None) -> Analysis:
        channels = {
            key: {"status": value.status, "limitations": value.limitations, **value.details}
            for key, value in self._channels.items()
            if allowed is None or key in allowed
        }
        states = {value["status"] for value in channels.values()}
        status = "available" if states == {"available"} else "partial"
        if not states & READABLE:
            status = "blocked" if "blocked" in states else "missing"
        return Analysis(status=status, evidence=[], limitations=[],
                        details={"channels": channels}).model_copy(deep=True)

    def contradictions(self, hypothesis_id: str, channels: set[str] | None = None) -> Analysis:
        ids = self._links.get(hypothesis_id)
        if ids and channels is not None:
            ids = {i for i in ids if self._index[i][0] in channels}
        if not ids:
            return Analysis(status="missing", evidence=[], limitations=["No explicit contradiction links."])
        selected = [self.by_id(key) for key in sorted(ids)]
        records = [item for result in selected for item in result.evidence]
        states = {result.status for result in selected}
        status = "available" if states == {"available"} else "partial"
        if not records:
            status = next(iter(states)) if len(states) == 1 else "blocked"
        return Analysis(
            status=status, evidence=records,
            limitations=list(dict.fromkeys(note for result in selected for note in result.limitations)),
            details={key: result.details for key, result in zip(sorted(ids), selected) if result.evidence},
        )

    def validate_finding(self, draft: SpecialistFinding | dict) -> SpecialistFinding:
        """Check binding and usable references, not scientific entailment."""
        payload = draft.model_dump() if isinstance(draft, SpecialistFinding) else draft
        finding = SpecialistFinding.model_validate(payload)
        if finding.investigation_id != self._id:
            raise ValueError("foreign finding")
        for key in finding.supporting_evidence_ids + finding.contradictory_evidence_ids:
            entry = self._index.get(key)
            if entry is None or self._channels[entry[0]].status not in READABLE:
                raise ValueError("unknown or unusable finding reference")
        return finding
