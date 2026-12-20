"""Publication allowlist, deterministic fallback and single-run pipeline."""

import asyncio
import json
from datetime import UTC, datetime
from unittest import TestCase
from unittest.mock import patch

from agents.chief import ROLES
from agents.orchestrator import run_investigation
from agents.pipeline import CompleteInvestigation, run_complete_investigation
from agents.reporting import InvestigationReportDraft, generate_report, render_markdown
from agents.task02_adapter import adapt_task02
from agents.tests.synthetic_transport import transport_fixture
from agents.tests.test_chief import chief_draft, factory_for
from agents.tests.test_orchestrator import streams
from agents.tests.test_transport import draft
from agents.verifier import verify_investigation

NOW = datetime(2026, 12, 18, tzinfo=UTC)


class ReportingTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = adapt_task02(transport_fixture())
        cls.complete = asyncio.run(run_investigation(cls.backend, factory=factory_for(streams())))

    def setUp(self):
        self.draft = self.complete.model_copy(deep=True)

    def report(self, backend=None):
        backend = backend or self.backend
        return generate_report(self.draft, verify_investigation(self.draft, backend, checked_at=NOW), backend)

    def test_internal_report_exact_facts_and_qualified_hypotheses(self):
        report = self.report()
        self.assertEqual(report.mode, "qualified")
        self.assertEqual(report.publication_status, "internal_only")
        self.assertIsNone(report.episode_id)
        self.assertFalse(report.synthetic)
        self.assertTrue(all(h.confidence is None and h.evidence_strength is None and h.outcome == "inconclusive"
                            for h in report.hypotheses.values()))
        mean = next(c for c in report.claims if c.metric.field == "mean_pm25")
        self.assertEqual(mean.statement, "Backend reported mean_pm25: 142.5 ug/m3.")
        self.assertEqual(mean.evidence_ids, ["EVD-PM25-001"])
        self.assertEqual(mean.status, "verified")
        self.assertEqual(InvestigationReportDraft.model_validate_json(report.model_dump_json()), report)
        md = render_markdown(report)
        self.assertIn("`EVD-PM25-001`", md)
        self.assertIn("142&#46;5 ug/m3", md)
        self.assertIn("## Missing evidence and limitations", md)

    def test_rejected_conclusion_and_unverified_numbers_never_render(self):
        marker = "Fires caused 999999% of pollution. <script>bad()</script>"
        self.draft.chief["finding"]["conclusion"] = marker
        self.draft.chief["finding"]["agreements"] = ["<iframe src=x>unverified narrative</iframe>"]
        report = self.report()
        self.assertIn("claim_chief_summary", report.verification.rejected_claim_ids)
        for output in (report.model_dump_json(), render_markdown(report)):
            for text in ("999999", "bad()", "unverified narrative"):
                self.assertNotIn(text, output)
        self.assertEqual(report.conclusion, "Attribution remains unresolved; the displayed facts do not establish a contribution.")

    def test_stale_or_forged_verification_is_rejected(self):
        verification = verify_investigation(self.draft, self.backend, checked_at=NOW)
        self.draft.chief["finding"]["conclusion"] = "Fires caused pollution."
        with self.assertRaisesRegex(ValueError, "verification_does_not_match"):
            generate_report(self.draft, verification, self.backend)
        verification = verify_investigation(self.draft, self.backend, checked_at=NOW)
        verification.status = "passed"
        with self.assertRaisesRegex(ValueError, "verification_does_not_match"):
            generate_report(self.draft, verification, self.backend)

    def test_all_model_assertions_rejected_uses_fallback(self):
        for result in self.draft.specialists.values():
            result["finding"]["conclusion"] = "Fires caused pollution."
        report = self.report()
        self.assertEqual(report.mode, "deterministic_fallback")
        self.assertTrue(report.claims)
        self.assertEqual(len(report.verification.rejected_claim_ids), 5)

    def test_provider_failure_fallback_keeps_authoritative_facts(self):
        self.draft = asyncio.run(run_investigation(
            self.backend, factory=factory_for([ConnectionError(), ConnectionError()])))
        first, second = self.report(), self.report()
        self.assertEqual(first, second)
        self.assertEqual(first.mode, "deterministic_fallback")
        self.assertEqual(first.verification.status, "passed")  # only exact backend claims, not workflow success
        self.assertEqual(first.execution_status, "failed")
        self.assertEqual(first.hypotheses, {})
        self.assertIn("connection_failed", render_markdown(first))
        self.assertTrue(first.claims)

    def test_failed_specialist_report_is_not_completed(self):
        from strands.types.exceptions import MaxTokensReachedException
        c = json.loads(chief_draft(disagreements=["Atmospheric specialist failed; interpretation is incomplete."]))
        c["atmospheric"].update(supporting_evidence_ids=[], outcome="inconclusive")
        seq = [MaxTokensReachedException("private"), [("get_fire_analysis", {})], draft(),
               [("get_data_quality", {})], json.dumps(c)]
        self.draft = asyncio.run(run_investigation(self.backend, factory=factory_for(seq)))
        report = self.report()
        self.assertEqual(report.execution_status, "incomplete")
        self.assertEqual(report.mode, "deterministic_fallback")
        self.assertEqual(report.findings[0].status, "failed")
        self.assertEqual(report.findings[0].error, "output_limit")
        self.assertIn("output_limit", render_markdown(report))
        self.assertNotIn("private", report.model_dump_json())

    def test_partial_chief_failure_preserves_specialist_stage(self):
        self.draft = asyncio.run(run_investigation(
            self.backend, factory=factory_for(streams(c="{") + ["{}"])))
        report = self.report()
        self.assertEqual(report.mode, "deterministic_fallback")
        self.assertEqual([f.status for f in report.findings], ["completed", "completed", "failed"])
        self.assertTrue(report.findings[0].qualified_claim_ids)

    def test_blocked_no_evidence(self):
        data = transport_fixture()
        for name in ("pm25", "meteorological", "stagnation", "fire", "temporal_overlap"):
            data[name + "_analysis"] = {"status": "blocked"}
        backend = adapt_task02(data)
        self.draft = asyncio.run(run_investigation(backend, factory=lambda *_: self.fail("unexpected inference")))
        report = self.report(backend)
        self.assertEqual(report.mode, "deterministic_fallback")
        self.assertEqual(report.verification.status, "failed")
        self.assertEqual(report.claims, [])
        self.assertEqual(report.evidence, [])
        self.assertEqual(report.execution_status, "blocked")

    def test_missing_vs_zero_report_and_synthetic_marker(self):
        for case, count, overlap in (("no_firms", None, None), ("zero", 0, False)):
            data = transport_fixture(case)
            data["analysis_metadata"]["synthetic"] = True
            backend = adapt_task02(data)
            self.draft = asyncio.run(run_investigation(
                backend, factory=factory_for([ConnectionError(), ConnectionError()])))
            report = self.report(backend)
            self.assertEqual(report.evidence_states.detection_count, count)
            self.assertIs(report.evidence_states.overlap, overlap)
            text = render_markdown(report)
            self.assertIn("Synthetic environmental evidence", text)
            self.assertIn("FIRMS count: " + ("0" if case == "zero" else "unknown"), text)

    def test_markdown_escapes_untrusted_backend_fields(self):
        report = self.report()
        report.scope["region"] = "<img src=x> [link](javascript:alert(1))\n# forged heading"
        text = render_markdown(report)
        self.assertNotIn("<img", text)
        self.assertNotIn("[link](", text)
        self.assertNotIn("\n# forged heading", text)

    def test_offline_pipeline_no_repeated_inference(self):
        factory = factory_for(streams())
        calls = []
        def counted(*args):
            calls.append(args)
            return factory(*args)
        result = asyncio.run(run_complete_investigation(self.backend, factory=counted, synthetic=True))
        self.assertEqual(len(calls), 6)
        self.assertEqual(result.draft.execution_status, "completed")
        self.assertEqual(result.report.execution_status, "completed")
        self.assertTrue(result.report.synthetic)
        self.assertEqual(result.draft.metadata["tool_calls"], 17)
        with patch("agents.integration.build_model", side_effect=AssertionError("no additional inference")):
            restored = CompleteInvestigation.model_validate_json(result.model_dump_json())
            self.assertEqual(render_markdown(restored.report), render_markdown(result.report))
            self.assertEqual(generate_report(restored.draft, restored.verification, self.backend, synthetic=True),
                             result.report)

    def test_selection_recovery_consumes_shared_budget(self):
        sequence = streams()
        sequence[2] = [("get_fire_analysis", {"investigation_id": "INV-wrong"})]
        result = asyncio.run(run_complete_investigation(self.backend, factory=factory_for(sequence)))
        self.assertEqual(result.report.execution_status, "completed")
        self.assertEqual(result.draft.metadata["tool_calls"], 18)
        self.assertEqual(result.draft.metadata["model_calls"], 6)
        self.assertEqual(result.draft.metadata["repairs"], 1)
        transport = result.draft.specialists[ROLES[1]]
        self.assertEqual(transport["metadata"]["selection_recoveries"], 1)
        self.assertEqual(result.verification.rejected_claim_ids, [])
