"""Phase 7 workflow checkpoint, including real SDK streams without network inference."""

import asyncio
import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from agents import orchestrator
from agents.chief import ROLES
from agents.execution import InvestigationLimits, current_budget
from agents.orchestrator import InvestigationDraft, run_investigation
from agents.provider import LocalConfig
from agents.task02_adapter import adapt_task02
from agents.tests.synthetic_transport import transport_fixture
from agents.tests.test_chief import factory_for, chief_draft, failed
from agents.tests.test_atmospheric import draft as atmospheric_draft
from agents.tests.test_transport import draft


def streams(a=None, t=None, c=None):
    return [[("get_stagnation_analysis", {})], a or atmospheric_draft(),
            [("get_fire_analysis", {})], t or draft(),
            [("get_data_quality", {})], c or chief_draft()]


class OrchestratorTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.backend = adapt_task02(transport_fixture())

    async def test_full_offline_investigation(self):
        with patch("agents.tools.legacy.pollution_summary", create=True, side_effect=AssertionError("legacy")):
            result = await run_investigation(self.backend, factory=factory_for(streams()))
        self.assertIsInstance(result, InvestigationDraft)
        self.assertEqual(result.execution_status, "completed")
        self.assertIsNone(result.episode_id)
        self.assertEqual(result.verification_status, "not_verified")
        self.assertEqual([p.stage for p in result.progress if p.state == "started"],
                         ["context", *ROLES, "chief_forensics"])
        self.assertEqual(result.metadata["model_calls"], 6)
        self.assertEqual(result.metadata["tool_calls"], 17)
        self.assertEqual(result.metadata["repairs"], 0)
        self.assertFalse(result.integrity["raw_observations_assessed"])
        for role, execution in result.specialists.items():
            self.assertEqual(execution["metadata"]["agent_id"], role)
            self.assertEqual(execution["metadata"]["investigation_id"], result.investigation_id)
        source = result.specialists[ROLES[0]]["finding"]
        self.assertEqual(result.chief["finding"]["specialist_findings"][ROLES[0]], source)
        self.assertEqual(result.chief["finding"]["verification_status"], "not_verified")
        self.assertEqual(InvestigationDraft.model_validate_json(result.model_dump_json()), result)

    async def test_partial_failure_runs_other_specialist(self):
        c = json.loads(chief_draft(disagreements=["Atmospheric specialist failed; interpretation is incomplete."]))
        c["atmospheric"].update(supporting_evidence_ids=[], outcome="inconclusive")
        seq = [ConnectionError(), [("get_fire_analysis", {})], draft(),
               [("get_data_quality", {})], json.dumps(c)]
        result = await run_investigation(self.backend, factory=factory_for(seq))
        self.assertEqual(result.execution_status, "incomplete")
        self.assertEqual(result.specialists[ROLES[0]]["error"], "connection_failed")
        self.assertIsNone(result.specialists[ROLES[1]]["error"])
        self.assertIsNone(result.chief["error"])
        self.assertIn(ROLES[0] + ": specialist unavailable", result.chief["finding"]["missing_evidence"])

    async def test_failed_specialist_cannot_complete_investigation(self):
        from strands.types.exceptions import MaxTokensReachedException
        c = json.loads(chief_draft(disagreements=["Atmospheric specialist failed; interpretation is incomplete."]))
        c["atmospheric"].update(supporting_evidence_ids=[], outcome="inconclusive")
        seq = [MaxTokensReachedException("private"), [("get_fire_analysis", {})], draft(),
               [("get_data_quality", {})], json.dumps(c)]
        result = await run_investigation(self.backend, factory=factory_for(seq))
        self.assertEqual(result.specialists[ROLES[0]]["error"], "output_limit")
        self.assertEqual(result.execution_status, "incomplete")
        self.assertNotEqual(result.execution_status, "completed")
        self.assertIsNotNone(result.specialists[ROLES[1]]["finding"])
        self.assertIsNone(result.chief["error"])
        self.assertNotIn("private", result.model_dump_json())
        failed = await run_investigation(self.backend, factory=factory_for(
            [MaxTokensReachedException("private"), TimeoutError("private")]))
        self.assertEqual([r["error"] for r in failed.specialists.values()],
                         ["output_limit", "timeout"])
        self.assertEqual(failed.execution_status, "failed")
        self.assertNotIn("private", failed.model_dump_json())

    async def test_both_provider_failures(self):
        result = await run_investigation(self.backend, factory=factory_for([ConnectionError(), ConnectionError()]))
        self.assertEqual(result.execution_status, "failed")
        self.assertEqual(result.error, "insufficient_specialist_findings")
        self.assertIsNone(result.chief)
        self.assertEqual(result.metadata["model_calls"], 2)

    async def test_model_missing(self):
        from ollama import ResponseError
        result = await run_investigation(self.backend, factory=factory_for(
            [ResponseError("not found", 404), ResponseError("not found", 404)]))
        self.assertEqual([r["error"] for r in result.specialists.values()], ["model_unavailable"] * 2)

    async def test_chief_failure_preserves_specialists(self):
        result = await run_investigation(self.backend, factory=factory_for(streams(c="{") + ["{}"]))
        self.assertEqual(result.execution_status, "incomplete")
        self.assertEqual(result.chief["error"], "validation_failed")
        self.assertTrue(all(r["finding"] for r in result.specialists.values()))
        self.assertIsNone(result.chief["finding"])

    async def test_blocked_no_inference(self):
        data = transport_fixture()
        for key in ("pm25", "meteorological", "stagnation", "fire", "temporal_overlap"):
            data[key + "_analysis"] = {"status": "blocked"}
        backend = adapt_task02(data)
        result = await run_investigation(backend, factory=lambda *_: self.fail("model must not run"))
        self.assertEqual(result.execution_status, "blocked")
        self.assertEqual(result.metadata["model_calls"], 0)
        self.assertIsNone(result.chief)

    async def test_model_budget(self):
        result = await run_investigation(self.backend, factory=factory_for(streams()),
                                        limits=InvestigationLimits(max_model_calls=1))
        self.assertEqual(result.metadata["model_calls"], 1)
        self.assertEqual(result.error, "investigation_budget_exhausted")
        self.assertFalse(any(r and r["finding"] for r in result.specialists.values()))

    async def test_read_budget(self):
        result = await run_investigation(self.backend, factory=factory_for(streams()),
                                        limits=InvestigationLimits(max_tool_calls=2))
        self.assertEqual(result.metadata["tool_calls"], 2)
        self.assertEqual(result.error, "investigation_budget_exhausted")

    async def test_repair_budget(self):
        result = await run_investigation(self.backend, factory=factory_for(streams(a="{")),
                                        limits=InvestigationLimits(max_repairs=0))
        self.assertEqual(result.metadata["repairs"], 0)
        self.assertEqual(result.error, "investigation_budget_exhausted")

    async def test_stage_exception_recovery(self):
        with patch.object(orchestrator, "investigate_atmosphere", new=AsyncMock(side_effect=RuntimeError("private"))):
            result = await run_investigation(self.backend, factory=factory_for(
                [[("get_fire_analysis", {})], draft(), [("get_data_quality", {})], "{", "{}"]))
        self.assertEqual(result.specialists[ROLES[0]]["error"], "stage_exception")
        self.assertIsNone(result.specialists[ROLES[1]]["error"])
        self.assertNotIn("private", result.model_dump_json())

    async def test_deadline_preserves_completed_result(self):
        async def slow(*args, **kwargs):
            await asyncio.sleep(1)
        with patch.object(orchestrator, "investigate_transport", new=slow):
            result = await run_investigation(
                self.backend, factory=factory_for(streams()),
                limits=InvestigationLimits(deadline_seconds=.1))
        self.assertEqual(result.error, "investigation_deadline_exhausted")
        self.assertIsNotNone(result.specialists[ROLES[0]]["finding"])
        self.assertIsNone(result.chief)
        self.assertEqual(result.specialists[ROLES[1]]["error"], result.error)

    async def test_cancellation_propagates_with_partial_draft(self):
        entered = asyncio.Event()
        async def slow(*args, **kwargs):
            entered.set()
            await asyncio.Event().wait()
        with patch.object(orchestrator, "investigate_transport", new=slow):
            task = asyncio.create_task(run_investigation(self.backend, factory=factory_for(streams())))
            await entered.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError) as caught:
                await task
        draft_result = caught.exception.investigation_draft
        self.assertEqual(draft_result.execution_status, "cancelled")
        self.assertIsNotNone(draft_result.specialists[ROLES[0]]["finding"])
        self.assertIsNone(current_budget.get())

    async def test_timeout_inside_actual_agent(self):
        from agents.tests.test_phase3 import Script
        class Slow(Script):
            async def stream(self, *args, **kwargs):
                await asyncio.sleep(1)
                if False:
                    yield None
        def factory(config, schema):
            return Slow(host=config.host, model_id=config.model_id)
        result = await run_investigation(self.backend, factory=factory, config=LocalConfig(timeout_seconds=.01))
        self.assertEqual([r["error"] for r in result.specialists.values()], ["timeout"] * 2)
        self.assertEqual(result.metadata["model_calls"], 2)

    async def test_deadline_inside_actual_agent_retains_ledger(self):
        from agents.tests.test_phase3 import Script
        class Slow(Script):
            async def stream(self, *args, **kwargs):
                await asyncio.sleep(1)
                if False:
                    yield None
        def factory(config, schema):
            return Slow(host=config.host, model_id=config.model_id)
        result = await run_investigation(self.backend, factory=factory,
                                        limits=InvestigationLimits(deadline_seconds=.02))
        self.assertEqual(result.error, "investigation_deadline_exhausted")
        self.assertEqual(result.metadata["model_calls"], 1)
        self.assertEqual(result.specialists[ROLES[0]]["metadata"]["model_calls"], 1)
        self.assertEqual(result.specialists[ROLES[0]]["error"], result.error)
        self.assertIsNone(current_budget.get())

    async def test_foreign_investigation_cannot_reuse_previous_finding(self):
        first = await run_investigation(self.backend, factory=factory_for(streams()))
        data = transport_fixture()
        data["investigation_id"] = "INV-new"
        fresh = adapt_task02(data)
        result = await run_investigation(fresh, factory=factory_for(streams()[:2] + [atmospheric_draft()]),
                                        config=LocalConfig(max_repairs=0))
        self.assertEqual(result.investigation_id, "INV-new")
        self.assertIsNone(result.specialists[ROLES[0]]["finding"])
        self.assertIsNotNone(first.specialists[ROLES[0]]["finding"])

    async def test_identity_and_conversation_isolation(self):
        first = await run_investigation(self.backend, factory=factory_for(streams()))
        second = await run_investigation(self.backend, factory=factory_for(streams()))
        self.assertIsNot(first.specialists[ROLES[0]]["metadata"]["tool_calls"],
                         second.specialists[ROLES[0]]["metadata"]["tool_calls"])
        self.assertNotEqual(first.specialists[ROLES[0]]["metadata"]["invocation_id"],
                            second.specialists[ROLES[0]]["metadata"]["invocation_id"])
        data = transport_fixture()
        data["episode_id"] = "EP-North"
        backend = adapt_task02(data)
        bound = await run_investigation(backend, factory=factory_for(streams()))
        self.assertEqual(bound.chief["finding"]["episode_id"], "EP-North")
        self.assertEqual(bound.episode_id, "EP-North")

    async def test_canonical_gate_retained(self):
        from agents.backend import BackendEvidence
        from agents.tests.synthetic_backend import CONTEXT, snapshot
        backend = BackendEvidence(CONTEXT, snapshot(), observations={"pollution": []})
        result = await run_investigation(backend, factory=factory_for([ConnectionError(), ConnectionError()]))
        self.assertTrue(result.integrity["raw_observations_assessed"])
        self.assertEqual(result.integrity["observation_gates"]["pollution"]["decision"], "block")
