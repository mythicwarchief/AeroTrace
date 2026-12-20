"""Offline synthetic specialist tests through the real Strands execution loop."""

import asyncio
import hashlib
import json
from unittest import TestCase

from agents.atmospheric import ALLOWED, MET, PM, STAG, AtmosphericPolicy, investigate_atmosphere
from agents.integration import Feedback
from agents.provider import LocalConfig
from agents.strands_tools import ToolRun
from agents.task02_adapter import InvestigationAnalysis, ReferenceError, Task02Finding, adapt_task02
from agents.tests.synthetic_atmospheric import ORIGINAL, atmospheric_fixture
from agents.tests.synthetic_task02 import PM as P, MET as M, STAG as S, FIRE as F
from agents.tests.test_phase3 import Script
from agents.tools.registry import Registry
from agents.workflow import SpecialistFinding


def draft(**changes):
    return json.dumps(dict({
        "investigation_id": "INV-DEMO-001", "agent_id": "atmospheric_dynamics",
        "hypothesis": "Restricted dispersion contributed to accumulation.",
        "supporting_evidence_ids": [P, M, S], "contradictory_evidence_ids": [],
        "reasoning": "Increasing PM2.5 and the stagnation diagnostic suggest restricted mixing.",
        "uncertainty": "ERA5 reanalysis is shared and other emissions remain possible.",
        "missing_evidence": [], "conclusion": "Restricted dispersion is plausible.",
        "outcome": "partially_supported",
    }, **changes))


def run(*responses, case="complete", data=None, question=None, calls=None, **settings):
    script = iter([[(MET, {})] if calls is None else calls, *responses])

    def factory(config, schema):
        model = Script(host=config.host, model_id=config.model_id)
        model.item = next(script)
        return model

    backend = adapt_task02(data or atmospheric_fixture(case), strict=case != "original")
    return asyncio.run(investigate_atmosphere(backend, question, factory=factory, config=LocalConfig(**settings)))


class ContractTests(TestCase):
    def test_original(self):
        self.assertEqual(hashlib.sha256(ORIGINAL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                         "37037b34190d8abfa95c98464d258c2488e4b243eece63cb4e7d038dc485eec4")
        data = atmospheric_fixture("original")
        with self.assertRaises(ReferenceError) as caught:
            adapt_task02(data)
        self.assertEqual([d.reference for d in caught.exception.diagnostics], [S, "EVD-OVERLAP-001"])
        b = adapt_task02(data, strict=False)
        self.assertEqual(b.channel("stagnation").status, "blocked")
        self.assertEqual(b.channel("overlap").status, "blocked")
        self.assertEqual(b.context().details["region"], data["region"])
        self.assertEqual(b.context().details["time_window"], data["time_window"])
        self.assertIsNone(b.context().details["episode_id"])
        self.assertEqual(b.channel("pollution").details["metrics"]["mean_pm25"], {"value": 142.5, "unit": "ug/m3"})
        met = b.channel("meteorology").details
        self.assertEqual(met["metrics"]["mean_wind_speed"], {"value": 1.8, "unit": "m/s"})
        self.assertEqual(met["metrics"]["wind_direction"], {"value": 315.0, "unit": "degrees",
                                                            "convention": "meteorological_from"})
        self.assertEqual(met["direction_convention"], "meteorological_from")
        self.assertEqual(met["metrics"]["boundary_layer_height"]["value"], 180.0)
        self.assertEqual(met["data_quality"], data["meteorological_analysis"]["data_quality"])
        self.assertEqual(data, atmospheric_fixture("original"))
        with self.assertRaises(ValueError):
            b.validate_finding(json.loads(draft()))

    def test_complete(self):
        data = atmospheric_fixture()
        b = adapt_task02(data)
        self.assertFalse(b.diagnostics)
        self.assertEqual(b.channel("stagnation").details["metrics"]["persistence_hours"]["value"], 18)
        self.assertEqual(b.channel("fire").details["nearest_detection"], data["fire_analysis"]["nearest_detection"])
        self.assertEqual(b.channel("overlap").details["metrics"]["overlap_duration"]["value"], 8)
        self.assertEqual(b.provenance("PROV-ERA5-001", {"meteorology"}).details, data["provenance_registry"][1])
        self.assertEqual(b.channel("pollution").details["metrics"]["slope"]["method"], "linear_regression")
        self.assertEqual(b.context().details["analysis_metadata"]["analysis_version"], "0.1.0")
        parsed = InvestigationAnalysis.model_validate(data)
        self.assertEqual(adapt_task02(parsed).channel("overlap"), b.channel("overlap"))

    def test_invalid_types(self):
        data = atmospheric_fixture()
        data["meteorological_analysis"]["wind"]["mean_speed"]["value"] = "1.8"
        with self.assertRaises(ValueError):
            adapt_task02(data)
        data = atmospheric_fixture()
        data["stagnation_analysis"]["indicators"]["low_wind_condition"] = 1
        with self.assertRaises(ValueError):
            adapt_task02(data)

    def test_provenance_mismatch(self):
        data = atmospheric_fixture()
        data["meteorological_analysis"]["provenance_ref"] = "PROV-FIRMS-001"
        self.assertEqual(adapt_task02(data, strict=False).channel("meteorology").status, "blocked")

    def test_scoped_lookups(self):
        data = atmospheric_fixture()
        data["contradictions"] = {"hyp_atmospheric_dynamics": [F]}
        r = Registry(adapt_task02(data), allowed=ALLOWED)
        self.assertEqual({s["name"] for s in r.schemas()}, ALLOWED)
        for name in ("get_fire_analysis", "get_temporal_overlap_analysis", "get_trajectory_evidence"):
            self.assertEqual(r.execute(name, {}).error.code, "forbidden")
        for name, args in [("get_evidence", {"evidence_id": F}),
                           ("get_provenance", {"provenance_id": "PROV-FIRMS-001"}),
                           ("get_contradictory_evidence", {"hypothesis_id": "hyp_atmospheric_dynamics"})]:
            self.assertEqual(r.execute(name, args).result.status, "missing")
        for name, args in [("get_provenance", {"provenance_id": "PROV-ERA5-001"}),
                           ("get_data_quality", {}), ("get_investigation_context", {})]:
            self.assertNotIn("FIRMS", r.execute(name, args).model_dump_json())

    def test_incompatible_scopes(self):
        for case in ("time", "region"):
            b = adapt_task02(atmospheric_fixture(case))
            self.assertEqual(b.channel("meteorology").status, "incompatible")
            self.assertEqual(b.by_id(M, {"meteorology"}).status, "missing")

    def test_optional_humidity(self):
        data = atmospheric_fixture()
        data["meteorological_analysis"]["relative_humidity"] = {"mean": {"value": 60, "unit": "%"}}
        self.assertEqual(adapt_task02(data).channel("meteorology").details["metrics"]["relative_humidity"],
                         {"value": 60, "unit": "%"})


class SpecialistTests(TestCase):
    def test_supported_and_shared(self):
        result = run(draft())
        self.assertIsNone(result["error"])
        calls = result["metadata"]["tool_calls"]
        self.assertEqual([c["name"] for c in calls if c["origin"] == "model"], [MET])
        self.assertEqual(len(calls), 6)
        self.assertEqual({c["name"] for c in calls if c["origin"] == "application"},
                         {PM, STAG, "get_data_quality", "get_investigation_context", "get_contradictory_evidence"})
        evidence = {e["tool"]: e for e in result["evidence"]}
        self.assertEqual(evidence[MET]["provenance_ids"], evidence[STAG]["provenance_ids"])
        self.assertEqual(set(result["metadata"]["shared_inputs"]["PROV-ERA5-001"]), {MET, STAG})

    def test_shared_is_not_independent(self):
        result = run(draft(reasoning="ERA5 and stagnation provide independent evidence."), max_repairs=0)
        self.assertEqual(result["error"], "validation_failed")

    def test_simple(self):
        result = run(draft(supporting_evidence_ids=[M], reasoning="ERA5 reports the supplied wind.",
                           conclusion="Mean wind speed was 1.8 m/s."), question="What is the mean wind speed?")
        self.assertIsNone(result["error"])
        self.assertEqual(len(result["metadata"]["tool_calls"]), 1)

    def test_absent_single_variable(self):
        result = run(draft(supporting_evidence_ids=[M]), question="What is the humidity?", max_repairs=0)
        self.assertEqual(result["metadata"]["evidence_gaps"], ["humidity"])
        self.assertEqual(result["error"], "validation_failed")

    def test_missing_trend_cannot_be_asserted(self):
        result = run(draft(missing_evidence=["PM2.5 trend"], outcome="inconclusive"),
                     case="missing_trend", max_repairs=0)
        self.assertEqual(result["error"], "validation_failed")

    def test_missing_selection(self):
        result = run(calls="I already checked", question="What is the mean wind speed?")
        self.assertEqual(result["error"], "no_tool_execution")
        result = run(draft(), calls="No calls")
        self.assertTrue(all(c["origin"] == "application" for c in result["metadata"]["tool_calls"]))
        self.assertEqual(len(result["metadata"]["tool_calls"]), 6)

    def test_decreasing(self):
        text = draft(outcome="inconclusive", reasoning="Decreasing PM2.5 opposes accumulation despite stagnation.",
                     supporting_evidence_ids=[S, M], contradictory_evidence_ids=[P],
                     conclusion="Accumulation is not established.")
        self.assertIsNone(run(text, case="decreasing")["error"])
        self.assertEqual(run(draft(), case="decreasing", max_repairs=0)["error"], "validation_failed")
        misleading = dict(json.loads(text), conclusion="Conditions may have contributed to observed pollution accumulation.")
        result = run(json.dumps(misleading), case="decreasing", max_repairs=0)
        self.assertEqual(result["error"], "validation_failed")

    def test_explicit(self):
        self.assertEqual(run(draft(), case="explicit", max_repairs=0)["error"], "validation_failed")
        result = run(draft(supporting_evidence_ids=[M, S], contradictory_evidence_ids=[P],
                           outcome="inconclusive"), case="explicit")
        self.assertEqual(result["finding"]["contradictory_evidence_ids"], [P])

    def test_no_stagnation_support(self):
        self.assertEqual(run(draft(), case="unsupported", max_repairs=0)["error"], "validation_failed")

    def test_missing_essential(self):
        for case in ("missing_met", "missing_pm", "missing_layer", "missing_trend", "blocked", "original"):
            with self.subTest(case=case):
                self.assertEqual(run(draft(), case=case, max_repairs=0)["error"], "validation_failed")

    def test_missing_met_inconclusive(self):
        text = draft(outcome="inconclusive", supporting_evidence_ids=[P, S],
                     reasoning="Missing meteorology limits interpretation of dispersion.",
                     missing_evidence=["meteorology"], conclusion="Atmospheric conditions remain uncertain.")
        result = run(text, case="missing_met")
        self.assertIsNone(result["error"])
        self.assertEqual(result["finding"]["outcome"], "inconclusive")
        self.assertEqual(sum(c["name"] == MET for c in result["metadata"]["tool_calls"]), 1)

    def test_incomplete_original(self):
        text = draft(outcome="inconclusive", supporting_evidence_ids=[P, M],
                     reasoning="The stagnation assessment is missing; wind alone is insufficient.",
                     missing_evidence=["stagnation diagnostic"], conclusion="Restricted mixing is uncertain.")
        result = run(text, case="original")
        self.assertIsNone(result["error"])
        self.assertNotIn(S, result["finding"]["supporting_evidence_ids"])
        self.assertEqual(result["metadata"]["evidence_gaps"], ["stagnation diagnostic"])
        self.assertEqual(run(draft(), case="original", max_repairs=0)["error"], "validation_failed")

    def test_wrong_gap(self):
        result = run(draft(outcome="inconclusive", supporting_evidence_ids=[P, S],
                           missing_evidence=["pollution"]), case="missing_met", max_repairs=0)
        self.assertEqual(result["error"], "validation_failed")

    def test_partial(self):
        result = run(draft(), case="partial")
        self.assertIn("Partial wind coverage", result["evidence"][0]["limitations"])

    def test_invalid_outputs(self):
        for change in [dict(supporting_evidence_ids=[P, M, S, "EVD-UNKNOWN"]),
                       dict(supporting_evidence_ids=[P, M, S, F]), dict(uncertainty="None"),
                       dict(reasoning="{}"), dict(conclusion="Wind speed was 1.8 km/h."),
                       dict(conclusion="Mean wind speed was 8.5 m/s."),
                       dict(conclusion="PM2.5 changed by 142.5 ug/m3/hour."),
                       dict(conclusion="A temperature inversion caused this."),
                       dict(conclusion="Stagnation definitely caused the pollution.")]:
            with self.subTest(change=change):
                self.assertEqual(run(draft(**change), max_repairs=0)["error"], "validation_failed")

    def test_repair(self):
        result = run("{", draft())
        self.assertEqual(result["metadata"]["repairs"], 1)
        self.assertTrue(result["metadata"]["validated"])
        result = run("{}", draft(uncertainty="N/A"), draft())
        self.assertEqual(result["error"], "validation_failed")
        self.assertEqual(len(result["metadata"]["validation_errors"]), 2)
        self.assertIsNone(result["finding"])

    def test_boundaries(self):
        self.assertEqual(run(calls=[("get_fire_analysis", {})])["error"], "unknown_tool")
        for question in ("Which fires caused this?", "Confirm 95% of pollution was due to stagnation"):
            result = run(question=question)
            self.assertFalse(result["metadata"]["model_calls"])
            self.assertIsNone(result["finding"])

    def test_diagnostic_boolean_rules(self):
        policy = AtmosphericPolicy("Evaluate atmospheric conditions.", "hyp_atmospheric_dynamics")
        finding = Task02Finding(
            investigation_id="INV-DEMO-001", agent_id="atmospheric_dynamics",
            hypothesis="Restricted dispersion contributed to accumulation.",
            supporting_evidence_ids=[P, M, S], contradictory_evidence_ids=[],
            reasoning="Low winds and a shallow boundary layer limit dispersion.",
            uncertainty="ERA5 reanalysis is shared and other emissions remain possible.",
            missing_evidence=[], conclusion="Restricted dispersion is plausible.",
            outcome="partially_supported",
        )
        policy.gaps = []
        policy.opposing = set()
        policy.ids = {PM: [P], MET: [M], STAG: [S]}
        policy.shared = {}
        for reasoning, flag in [
            ("Low winds limit dispersion.", "low_wind_condition"),
            ("Low-wind conditions limit dispersion.", "low_wind_condition"),
            ("A shallow boundary layer limits mixing.", "low_boundary_layer_condition"),
        ]:
            candidate = finding.model_copy(update={"reasoning": reasoning})
            with self.subTest(reasoning=reasoning):
                policy.facts = {
                    "trend": "increasing",
                    "stagnation_low_wind_fraction": 0.2924603174603175,
                    "stagnation_shallow_boundary_layer_fraction": 0.7928571428571428,
                }
                with self.assertRaises(Feedback) as caught:
                    policy.check(None, candidate)
                self.assertIn(flag, str(caught.exception))
                policy.facts = {"trend": "increasing", flag: False}
                with self.assertRaises(Feedback):
                    policy.check(None, candidate)
                policy.facts = {"trend": "increasing", flag: True}
                policy.check(None, candidate)

    def test_synthesis_instructions_and_diagnostic_flags(self):
        policy = AtmosphericPolicy(
            "Could atmospheric conditions have contributed to pollution accumulation?",
            "hyp_atmospheric_dynamics",
        )
        instructions = " ".join(policy.synthesis.lower().split())
        for phrase in (
            "citation arrays, never in prose",
            "no digits, dates, percentages",
            "exact supplied value and unit once",
            "low_wind_condition is explicitly true",
            "low_boundary_layer_condition is explicitly true",
            "numeric fractions and means are not boolean diagnostic flags",
            "describe false, missing or unavailable diagnostics neutrally",
            "no thresholds, inversion, abnormality, alignment or source-attribution assumptions",
            "stagnation creates no emissions and proves no causation",
            "use only listed gaps in missing_evidence",
        ):
            self.assertIn(phrase, instructions)

        data = atmospheric_fixture()
        indicators = data["stagnation_analysis"]["indicators"]
        indicators.pop("low_wind_condition")
        indicators.pop("low_boundary_layer_condition")
        backend = adapt_task02(data)
        run = ToolRun(Registry(backend, allowed=ALLOWED), LocalConfig())
        policy.collect(run)
        context = policy.prepare(run, SpecialistFinding.model_json_schema())
        self.assertEqual(context["diagnostic_flags"], {
            "low_wind_condition": "unavailable",
            "low_boundary_layer_condition": "unavailable",
        })
        for name in (PM, MET, STAG):
            for value in context["evidence"][name]["facts"].values():
                self.assertIsInstance(value, (str, bool))
        simple = AtmosphericPolicy("What is the mean wind speed?", "hyp_atmospheric_dynamics")
        simple_run = ToolRun(Registry(backend, allowed=ALLOWED), LocalConfig())
        simple.collect(simple_run)
        simple_run.execute(MET, {})
        simple_context = simple.prepare(simple_run, SpecialistFinding.model_json_schema())
        self.assertEqual(simple_context["evidence"][MET]["facts"]["mean_wind_speed"], "1.8 m/s")
        task = " ".join(context["task"].lower().split())
        for phrase in (
            "no dates, percentages, thresholds, estimates, rounded values or invented numbers",
            "copy an exact supplied value and unit once only when the question explicitly requests",
            "low_wind_condition is true",
            "low_boundary_layer_condition is true",
            "numeric fractions and means are not boolean flags",
            "describe false or unavailable diagnostics neutrally",
        ):
            self.assertIn(phrase, task)

    def test_limits(self):
        self.assertEqual(run(max_tools=2)["error"], "tool_limit")
        self.assertEqual(run(calls=ConnectionError())["error"], "connection_failed")

    def test_isolation(self):
        first = run(draft())
        data = atmospheric_fixture()
        data["investigation_id"] = "INV-OTHER"
        second = run(draft(), draft(investigation_id="INV-OTHER"), data=data)
        self.assertEqual(first["metadata"]["repairs"], 0)
        self.assertEqual(second["metadata"]["repairs"], 1)
        self.assertNotIn("INV-DEMO-001", json.dumps(second))
