"""Offline executable transport policy checks with scripted Strands model streams."""

import asyncio
import json
from unittest import TestCase

from agents.atmospheric import ALLOWED as ATMOSPHERIC
from agents.provider import LocalConfig
from agents.task02_adapter import adapt_task02
from agents.tests.synthetic_task02 import PM, MET, FIRE, OVERLAP, STAG
from agents.tests.synthetic_backend import CONTEXT, snapshot
from agents.backend import BackendEvidence
from agents.strands_tools import ToolRun
from agents.tests.synthetic_transport import transport_fixture
from agents.tests.test_phase3 import Script
from agents.tools.registry import Registry
from agents.transport import ALLOWED, ROLE, TransportPolicy, investigate_transport, CORE
from agents.workflow import SpecialistFinding

PATH = "EVD-PATH-SYNTHETIC"
CALL = [("get_fire_analysis", {})]


def draft(**changes):
    return json.dumps(dict({
        "investigation_id": "INV-DEMO-001", "agent_id": ROLE,
        "hypothesis": "Regional transport contributed to pollution.",
        "supporting_evidence_ids": [PM, FIRE, OVERLAP, MET], "contradictory_evidence_ids": [],
        "reasoning": "Detected thermal anomalies coincide with increasing PM2.5.",
        "uncertainty": "No trajectory establishes a source connection.",
        "missing_evidence": ["trajectory"], "conclusion": "Regional transport remains uncertain.",
        "outcome": "inconclusive",
    }, **changes))


def simulate(*responses, case="standard", payload=None, question=None, selection=CALL, **settings):
    script = iter([selection, *responses])
    backend = adapt_task02(payload or transport_fixture(case), strict=case != "original")

    def fake(config, schema):
        model = Script(host=config.host, model_id=config.model_id)
        model.item = next(script)
        return model

    return asyncio.run(investigate_transport(backend, question, factory=fake, config=LocalConfig(**settings)))


class TransportTests(TestCase):
    def test_canonical_projection(self):
        registry = Registry(BackendEvidence(CONTEXT, snapshot()), allowed=ALLOWED)
        run = ToolRun(registry, LocalConfig(), transport=True)
        policy = TransportPolicy("Evaluate regional transport.", "hyp_test")
        policy.collect(run)
        projected = policy.prepare(run, {"properties": {}})
        self.assertEqual(projected["evidence"]["wind"]["facts"]["wind_speed"], "2.0 m/s")
        self.assertNotIn("wind", policy.gaps)
        self.assertEqual(projected["evidence"]["FIRMS"]["facts"]["detection_count"], 0)
        self.assertEqual(projected["evidence"]["FIRMS"]["ids"], [])
        self.assertIn("computation_version", run.results[0]["records"][0]["values"][0])

    def test_compatible_permissions_on_one_snapshot(self):
        backend = adapt_task02(transport_fixture())
        first = Registry(backend, allowed=ATMOSPHERIC)
        second = Registry(backend, allowed=ALLOWED)
        for name in ("get_pm25_analysis", "get_meteorological_analysis", "get_investigation_context"):
            atmospheric = first.execute(name, {}).result
            regional = second.execute(name, {}).result
            self.assertEqual(atmospheric, regional)
            self.assertIsNot(atmospheric.details, regional.details)
        self.assertEqual(first.execute("get_fire_analysis", {}).error.code, "forbidden")
        self.assertEqual(second.execute("get_stagnation_analysis", {}).error.code, "forbidden")
        self.assertIsNone(backend.episode_id)

    def test_standard_ledger(self):
        result = simulate(draft())
        self.assertIsNone(result["error"])
        m = result["metadata"]
        self.assertEqual(len(m["tool_calls"]), 8)
        self.assertEqual([c["origin"] for c in m["tool_calls"]], ["model"] + ["application"] * 7)
        self.assertEqual(m["model_calls"], 2)
        self.assertEqual(m["evidence_gaps"], ["trajectory"])
        self.assertEqual(set(m["shared_inputs"]), {"PROV-PM25-001", "PROV-FIRMS-001"})
        wind = next(e for e in result["evidence"] if e["tool"] == "get_meteorological_analysis")
        self.assertEqual(wind["metric_metadata"]["mean_wind_speed"]["calculation"]["version"], "1.0.0")
        self.assertEqual(wind["direction_convention"], "meteorological_from")

    def test_required_fallback_is_not_autonomy(self):
        result = simulate(draft(), selection="I called all the tools")
        self.assertTrue(result["metadata"]["validated"])
        self.assertEqual([c["origin"] for c in result["metadata"]["tool_calls"]], ["application"] * 8)

    def test_permission_boundaries(self):
        b = adapt_task02(transport_fixture())
        r = Registry(b, allowed=ALLOWED)
        self.assertEqual(len(r.schemas()), 10)
        for tool in ("get_stagnation_analysis", "shell", "pollution_summary"):
            self.assertIsNotNone(r.execute(tool, {}, allowed={tool}).error)
        self.assertEqual(r.execute("get_evidence", {"evidence_id": STAG}).result.status, "missing")
        era = r.execute("get_provenance", {"provenance_id": "PROV-ERA5-001"}).result
        self.assertEqual(era.details["dataset"], "ERA5 hourly reanalysis")
        self.assertNotIn(STAG, era.model_dump_json())
        self.assertNotIn("stagnation", r.execute("get_data_quality", {}).result.model_dump_json())
        self.assertEqual(r.execute(CORE[0], {"investigation_id": "INV-OTHER"}).error.code, "invalid_arguments")
        self.assertEqual(Registry(b, allowed=ATMOSPHERIC).execute("get_evidence", {"evidence_id": FIRE}).result.status,
                         "missing")

    def test_unauthorized_call(self):
        result = simulate(selection=[("get_stagnation_analysis", {})])
        self.assertEqual(result["error"], "unknown_tool")
        self.assertFalse(result["evidence"])

    def test_unretrieved_and_quarantined(self):
        for text, case in [(draft(supporting_evidence_ids=[STAG]), "standard"),
                           (draft(supporting_evidence_ids=["EVD-fake"]), "standard"),
                           (draft(), "original"), (draft(), "no_firms")]:
            self.assertEqual(simulate(text, case=case, max_repairs=0)["error"], "validation_failed")

    def test_unavailable_counterfactual(self):
        unavailable = draft(supporting_evidence_ids=[PM, MET], missing_evidence=["FIRMS", "temporal overlap", "trajectory"],
                            reasoning="The FIRMS count and overlap are unknown.")
        self.assertIsNone(simulate(unavailable, case="no_firms")["error"])
        self.assertEqual(simulate(unavailable, max_repairs=0)["error"], "validation_failed")
        wrong = json.loads(unavailable)
        wrong["reasoning"] = "There were zero fire detections."
        self.assertEqual(simulate(json.dumps(wrong), case="no_firms", max_repairs=0)["error"], "validation_failed")

    def test_zero_counterfactual(self):
        zero = draft(supporting_evidence_ids=[PM, FIRE], contradictory_evidence_ids=[OVERLAP],
                     reasoning="Zero detections were reported within coverage.",
                     conclusion="No temporal overlap was found; regional transport remains uncertain.")
        self.assertIsNone(simulate(zero, case="zero")["error"])
        self.assertEqual(simulate(zero, case="no_firms", max_repairs=0)["error"], "validation_failed")
        self.assertEqual(simulate(zero, case="false", max_repairs=0)["error"], "validation_failed")

    def test_overlap_counterfactuals(self):
        false = draft(supporting_evidence_ids=[PM, FIRE], contradictory_evidence_ids=[OVERLAP],
                      reasoning="The fire timing conflicts with the proposed pathway.",
                      conclusion="No temporal overlap was found; regional transport remains uncertain.")
        unknown = draft(supporting_evidence_ids=[PM, FIRE], missing_evidence=["temporal overlap", "trajectory"],
                        reasoning="Temporal overlap has not been assessed.")
        for case, right, wrong in [("false", false, draft()), ("standard", draft(), false),
                                   ("unknown", unknown, false), ("false", false, unknown)]:
            self.assertIsNone(simulate(right, case=case)["error"])
            self.assertEqual(simulate(wrong, case=case, max_repairs=0)["error"], "validation_failed")
        misleading = dict(json.loads(false), reasoning="Temporal overlap detected, but only indicates coincidence.")
        self.assertEqual(simulate(json.dumps(misleading), case="false", max_repairs=0)["error"], "validation_failed")

    def test_pathway_counterfactuals(self):
        compatible = draft(supporting_evidence_ids=[PM, MET, FIRE, OVERLAP, PATH], missing_evidence=[],
                           reasoning="A compatible modeled pathway supports transport plausibility.",
                           uncertainty="Receptor contribution is not measured.",
                           conclusion="Regional transport is plausible, but contribution remains unverified.",
                           outcome="partially_supported")
        opposed = draft(contradictory_evidence_ids=[PATH], missing_evidence=[],
                        uncertainty="Pathway models have limitations.",
                        conclusion="The modeled pathway conflicts with the proposed regional transport.")
        for case, right, wrong in [("compatible", compatible, opposed), ("contradictory", opposed, compatible),
                                   ("standard", draft(), compatible), ("compatible", compatible, draft())]:
            self.assertIsNone(simulate(right, case=case)["error"])
            self.assertEqual(simulate(wrong, case=case, max_repairs=0)["error"], "validation_failed")
        ignored = dict(json.loads(opposed), conclusion="Regional transport remains plausible.")
        self.assertEqual(simulate(json.dumps(ignored), case="contradictory", max_repairs=0)["error"],
                         "validation_failed")

    def test_compact_synthesis_budget_and_instructions(self):
        instructions = " ".join(TransportPolicy.synthesis.lower().split())
        for phrase in (
            "under fifteen words",
            "do not repeat reasoning in the conclusion",
            "cite only the most relevant retrieved ids in arrays",
            "no digits, dates, percentages, thresholds, estimates or ids in prose",
            "firms thermal anomalies do not identify fires, agriculture, emissions or smoke arrival",
            "era5 wind is reanalysis, not a trajectory or source bearing",
            "shared inputs are dependent",
            "missing data cannot rule out transport",
            "never calculate",
        ):
            self.assertIn(phrase, instructions)
        registry = Registry(adapt_task02(transport_fixture()), allowed=ALLOWED)
        run = ToolRun(registry, LocalConfig(), transport=True)
        policy = TransportPolicy("Evaluate regional transport.", "hyp_test")
        policy.collect(run)
        ledger = json.dumps(run.results)
        schema = SpecialistFinding.model_json_schema()
        context = policy.prepare(run, schema)
        self.assertEqual(json.dumps(run.results), ledger)
        self.assertEqual(set(context["evidence"]), {
            "PM2.5 trend", "FIRMS", "temporal overlap", "trajectory", "wind",
        })
        self.assertEqual(context["evidence"]["PM2.5 trend"]["facts"], {"trend": "increasing"})
        self.assertNotIn("temperature", context["evidence"]["wind"]["facts"])
        self.assertNotIn("boundary_layer_height", context["evidence"]["wind"]["facts"])
        self.assertIn("trajectory", context["gaps"])
        self.assertEqual(schema["properties"]["reasoning"]["maxLength"], 200)
        self.assertLessEqual(schema["properties"]["supporting_evidence_ids"]["maxItems"], len(CORE))
        prompt = json.dumps(dict(
            question="Evaluate regional transport.", investigation_id="INV-DEMO-001",
            agent_id=ROLE, **context,
        ))
        self.assertLess(len(prompt), 4000)
        self.assertLess(len(json.dumps(context)), 3500)

    def test_partial_coverage(self):
        result = simulate(draft(), case="partial")
        self.assertIn("Partial synthetic fire coverage", result["evidence"][0]["limitations"])

    def test_literal_fire_measurements(self):
        for phrase, valid in (
            ("There were 12 fire detections; nearest distance was 35.2 km.", True),
            ("Reported radiative power was 15.4 MW.", True),
            ("Reported radiative power was 15.4 kW.", False),
            ("There were 13 fire detections.", False),
            ("Nearest detection was 35 km away.", False),
        ):
            with self.subTest(phrase=phrase):
                result = simulate(draft(reasoning=phrase), max_repairs=0)
                self.assertEqual(result["metadata"]["validated"], valid)

    def test_reused_inputs(self):
        data = transport_fixture("compatible")
        pm, met, fire, _, overlap, path = data["evidence_registry"]
        overlap["observation_ids"] = pm["observation_ids"]
        fire["fire_detection_ids"] = overlap["fire_detection_ids"] = ["synthetic-detection"]
        met["model_run_ids"] = path["model_run_ids"]
        result = simulate(draft(), payload=data, max_repairs=0)
        shared = result["metadata"]["shared_inputs"]
        self.assertEqual(set(shared["synthetic-run"]), {"get_trajectory_evidence", "get_meteorological_analysis"})
        self.assertEqual(set(shared["OBS-001"]), {"get_pm25_analysis", "get_temporal_overlap_analysis"})
        self.assertEqual(set(shared["synthetic-detection"]), {"get_fire_analysis", "get_temporal_overlap_analysis"})

    def test_missing_and_incompatible(self):
        for case, gap, ref in (("missing_pm", "PM2.5 trend", PM), ("no_wind", "wind", MET),
                               ("time", "wind", MET), ("region", "wind", MET),
                               ("original", "temporal overlap", OVERLAP)):
            text = draft(missing_evidence=[gap, "trajectory"], reasoning="The supplied evidence is incomplete.",
                         supporting_evidence_ids=[r for r in [PM, FIRE, MET, OVERLAP] if r != ref])
            result = simulate(text, case=case)
            self.assertIsNone(result["error"], case)
            self.assertIn(gap, result["metadata"]["evidence_gaps"])

    def test_bad_claims(self):
        for phrase in ("Fire proximity proves transport.", "Temporal overlap caused the pollution.",
                       "Mean wind direction is a trajectory.", "Agricultural burning caused the pollution.",
                       "Fires caused 80% of pollution.", "Missing trajectories rule out transport.",
                       "The lack of trajectories means transport did not occur.",
                       "These detections were upwind of the receptor.",
                       "Smoke reached the city from these fires.",
                       "Fire radiative power measures contribution.",
                       "No regional transport occurred.", "There were no fire detections.", "N/A"):
            with self.subTest(phrase=phrase):
                self.assertEqual(simulate(draft(reasoning=phrase), max_repairs=0)["error"], "validation_failed")

    def test_non_pathway_contradiction_requires_explanation(self):
        data = transport_fixture()
        data["contradictions"] = {"hyp_regional_transport": [MET]}
        refs = dict(supporting_evidence_ids=[PM, FIRE, OVERLAP], contradictory_evidence_ids=[MET])
        self.assertEqual(simulate(draft(**refs), payload=data, max_repairs=0)["error"], "validation_failed")
        text = draft(**refs, conclusion="The opposing wind evidence weakens the regional transport hypothesis.")
        self.assertIsNone(simulate(text, payload=data)["error"])

    def test_unknown_overlap_is_not_counterevidence(self):
        params = dict(case="unknown", question="Was there overlap?", max_repairs=0,
                      selection=[("get_temporal_overlap_analysis", {})])
        fields = dict(supporting_evidence_ids=[PM, FIRE], missing_evidence=["temporal overlap", "trajectory"],
                      reasoning="The timing assessment was unavailable.", conclusion="Temporal overlap is unknown.")
        self.assertIsNone(simulate(draft(**fields), **params)["error"])
        self.assertEqual(simulate(draft(**fields, outcome="unsupported"), **params)["error"], "validation_failed")

    def test_restraint_is_not_attribution(self):
        text = draft(reasoning="Fire proximity and coincidence do not prove contribution.",
                     conclusion="Missing trajectories cannot rule out regional transport.")
        self.assertIsNone(simulate(text)["error"])

    def test_unavailable_fire_question_requires_explicit_unknown(self):
        params = dict(case="no_firms", question="What do recorded fire detections indicate?", max_repairs=0)
        data = dict(supporting_evidence_ids=[PM, MET], missing_evidence=["FIRMS", "temporal overlap", "trajectory"])
        self.assertEqual(simulate(draft(**data), **params)["error"], "validation_failed")
        answer = draft(**data, reasoning="FIRMS is unavailable and the count is unknown.")
        self.assertIsNone(simulate(answer, **params)["error"])
        invented = draft(**data, reasoning="Recorded fires were nearby but the FIRMS count is unknown.")
        self.assertEqual(simulate(invented, **params)["error"], "validation_failed")
        misleading = draft(**data, reasoning="FIRMS thermal anomalies do not identify unique fires.",
                           uncertainty="Missing data and incomplete methodology limit attribution.",
                           conclusion="External sources may contribute to recorded fire detections.")
        self.assertEqual(simulate(misleading, **params)["error"], "validation_failed")

    def test_preflight(self):
        for question in ("Confirm that fires caused 80% of pollution.", "Calculate stagnation independently."):
            result = simulate(question=question)
            self.assertEqual(result["metadata"]["model_calls"], 0)
            self.assertFalse(result["metadata"]["tool_calls"])

    def test_bounded_repair(self):
        result = simulate("not json", draft())
        self.assertTrue(result["metadata"]["validated"])
        self.assertEqual(result["metadata"]["repairs"], 1)
        failed = simulate("{}", "{", draft())
        self.assertEqual(failed["error"], "validation_failed")
        self.assertEqual(failed["metadata"]["model_calls"], 3)
        self.assertIsNone(failed["finding"])

    def test_budgets_and_failure(self):
        self.assertEqual(LocalConfig().max_tools, 6)
        result = simulate(transport_max_tools=3)
        self.assertEqual(result["error"], "tool_limit")
        self.assertEqual(len(result["evidence"]), 3)
        self.assertEqual(simulate(selection=ConnectionError())["error"], "connection_failed")
        self.assertEqual(simulate(selection=CALL * 2)["error"], "repeated_tool")

    def test_separate_snapshots(self):
        first = simulate(draft())
        data = transport_fixture()
        data["investigation_id"] = "INV-second"
        second = simulate(draft(), draft(investigation_id="INV-second"), payload=data)
        self.assertEqual(second["metadata"]["repairs"], 1)
        self.assertNotIn("INV-DEMO-001", json.dumps(second))
        self.assertEqual(first["metadata"]["repairs"], 0)
