"""Phase 6 checkpoint: real Strands invocation, deterministic model streams."""

import asyncio
from copy import deepcopy
import json
from unittest import TestCase

from agents.chief import ChiefFinding, ROLES, synthesize_findings
from agents.provider import LocalConfig
from agents.task02_adapter import adapt_task02
from agents.tests.synthetic_transport import transport_fixture
from agents.tests.test_phase3 import Script
from agents.tests.test_transport import simulate, draft, PM, MET, FIRE, OVERLAP, STAG
from agents.atmospheric import investigate_atmosphere
from agents.tests.test_atmospheric import draft as atmospheric_draft


def factory_for(items):
    iterator = iter(items)
    def factory(config, schema):
        model = Script(host=config.host, model_id=config.model_id)
        model.item = next(iterator)
        return model
    return factory


def specialists(case="standard"):
    backend = adapt_task02(transport_fixture(case))
    a = asyncio.run(investigate_atmosphere(backend, factory=factory_for([
        [("get_stagnation_analysis", {})], atmospheric_draft()])))
    t = simulate(draft(), case=case)
    return backend, a, t


def failed(backend, role, error="connection_failed"):
    return dict(metadata=dict(investigation_id=backend.investigation_id, agent_id=role,
                              episode_id=backend.context().details["episode_id"], validated=False,
                              model_calls=0, repairs=0, tool_calls=[], usage=[], latency_ms=0),
                error=error, finding=None, evidence=[])


def chief_draft(**changes):
    def h(name, refs):
        return dict(hypothesis=name, outcome="inconclusive", supporting_evidence_ids=refs,
                    contradictory_evidence_ids=[], justification="Evidence is consistent with this possible mechanism.")
    return json.dumps(dict(dict(
        atmospheric=h("Restricted dispersion contributed to pollution.", [PM, MET, STAG]),
        transport=h("Regional transport contributed to pollution.", [PM, FIRE, OVERLAP]),
        agreements=["Restricted dispersion and regional transport can coexist."],
        disagreements=[], uncertainty="Shared inputs and a missing trajectory limit attribution.",
        conclusion="Both mechanisms remain possible, but attribution is unresolved.",
    ), **changes))


def chief(backend, a, t, *texts, **settings):
    return asyncio.run(synthesize_findings(
        backend, a, t, factory=factory_for([[("get_data_quality", {})], *texts]),
        config=LocalConfig(**settings)))


class ChiefTests(TestCase):
    def setUp(self):
        self.backend, self.a, self.t = specialists()
        assert self.a["error"] is None, self.a
        assert self.t["error"] is None, self.t

    def test_complementary_and_shared(self):
        result = chief(self.backend, self.a, self.t, chief_draft())
        self.assertIsNone(result["error"])
        finding = ChiefFinding.model_validate(result["finding"])
        self.assertIsNone(finding.episode_id)
        self.assertEqual(finding.verification_status, "not_verified")
        self.assertEqual(finding.agent_id, "chief_forensics")
        self.assertIn("PROV-PM25-001", finding.shared_evidence_dependencies)
        self.assertIn("PROV-ERA5-001", finding.shared_evidence_dependencies)
        self.assertIn("trajectory", finding.missing_evidence)
        self.assertEqual(len(result["metadata"]["tool_calls"]), 3)
        self.assertEqual(len(result["metadata"]["reused_evidence"]), 8)
        self.assertTrue(all(x["invocation_id"] for x in result["metadata"]["reused_evidence"]))
        self.assertEqual(result["metadata"]["tool_calls"][0]["origin"], "model")

    def test_inconclusive_is_not_failure(self):
        self.a["finding"]["outcome"] = "inconclusive"
        self.assertEqual(self.a["finding"]["outcome"], "inconclusive")
        result = chief(self.backend, self.a, self.t, chief_draft())
        self.assertEqual(set(result["finding"]["specialist_execution_outcomes"].values()), {"completed"})

    def test_one_failure(self):
        t = failed(self.backend, ROLES[1])
        data = json.loads(chief_draft(disagreements=["Transport specialist is unavailable."]))
        data["transport"].update(supporting_evidence_ids=[], outcome="inconclusive")
        result = chief(self.backend, self.a, t, json.dumps(data))
        self.assertIsNone(result["error"])
        self.assertIn(ROLES[1] + ": specialist unavailable", result["finding"]["missing_evidence"])
        self.assertIsNone(result["finding"]["specialist_findings"][ROLES[1]])
        data["transport"]["outcome"] = "unsupported"
        self.assertEqual(chief(self.backend, self.a, t, json.dumps(data), max_repairs=0)["error"], "validation_failed")
        invalid = deepcopy(self.t)
        invalid["finding"]["reasoning"] = "There were zero fire detections."
        result = chief(self.backend, self.a, invalid, json.dumps(dict(
            data, transport=dict(data["transport"], outcome="inconclusive"))))
        self.assertEqual(result["metadata"]["specialist_input_errors"][ROLES[1]], "specialist_semantic_conflict")
        self.assertIsNone(result["finding"]["specialist_findings"][ROLES[1]])

    def test_both_failed(self):
        result = chief(self.backend, failed(self.backend, ROLES[0]), failed(self.backend, ROLES[1]))
        self.assertEqual(result["error"], "insufficient_specialist_findings")
        self.assertEqual(result["metadata"]["model_calls"], 0)

    def test_material_disagreement(self):
        a = deepcopy(self.a)
        a["finding"]["outcome"] = "unsupported"
        t = deepcopy(self.t)
        t["finding"]["outcome"] = "partially_supported"
        result = chief(self.backend, a, t, chief_draft(), max_repairs=0)
        self.assertEqual(result["error"], "validation_failed")
        result = chief(self.backend, a, t, chief_draft(
            disagreements=["Specialists differ in their interpretations; the mechanisms are not exclusive."]))
        self.assertIsNone(result["error"])

    def test_citations_and_causal_claims(self):
        for ref in ("EVD-invented", "EVD-PATH-SYNTHETIC"):
            data = json.loads(chief_draft())
            data["transport"]["supporting_evidence_ids"] = [ref]
            self.assertEqual(chief(self.backend, self.a, self.t, json.dumps(data),
                                   max_repairs=0)["error"], "validation_failed")
        for text in ("Fire proximity proves attribution.", "Fires caused pollution.",
                     "Regional transport contributed 80%.", "Independent evidence confirms both mechanisms.",
                     "Missing trajectories rule out transport.",
                     "The transport hypothesis is not supported, as the lack of trajectory data limits attribution."):
            self.assertEqual(chief(self.backend, self.a, self.t, chief_draft(conclusion=text),
                                   max_repairs=0)["error"], "validation_failed")

    def test_malformed_bounded_repair(self):
        self.assertIsNone(chief(self.backend, self.a, self.t, "{", chief_draft())["error"])
        result = chief(self.backend, self.a, self.t, "{", "{}")
        self.assertEqual(result["error"], "validation_failed")
        self.assertEqual(result["metadata"]["model_calls"], 3)
        self.assertEqual(result["metadata"]["repairs"], 1)
        self.assertIsNone(result["finding"])

    def test_identity_and_changed_ledger(self):
        for part, field, value in (
            ("metadata", "investigation_id", "INV-foreign"),
            ("metadata", "episode_id", "EP-foreign"),
            ("finding", "agent_id", ROLES[1]),
            ("finding", "investigation_id", "INV-foreign"),
        ):
            a = deepcopy(self.a)
            a[part][field] = value
            with self.assertRaises(ValueError):
                chief(self.backend, a, self.t, chief_draft())
        a = deepcopy(self.a)
        a["evidence"][0]["status"] = "available"
        with self.assertRaises(ValueError):
            chief(self.backend, a, self.t, chief_draft())
        a = deepcopy(self.a)
        a["metadata"]["tool_calls"] = []
        with self.assertRaises(ValueError):
            chief(self.backend, a, self.t, chief_draft())

    def test_unavailable_and_zero_states(self):
        from agents.evidence_states import evidence_states, check_state_language
        for case, state in (("no_firms", "unknown"), ("zero", "zero"), ("standard", "positive")):
            states = evidence_states(adapt_task02(transport_fixture(case)))
            self.assertEqual(states.firms, state)
            if case != "zero":
                with self.assertRaises(ValueError):
                    check_state_language(states, "There were zero fire detections.")
            if case == "no_firms":
                for text in ("Recorded fires indicate activity.", "No temporal overlap was identified."):
                    with self.assertRaises(ValueError):
                        check_state_language(states, text)

    def test_chief_uses_unavailable_and_zero_without_substitution(self):
        for case in ("no_firms", "zero"):
            backend = adapt_task02(transport_fixture(case))
            a = asyncio.run(investigate_atmosphere(backend, factory=factory_for([
                [("get_stagnation_analysis", {})], atmospheric_draft()])))
            source = dict(supporting_evidence_ids=[PM, MET],
                          reasoning="The FIRMS count is unknown; regional transport remains unresolved.",
                          conclusion="Regional transport is uncertain because source observations are unavailable.",
                          missing_evidence=["FIRMS", "temporal overlap", "trajectory"])
            text = json.loads(chief_draft())
            if case == "zero":
                source.update(supporting_evidence_ids=[PM, FIRE], contradictory_evidence_ids=[OVERLAP],
                              missing_evidence=["trajectory"],
                              reasoning="Zero fire detections were reported within assessed coverage.",
                              conclusion="No temporal overlap was found; regional transport remains unresolved.")
                text["transport"].update(contradictory_evidence_ids=[OVERLAP],
                                         justification="No temporal overlap weakens the proposed coincident fire link.")
            t = simulate(draft(**source), case=case)
            self.assertIsNone(t["error"])
            text["transport"]["supporting_evidence_ids"] = source["supporting_evidence_ids"]
            result = chief(backend, a, t, json.dumps(text))
            self.assertIsNone(result["error"])
            self.assertEqual(result["finding"]["evidence_states"]["firms"], "zero" if case == "zero" else "unknown")
            wrong = dict(text, conclusion="Zero fire detections were recorded.") if case == "no_firms" else dict(
                text, conclusion="Regional transport is impossible because missing trajectories rule out transport.")
            self.assertEqual(chief(backend, a, t, json.dumps(wrong), max_repairs=0)["error"], "validation_failed")

    def test_complementary_positive_specialists_are_not_exclusive(self):
        self.a["finding"]["outcome"] = "partially_supported"
        self.t["finding"]["outcome"] = "partially_supported"
        text = json.loads(chief_draft())
        text["atmospheric"]["outcome"] = text["transport"]["outcome"] = "partially_supported"
        result = chief(self.backend, self.a, self.t, json.dumps(text))
        self.assertIsNone(result["error"])
        self.assertEqual(result["finding"]["atmospheric"]["outcome"], "partially_supported")
        self.assertEqual(result["finding"]["transport"]["outcome"], "partially_supported")

    def test_stale_or_quarantined_records_rejected(self):
        data = transport_fixture()
        data["fire_analysis"]["status"] = "blocked"
        backend = adapt_task02(data, strict=False)
        with self.assertRaises(ValueError):
            chief(backend, self.a, self.t, chief_draft())

    def test_transport_trend_regression(self):
        data = transport_fixture()
        data["pm25_analysis"]["trend"]["direction"] = "decreasing"
        data["pm25_analysis"]["trend"]["slope"]["value"] = -2.1
        from agents.tests.test_transport import simulate
        result = simulate(draft(reasoning="PM2.5 is increasing near detected thermal anomalies."),
                          payload=data, max_repairs=0)
        self.assertEqual(result["error"], "validation_failed")
