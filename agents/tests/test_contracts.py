"""v1.1 contract compatibility and rejection tests using only synthetic inputs."""

import json
import unittest
from copy import deepcopy
from datetime import UTC, datetime

from pydantic import BaseModel, ValidationError

from agents.common import Observation, TimeRange
from agents.contracts import (
    ApiHypothesis, Claim, ErrorResponse, Evidence, Hypothesis, InvestigationReport,
    InvestigationRequest, InvestigationResult, StructuredValue,
)
from agents.workflow import (
    AgentResult, InvestigationContext, SensorIntegrityResult, ToolInput, ToolOutput,
)
from agents.tests import synthetic as s


class ContractTests(unittest.TestCase):
    def reject(self, model: type[BaseModel], data: dict, **changes: object) -> None:
        """Apply each invalid mutation independently, including nested list paths."""
        for path, value in changes.items():
            with self.subTest(model=model.__name__, path=path, value=value):
                payload = deepcopy(data)
                target = payload
                *parents, key = path.split(".")
                for part in parents:
                    target = target[int(part) if part.isdigit() else part]
                if value is ...:
                    del target[key]
                else:
                    target[key] = value
                with self.assertRaises(ValidationError):
                    model.model_validate(payload)
                with self.assertRaises(ValidationError):
                    model.model_validate_json(json.dumps(payload))

    def test_public_round_trips(self):
        for model, payload in [
            (InvestigationResult, s.RESULT), (InvestigationReport, s.REPORT),
            (AgentResult, s.AGENT), (Evidence, s.EVIDENCE), (Claim, s.CLAIM),
        ]:
            with self.subTest(model=model):
                parsed = model.model_validate_json(json.dumps(payload))
                self.assertEqual(json.loads(parsed.model_dump_json()), payload)
                self.assertEqual(model.model_validate(payload), parsed)

    def test_request_and_context(self):
        scope = InvestigationRequest.model_validate(s.REQUEST).investigation_scope
        self.assertEqual(scope.model_dump(), dict(
            region="Synthetic region", include_transport=True, include_meteorology=True,
            include_fire_evidence=True, include_satellite_evidence=False,
        ))
        self.assertEqual(InvestigationContext.model_validate(s.CONTEXT).status, "running")
        self.reject(InvestigationRequest, s.REQUEST, episode_id="episode_", status="queued",
                    **{"investigation_scope.include_transport": "false", "investigation_scope.region": " "})
        self.reject(InvestigationContext, s.CONTEXT, status="inconclusive", investigation_id="episode_test")

    def test_utc(self):
        interval = TimeRange(start_time=datetime(2026, 1, 1, tzinfo=UTC), end_time=s.END)
        self.assertEqual(interval.model_dump(mode="json"), s.INTERVAL)
        for invalid in (s.END, "2026-01-01", "2026-01-01T00:00:00", "2026-02-30T00:00:00Z",
                        "2026-01-01T00:00:00+00:00", "2026-01-01T02:00:00+02:00", 0, None):
            self.reject(TimeRange, s.INTERVAL, start_time=invalid)
        self.reject(TimeRange, s.INTERVAL, end_time="2025-12-31T23:00:00Z")

    def test_observation(self):
        obs = Observation.model_validate(s.OBSERVATION)
        self.assertEqual(obs.model_dump(mode="json", exclude_unset=True), s.OBSERVATION)
        self.reject(Observation, s.OBSERVATION, station_id="station_", observation_id="obs_x y",
                    provenance=..., unit=None, original_unit="", original_value=None, value="2",
                    averaging_duration_seconds=-1, timestamp_semantics="hourly",
                    **{"location.latitude": -91, "location.longitude": 180.1,
                       "provenance.licence": " ", "provenance.source_record_id": None,
                       "quality.flags": ["arbitrary"], "quality.status": "missing"})
        self.reject(Observation, s.OBSERVATION, value=float("nan"))

    def test_missing_is_never_zero(self):
        for flag, source_id in (("missing_source_record", None), ("missing_value", "record_test")):
            data = deepcopy(s.OBSERVATION)
            data.update(value=None, original_value=None)
            data["quality"].update(status="missing", flags=[flag])
            data["provenance"]["source_record_id"] = source_id
            self.assertIsNone(Observation.model_validate(data).value)
            self.reject(Observation, data, value=0, original_value=0, **{
                "quality.flags": [], "provenance.source_record_id": None if source_id else "record_test",
            })

    def test_tools_and_gate(self):
        inputs = dict(**s.INTERVAL, observation_ids=["obs_test"])
        ToolInput.model_validate(inputs)
        ToolOutput(evidence=[s.EVIDENCE], limitations=[])
        self.reject(ToolInput, inputs, observation_ids=["evidence_test"], start_time=s.END)
        gate = dict(decision="qualify", completeness=None, flags=[], reasons=["Synthetic"])
        SensorIntegrityResult.model_validate(gate)
        self.reject(SensorIntegrityResult, gate, decision="fail", completeness=1.01, reasons="ok")

    def test_evidence_provenance(self):
        self.reject(StructuredValue, s.VALUE, source_observation_ids=[], unit=...,
                    computation_version="", value=True, **{"time_interval.end_time": None})
        self.reject(Evidence, s.EVIDENCE, observation_ids=["obs_else"], provenance=...,
                    timestamp_end=s.START, evidence_id="claim_test", **{
                        "geographic_scope.south": 2, "geographic_scope.east": 181,
                        "provenance.tool_version": "", "structured_values.0.computation_method": ...,
                    })

    def test_hypothesis_boundaries(self):
        api = ApiHypothesis.model_validate(s.RESULT["hypotheses"][0])
        self.assertEqual(api.as_record(), Hypothesis.model_validate(s.REPORT["hypotheses"][0]))
        self.reject(ApiHypothesis, api.model_dump(), reasoning="", explanation=..., confidence=0.8,
                    confidence_calibration={}, evidence_strength="certain", outcome="completed")
        self.reject(Hypothesis, api.as_record().model_dump(), confidence=..., explanation="")

    def test_agent_interface(self):
        for name in ("atmospheric_dynamics", "regional_transport_source_evidence", "chief_forensics"):
            AgentResult.model_validate({**s.AGENT, "agent_id": name})
        self.reject(AgentResult, s.AGENT, agent_id="sensor_integrity_gate", execution_status="queued",
                    evidence_ids=[], claims=[s.CLAIM, s.CLAIM], **{
                        "execution_metadata.input_tokens": -1, "execution_metadata.completed_at": s.START,
                        "execution_metadata.latency_ms": "0", "execution_metadata.tool_calls": ...,
                    })

    def test_results_require_reciprocal_links_and_matching_numbers(self):
        self.reject(InvestigationResult, s.RESULT, evidence=[], claims=[], status="inconclusive", **{
            "claims.0.numeric_facts.0.value": 3, "claims.0.numeric_facts.0.unit": "km/h",
            "claims.0.numeric_facts.0.evidence_id": "evidence_other",
            "claims.0.verification.repair_attempts": 2,
            "evidence.0.claim_ids": [], "hypotheses.0.claim_ids": [],
            "hypotheses.0.supporting_evidence_ids": ["evidence_other"],
        })

    def test_publication(self):
        for model, data in [(InvestigationResult, s.RESULT), (InvestigationReport, s.REPORT)]:
            self.reject(model, data, **{
                "verification.status": "failed", "claims.0.verification.status": "not_verified",
                "claims.0.verification.checks.numeric_fidelity": False,
                "data_coverage.completeness": 0.2, "data_coverage.missing_records": 1,
                "data_freshness.freshness_status": "old", "verification.rejected_claim_ids": ["claim_test"],
            })
            rejected = dict(data["verification"], status="passed_with_rejections",
                            rejected_claim_ids=["claim_test"])
            self.reject(model, data, verification=rejected)

    def test_report_references(self):
        result = InvestigationResult.model_validate(s.RESULT)
        InvestigationReport.model_validate(s.REPORT).validate_against(result)
        self.reject(InvestigationReport, s.REPORT, supporting_evidence=[s.EVIDENCE])
        changed = dict(s.REPORT["hypotheses"][0], outcome="supported")
        for change in (dict(episode_id="episode_other"), dict(contradictory_evidence=["evidence_other"]),
                       dict(hypotheses=[changed]), dict(hypotheses=[], claims=[])):
            with self.assertRaises(ValueError):
                InvestigationReport.model_validate({**s.REPORT, **change}).validate_against(result)

    def test_errors(self):
        payload = dict(error=dict(code="VALIDATION_ERROR", message="Synthetic", details={}, request_id="req_test"))
        ErrorResponse.model_validate(payload)
        self.reject(ErrorResponse, payload, **{"error.code": "oops", "error.details": [],
                                              "error.message": ..., "error.request_id": "inv_test"})
