"""Deterministic snapshot, retrieval and claim checks. No model calls."""

from collections.abc import Sequence
from datetime import UTC, datetime
import re
from typing import Literal

from pydantic import Field, JsonValue

from . import atmospheric, transport
from .backend import CHANNELS, READABLE
from .chief import ALLOWED, Backend, ChiefFinding, ROLES
from .common import ClaimId, Contract, Identifier, Text, Timestamp
from .evidence_states import EvidenceStates, check_state_language, evidence_states
from .integration import check_numeric_literals
from .orchestrator import InvestigationDraft
from .strands_tools import compact, shared_inputs
from .tools.registry import CHANNEL_TOOLS, Registry

VERSION = "snapshot-verifier-v1"
CHIEF = "chief_forensics"
PERMISSIONS = dict(zip((*ROLES, CHIEF), (atmospheric.ALLOWED, transport.ALLOWED, ALLOWED)))
LINKS = dict(zip(ROLES, ("hyp_atmospheric_dynamics", "hyp_regional_transport")))
KINDS = dict(pollution="ground_observation_analysis", meteorology="meteorological_analysis",
             stagnation="stagnation_analysis", fire="satellite_fire_detection",
             overlap="temporal_overlap_analysis", trajectory="modeled_trajectory")


class MetricBinding(Contract):
    evidence_id: Identifier
    field: Text
    value: int | float | bool | str
    unit: str | None = None
    calculation_method: Text | None = None
    calculation_version: Text | None = None
    provenance_ids: list[Identifier] = Field(default_factory=list)
    scope: dict[str, JsonValue]


class FactClaim(Contract):
    claim_id: ClaimId
    statement: Text
    claim_type: Literal["observation", "model_diagnostic"]
    metric: MetricBinding


class ClaimCheck(Contract):
    claim_id: ClaimId
    statement: Text
    claim_type: Literal["observation", "model_diagnostic", "interpretation", "hypothesis_assessment"]
    origin: str
    status: Literal["verified", "failed", "not_verified"]
    evidence_ids: list[Identifier]
    reasons: list[str]
    metric: MetricBinding | None = None


class EvidenceReference(Contract):
    evidence_id: Identifier
    channel: str
    evidence_type: str
    source_category: str
    status: Literal["available", "partial"]
    scope: dict[str, JsonValue]
    provenance_ids: list[Identifier]
    provenance: list[dict[str, JsonValue]]
    retrieved_by: list[str]


class VerificationReport(Contract):
    investigation_id: Identifier
    episode_id: Identifier | None
    status: Literal["passed", "passed_with_rejections", "review_required", "failed"]
    verifier_version: Literal["snapshot-verifier-v1"] = VERSION
    checked_at: Timestamp
    claims: list[ClaimCheck]
    accepted_claim_ids: list[ClaimId]
    rejected_claim_ids: list[ClaimId]
    review_required_claim_ids: list[ClaimId]
    evidence: list[EvidenceReference]
    evidence_states: EvidenceStates
    shared_dependencies: dict[str, list[str]]
    opposing_evidence: dict[str, list[Identifier]]
    reasons: list[str]
    limitations: list[str]
    # Retain requested bindings for deterministic replay before rendering a stored review.
    requested_claims: list[FactClaim]


def _ids(result):
    return ([e.evidence_id for e in result.evidence] + result.details.get("evidence_ids", [])
            + result.details.get("contradictory_evidence_ids", []))


def _binding_statement(metric: MetricBinding) -> str:
    value = str(metric.value).lower() if isinstance(metric.value, bool) else str(metric.value)
    return f"Backend reported {metric.field}: {value}{' ' + metric.unit if metric.unit else ''}."


def _catalog(backend, scope):
    if hasattr(backend, "verification_catalog"):
        return backend.verification_catalog(scope)
    references, bindings, rows = {}, {}, []
    for name, (channel, _) in CHANNEL_TOOLS.items():
        analysis = backend.channel(channel)
        if analysis.status not in READABLE:
            continue
        rows.append({"tool": name, **compact(analysis)})
        ids = _ids(analysis)
        for eid in ids:
            record = backend.by_id(eid, {channel})
            if record.status not in READABLE:
                continue
            details = record.details
            original = record.evidence[0] if record.evidence else None
            wire = details.get("record", {})
            prov_ids = wire.get("provenance_ids", [])
            provenance = [backend.provenance(ref, {channel}) for ref in prov_ids]
            if any(p.status not in READABLE for p in provenance) or (not original and not prov_ids):
                continue
            ref_scope = dict(scope)
            values = {}
            if original:
                coverage = details.get("data_coverage")
                if coverage and not (
                    datetime.fromisoformat(coverage["requested_start"]) <= original.timestamp_start
                    < original.timestamp_end <= datetime.fromisoformat(coverage["requested_end"])
                ):
                    continue
                ref_scope.update(start=original.timestamp_start.isoformat(), end=original.timestamp_end.isoformat(),
                                 geographic_scope=original.geographic_scope.model_dump(mode="json"))
                for value in original.structured_values:
                    interval = value.time_interval
                    if interval.start_time is not None and (
                        original.timestamp_start <= interval.start_time < interval.end_time <= original.timestamp_end
                    ):
                        values.setdefault(value.field, []).append(dict(
                            value=value.value, unit=value.unit, method=value.computation_method,
                            version=value.computation_version,
                            computation_interval=interval.model_dump(mode="json")))
                values = {field: entries[0] for field, entries in values.items() if len(entries) == 1}
            elif len(ids) == 1:
                # Task 02 metrics bind to an aggregate, not an arbitrary member of a multi-ID channel.
                values = details.get("metrics", {})
            evidence_type = original.evidence_type if original else wire.get("evidence_type") or KINDS[channel]
            source_metadata = ([original.provenance.model_dump(mode="json")] if original
                               else [p.details for p in provenance])
            category = ("reanalysis" if channel == "meteorology" and
                        ("era5" in str(wire.get("source")).lower() or
                         (original and "era5" in original.source.lower()) or
                         any("era5" in str(p.get("dataset", "")).lower() for p in source_metadata))
                        else KINDS[channel])
            references[eid] = EvidenceReference(
                evidence_id=eid, channel=channel, status=record.status, scope=ref_scope,
                evidence_type=evidence_type, source_category=category,
                provenance_ids=prov_ids, provenance=source_metadata, retrieved_by=[])
            for field, metric in values.items():
                value = metric["value"]
                if isinstance(value, str) and (field, value) not in {
                    ("trend", "increasing"), ("trend", "decreasing"), ("trend", "stable"),
                    ("pathway_compatibility", "compatible"), ("pathway_compatibility", "contradictory"),
                } or value is None:
                    continue
                calculation = metric.get("calculation") or {}
                refs = metric.get("provenance_refs", prov_ids)
                if len(refs) != len(set(refs)) or not set(refs) <= set(prov_ids):
                    continue
                bindings[eid, field] = MetricBinding(
                    evidence_id=eid, field=field, value=value, unit=metric.get("unit"),
                    calculation_method=calculation.get("method", metric.get("method")),
                    calculation_version=calculation.get("version", metric.get("version")),
                    provenance_ids=refs, scope=(
                        {**ref_scope, "computation_interval": metric["computation_interval"]}
                        if "computation_interval" in metric else ref_scope))
    return references, bindings, rows


def _replay(backend, role, result, links):
    """Check stored successful reads against the scoped registry. Never fill in missing ledger entries."""
    metadata = result["metadata"]
    if (metadata.get("investigation_id"), metadata.get("episode_id"), metadata.get("agent_id")) != (
        backend.investigation_id, backend.context().details["episode_id"], role
    ):
        raise ValueError("execution_identity_mismatch")
    registry = Registry(backend, allowed=set(PERMISSIONS[role]))
    calls = [c for c in metadata["tool_calls"] if "evidence_ids" in c]
    rows = result["evidence"]
    if len(calls) != len(rows) or (rows and not metadata.get("invocation_id")):
        raise ValueError("retrieval_ledger_incomplete")
    links_iter = iter(links)
    retrieved, analytical = set(), []
    for call, row in zip(calls, rows, strict=True):
        name = call["name"]
        if name != row["tool"] or call["origin"] not in ("model", "application"):
            raise ValueError("retrieval_ledger_mismatch")
        if name == "get_contradictory_evidence":
            args = {"hypothesis_id": next(links_iter, None)}
            if "arguments" in call and args != call["arguments"]:
                raise ValueError("contradiction_link_mismatch")
        elif name in ("get_evidence", "get_provenance"):
            if "arguments" not in call:
                raise ValueError("lookup_selector_not_recorded")
            args = call["arguments"]
        else:
            args = call.get("arguments", {})
        read = registry.execute(name, args)
        if (read.error or compact(read.result) != {k: v for k, v in row.items() if k != "tool"}
                or _ids(read.result) != call["evidence_ids"] or call["status"] != row["status"]):
            raise ValueError("retrieval_ledger_mismatch")
        retrieved.update(call["evidence_ids"])
        if name in CHANNEL_TOOLS:
            analytical.append(dict(source_agent=role, invocation_id=metadata["invocation_id"],
                                   tool=name, evidence_ids=call["evidence_ids"]))
    return retrieved, analytical


def _narrative_reasons(text, refs, bindings, states, shared):
    reasons = []
    try:
        check_state_language(states, text)
    except ValueError as exc:
        reasons.append(str(exc))
    try:
        check_numeric_literals(text, set(refs), [
            {"field": m.field, "value": m.value, "unit": m.unit}
            for (eid, _), m in bindings.items() if eid in refs])
    except ValueError:
        reasons.append("unmatched_numeric_literal_or_reference")
    if re.search(r"\bera5\b.{0,35}\b(?:is|was|are|were) (?:a |an )?(?:ground|station|direct) "
                 r"(?:observation|measurement)", text, re.I):
        reasons.append("reanalysis_misclassified")
    if shared and re.search(r"(?<!not )\bindependent(?:ly)? (?:confirm|support|evidence)", text, re.I):
        reasons.append("shared_sources_counted_independently")
    if not states.trajectory_available and re.search(
        r"(?:transport|transport hypothesis)[^.]{0,60}(?:not supported|unsupported)"
        r"[^.]{0,90}(?:lack|missing|absence)[^.]{0,20}trajector", text, re.I
    ):
        reasons.append("missing_pathway_is_not_counterevidence")
    if states.overlap is True and re.search(
        r"\bno (?:temporal )?overlap\b|did not (?:overlap|coincide)|overlap (?:was |is )?false", text, re.I
    ):
        reasons.append("overlap_state_conflict")
    if states.firms == "zero" and re.search(
        r"\b(?:recorded|observed|detected) (?:fires|thermal anomalies)\b|"
        r"\b(?:fires|thermal anomalies) (?:were |are )?(?:recorded|observed|detected)", text, re.I
    ):
        reasons.append("observations_conflict_with_zero_count")
    assertions = re.sub(r"\b(?:does not|do not|cannot) (?:prove|establish|confirm)\b", "limits", text, flags=re.I)
    if re.search(r"\b(?:proves?|establishes?|confirms?) (?:that |the )?(?:causation|attribution|source contribution)|"
                 r"\b(?:smoke|plume) (?:reached|arrived)|\bwind direction (?:proves?|establishes?|shows) "
                 r"(?:a |the )?(?:trajectory|source)|\bpollution (?:was |is )?caused by", assertions, re.I):
        reasons.append("unsupported_attribution")
    return reasons


def verify_investigation(
    draft: InvestigationDraft, backend: Backend, *,
    claims: Sequence[FactClaim] = (), checked_at: datetime | None = None,
) -> VerificationReport:
    """Verify exact facts and audit narratives; only exact, scoped fact assertions can pass."""
    context = backend.context()
    identity = (backend.investigation_id, context.details["episode_id"])
    if (draft.investigation_id, draft.episode_id) != identity or draft.context != context.model_dump(mode="json"):
        raise ValueError("draft_context_mismatch")
    scope = {key: context.details[key] for key in ("region", "time_window", "interval") if key in context.details}
    references, bindings, rows = _catalog(backend, scope)
    states = evidence_states(backend)
    shared = shared_inputs(rows)
    results = {**{role: draft.specialists.get(role) for role in ROLES}, CHIEF: draft.chief}
    links = {role: (results[role] or {}).get("metadata", {}).get("hypothesis_id", default)
             for role, default in LINKS.items()}
    opposing = {}
    for role in ROLES:
        channels = {channel for name, (channel, _) in CHANNEL_TOOLS.items() if name in PERMISSIONS[role]}
        contrary = {eid for link in (LINKS[role], links[role]) if isinstance(link, str)
                    for eid in _ids(backend.contradictions(link, channels))}
        for (eid, field), metric in bindings.items():
            if ((role == ROLES[0] and field == "trend" and metric.value == "decreasing")
                or (role == ROLES[1] and (
                    (field == "overlap_detected" and metric.value is False)
                    or (field == "pathway_compatibility" and metric.value == "contradictory")))):
                contrary.add(eid)
        opposing[role] = sorted(contrary & references.keys())

    checks = []
    global_reasons = []
    provenance_rows = []
    stage_rejected = set()
    for role, result in results.items():
        if result is None:
            continue
        errors = []
        try:
            retrieved, lineage = _replay(backend, role, result, list(links.values()) if role == CHIEF else [links[role]])
        except (KeyError, TypeError, ValueError):
            retrieved, lineage = set(), []
            errors.append("invalid_execution_provenance")
        findings = result.get("finding")
        if not findings:
            global_reasons.extend(f"{role}:{e}" for e in errors)
            continue
        if not isinstance(findings, dict):
            findings = {}
            errors.append("invalid_finding_shape")
        if result.get("error") or result["metadata"].get("validated") is not True:
            errors.append("invalid_execution_state")
        if role == CHIEF:
            try:
                chief = ChiefFinding.model_validate(findings)
                if (chief.investigation_id, chief.episode_id) != identity:
                    errors.append("finding_identity_mismatch")
                if chief.evidence_states != states:
                    errors.append("evidence_state_mismatch")
                reused = result["metadata"].get("reused_evidence", [])
                expected = [row for row in provenance_rows
                            if chief.specialist_findings.get(row["source_agent"]) is not None]
                if set(chief.specialist_findings) != set(ROLES) or reused != expected or any(
                    f is not None and f != (results.get(r) or {}).get("finding")
                    for r, f in chief.specialist_findings.items()
                ):
                    errors.append("invalid_reused_evidence")
                else:
                    retrieved.update(eid for row in reused for eid in row["evidence_ids"])
                participants = {row["tool"] for row in expected}
                if stage_rejected.intersection(ROLES):
                    errors.append("dependent_specialist_claim_rejected")
                for key, domain in zip(("atmospheric", "transport"), ROLES, strict=True):
                    if (chief.specialist_findings.get(domain) is None and
                        getattr(chief, key).outcome != "inconclusive"):
                        errors.append("outcome_without_specialist")
                material = [row for row in rows if row["tool"] in participants or
                            row["tool"] in [read["tool"] for read in result["evidence"]]]
                actual_shared = shared_inputs(material)
                if any(set(chief.shared_evidence_dependencies.get(ref, [])) != set(names)
                       for ref, names in actual_shared.items()):
                    errors.append("shared_dependencies_omitted")
            except (ValueError, TypeError, KeyError):
                errors.append("invalid_chief_schema")
            groups = [(domain, findings.get(key, {}), ("hypothesis", "justification"))
                      for key, domain in zip(("atmospheric", "transport"), ROLES, strict=True)]
        else:
            try:
                if backend.validate_finding(findings).agent_id != role:
                    errors.append("finding_identity_mismatch")
            except (ValueError, TypeError):
                errors.append("invalid_specialist_schema_or_reference")
            groups = [(role, findings, ("hypothesis", "reasoning", "uncertainty", "conclusion", "missing_evidence"))]
            if not errors:
                provenance_rows.extend(lineage)
        for eid in retrieved & references.keys():
            references[eid].retrieved_by.append(role)
        group_refs = set()
        stage_issues = list(errors)
        for domain, finding, fields in groups:
            if not isinstance(finding, dict):
                finding = {}
            support = finding.get("supporting_evidence_ids", [])
            contrary = finding.get("contradictory_evidence_ids", [])
            refs = [v for v in [*support, *contrary] if isinstance(v, str)] if (
                isinstance(support, list) and isinstance(contrary, list)) else []
            group_refs.update(refs)
            reasons = list(errors)
            if (not isinstance(support, list) or not isinstance(contrary, list)
                or len(refs) != len(support) + len(contrary) or len(refs) != len(set(refs))
                or not set(refs) <= references.keys() & retrieved):
                reasons.append("ineligible_or_unretrieved_reference")
            opposing_refs = {v for v in contrary if isinstance(v, str)} if isinstance(contrary, list) else set()
            if not set(opposing[domain]) <= opposing_refs:
                reasons.append("material_contradiction_omitted")
            if (finding.get("outcome") in ("supported", "partially_supported") and not support
                or finding.get("outcome") == "unsupported" and not contrary):
                reasons.append("outcome_without_applicable_evidence")
            if finding.get("confidence") is not None or finding.get("confidence_calibration") is not None:
                reasons.append("uncalibrated_confidence")
            text = "\n".join(str(finding.get(field, "")) for field in fields).strip() or "(missing narrative)"
            reasons.extend(_narrative_reasons(text, refs, bindings, states, shared))
            stage_issues.extend(reasons)
            checks.append(ClaimCheck(claim_id=f"claim_{role}_{domain}", statement=text,
                                     claim_type="hypothesis_assessment", origin=role,
                                     status="failed" if reasons else "not_verified", evidence_ids=refs,
                                     reasons=sorted(set(reasons)) or ["scientific_entailment_requires_review"]))
        if role == CHIEF:
            summary = "\n".join(str(findings.get(field, "")) for field in
                                ("agreements", "disagreements", "uncertainty", "conclusion")).strip()
            stage_issues.extend(_narrative_reasons(summary, group_refs, bindings, states, shared))
            checks.append(ClaimCheck(claim_id="claim_chief_summary", statement=summary or "(missing summary)",
                                     claim_type="interpretation", origin=role, evidence_ids=sorted(group_refs),
                                     status="failed" if stage_issues else "not_verified",
                                     reasons=sorted(set(stage_issues)) or ["scientific_entailment_requires_review"]))
        if stage_issues:
            stage_rejected.add(role)

    seen = {c.claim_id for c in checks}
    for index, metric in enumerate(bindings.values(), 1):
        cid = f"claim_backend_{index}"
        seen.add(cid)
        kind = _fact_type(metric, references)
        checks.append(ClaimCheck(claim_id=cid, statement=_binding_statement(metric), claim_type=kind,
                                 origin="backend_snapshot", status="verified", evidence_ids=[metric.evidence_id],
                                 reasons=[], metric=metric))
    for claim in claims:
        if claim.claim_id in seen:
            raise ValueError("duplicate_claim_id")
        seen.add(claim.claim_id)
        metric = claim.metric
        original = bindings.get((metric.evidence_id, metric.field))
        reasons = []
        if original is None:
            reasons.append("missing_or_ineligible_metric")
        elif (type(original.value) is not type(metric.value) or original != metric):
            reasons.append("metric_value_unit_scope_or_provenance_mismatch")
        if original and claim.claim_type != _fact_type(original, references):
            reasons.append("evidence_type_mismatch")
        if claim.statement != _binding_statement(metric):
            reasons.extend(_narrative_reasons(claim.statement, [metric.evidence_id], bindings, states, shared))
        checks.append(ClaimCheck(claim_id=claim.claim_id, statement=claim.statement, claim_type=claim.claim_type,
                                 origin="submitted_binding", evidence_ids=[metric.evidence_id], metric=metric,
                                 status="failed" if reasons else "verified" if claim.statement ==
                                 _binding_statement(metric) else "not_verified",
                                 reasons=reasons or ([] if claim.statement == _binding_statement(metric)
                                                     else ["statement_entailment_requires_review"])))
    accepted, rejected, review = ([c.claim_id for c in checks if c.status == status]
                                  for status in ("verified", "failed", "not_verified"))
    return VerificationReport(
        investigation_id=identity[0], episode_id=identity[1], checked_at=checked_at or datetime.now(UTC),
        status=("failed" if not accepted else "passed_with_rejections" if rejected
                else "review_required" if review or global_reasons else "passed"),
        claims=checks, accepted_claim_ids=accepted, rejected_claim_ids=rejected, review_required_claim_ids=review,
        evidence=list(references.values()), evidence_states=states, shared_dependencies=shared,
        opposing_evidence=opposing, reasons=global_reasons, requested_claims=list(claims),
        limitations=["Only exact backend statements are verified; interpretation requires scientific review.",
                     "Scope and methodology can only be checked to the extent supplied by the backend."])


def _fact_type(metric, references):
    ref = references[metric.evidence_id]
    return "observation" if ref.evidence_type == "observation" and not metric.calculation_method else "model_diagnostic"
