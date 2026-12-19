"""Trusted qualitative state projection, not environmental calculations or verification."""

import re
from typing import Literal

from .common import Contract
from .backend import READABLE


class EvidenceStates(Contract):
    firms: Literal["positive", "zero", "unknown"]
    detection_count: int | float | None
    overlap: bool | None
    trajectory_available: bool
    pm25_trend: str | None


def evidence_states(backend) -> EvidenceStates:
    def facts(channel):
        row = backend.channel(channel)
        if row.status not in READABLE:
            return {}
        values = {k: m["value"] for k, m in row.details.get("metrics", {}).items()}
        for record in row.evidence:
            values.update({v.field: v.value for v in record.structured_values})
            if record.trajectory_ids:
                values["trajectory_id"] = record.trajectory_ids
        if row.details.get("fire_coverage", {}).get("detection_count") == 0:
            values["detection_count"] = 0
        return values
    count = facts("fire").get("detection_count")
    trend = facts("pollution").get("trend")
    overlap = facts("overlap").get("overlap_detected")
    return EvidenceStates(
        firms="unknown" if count is None else "zero" if count == 0 else "positive",
        detection_count=count, overlap=overlap if type(overlap) is bool else None,
        trajectory_available=bool(facts("trajectory").get("trajectory_id")),
        pm25_trend=trend if isinstance(trend, str) else None,
    )


def check_state_language(states: EvidenceStates, text: str) -> None:
    """Target known failure modes. Not a general entailment verifier."""
    text = text.lower()
    zero = re.search(r"\b(?:zero|no) (?:reported |nearby |fire )*(?:detections?|fires?|thermal anomalies)", text)
    if states.firms != "zero" and zero:
        raise ValueError("detection_count_conflict")
    if states.firms == "unknown" and re.search(
        r"(?:recorded|observed|detected) (?:fires?|fire detections?|thermal anomalies)|"
        r"(?:fires?|thermal anomalies) (?:were |are )?(?:recorded|observed|detected)|"
        r"fire detections (?:indicate|suggest|show)", text
    ):
        raise ValueError("unavailable_firms_observations")
    positive = re.sub(r"\b(?:no|not) (?:temporal )?overlap\b", "negative assessment", text)
    if states.overlap is not True and re.search(
        r"(?<!not )\boverlap (?:was |is )?(?:detected|identified|confirmed)|"
        r"(?<!not )\b(?:fires?|activity) (?:overlapped|coincided)", positive
    ):
        raise ValueError("overlap_state_conflict")
    if states.overlap is None and re.search(
        r"\bno (?:temporal )?overlap(?! (?:data|information|assessment|evidence))|"
        r"overlap (?:was |is )?(?:false|absent)|did not (?:overlap|coincide)", text
    ):
        raise ValueError("unknown_overlap_is_not_false")
    if states.pm25_trend == "decreasing" and re.search(
        r"(?:pm2.5|pollution|concentrations?) (?:is |was |are |were )?(?:increasing|rising|increased)|"
        r"observed (?:pollution )?accumulation", text
    ):
        raise ValueError("pm25_trend_conflict")
    if states.pm25_trend == "increasing" and re.search(
        r"(?:pm2.5|pollution|concentrations?) (?:is |was |are |were )?(?:decreasing|falling|decreased)", text
    ):
        raise ValueError("pm25_trend_conflict")
    pathway_claims = re.sub(r"\b(?:cannot|does not|do not) (?:rule out|disprove)\b", "leaves unresolved", text)
    if not states.trajectory_available and re.search(
        r"(?:missing|absent|no|lack of) trajector(?:y|ies).{0,60}"
        r"(?:rules? out|disproves?|impossible|did not occur)|"
        r"(?:trajectory|pathway) (?:shows|confirms|demonstrates)", pathway_claims
    ):
        raise ValueError("missing_pathway_is_not_counterevidence")
    assertions = re.sub(r"\b(?:does not|do not|cannot|never) (?:prove|confirm|establish)\b", "limits", text)
    if re.search(
        r"%|percent|(?:proximity|coincidence|overlap) (?:proves?|confirms?|establishes?|caused)|"
        r"(?:fires?|transport|stagnation) (?:directly )?caused|"
        r"(?:sole|dominant|primary) (?:cause|source)|agricultural burning", assertions
    ):
        raise ValueError("unsupported_attribution")
