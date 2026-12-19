"""Synthetic test fixtures only. No real observations, tool calls or model results."""

import json

from agents.contracts import InvestigationRequest
from agents.workflow import AgentResult, InvestigationContext

METADATA = {"synthetic": True, "purpose": "contract tests only"}
START = "2026-01-01T00:00:00Z"
END = "2026-01-01T01:00:00Z"
INTERVAL = dict(start_time=START, end_time=END)
REQUEST = dict(episode_id="episode_test", investigation_scope={"region": "Synthetic region"})
IDENTITY = dict(investigation_id="inv_test", episode_id="episode_test")
CONTEXT = {**REQUEST, **IDENTITY, "status": "running"}
OBSERVATION = dict(
    observation_id="obs_test", source="Synthetic", provider="Synthetic",
    station_id="station_test", source_station_id="test", timestamp=START,
    timestamp_semantics="period_start", location=dict(latitude=0, longitude=0),
    variable="wind_speed", value=2.0, original_value=2.0, unit="m/s", original_unit="m/s",
    averaging_duration_seconds=3600,
    quality=dict(status="valid", flags=[], source_quality_flags=[]),
    provenance=dict(dataset="Synthetic", source_record_id="record_test",
                    ingestion_run_id="ingest_test", retrieved_at=END,
                    processing_version="test", licence="synthetic"),
)
NUMBER = dict(field="wind_speed", value=2.0, unit="m/s")
SOURCES = dict(observation_ids=["obs_test"], model_run_ids=[], trajectory_ids=[],
               fire_detection_ids=[], satellite_product_ids=[])
VALUE = dict(**NUMBER, computation_method="synthetic_identity", computation_version="test",
             time_interval=INTERVAL, **{"source_" + k: v for k, v in SOURCES.items()})
EVIDENCE = dict(
    evidence_id="evidence_test", evidence_type="meteorological_observation",
    source="Synthetic", description="Synthetic wind fixture", timestamp_start=START,
    timestamp_end=END, geographic_scope=dict(type="bounding_box", west=-1, east=1, south=-1, north=1),
    **SOURCES, structured_values=[VALUE], interpretation="", quality=dict(status="valid", flags=[]),
    limitations=["Synthetic only"], claim_ids=["claim_test"],
    provenance=dict(tool_name="synthetic_identity", tool_version="test", computed_at=END,
                    ingestion_run_id="ingest_test", processing_version="test"),
)
CLAIM = dict(
    claim_id="claim_test", text="Synthetic wind speed: 2 m/s.", claim_type="observation",
    hypothesis_id="hyp_test", relation_to_hypothesis="context", evidence_ids=["evidence_test"],
    numeric_facts=[dict(**NUMBER, evidence_id="evidence_test")],
    verification=dict(
        status="verified", verifier_version="synthetic", checked_at=END,
        checks=dict(references_exist=True, numeric_fidelity=True, time_scope_aligned=True,
                    evidence_type_valid=True, outcome_rule_consistent=True,
                    contradictory_evidence_complete=True, language_guardrails=True,
                    provenance_complete=True),
        violations=[], repair_attempts=0,
    ),
)
AGENT = dict(
    agent_id="atmospheric_dynamics", execution_status="completed",
    claims=[CLAIM], evidence_ids=["evidence_test"], uncertainties=["Synthetic only"],
    limitations=["No real measurements"],
    execution_metadata=dict(model_id="synthetic", prompt_template_version="test",
                            started_at=END, completed_at=END, latency_ms=0, input_tokens=None,
                            output_tokens=None, tool_calls=[{"tool_name": "synthetic_identity"}]),
)
HYPOTHESIS = dict(
    hypothesis_id="hyp_test", name="Synthetic hypothesis", outcome="inconclusive",
    confidence=None, confidence_calibration=None, evidence_strength="low",
    evidence_strength_methodology="synthetic_placeholder",
    evidence_strength_rationale="Test label only; no scoring performed.",
    supporting_evidence_ids=[], contradictory_evidence_ids=[], claim_ids=["claim_test"],
    missing_evidence=["Independent evidence"], limitations=["Synthetic only"],
)
PUBLISHED = dict(
    **IDENTITY, status="completed", summary=CLAIM["text"], claims=[CLAIM],
    uncertainties=AGENT["uncertainties"], limitations=AGENT["limitations"],
    data_coverage=dict(requested_start=START, requested_end=END, available_start=START,
                       available_end=START, expected_records=1, observed_records=1,
                       missing_records=0, completeness=1.0, gaps=[], variables={}),
    data_freshness=dict(source_latest_observation_at=START, last_ingested_at=END,
                        last_verified_at=END, freshness_status="not_applicable",
                        staleness_seconds=None, notes=[]),
    verification=dict(status="passed", verifier_version="synthetic", checked_at=END,
                      rejected_claim_ids=[]), generated_at=END,
)
RESULT = dict(**PUBLISHED, evidence=[EVIDENCE], hypotheses=[dict(**HYPOTHESIS, explanation="")])
REPORT = dict(**PUBLISHED, observed_conditions=[], supporting_evidence=[], contradictory_evidence=[],
              data_sources=["Synthetic"], hypotheses=[dict(**HYPOTHESIS, reasoning="")])

if __name__ == "__main__":
    # Demonstrate validation of both sides, not execution of an agent.
    print(json.dumps({
        "metadata": METADATA,
        "request": InvestigationRequest.model_validate(REQUEST).model_dump(mode="json"),
        "input": InvestigationContext.model_validate(CONTEXT).model_dump(mode="json"),
        "output": AgentResult.model_validate(AGENT).model_dump(mode="json"),
    }, indent=2))
