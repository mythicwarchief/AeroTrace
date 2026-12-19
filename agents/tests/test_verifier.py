"""Independent expected values and corruptions for deterministic verification."""

import asyncio
from datetime import UTC, datetime
from unittest import TestCase

from agents.chief import ROLES
from agents.orchestrator import run_investigation
from agents.task02_adapter import adapt_task02
from agents.tests.synthetic_transport import transport_fixture
from agents.tests.test_chief import factory_for
from agents.tests.test_orchestrator import streams
from agents.tests.test_transport import draft as transport_draft, simulate
from agents.verifier import FactClaim, MetricBinding, verify_investigation

NOW = datetime(2026, 12, 18, tzinfo=UTC)


class VerifierTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = adapt_task02(transport_fixture())
        cls.complete = asyncio.run(run_investigation(cls.backend, factory=factory_for(streams())))

    def setUp(self):
        self.draft = self.complete.model_copy(deep=True)

    def verify(self, *claims, backend=None):
        return verify_investigation(self.draft, backend or self.backend, claims=claims, checked_at=NOW)

    def wind(self, statement="Backend reported mean_wind_speed: 1.8 m/s.", **changes):
        return FactClaim(claim_id="claim_wind", statement=statement, claim_type="model_diagnostic",
                         metric=MetricBinding(**dict(dict(
                             evidence_id="EVD-MET-001", field="mean_wind_speed", value=1.8, unit="m/s",
                             calculation_method="vector_mean_wind_speed", calculation_version="1.0.0",
                             provenance_ids=["PROV-ERA5-001"],
                             scope={"region": {"name": "Delhi-NCR", "country": "India", "bounding_box": {
                                 "south": 28.4, "west": 76.8, "north": 28.9, "east": 77.4}},
                                 "time_window": {"start": "2026-12-01T00:00:00Z",
                                                 "end": "2026-12-03T23:59:59Z", "timezone": "UTC"},
                                 "interval": "[start, end)"}
                         ), **changes)))

    def test_binding_is_exact_and_deterministic(self):
        report = self.verify(self.wind())
        self.assertIn("claim_wind", report.accepted_claim_ids)
        self.assertEqual(report, self.verify(self.wind()))
        self.assertEqual(report.status, "review_required")
        self.assertEqual(len(report.review_required_claim_ids), 5)

    def test_binding_tampering(self):
        for changes in (dict(value=1.9), dict(unit="km/h"), dict(calculation_version="2"),
                        dict(calculation_method="invented"), dict(provenance_ids=["PROV-fake"]),
                        dict(scope={}), dict(evidence_id="EVD-fake")):
            self.assertIn("claim_wind", self.verify(self.wind(**changes)).rejected_claim_ids)

    def test_free_text_not_certified(self):
        report = self.verify(self.wind(statement="Weak winds reduced dispersion."))
        self.assertIn("claim_wind", report.review_required_claim_ids)
        self.assertNotIn("claim_wind", report.accepted_claim_ids)
        with self.assertRaisesRegex(ValueError, "duplicate_claim_id"):
            self.verify(self.wind(), self.wind())

    def test_foreign_identity_and_geographic_context(self):
        self.draft.investigation_id = "INV-other"
        with self.assertRaisesRegex(ValueError, "draft_context_mismatch"):
            self.verify()
        self.draft = self.complete.model_copy(deep=True)
        self.draft.context["details"]["region"]["name"] = "Another region"
        with self.assertRaisesRegex(ValueError, "draft_context_mismatch"):
            self.verify()

    def test_quarantined_and_scope_incompatible_metrics_not_certified(self):
        for case, mutate in (
            ("region", lambda data: None),
            ("time", lambda data: None),
            ("standard", lambda data: data["meteorological_analysis"].update(provenance_ref="PROV-unknown")),
        ):
            data = transport_fixture(case)
            mutate(data)
            report = self.verify(self.wind(), backend=adapt_task02(data, strict=False))
            self.assertIn("claim_wind", report.rejected_claim_ids)
            self.assertNotIn("EVD-MET-001", {item.evidence_id for item in report.evidence})

    def test_chief_reuse_ledger_must_match(self):
        self.draft.chief["metadata"]["reused_evidence"][0]["invocation_id"] = "foreign"
        report = self.verify()
        self.assertIn("claim_chief_summary", report.rejected_claim_ids)
        self.assertIn("invalid_reused_evidence", report.claims[2].reasons)

    def test_all_narrative_surfaces_are_checked(self):
        for text, code in (
            ("ERA5 is a station measurement.", "reanalysis_misclassified"),
            ("Fires caused the pollution.", "unsupported_attribution"),
            ("Agricultural burning contributed 80%.", "unsupported_attribution"),
            ("Wind speed was 23 m/s.", "unmatched_numeric_literal_or_reference"),
            ("Missing trajectories rule out transport.", "missing_pathway_is_not_counterevidence"),
            ("Independent evidence confirms both hypotheses.", "shared_sources_counted_independently"),
        ):
            self.draft.chief["finding"]["conclusion"] = text
            claim = next(c for c in self.verify().claims if c.claim_id == "claim_chief_summary")
            self.assertEqual(claim.status, "failed", text)
            self.assertIn(code, claim.reasons)
            self.assertIn(text, claim.statement)

    def test_confidence_and_dependent_summary(self):
        self.draft.specialists[ROLES[0]]["finding"]["confidence"] = 0.8
        self.draft.specialists[ROLES[0]]["finding"]["conclusion"] = "Stagnation caused the pollution."
        report = self.verify()
        self.assertIn("uncalibrated_confidence", report.claims[0].reasons)
        summary = next(c for c in report.claims if c.claim_id == "claim_chief_summary")
        self.assertIn("dependent_specialist_claim_rejected", summary.reasons)

    def test_contradictions_preserved_even_if_omitted_in_draft(self):
        report = self.verify(backend=adapt_task02(transport_fixture("contradictory")))
        self.assertEqual(report.opposing_evidence[ROLES[1]], ["EVD-PATH-SYNTHETIC"])
        self.assertIn("material_contradiction_omitted", report.claims[1].reasons)
        data = transport_fixture()
        data["pm25_analysis"]["trend"]["direction"] = "decreasing"
        report = self.verify(backend=adapt_task02(data))
        self.assertIn("EVD-PM25-001", report.opposing_evidence[ROLES[0]])

    def test_zero_unknown_and_false_are_not_equivalent(self):
        self.draft.chief["finding"]["conclusion"] = "No temporal overlap was identified. Zero fire detections were recorded."
        missing = self.verify(backend=adapt_task02(transport_fixture("no_firms")))
        zero = self.verify(backend=adapt_task02(transport_fixture("zero")))
        self.assertIsNone(missing.evidence_states.detection_count)
        self.assertIsNone(missing.evidence_states.overlap)
        self.assertEqual(zero.evidence_states.detection_count, 0)
        self.assertIs(zero.evidence_states.overlap, False)
        missing_summary = next(c for c in missing.claims if c.claim_id == "claim_chief_summary")
        self.assertIn("detection_count_conflict", missing_summary.reasons)

    def test_transport_recovers_once_from_bad_empty_tool_arguments(self):
        selection = [("get_fire_analysis", {"invented": "INV-fake"})]
        result = simulate(transport_draft(), selection=selection)
        meta = result["metadata"]
        self.assertIsNone(result["error"])
        self.assertEqual(meta["selection_recoveries"], 1)
        self.assertEqual(meta["repairs"], 1)
        self.assertEqual(meta["model_calls"], 2)
        self.assertEqual(meta["tool_calls"][0]["status"], "invalid_arguments")
        self.assertEqual(meta["tool_calls"][0]["origin"], "model")
        self.assertNotIn("evidence_ids", meta["tool_calls"][0])
        self.assertTrue(all(c["origin"] == "application" for c in meta["tool_calls"][1:]))
        self.assertEqual(simulate(transport_draft(), selection=selection, max_repairs=0)["error"], "invalid_arguments")
        self.assertEqual(simulate("{", selection=selection)["error"], "validation_failed")
