"""Offline checks for forwarding the existing local model configuration."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch

from agents.provider import LocalConfig
from agents.analysis_adapter import adapt_analysis_result
from agents.atmospheric import AtmosphericPolicy, ALLOWED, OBJECTIVE
from agents.chief import ChiefPolicy, ChiefNarrative, ROLES, ALLOWED as CHIEF_ALLOWED
from agents.real_analysis import run_files
from agents.strands_tools import ToolRun
from agents.tests.native_analysis_fixture import native_fixture
from agents.tests.test_chief import specialists
from agents.tools.registry import Registry
from agents.transport import TransportPolicy, ALLOWED as TRANSPORT_ALLOWED, OBJECTIVE as TRANSPORT_OBJECTIVE
from agents.workflow import SpecialistFinding


class ConciseGenerationTests(TestCase):
    def test_chief_limits_keep_original_and_opposing_ids(self):
        backend, atmosphere, transport = specialists()
        policy = ChiefPolicy(backend, dict(zip(ROLES, (atmosphere, transport))))
        run = ToolRun(Registry(backend, allowed=set(CHIEF_ALLOWED)), LocalConfig())
        policy.initialize(run)
        policy.collect(run)
        opposing = sorted(policy.refs)[:4]
        policy.opposing[ROLES[0]] = set(opposing)
        schema = ChiefNarrative.model_json_schema()
        policy.prepare(run, schema)
        for field in ("atmospheric", "transport"):
            props = schema["properties"][field]["properties"]
            self.assertEqual(props["supporting_evidence_ids"]["maxItems"], 3)
            self.assertEqual(props["justification"]["maxLength"], 200)
        props = schema["properties"]["atmospheric"]["properties"]
        self.assertEqual(props["contradictory_evidence_ids"], {"const": opposing})
        self.assertEqual(set(props["supporting_evidence_ids"]["items"]["enum"]),
                         policy.refs - set(opposing))

    def test_supporting_citations_bounded_without_truncating_ledger(self):
        dataset, analysis = native_fixture(multiple=True)
        backend = adapt_analysis_result(dataset, analysis)
        before = backend.audit()
        for policy, allowed, maximum in (
            (AtmosphericPolicy(OBJECTIVE, "hyp_atmospheric_dynamics"), ALLOWED, 3),
            (TransportPolicy(TRANSPORT_OBJECTIVE, "hyp_regional_transport"), TRANSPORT_ALLOWED, 5),
        ):
            with self.subTest(policy=policy.version):
                run = ToolRun(Registry(backend, allowed=set(allowed)), LocalConfig(),
                              transport=isinstance(policy, TransportPolicy))
                policy.collect(run)
                ledger = json.dumps(run.results)
                schema = SpecialistFinding.model_json_schema()
                context = policy.prepare(run, schema)
                props = schema["properties"]
                self.assertLessEqual(props["supporting_evidence_ids"]["maxItems"], maximum)
                self.assertEqual(set(props["supporting_evidence_ids"]["items"]["enum"]),
                                 set(context["eligible_ids"]))
                self.assertEqual(props["contradictory_evidence_ids"], {"const": []})
                for field in ("hypothesis", "reasoning", "uncertainty", "conclusion"):
                    self.assertEqual(props[field]["maxLength"], 200)
                self.assertEqual(json.dumps(run.results), ledger)
                self.assertNotIn("meteorological_observation_ids", json.dumps(context))
                question = (OBJECTIVE if isinstance(policy, AtmosphericPolicy)
                            else TRANSPORT_OBJECTIVE)
                role = ("atmospheric_dynamics" if isinstance(policy, AtmosphericPolicy)
                        else "regional_transport_source_evidence")
                prompt = json.dumps(dict(question=question, investigation_id=backend.investigation_id,
                                         agent_id=role, **context), ensure_ascii=False)
                self.assertLess(len(prompt.encode()), 5500)
                if isinstance(policy, AtmosphericPolicy):
                    self.assertEqual(context["diagnostic_flags"], {
                        "low_wind_condition": "unavailable",
                        "low_boundary_layer_condition": "unavailable",
                    })
                else:
                    self.assertLess(len(prompt.encode()), 4000)
                    self.assertLess(len(json.dumps(context, ensure_ascii=False)), 3500)
        self.assertEqual(backend.audit(), before)


class RealAnalysisConfigTests(IsolatedAsyncioTestCase):
    async def test_token_budget_forwarded_and_recorded(self):
        dataset, analysis = native_fixture()
        config = LocalConfig(max_tokens=1024)
        with TemporaryDirectory() as directory:
            attempts = Path(directory) / "attempts.jsonl"
            with (patch("agents.real_analysis.load_inputs", return_value=(dataset, analysis)),
                  patch("agents.real_analysis.ATTEMPTS", attempts),
                  patch("agents.real_analysis.run_complete_investigation",
                        new_callable=AsyncMock, side_effect=RuntimeError("stop before inference")) as run):
                with self.assertRaisesRegex(RuntimeError, "stop before inference"):
                    await run_files(config=config)
            self.assertEqual(run.call_args.kwargs["config"], config)
            events = [json.loads(line) for line in attempts.read_text().splitlines()]
            self.assertEqual(events[0]["config"]["max_tokens"], 1024)
            self.assertEqual(events[1]["event"], "exception")
