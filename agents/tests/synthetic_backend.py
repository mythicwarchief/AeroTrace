"""Synthetic precomputed examples only. Not real observations or Task 02 responses."""

from copy import deepcopy
import json

from agents.backend import BackendEvidence, BackendSnapshot
from agents.tests import synthetic as s
from agents.tools.registry import Registry
from agents.workflow import InvestigationContext

METADATA = {"synthetic": True, "purpose": "provisional offline backend boundary"}
CONTEXT = InvestigationContext.model_validate(s.CONTEXT)
COVERAGE = s.PUBLISHED["data_coverage"]
PARTIAL = dict(COVERAGE, expected_records=2, missing_records=1, completeness=0.5)
PM = dict(
    s.EVIDENCE, evidence_id="evidence_backend-pm-42", claim_ids=[],
    description="Synthetic backend PM2.5 trend", evidence_type="derived_calculation",
    structured_values=[dict(s.VALUE, field="pm25_change", value=3.125, unit="ug/m3",
                            computation_method="synthetic_backend_trend")],
)
WIND = dict(s.EVIDENCE, evidence_id="evidence_wind", claim_ids=[])
STAGNATION = dict(
    s.EVIDENCE, evidence_id="evidence_stagnation", claim_ids=[],
    description="Synthetic backend stagnation diagnostic", evidence_type="model_output",
    observation_ids=[], model_run_ids=["run_synthetic"],
    structured_values=[dict(s.VALUE, field="boundary_layer_height", value=500.0, unit="m",
                            source_observation_ids=[], source_model_run_ids=["run_synthetic"])],
)
ZERO = dict(status="available", provider="Synthetic FIRMS", data_coverage=COVERAGE,
            confirmed_zero=dict(detection_count=0, provenance=s.OBSERVATION["provenance"]))
MISSING_FIRE = dict(status="missing", limitations=["Synthetic FIRMS coverage missing."])
NO_PATHS = dict(status="unavailable", limitations=["Synthetic HYSPLIT unavailable."])
INVALID = dict(WIND, quality=dict(status="invalid", flags=["impossible_value"]))
FOREIGN = dict(s.IDENTITY, investigation_id="inv_elsewhere")
CONFLICT = dict(PM, structured_values=[dict(PM["structured_values"][0], value=7.0)])


def group(*records, **changes):
    return deepcopy(dict({"status": "available", "provider": "Synthetic provider",
                          "data_coverage": COVERAGE, "evidence": list(records)}, **changes))


PARTIAL_MET = group(WIND, status="partial", data_coverage=PARTIAL,
                    limitations=["Synthetic second sample missing."])


def snapshot(**overrides):
    channels = dict(pollution=group(PM), meteorology=group(WIND), stagnation=group(STAGNATION),
                    fire=ZERO, trajectory=NO_PATHS)
    channels.update(overrides)
    return deepcopy(dict(**s.IDENTITY, channels=channels,
                         contradictions={"hyp_test": ["evidence_wind"]}))


FINDING = dict(
    investigation_id="inv_test", agent_id="atmospheric_dynamics",
    hypothesis="Synthetic stagnation hypothesis",
    supporting_evidence_ids=["evidence_stagnation"],
    contradictory_evidence_ids=["evidence_wind"],
    reasoning="The synthetic diagnostic and the supplied opposing evidence do not resolve attribution.",
    uncertainty="The supplied meteorological coverage is partial.",
    missing_evidence=["Independent observations"],
    conclusion="The synthetic evidence is inconclusive.", outcome="inconclusive",
)


def demo() -> None:
    data = snapshot(meteorology=PARTIAL_MET)
    backend = BackendEvidence(CONTEXT, BackendSnapshot.model_validate(data))
    tools = Registry(backend)
    calls = {}
    for schema in tools.schemas():
        name = schema["name"]
        args = {"get_evidence": {"evidence_id": PM["evidence_id"]},
                "get_provenance": {"provenance_id": "PROV-TEST-001"},
                "get_contradictory_evidence": {"hypothesis_id": "hyp_test"}}.get(name, {})
        execution = tools.execute(name, args)
        if execution.error:
            raise RuntimeError(execution.error.code)
        calls[name] = execution.result.model_dump(mode="json")
    print(json.dumps({
        "metadata": METADATA, "precomputed_input": data,
        "tools": list(calls), "validated_reads": calls,
        "draft": backend.validate_finding(FINDING).model_dump(mode="json"),
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    demo()
