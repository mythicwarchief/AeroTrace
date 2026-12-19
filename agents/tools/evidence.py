"""Legacy Phase 2B evidence generation and lookup, not used in production."""

import hashlib
import json
from copy import deepcopy
from typing import Literal, Self

from pydantic import Field, JsonValue, TypeAdapter, model_validator

from ..common import (
    BoundingBox, Contract, EvidenceId, HypothesisId, Identifier, ObservationId, Text, TimeRange,
)
from ..contracts import Evidence, InvestigationResult, StructuredValue, ToolProvenance
from ..workflow import Analysis
from .sources import ToolContext

VERSION = "1.0"
_CONTENT = TypeAdapter(list[object])


def _namespace(ctx: ToolContext) -> str:
    scope = json.dumps([ctx.investigation_id, ctx.episode_id])
    return "evidence_" + hashlib.sha256(scope.encode()).hexdigest()[:32] + "_"


def absent(status: str, reason: str) -> Analysis:
    return Analysis(status=status, limitations=[reason], evidence=[])


class References(Contract):
    observation_ids: list[ObservationId] = Field(default_factory=list)
    model_run_ids: list[Identifier] = Field(default_factory=list)
    trajectory_ids: list[Identifier] = Field(default_factory=list)
    fire_detection_ids: list[Identifier] = Field(default_factory=list)
    satellite_product_ids: list[Identifier] = Field(default_factory=list)


def record(
    ctx: ToolContext, *, tool: str, kind: str, source: str, description: str,
    window: TimeRange, bounds: BoundingBox, refs: References,
    ingestion_run_id: str, processing_version: str,
    facts: dict[str, tuple[float, str, str]], limitations: list[str],
    lineage: dict[str, JsonValue],
) -> Evidence:
    """Bind field, numeric value, unit and method to this exact input scope."""
    sources = refs.model_dump()
    values = [
        StructuredValue(
            field=name, value=value, unit=unit, computation_method=method,
            computation_version=VERSION, time_interval=window.model_dump(),
            **{"source_" + k: v for k, v in sources.items()},
        )
        for name, (value, unit, method) in facts.items()
    ]
    provenance = ToolProvenance(
        tool_name=tool, tool_version=VERSION, computed_at=ctx.computed_at,
        ingestion_run_id=ingestion_run_id, processing_version=processing_version,
    )
    fields = dict(
        evidence_type=kind, source=source, description=description,
        timestamp_start=window.start_time, timestamp_end=window.end_time,
        geographic_scope=bounds, **sources, structured_values=values,
        interpretation="", quality={"status": "valid", "flags": []},
        limitations=limitations, claim_ids=[], provenance=provenance,
    )
    # Hash canonical content, including internal lineage, before assigning the ID.
    content = _CONTENT.dump_python(
        [ctx.investigation_id, ctx.episode_id, fields, lineage], mode="json"
    )
    payload = json.dumps(content, sort_keys=True, allow_nan=False, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode()).hexdigest()
    return Evidence(evidence_id=_namespace(ctx) + digest, **fields)


class Lookup(Contract):
    evidence_ids: list[EvidenceId] | None = Field(default=None, min_length=1)
    source: Text | None = None
    evidence_type: Text | None = None
    hypothesis_id: HypothesisId | None = None
    relation: Literal["supporting", "contradictory"] | None = None

    @model_validator(mode="after")
    def paired(self) -> Self:
        if (self.hypothesis_id is None) != (self.relation is None):
            raise ValueError("supply hypothesis_id and relation together")
        return self


class EvidenceStore:
    """One private in-memory collection per trusted investigation."""

    def __init__(self, ctx: ToolContext):
        self._identity = (ctx.investigation_id, ctx.episode_id)
        self._namespace = _namespace(ctx)
        self._records: dict[str, Evidence] = {}
        self._details: dict[str, dict] = {}
        self._partial: set[str] = set()
        self._links: dict[tuple[str, str], set[str]] = {}

    def remember(self, result: Analysis) -> None:
        if any(not item.evidence_id.startswith(self._namespace) for item in result.evidence):
            raise ValueError("wrong investigation")
        pending = {}
        for item in result.evidence:
            details = result.details
            if item.trajectory_ids:
                details = {key: details[key] for key in item.trajectory_ids}
            pending[item.evidence_id] = deepcopy(details)
        for item in result.evidence:
            self._records.setdefault(item.evidence_id, item.model_copy(deep=True))
            self._details.setdefault(item.evidence_id, pending[item.evidence_id])
            if result.status == "partial":
                self._partial.add(item.evidence_id)

    def link(self, result: InvestigationResult) -> None:
        """Import explicit relationships only for records already owned here."""
        result = InvestigationResult.model_validate(result.model_dump())
        if (result.investigation_id, result.episode_id) != self._identity:
            raise ValueError("wrong investigation")
        for item in result.evidence:
            original = self._records.get(item.evidence_id)
            if not original or original.model_copy(update={"claim_ids": item.claim_ids}) != item:
                raise ValueError("unknown or changed evidence")
        for item in result.evidence:
            self._records[item.evidence_id] = item
        self._links.clear()
        for h in result.hypotheses:
            self._links[h.hypothesis_id, "supporting"] = set(h.supporting_evidence_ids)
            self._links[h.hypothesis_id, "contradictory"] = set(h.contradictory_evidence_ids)
        for claim in result.claims:
            if claim.relation_to_hypothesis in ("supporting", "contradictory"):
                self._links[claim.hypothesis_id, claim.relation_to_hypothesis].update(claim.evidence_ids)

    def lookup(self, query: Lookup) -> Analysis:
        ids = set(query.evidence_ids or self._records)
        if not ids <= self._records.keys():
            return absent("missing", "Requested evidence not found in this investigation.")
        if query.relation:
            ids &= self._links.get((query.hypothesis_id, query.relation), set())
        selected = []
        for key in sorted(ids):
            item = self._records[key]
            if query.source and query.source != item.source:
                continue
            if query.evidence_type and query.evidence_type != item.evidence_type:
                continue
            selected.append(item.model_copy(deep=True))
        if not selected:
            return absent("missing", "No matching evidence or explicit links.")
        return Analysis(
            status="partial" if any(e.evidence_id in self._partial for e in selected) else "available",
            evidence=selected,
            limitations=sorted({note for e in selected for note in e.limitations}),
            details={e.evidence_id: self._details[e.evidence_id] for e in selected},
        )
