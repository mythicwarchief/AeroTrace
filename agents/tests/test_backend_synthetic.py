"""Synthetic backend snapshots and drafts only; no services or inference."""

from contextlib import ExitStack
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from agents.backend import BackendEvidence, BackendSnapshot
from agents.contracts import InvestigationResult
from agents.sensor_integrity_gate import GatePolicy, sensor_integrity_gate
from agents.tests import synthetic as s
from agents.tests import synthetic_backend as f
from agents.tools.registry import Registry
from agents.workflow import SpecialistFinding


def load(**changes):
    return BackendEvidence(f.CONTEXT, f.snapshot(**changes))


class AdapterTests(unittest.TestCase):
    def test_exact_record_and_provenance(self):
        expected = deepcopy(f.PM)
        expected["quality"]["flags"] = ["unit_converted"]
        payload = f.snapshot(pollution=f.group(expected))
        backend = BackendEvidence(f.CONTEXT, payload)
        payload["channels"]["pollution"]["evidence"][0]["structured_values"][0]["value"] = 999
        result = backend.by_id("evidence_backend-pm-42")
        self.assertEqual(result.evidence[0].model_dump(mode="json"), expected)
        self.assertEqual(result.details["provider"], "Synthetic provider")
        self.assertEqual(result.details["data_coverage"], f.COVERAGE)
        self.assertIsNone(result.details["observation_gate"])
        self.assertIn("No raw observations", str(result.limitations))
        self.assertEqual(result.status, "available")

    def test_missing_quality_provenance_or_bad_numbers(self):
        for key in ("quality", "provenance", "source", "geographic_scope"):
            item = deepcopy(f.PM)
            del item[key]
            with self.subTest(key=key), self.assertRaises(ValidationError):
                load(pollution=f.group(item))
        for value in (float("nan"), None, "3"):
            item = deepcopy(f.PM)
            item["structured_values"][0]["value"] = value
            with self.assertRaises(ValidationError):
                load(pollution=f.group(item))

    def test_identical_and_conflicting_duplicates(self):
        backend = load(pollution=f.group(f.PM, deepcopy(f.PM)))
        self.assertEqual(backend.duplicate_ids, {f.PM["evidence_id"]})
        self.assertEqual(len(backend.channel("pollution").evidence), 1)
        for items in ((f.PM, f.CONFLICT), (f.CONFLICT, f.PM)):
            with self.assertRaisesRegex(ValueError, "conflicting"):
                load(pollution=f.group(*items))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            load(fire=f.group(f.PM))

    def test_explicit_and_trusted_binding(self):
        for change in (f.FOREIGN, {"episode_id": "episode_foreign"}):
            with self.assertRaises(ValueError):
                BackendEvidence(f.CONTEXT, {**f.snapshot(), **change})
        unbound = {"channels": f.snapshot()["channels"]}
        one = BackendEvidence(f.CONTEXT, unbound)
        other_context = f.CONTEXT.model_copy(update={"investigation_id": "inv_elsewhere"})
        two = BackendEvidence(other_context, {"channels": {"pollution": f.group(f.CONFLICT)}})
        key = f.PM["evidence_id"]
        self.assertEqual(one.by_id(key).evidence[0].structured_values[0].value, 3.125)
        self.assertEqual(two.by_id(key).evidence[0].structured_values[0].value, 7)
        self.assertEqual(two.by_id("evidence_wind").status, "missing")
        with self.assertRaises(ValidationError):
            load(pollution=f.group(dict(f.PM, investigation_id="inv_foreign")))

    def test_coverage_and_configured_policy(self):
        result = load(meteorology=f.PARTIAL_MET).channel("meteorology")
        self.assertEqual(result.status, "partial")
        self.assertIn("Synthetic second sample missing.", result.limitations)
        backend = BackendEvidence(f.CONTEXT, f.snapshot(meteorology=f.PARTIAL_MET),
                                  gate_policy=GatePolicy(minimum_completeness=1))
        self.assertEqual(backend.channel("meteorology").status, "blocked")
        unknown = load(pollution=f.group(f.PM, data_coverage=None)).channel("pollution")
        self.assertEqual(unknown.status, "partial")
        self.assertIsNone(unknown.details["data_coverage"])

    def test_blocked_invalid_and_incompatible(self):
        for group, state in [(f.group(f.INVALID), "blocked"), (f.group(f.WIND, status="blocked"), "blocked"),
                             (f.group(f.WIND, status="incompatible"), "incompatible")]:
            backend = load(meteorology=group)
            for result in (backend.channel("meteorology"), backend.by_id("evidence_wind"),
                           backend.contradictions("hyp_test")):
                self.assertEqual(result.evidence, [])
            self.assertEqual(backend.by_id("evidence_wind").status, state)
            with self.assertRaises(ValueError):
                backend.validate_finding(f.FINDING)

    def test_observation_gate_only_when_requested(self):
        with patch("agents.backend.assess_observations", side_effect=AssertionError) as gate:
            load().quality()
            gate.assert_not_called()
        rows = [s.OBSERVATION]
        report = sensor_integrity_gate(rows, expected_records=1)
        backend = BackendEvidence(f.CONTEXT, f.snapshot(), observations={"meteorology": rows})
        self.assertEqual(backend.channel("meteorology").details["observation_gate"], report.model_dump())
        for bad in ([], [dict(s.OBSERVATION, observation_id="obs_other")], [{}]):
            blocked = BackendEvidence(f.CONTEXT, f.snapshot(), observations={"meteorology": bad})
            self.assertEqual(blocked.by_id("evidence_wind").status, "blocked")

    def test_fire_zero_is_not_missing_or_citable(self):
        zero = load().channel("fire")
        self.assertEqual(zero.status, "available")
        self.assertEqual(zero.details["fire_coverage"]["detection_count"], 0)
        self.assertFalse(zero.evidence)
        for status in ("missing", "unavailable", "partial"):
            result = load(fire=dict(status=status)).channel("fire")
            self.assertEqual(result.status, status)
            self.assertNotIn("fire_coverage", result.details)
        for change in (dict(data_coverage=f.PARTIAL), dict(data_coverage=None), dict(evidence=[f.WIND])):
            with self.assertRaises(ValidationError):
                load(fire=dict(f.ZERO, **change))

    def test_trajectory_and_fire_lineage(self):
        for key, field, ref in [("trajectory", "trajectory_ids", "traj_test"),
                                ("fire", "fire_detection_ids", "detection_test")]:
            item = dict(f.PM, evidence_id="evidence_" + key, observation_ids=[], **{field: [ref]})
            item["structured_values"] = [dict(s.VALUE, source_observation_ids=[],
                                              **{"source_" + field: [ref]})]
            result = load(**{key: f.group(item)}).channel(key)
            self.assertEqual(result.evidence[0].model_dump(mode="json"), item)

    def test_wind_is_not_trajectory_evidence(self):
        with self.assertRaisesRegex(ValueError, "trajectory reference"):
            load(trajectory=f.group(f.WIND))
        result = load(trajectory=dict(status="missing")).channel("trajectory")
        self.assertEqual(result.status, "unavailable")

    def test_explicit_links_from_validated_results(self):
        claim = dict(s.CLAIM, relation_to_hypothesis="contradictory")
        result = InvestigationResult.model_validate(dict(s.RESULT, claims=[claim]))
        data = {"channels": {"meteorology": f.group(s.EVIDENCE)}}
        backend = BackendEvidence(f.CONTEXT, data, relationships=result)
        self.assertEqual(backend.contradictions("hyp_test").evidence, result.evidence)
        self.assertEqual(backend.contradictions("hyp_unknown").status, "missing")
        result.investigation_id = "inv_foreign"
        with self.assertRaises(ValueError):
            BackendEvidence(f.CONTEXT, data, relationships=result)
        with self.assertRaises(ValueError):
            BackendEvidence(f.CONTEXT, dict(data, contradictions={"hyp_test": ["evidence_unknown"]}))


class ProductionToolsTests(unittest.TestCase):
    def setUp(self):
        self.registry = Registry(load())

    def test_discovery_and_execution_have_same_permissions(self):
        allowed = {"get_pm25_analysis"}
        registry = Registry(load(), allowed=allowed)
        allowed.add("get_meteorological_analysis")
        self.assertEqual([t["name"] for t in registry.schemas()], ["get_pm25_analysis"])
        self.assertFalse(registry.schemas(allowed={"get_meteorological_analysis"}))
        self.assertEqual(registry.execute("get_meteorological_analysis", {}, allowed=allowed).error.code, "forbidden")
        self.assertEqual(registry.execute("get_pm25_analysis", {}, allowed=set()).error.code, "forbidden")
        self.assertEqual(registry.execute("get_pm25_analysis", {}).result.status, "available")
        with self.assertRaises(ValueError):
            registry._register("get_meteorological_analysis", "duplicate", SpecialistFinding, lambda *_: None)

    def test_reject_arguments_and_unknown_tools(self):
        for arg in ("station_id", "observations", "investigation_id", "url", "path", "measurements"):
            self.assertEqual(self.registry.execute("get_meteorological_analysis", {arg: "override"}).error.code,
                             "invalid_arguments")
        for value in (0, "obs_test", "evidence_../../path", "evidence_https://example.invalid"):
            failure = self.registry.execute("get_evidence", {"evidence_id": value})
            self.assertEqual(failure.error.code, "invalid_arguments")
        self.assertEqual(self.registry.execute("pollution_summary", {}).error.code, "unknown_tool")
        self.assertEqual(self.registry.execute("get_contradictory_evidence", {}).error.code, "invalid_arguments")
        self.assertFalse(hasattr(self.registry, "register"))

    def test_scope_filters_also_apply_to_lookup_and_contradictions(self):
        ctx = f.CONTEXT.model_copy(deep=True)
        ctx.investigation_scope.include_meteorology = False
        registry = Registry(BackendEvidence(ctx, f.snapshot()))
        for name, args in [("get_meteorological_analysis", {}), ("get_stagnation_analysis", {}),
                           ("get_evidence", {"evidence_id": "evidence_wind"}),
                           ("get_contradictory_evidence", {"hypothesis_id": "hyp_test"})]:
            result = registry.execute(name, args).result
            self.assertFalse(result.evidence)
            self.assertEqual(result.status, "unavailable")

    def test_reads_are_independent(self):
        first = self.registry.execute("get_pm25_analysis", {}).result
        first.evidence[0].structured_values[0].value = 999
        first.details["data_coverage"].clear()
        second = self.registry.execute("get_pm25_analysis", {}).result
        self.assertEqual(second.evidence[0].structured_values[0].value, 3.125)
        self.assertEqual(second.details["data_coverage"], f.COVERAGE)

    def test_failure_not_missing(self):
        with patch.object(BackendEvidence, "channel", side_effect=RuntimeError("private_marker")):
            failure = self.registry.execute("get_meteorological_analysis", {})
            self.assertEqual(failure.error.code, "tool_failure")
            self.assertNotIn("private_marker", failure.model_dump_json())
            self.assertIsNone(failure.result)

    def test_no_legacy_execution_even_when_backend_empty(self):
        with ExitStack() as stack:
            calls = [stack.enter_context(patch("agents.tools." + target, side_effect=AssertionError))
                     for target in ("legacy.pollution_summary", "legacy.meteorology_summary",
                                    "legacy.compare_periods", "legacy.fire_detections",
                                    "legacy.transport_paths", "evidence.record", "statistics.circular",
                                    "observations.scalar", "observations.change", "observations.circular")]
            for registry in (self.registry, Registry(BackendEvidence(f.CONTEXT, {}))):
                self.assertEqual(len(registry.schemas()), 11)
                json.dumps(registry.schemas())
                for spec in registry.schemas():
                    name = spec["name"]
                    args = {"get_provenance": {"provenance_id": "PROV-TEST-001"},
                            "get_evidence": {"evidence_id": "evidence_wind"},
                            "get_contradictory_evidence": {"hypothesis_id": "hyp_test"}}.get(name, {})
                    execution = registry.execute(name, args)
                    self.assertIsNone(execution.error)
                    if name == "get_trajectory_evidence":
                        self.assertEqual(execution.result.status, "unavailable")
            for mock in calls:
                mock.assert_not_called()


class SpecialistTests(unittest.TestCase):
    def test_required_fields_and_outcomes(self):
        for name in SpecialistFinding.model_fields:
            draft = dict(f.FINDING)
            del draft[name]
            with self.subTest(name=name), self.assertRaises(ValidationError):
                SpecialistFinding.model_validate(draft)
        for invalid in (dict(agent_id="chief_forensics"), dict(outcome="completed"), dict(confidence=0.9),
                        dict(reasoning=" "), dict(outcome="supported", supporting_evidence_ids=[]),
                        dict(outcome="partially_supported", supporting_evidence_ids=[]),
                        dict(contradictory_evidence_ids=["evidence_stagnation"])):
            with self.assertRaises(ValidationError):
                SpecialistFinding.model_validate(dict(f.FINDING, **invalid))
        empty = dict(f.FINDING, supporting_evidence_ids=[], contradictory_evidence_ids=[],
                     agent_id="regional_transport_source_evidence")
        self.assertEqual(load().validate_finding(empty).outcome, "inconclusive")

    def test_membership_and_investigation_required(self):
        for update in (dict(investigation_id="inv_other"), dict(supporting_evidence_ids=["evidence_other"]),
                       dict(contradictory_evidence_ids=["evidence_other"])):
            with self.assertRaises(ValueError):
                load().validate_finding(dict(f.FINDING, **update))

    def test_backend_to_validated_draft(self):
        data = BackendSnapshot.model_validate_json(json.dumps(f.snapshot(meteorology=f.PARTIAL_MET)))
        backend = BackendEvidence(f.CONTEXT, data)
        tools = Registry(backend)
        support = tools.execute("get_stagnation_analysis", {}).result
        against = tools.execute("get_contradictory_evidence", {"hypothesis_id": "hyp_test"}).result
        self.assertEqual(against.status, "partial")
        draft = backend.validate_finding(dict(
            f.FINDING, supporting_evidence_ids=[support.evidence[0].evidence_id],
            contradictory_evidence_ids=[against.evidence[0].evidence_id],
        ))
        self.assertEqual(draft.model_dump(), f.FINDING)
