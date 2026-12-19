"""Phase 10 backend payload boundary, lifecycle and isolation tests (all synthetic)."""

import asyncio
import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from agents.backend_integration import BackendInvestigationResult, investigate_backend_payload
from agents.execution import InvestigationLimits, current_budget
from agents.provider import LocalConfig
from agents.reporting import InvestigationReportDraft
from agents.task02_adapter import InvestigationAnalysis
from agents.tests.synthetic_transport import transport_fixture
from agents.tests.test_chief import factory_for
from agents.tests.test_orchestrator import streams
from agents.tests.test_phase3 import Script


class SlowScript(Script):
    async def stream(self, *args, **kwargs):
        await asyncio.sleep(1)
        if False:
            yield None


class BackendIntegrationTests(IsolatedAsyncioTestCase):
    async def test_valid_payload_runs_once_and_returns_structured_result(self):
        seen = []
        inner = factory_for(streams())

        def factory(config, schema):
            seen.append(1)
            return inner(config, schema)

        outcome = await investigate_backend_payload(
            transport_fixture(), factory=factory, synthetic=True)
        self.assertIsInstance(outcome, BackendInvestigationResult)
        self.assertTrue(outcome.accepted)
        self.assertEqual(outcome.diagnostics, [])
        self.assertEqual(outcome.execution_status, "completed")
        self.assertEqual(outcome.investigation_id, "INV-DEMO-001")
        self.assertIsNone(outcome.episode_id)
        self.assertTrue(outcome.synthetic)
        self.assertEqual(len(seen), 6)
        self.assertIsInstance(outcome.result.report, InvestigationReportDraft)
        self.assertEqual(outcome.result.report.schema_version, "internal-report-v1")
        self.assertEqual(len(outcome.result.report.claims), 21)
        self.assertEqual(outcome.result.draft.metadata["model_calls"], 6)
        self.assertEqual(outcome.result.draft.metadata["tool_calls"], 17)

    async def test_validated_model_payload_is_accepted(self):
        payload = InvestigationAnalysis.model_validate(transport_fixture())
        outcome = await investigate_backend_payload(
            payload, factory=factory_for(streams()), synthetic=True)
        self.assertTrue(outcome.accepted)
        self.assertEqual(outcome.execution_status, "completed")
        self.assertTrue(outcome.result.report.synthetic)

    async def test_nullable_and_bound_episode_identity(self):
        outcome = await investigate_backend_payload(
            transport_fixture(), factory=factory_for(streams()))
        self.assertIsNone(outcome.episode_id)
        payload = transport_fixture()
        payload["episode_id"] = "EP-North"
        outcome = await investigate_backend_payload(payload, factory=factory_for(streams()))
        self.assertEqual(outcome.episode_id, "EP-North")
        self.assertEqual(outcome.result.report.episode_id, "EP-North")
        bad = await investigate_backend_payload(payload, factory=lambda *_: self.fail("no inference"),
                                                episode_id="EP-Other")
        self.assertFalse(bad.accepted)
        self.assertEqual(bad.execution_status, "rejected")
        self.assertEqual(bad.diagnostics[0].code, "payload_rejected")
        self.assertIsNone(bad.result)

    async def test_unsupported_schema_and_broken_references_rejected_without_inference(self):
        bad_version = transport_fixture()
        bad_version["schema_version"] = "2.0"
        outcome = await investigate_backend_payload(
            bad_version, factory=lambda *_: self.fail("no inference"))
        self.assertFalse(outcome.accepted)
        self.assertIn("payload_schema_error", {item.code for item in outcome.diagnostics})
        missing_provenance = transport_fixture()
        missing_provenance["provenance_registry"].pop(0)
        outcome = await investigate_backend_payload(
            missing_provenance, factory=lambda *_: self.fail("no inference"))
        self.assertFalse(outcome.accepted)
        self.assertIn("task02_missing_provenance", {item.code for item in outcome.diagnostics})
        self.assertTrue(all(item.reference for item in outcome.diagnostics))

    async def test_identity_binding_and_diagnostic_redaction(self):
        payload = transport_fixture()
        payload["analysis_metadata"] = "SECRET_TOKEN_VALUE"
        outcome = await investigate_backend_payload(
            payload, factory=lambda *_: self.fail("no inference"))
        self.assertFalse(outcome.accepted)
        serialized = outcome.model_dump_json()
        self.assertNotIn("SECRET_TOKEN_VALUE", serialized)
        payload = transport_fixture()
        outcome = await investigate_backend_payload(
            payload, factory=lambda *_: self.fail("no inference"),
            investigation_id="INV-Other")
        self.assertFalse(outcome.accepted)
        self.assertEqual(outcome.diagnostics[0].code, "payload_rejected")

    async def test_partial_and_failed_workflows_return_structured_reports(self):
        outcome = await investigate_backend_payload(
            transport_fixture(), synthetic=True,
            factory=factory_for([ConnectionError(), ConnectionError()]))
        self.assertTrue(outcome.accepted)
        self.assertEqual(outcome.execution_status, "failed")
        self.assertEqual(outcome.result.report.mode, "deterministic_fallback")
        self.assertEqual(outcome.result.report.execution_error, "insufficient_specialist_findings")
        self.assertTrue(outcome.result.report.claims)

    async def test_unavailable_source_stays_unknown_not_zero(self):
        outcome = await investigate_backend_payload(
            transport_fixture("no_firms"), synthetic=True,
            factory=factory_for([ConnectionError(), ConnectionError()]))
        self.assertTrue(outcome.accepted)
        states = outcome.result.report.evidence_states
        self.assertIsNone(states.detection_count)
        self.assertIsNone(states.overlap)
        self.assertIn("FIRMS detection count unknown.", outcome.result.report.missing_evidence)

    async def test_confirmed_zero_and_unavailable_firms_remain_distinct(self):
        zero = await investigate_backend_payload(
            transport_fixture("zero"), synthetic=True,
            factory=factory_for([ConnectionError(), ConnectionError()]))
        unavailable = await investigate_backend_payload(
            transport_fixture("no_firms"), synthetic=True,
            factory=factory_for([ConnectionError(), ConnectionError()]))
        self.assertEqual(zero.result.report.evidence_states.firms, "zero")
        self.assertEqual(zero.result.report.evidence_states.detection_count, 0)
        self.assertIs(zero.result.report.evidence_states.overlap, False)
        self.assertEqual(unavailable.result.report.evidence_states.firms, "unknown")
        self.assertIsNone(unavailable.result.report.evidence_states.detection_count)
        self.assertIsNone(unavailable.result.report.evidence_states.overlap)

    async def test_deadline_returns_incomplete_with_fallback_report(self):
        outcome = await investigate_backend_payload(
            transport_fixture(), synthetic=True,
            config=LocalConfig(),
            factory=lambda config, schema: SlowScript(host=config.host, model_id=config.model_id),
            limits=InvestigationLimits(deadline_seconds=0.02))
        self.assertTrue(outcome.accepted)
        self.assertEqual(outcome.execution_status, "incomplete")
        self.assertEqual(outcome.result.draft.error, "investigation_deadline_exhausted")
        self.assertEqual(outcome.result.report.mode, "deterministic_fallback")
        self.assertIsNone(current_budget.get())

    async def test_cancellation_propagates_with_partial_draft(self):
        entered = asyncio.Event()

        async def slow(*args, **kwargs):
            entered.set()
            await asyncio.Event().wait()

        with patch("agents.orchestrator.investigate_transport", new=slow):
            task = asyncio.create_task(investigate_backend_payload(
                transport_fixture(), factory=factory_for(streams())))
            await entered.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError) as caught:
                await task
        partial = caught.exception.backend_investigation
        self.assertIsInstance(partial, BackendInvestigationResult)
        self.assertTrue(partial.accepted)
        self.assertEqual(partial.execution_status, "cancelled")
        self.assertEqual(partial.draft.execution_status, "cancelled")
        self.assertIsNone(partial.result)
        self.assertIsNone(current_budget.get())

    async def test_concurrent_requests_have_isolated_identity_and_state(self):
        first = transport_fixture()
        first["investigation_id"] = "INV-A"
        second = transport_fixture()
        second["investigation_id"] = "INV-B"
        second["episode_id"] = "EP-B"
        left, right = await asyncio.gather(
            investigate_backend_payload(first, factory=factory_for(streams()), synthetic=True),
            investigate_backend_payload(second, factory=factory_for(streams()), synthetic=True),
        )
        self.assertEqual(left.investigation_id, "INV-A")
        self.assertEqual(right.investigation_id, "INV-B")
        self.assertIsNone(left.episode_id)
        self.assertEqual(right.episode_id, "EP-B")
        self.assertNotEqual(left.result.draft.specialists["atmospheric_dynamics"]["metadata"]["invocation_id"],
                            right.result.draft.specialists["atmospheric_dynamics"]["metadata"]["invocation_id"])
        self.assertEqual(left.result.draft.investigation_id, "INV-A")
        self.assertEqual(right.result.draft.investigation_id, "INV-B")
        self.assertEqual(left.result.report.investigation_id, "INV-A")
        self.assertEqual(right.result.report.investigation_id, "INV-B")
        self.assertIsNone(current_budget.get())
        self.assertEqual(json.loads(left.model_dump_json())["schema_version"], "backend-integration-v1")
