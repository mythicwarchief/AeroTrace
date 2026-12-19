"""Synthetic end-to-end dispatch, lineage and isolation checks."""

import json
import unittest

from pydantic import ValidationError

from agents.contracts import InvestigationResult
from agents.tests import synthetic as s
from agents.tests.synthetic_tools import context, hour, stream
from agents.tools.external import InScope
from agents.tools.legacy import LegacyRegistry as Registry


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.ctx = context({"p": stream([3, None, 9]), "m": stream([4], "wind_speed", "m/s")})
        self.registry = Registry(self.ctx)

    def test_schema_and_allowed(self):
        schemas = self.registry.schemas()
        json.dumps(schemas, allow_nan=False)
        self.assertEqual(len(schemas), 6)
        limited = self.registry.schemas(allowed={"pollution_summary"})
        self.assertEqual(len(limited), 1)
        self.assertFalse(limited[0]["input_schema"]["additionalProperties"])
        self.assertEqual(limited[0]["input_schema"]["required"], ["series"])
        self.assertEqual(self.registry.execute("retrieve_evidence", {}, allowed=set()).error.code,
                         "forbidden")
        self.assertEqual(self.registry.execute("__import__", {}).error.code, "unknown_tool")
        with self.assertRaises(ValueError):
            self.registry.register("pollution_summary", "duplicate", InScope, lambda *_: None)

    def test_invalid_inputs_never_reach_handler(self):
        calls = []
        self.registry.register("probe", "Synthetic test", InScope, lambda *_: calls.append(1))
        for key in ("investigation_id", "observations", "computed_at", "bounds", "window",
                    "allowed", "policy", "context"):
            execution = self.registry.execute("probe", {key: "override"})
            self.assertEqual(execution.error.code, "invalid_arguments")
        self.assertFalse(calls)
        for arguments in ({"series": 1}, {}, [], {"series": "p", "injected": []}):
            self.assertEqual(self.registry.execute("pollution_summary", arguments).error.code,
                             "invalid_arguments")

    def test_execution_failure_is_sanitized(self):
        def fail(*_):
            raise RuntimeError("synthetic_private_marker")
        self.registry.register("fail", "Synthetic failure", InScope, fail)
        execution = self.registry.execute("fail", {})
        self.assertIsNone(execution.result)
        self.assertEqual(execution.error.code, "tool_failure")
        self.assertNotIn("synthetic_private_marker", execution.model_dump_json())

    def test_full_flow_and_snapshot(self):
        self.ctx.series["p"].observations.clear()
        execution = self.registry.execute("pollution_summary", {"series": "p"})
        self.assertGreaterEqual(execution.elapsed_ns, 0)
        self.assertIsNone(execution.error)
        result = execution.result
        again = self.registry.execute("pollution_summary", {"series": "p"}).result
        self.assertEqual(result, again)
        self.assertEqual(result.details["gate"]["decision"], "qualify")
        item = result.evidence[0]
        self.assertEqual(item.observation_ids, ["obs_PM2.5_0", "obs_PM2.5_2"])
        self.assertEqual(next(v.value for v in item.structured_values if v.field == "sample_mean"), 6)
        query = {"evidence_ids": [item.evidence_id]}
        item.observation_ids.clear()
        lookup = self.registry.execute("retrieve_evidence", query).result
        self.assertEqual(lookup.evidence, again.evidence)
        self.assertEqual(lookup.status, "partial")
        self.assertEqual(lookup.details[item.evidence_id]["gate"]["completeness"], 2 / 3)

    def test_isolation_and_missing_ids(self):
        item = self.registry.execute("pollution_summary", {"series": "p"}).result.evidence[0]
        other = Registry(context(self.ctx.series, investigation_id="inv_other"))
        other_item = other.execute("pollution_summary", {"series": "p"}).result.evidence[0]
        self.assertNotEqual(item.evidence_id, other_item.evidence_id)
        for ids in ([item.evidence_id], ["evidence_missing", other_item.evidence_id]):
            result = other.execute("retrieve_evidence", {"evidence_ids": ids}).result
            self.assertEqual(result.status, "missing")
            self.assertFalse(result.evidence)
        for invalid in ({"evidence_ids": ["obs_wrong"]}, {"evidence_ids": []},
                        {"investigation_id": "inv_test"}, {"relation": "supporting"}):
            self.assertEqual(other.execute("retrieve_evidence", invalid).error.code, "invalid_arguments")
        with self.assertRaises(ValidationError):
            context({"x": {**stream([1]), "window": dict(start_time=hour(0), end_time=hour(21))}})

    def test_foreign_handler_result_cannot_enter_store(self):
        foreign = Registry(context(self.ctx.series, investigation_id="inv_other"))
        wrong = foreign.execute("pollution_summary", {"series": "p"}).result
        self.registry.register("wrong", "Synthetic misrouted result", InScope, lambda *_: wrong)
        self.assertEqual(self.registry.execute("wrong", {}).error.code, "tool_failure")
        self.assertFalse(self.registry.execute("retrieve_evidence", {}).result.evidence)

    def test_explicit_claim_relationship(self):
        item = self.registry.execute("pollution_summary", {"series": "p"}).result.evidence[0]
        item.claim_ids = ["claim_test"]
        claim = dict(s.CLAIM, relation_to_hypothesis="contradictory", numeric_facts=[],
                     text="Synthetic contrary evidence.", evidence_ids=[item.evidence_id])
        self.registry.link(InvestigationResult.model_validate(dict(
            s.RESULT, claims=[claim], evidence=[item], summary=claim["text"],
        )))
        result = self.registry.execute("retrieve_evidence", {
            "hypothesis_id": "hyp_test", "relation": "contradictory"
        }).result
        self.assertEqual(result.evidence, [item])

    def test_explicit_links_only_and_filters(self):
        a = self.registry.execute("pollution_summary", {"series": "p"}).result.evidence[0]
        b = self.registry.execute("meteorology_summary", {"series": "m"}).result.evidence[0]

        def lookup(**args):
            return self.registry.execute("retrieve_evidence", args).result.evidence

        self.assertEqual(len(lookup(evidence_ids=[a.evidence_id, b.evidence_id])), 2)
        self.assertEqual(len(lookup(source="Synthetic", evidence_type="derived_calculation")), 2)
        self.assertFalse(lookup(source="other"))
        self.assertFalse(lookup(evidence_type="model_output"))
        self.assertFalse(lookup(hypothesis_id="hyp_test", relation="supporting"))
        hyp = dict(s.HYPOTHESIS, explanation="", claim_ids=[], supporting_evidence_ids=[a.evidence_id],
                   contradictory_evidence_ids=[b.evidence_id])
        result = InvestigationResult.model_validate(dict(
            s.PUBLISHED, claims=[], hypotheses=[hyp], evidence=[a, b], summary="",
        ))
        self.registry.link(result)
        self.assertEqual(lookup(hypothesis_id="hyp_test", relation="supporting"), [a])
        self.assertEqual(lookup(hypothesis_id="hyp_test", relation="contradictory"), [b])
        with self.assertRaises(ValueError):
            Registry(context(investigation_id="inv_other")).link(result)
        result.evidence[0].description = "changed"
        with self.assertRaises(ValueError):
            self.registry.link(result)
