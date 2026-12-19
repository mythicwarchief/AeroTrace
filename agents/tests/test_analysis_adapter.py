"""Offline native Task 02 integration, using actual extra-forbid backend models."""

from datetime import timedelta
import json
import random
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

from pydantic import ValidationError

from agents.analysis_adapter import AnalysisEvidence, adapt_analysis_result, investigate_analysis
from agents.evidence_states import evidence_states
from agents.pipeline import run_complete_investigation
from agents.publication import build_canonical_report
from agents.strands_tools import compact
from agents.tests.native_analysis_fixture import native_fixture
from agents.tests.test_chief import factory_for
from agents.verifier import verify_investigation


class AnalysisAdapterTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset, cls.analysis = native_fixture(multiple=True)

    def setUp(self):
        self.d = self.dataset.model_copy(deep=True)
        self.a = self.analysis.model_copy(deep=True)

    def test_actual_models_extra_forbid_and_no_mutation(self):
        before = self.d.model_dump(), self.a.model_dump()
        b = adapt_analysis_result(self.d, self.a)
        self.assertIsInstance(b, AnalysisEvidence)
        self.assertEqual(before, (self.d.model_dump(), self.a.model_dump()))
        self.assertEqual(b.investigation_id, "inv_" + self.a.analysis_id)
        self.assertEqual(b.context().details["dataset_id"], self.d.dataset_id)
        self.assertEqual(b.context().details["analysis_id"], self.a.analysis_id)
        for model in (self.d, self.a, self.a.metrics[0], self.a.evidence[0]):
            with self.assertRaises(ValidationError):
                type(model).model_validate({**model.model_dump(), "agent_generated": True})
        with self.assertRaises(TypeError):
            adapt_analysis_result(self.d.model_dump(), self.a)

    def test_join_by_id_not_position_and_order_independence(self):
        original = adapt_analysis_result(self.d, self.a)
        random.Random(4).shuffle(self.a.metrics)
        random.Random(8).shuffle(self.a.evidence)
        shuffled = adapt_analysis_result(self.d, self.a)
        for channel in ("pollution", "meteorology", "stagnation", "fire"):
            self.assertEqual(original.channel(channel), shuffled.channel(channel))
        refs, bindings, _ = shuffled.verification_catalog({})
        for (eid, field), binding in bindings.items():
            metric = next(m for m in self.a.metrics if m.evidence_id == eid and m.metric_name == field)
            self.assertEqual((binding.value, binding.unit), (metric.value, metric.unit))
            self.assertEqual(binding.calculation_method, metric.calculation_method)
            self.assertEqual(binding.calculation_version, metric.method_version)
            self.assertIn(eid, refs)

    def test_unresolved_metric_and_conflicting_duplicates(self):
        self.a.metrics[0].evidence_id = "evidence_missing"
        with self.assertRaisesRegex(ValueError, "unresolved metric"):
            adapt_analysis_result(self.d, self.a)
        self.a = self.analysis.model_copy(deep=True)
        duplicate = self.a.evidence[0].model_copy(deep=True)
        duplicate.description = "conflict"
        self.a.evidence.append(duplicate)
        with self.assertRaisesRegex(ValueError, "conflicting evidence_id"):
            adapt_analysis_result(self.d, self.a)

    def test_identical_duplicates_collapse_without_rebinding(self):
        self.a.evidence.append(self.a.evidence[0].model_copy(deep=True))
        self.a.metrics.append(self.a.metrics[0].model_copy(deep=True))
        b = adapt_analysis_result(self.d, self.a)
        self.assertEqual(b.channel("pollution"),
                         adapt_analysis_result(self.dataset, self.analysis).channel("pollution"))
        self.assertEqual(len(b.audit()["analysis"]["evidence"]), len(self.a.evidence))

    def test_identity_and_analysis_scope_rejected(self):
        for field, value in (("dataset_id", "dataset_other"), ("region", "other"),
                             ("end_time", self.a.end_time + timedelta(hours=1))):
            with self.subTest(field=field):
                a = self.a.model_copy(update={field: value})
                with self.assertRaises(ValueError):
                    adapt_analysis_result(self.d, a)
        a = self.a.model_copy(deep=True)
        a.bbox.west += .1
        with self.assertRaises(ValueError):
            adapt_analysis_result(self.d, a)

    def test_metric_record_scope_and_value_mismatch(self):
        for change in ("time", "space", "value", "method"):
            a = self.a.model_copy(deep=True)
            m = next(m for m in a.metrics if m.value is not None)
            if change == "time":
                m.time_window.end_time += timedelta(hours=1)
            elif change == "space":
                m.spatial_scope.west = 0
            elif change == "value":
                m.value = 98765
            else:
                m.calculation_method = "wrong method"
            with self.subTest(change=change), self.assertRaises(ValueError):
                adapt_analysis_result(self.d, a)

    def test_multiple_episodes_nullable_and_explicit_binding(self):
        self.assertGreater(len(self.a.episodes), 1)
        b = adapt_analysis_result(self.d, self.a)
        self.assertIsNone(b.context().details["episode_id"])
        selected = self.a.episodes[-1].episode_id
        b = adapt_analysis_result(self.d, self.a, episode_id=selected, investigation_id="inv_bound")
        self.assertEqual(b.context().details["episode_id"], selected)
        self.assertEqual(b.context().details["time_window"]["start_time"], self.a.start_time.isoformat())
        self.assertEqual(b.audit()["analysis"]["episodes"], self.a.model_dump(mode="json")["episodes"])
        with self.assertRaises(ValueError):
            adapt_analysis_result(self.d, self.a, episode_id="episode_unknown")

    def test_not_requested_firms_five_nulls_context_not_facts(self):
        b = adapt_analysis_result(self.d, self.a)
        records = {e.evidence_id: e for e in self.a.evidence}
        fire = [m for m in self.a.metrics if records[m.evidence_id].source == "NASA FIRMS"]
        self.assertEqual(len(fire), 5)
        self.assertTrue(all(m.value is None for m in fire))
        self.assertNotIn("firms", self.d.sources_requested)
        self.assertEqual(self.d.source_status["firms"], "not_requested")
        self.assertEqual(b.channel("fire").status, "unavailable")
        self.assertEqual(b.channel("fire").details["evidence_ids"], [])
        state = evidence_states(b)
        self.assertIsNone(state.detection_count)
        self.assertIsNone(state.overlap)
        metadata = b.report_metadata()
        self.assertTrue({m.evidence_id for m in fire} <= set(metadata["context_evidence_ids"]))
        refs, bindings, _ = b.verification_catalog({})
        self.assertFalse({m.evidence_id for m in fire} & refs.keys())
        for hypothesis in metadata["hypotheses"]:
            self.assertEqual(hypothesis["outcome"], "inconclusive")
            self.assertIsNone(hypothesis["confidence"])
            self.assertEqual(hypothesis["supporting_evidence_ids"], [])
            self.assertEqual(hypothesis["contradictory_evidence_ids"], [])
        self.assertTrue(all(ep["severity"] is None for ep in metadata["episodes"]))
        self.assertEqual(len(metadata["hypotheses"]), 3)

    def test_available_zero_vs_unavailable_even_if_bad_metric_present(self):
        d, a = native_fixture(firms=True)
        d.fire_detections = []
        from ml.feature_engineering.analysis import run_deterministic_analysis
        a = run_deterministic_analysis(d)
        b = adapt_analysis_result(d, a)
        self.assertEqual(evidence_states(b).detection_count, 0)
        self.assertEqual(evidence_states(b).firms, "zero")
        # A stale numeric result cannot override the actual source selection/status.
        d.sources_requested.remove("firms")
        d.source_status["firms"] = "not_requested"
        b = adapt_analysis_result(d, a)
        self.assertIsNone(evidence_states(b).detection_count)
        self.assertEqual(b.channel("fire").details["metrics"], {})

    def test_full_native_audit_and_compact_reads(self):
        b = adapt_analysis_result(self.d, self.a)
        self.assertEqual(b.audit()["analysis"], self.a.model_dump(mode="json"))
        self.assertEqual(b.report_metadata()["data_coverage"],
                         self.a.model_dump(mode="json")["data_coverage"])
        self.assertEqual(b.report_metadata()["data_freshness"],
                         self.a.model_dump(mode="json")["data_freshness"])
        for channel in ("pollution", "meteorology", "stagnation"):
            projection = json.dumps(compact(b.channel(channel)))
            self.assertLess(len(projection), 5000)
            self.assertNotIn('"series"', projection)
            self.assertNotIn('"meteorological_observation_ids"', projection)
        # External mutation after adaptation cannot change its trusted snapshot.
        self.a.metrics[0].value = 54321
        self.d.source_status["era5"] = "failed"
        self.assertNotEqual(b.audit()["analysis"], self.a.model_dump(mode="json"))
        self.assertEqual(b.channel("meteorology").status, "partial")

    def test_missing_quality_cannot_be_positive(self):
        m = next(m for m in self.a.metrics if m.value is not None)
        next(e for e in self.a.evidence if e.evidence_id == m.evidence_id).quality.status = "missing"
        b = adapt_analysis_result(self.d, self.a)
        self.assertNotIn(m.evidence_id, b.verification_catalog({})[0])
        with self.assertRaises(ValueError):
            b.validate_finding(dict(investigation_id=b.investigation_id, agent_id="atmospheric_dynamics",
                hypothesis="Synthetic hypothesis", supporting_evidence_ids=[m.evidence_id],
                contradictory_evidence_ids=[], reasoning="Synthetic reasoning.",
                uncertainty="Synthetic uncertainty.", missing_evidence=[], conclusion="Synthetic conclusion.",
                outcome="inconclusive"))


class NativePipelineTests(IsolatedAsyncioTestCase):
    async def test_complete_scripted_sdk_pipeline_native_evidence(self):
        d, a = native_fixture()
        b = adapt_analysis_result(d, a)
        pm = b.channel("pollution").details["evidence_ids"][0]
        met = b.channel("meteorology").details["evidence_ids"][0]
        stag = b.channel("stagnation").details["evidence_ids"][0]
        def specialist(role, refs, gaps, conclusion):
            return json.dumps(dict(investigation_id=b.investigation_id, agent_id=role,
                hypothesis="The mechanism remains unresolved.", supporting_evidence_ids=refs,
                contradictory_evidence_ids=[], reasoning="Atmospheric mixing warrants further investigation.",
                uncertainty="Reanalysis and missing evidence limit interpretation.",
                missing_evidence=gaps, conclusion=conclusion, outcome="inconclusive"))
        from agents.tests.test_chief import chief_draft
        chief = json.loads(chief_draft())
        chief["atmospheric"]["supporting_evidence_ids"] = [pm, met, stag]
        chief["transport"]["supporting_evidence_ids"] = [pm, met]
        result = await run_complete_investigation(b, synthetic=True, factory=factory_for([
            [("get_stagnation_analysis", {})],
            specialist("atmospheric_dynamics", [pm, met, stag], ["PM2.5 trend"],
                       "Atmospheric dispersion remains unresolved with missing trend context."),
            [("get_meteorological_analysis", {})],
            specialist("regional_transport_source_evidence", [pm, met],
                       ["PM2.5 trend", "FIRMS", "temporal overlap", "trajectory"],
                       "Regional transport remains unresolved; FIRMS count is unknown and trajectories are unavailable."),
            [("get_data_quality", {})], json.dumps(chief)]))
        self.assertEqual(result.draft.execution_status, "completed", result.draft.model_dump_json())
        self.assertEqual(result.draft.metadata["model_calls"], 6)
        self.assertEqual(len(result.verification.review_required_claim_ids), 5)
        self.assertEqual(result.verification.rejected_claim_ids, [])
        self.assertTrue(all(c.origin == "backend_snapshot" for c in result.report.claims))
        self.assertEqual(len(result.report.integrity["backend_analysis"]["hypotheses"]), 3)
        from agents.reporting import generate_report
        altered = result.draft.model_copy(deep=True)
        altered.chief["finding"]["conclusion"] = "Agricultural burning caused 80% of the pollution."
        verification = verify_investigation(altered, b)
        self.assertIn("claim_chief_summary", verification.rejected_claim_ids)
        report = generate_report(altered, verification, b, synthetic=True)
        self.assertNotIn("Agricultural burning", report.model_dump_json())

    async def test_native_pipeline_failure_is_offline_and_preserves_audit(self):
        d, a = native_fixture()
        before = d.model_dump(), a.model_dump()
        with patch("ml.feature_engineering.analysis.run_deterministic_analysis",
                   side_effect=AssertionError("must not rerun")):
            result = await investigate_analysis(d, a, synthetic=True,
                factory=factory_for([ConnectionError(), ConnectionError()]))
        self.assertEqual(before, (d.model_dump(), a.model_dump()))
        self.assertEqual(result.backend_audit["analysis"], a.model_dump(mode="json"))
        self.assertEqual(result.report.mode, "deterministic_fallback")
        self.assertIsNone(result.report.episode_id)
        self.assertIsNone(result.report.evidence_states.detection_count)
        self.assertIsNone(result.report.evidence_states.overlap)
        self.assertTrue(result.report.claims)
        ids = {e.evidence_id for e in a.evidence if e.quality.status == "valid"}
        for c in result.report.claims:
            self.assertEqual(c.status, "verified")
            self.assertTrue(set(c.evidence_ids) <= ids)
        self.assertEqual(result.report.integrity["backend_analysis"]["hypotheses"],
                         a.model_dump(mode="json")["hypothesis_evidence_summaries"])
        self.assertEqual(build_canonical_report(result.report).status, "blocked")
        # Reverification consumes the same native snapshot, not new scientific calculations.
        self.assertEqual(verify_investigation(result.draft, adapt_analysis_result(d, a),
                         checked_at=result.verification.checked_at), result.verification)

    async def test_saved_model_loading_and_reproducibility_without_inference(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from agents.real_analysis import load_inputs, reproduce, summarize
        d, a = native_fixture()
        with TemporaryDirectory() as tmp:
            dp, ap = Path(tmp) / "dataset.json", Path(tmp) / "analysis.json"
            dp.write_text(d.model_dump_json(), encoding="utf-8")
            ap.write_text(a.model_dump_json(), encoding="utf-8")
            loaded_d, loaded_a = load_inputs(dp, ap)
            self.assertEqual((loaded_d, loaded_a), (d, a))
            before = dp.read_bytes(), ap.read_bytes()
            self.assertTrue(reproduce(loaded_d, loaded_a))
            self.assertEqual((dp.read_bytes(), ap.read_bytes()), before)
            self.assertEqual(summarize(d, a)["null_firms_metrics"], 5)
