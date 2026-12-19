"""Phase 10 canonical report mapping: facts only, no invented public fields."""

from copy import deepcopy
from datetime import UTC, datetime
from unittest import TestCase

from agents.common import Coverage, Freshness
from agents.contracts import Evidence, Hypothesis
from agents.publication import CanonicalInputs, build_canonical_report
from agents.reporting import EvidenceReference, InvestigationReportDraft, ReportVerification
from agents.evidence_states import EvidenceStates
from agents.tests import synthetic as s
from agents.verifier import ClaimCheck, MetricBinding

NOW = datetime(2026, 12, 18, tzinfo=UTC)


def canonical_evidence(value=1.8):
    raw = deepcopy(s.EVIDENCE)
    raw["evidence_id"] = "evidence_test"
    raw["structured_values"] = [dict(s.VALUE, field="mean_wind_speed", value=value, unit="m/s")]
    raw["claim_ids"] = []
    return Evidence.model_validate(raw)


def canonical_hypothesis(**changes):
    raw = deepcopy(s.HYPOTHESIS)
    raw.pop("explanation", None)
    raw.update(
        reasoning="Reviewed synthetic hypothesis.", claim_ids=[],
        supporting_evidence_ids=["evidence_test"],
        evidence_strength_methodology="reviewed_rubric_v1",
    )
    raw.update(changes)
    return Hypothesis.model_validate(raw)


def internal_report(*, review=(), rejected=(), status="passed", metric=None):
    metric = metric or MetricBinding(
        evidence_id="evidence_test", field="mean_wind_speed", value=1.8, unit="m/s",
        calculation_method="synthetic_identity", calculation_version="test",
        provenance_ids=["PROV-TEST-001"], scope={})
    if status != "failed":
        status = "review_required" if review else "passed_with_rejections" if rejected else status
    report = InvestigationReportDraft(
        investigation_id="inv_test", episode_id="episode_test", synthetic=True,
        mode="qualified", execution_status="completed", execution_error=None, scope={},
        summary="Backend fact passed exact matching; model interpretations withheld.", conclusion="Attribution remains unresolved.",
        integrity={}, findings=[], hypotheses={},
        claims=[ClaimCheck(
            claim_id="claim_backend_1",
            statement="Backend reported mean_wind_speed: 1.8 m/s.",
            claim_type="model_diagnostic", origin="backend_snapshot", status="verified",
            evidence_ids=["evidence_test"], reasons=[], metric=metric)],
        evidence=[EvidenceReference(
            evidence_id="evidence_test", channel="meteorology", evidence_type="meteorological_observation",
            source_category="reanalysis", status="available", scope={}, provenance_ids=["PROV-TEST-001"],
            provenance=[{"dataset": "Synthetic reanalysis"}], retrieved_by=["regional_transport_source_evidence"])],
        supporting_evidence=[], contradictory_evidence=[], shared_dependencies={}, missing_evidence=[],
        evidence_states=EvidenceStates(
            firms="unknown", detection_count=None, overlap=None,
            trajectory_available=False, pm25_trend=None),
        uncertainties=[], limitations=[],
        verification=ReportVerification(
            status=status, verifier_version="snapshot-verifier-v1", checked_at=NOW,
            accepted_claim_ids=["claim_backend_1"], rejected_claim_ids=list(rejected),
            review_required_claim_ids=list(review), issues={}),
        execution_metadata={},
    )
    return report


def inputs(**changes):
    values = dict(
        investigation_id="inv_test", episode_id="episode_test",
        coverage=Coverage.model_validate(s.PUBLISHED["data_coverage"]),
        freshness=Freshness.model_validate(s.PUBLISHED["data_freshness"]),
        evidence=[canonical_evidence()], hypotheses=[canonical_hypothesis()],
        generated_at=NOW, data_sources=["Synthetic"], observed_conditions=[],
        claim_links={}, rubric_approved=True,
    )
    values.update(changes)
    return CanonicalInputs(**values)


class PublicationTests(TestCase):
    def codes(self, publication):
        return {issue.code for issue in publication.diagnostics}

    def test_blocked_without_canonical_inputs_preserves_internal_report(self):
        internal = internal_report()
        publication = build_canonical_report(internal)
        self.assertEqual(publication.status, "blocked")
        self.assertIsNone(publication.report)
        self.assertEqual(publication.evidence, [])
        self.assertTrue({
            "canonical_evidence_missing", "canonical_hypotheses_missing",
            "data_coverage_missing", "data_freshness_missing",
            "evidence_strength_rubric_unapproved",
        } <= self.codes(publication))
        self.assertEqual(internal.claims[0].claim_id, "claim_backend_1")

    def test_ready_mapping_preserves_ids_facts_and_null_confidence(self):
        publication = build_canonical_report(internal_report(), inputs=inputs())
        self.assertEqual(publication.status, "ready")
        self.assertEqual(publication.diagnostics, [])
        report = publication.report
        self.assertEqual(report.investigation_id, "inv_test")
        self.assertEqual(report.episode_id, "episode_test")
        claim = report.claims[0]
        self.assertEqual(claim.claim_id, "claim_backend_1")
        self.assertEqual(claim.evidence_ids, ["evidence_test"])
        self.assertEqual(claim.numeric_facts[0].value, 1.8)
        self.assertEqual(claim.numeric_facts[0].unit, "m/s")
        self.assertEqual(claim.numeric_facts[0].field, "mean_wind_speed")
        self.assertEqual(claim.numeric_facts[0].evidence_id, "evidence_test")
        self.assertEqual(claim.verification.status, "verified")
        self.assertEqual(report.hypotheses[0].confidence, None)
        self.assertEqual(report.hypotheses[0].confidence_calibration, None)
        self.assertEqual(report.hypotheses[0].evidence_strength, "low")
        self.assertEqual(publication.evidence[0].claim_ids, ["claim_backend_1"])
        self.assertEqual(report.supporting_evidence, ["evidence_test"])
        self.assertEqual(report.verification.status, "passed")
        self.assertNotIn("EVD-", report.model_dump_json())

    def test_rejected_claims_not_reintroduced(self):
        publication = build_canonical_report(
            internal_report(rejected=["claim_rejected"]), inputs=inputs())
        self.assertEqual(publication.status, "ready")
        report = publication.report
        self.assertEqual([claim.claim_id for claim in report.claims], ["claim_backend_1"])
        self.assertEqual(report.verification.status, "passed_with_rejections")
        self.assertEqual(report.verification.rejected_claim_ids, ["claim_rejected"])
        self.assertNotIn("claim_rejected", [claim.claim_id for claim in report.claims])

    def test_review_required_and_failed_verification_block(self):
        review = build_canonical_report(
            internal_report(review=["claim_narrative"]), inputs=inputs())
        self.assertEqual(review.status, "blocked")
        self.assertIn("review_required_claims", self.codes(review))
        failed = build_canonical_report(
            internal_report(rejected=["claim_bad"], status="failed"), inputs=inputs())
        self.assertEqual(failed.status, "blocked")
        self.assertIn("verification_failed", self.codes(failed))

    def test_internal_review_required_status_blocks_even_without_review_ids(self):
        publication = build_canonical_report(
            internal_report(status="review_required"), inputs=inputs())
        self.assertEqual(publication.status, "blocked")
        self.assertIn("verification_requires_review", self.codes(publication))

    def test_rubric_approval_and_placeholder_are_explicit(self):
        unapproved = build_canonical_report(internal_report(), inputs=inputs(rubric_approved=False))
        self.assertEqual(unapproved.status, "blocked")
        self.assertIn("evidence_strength_rubric_unapproved", self.codes(unapproved))
        placeholder = build_canonical_report(
            internal_report(),
            inputs=inputs(hypotheses=[canonical_hypothesis(evidence_strength_methodology="heuristic_rubric_v1")]))
        self.assertEqual(placeholder.status, "blocked")
        self.assertIn("evidence_strength_rubric_placeholder", self.codes(placeholder))

    def test_hypothesis_claim_links_must_be_reciprocal(self):
        linked = build_canonical_report(
            internal_report(),
            inputs=inputs(
                hypotheses=[canonical_hypothesis(claim_ids=["claim_backend_1"])],
                claim_links={"claim_backend_1": "hyp_test"}))
        self.assertEqual(linked.status, "ready")
        self.assertEqual(linked.report.claims[0].hypothesis_id, "hyp_test")
        self.assertEqual(linked.report.claims[0].relation_to_hypothesis, "context")
        missing = build_canonical_report(
            internal_report(), inputs=inputs(hypotheses=[canonical_hypothesis(claim_ids=["claim_backend_1"])]))
        self.assertEqual(missing.status, "blocked")
        self.assertIn("reciprocal_hypothesis_claim_links", self.codes(missing))
        unknown = build_canonical_report(
            internal_report(), inputs=inputs(claim_links={"claim_backend_1": "hyp_missing"}))
        self.assertEqual(unknown.status, "blocked")
        self.assertIn("unknown_claim_hypothesis", self.codes(unknown))

    def test_missing_or_mismatched_evidence_and_identity_block(self):
        wrong_value = build_canonical_report(
            internal_report(), inputs=inputs(evidence=[canonical_evidence(value=1.9)]))
        self.assertEqual(wrong_value.status, "blocked")
        self.assertIn("canonical_numeric_fact_missing", self.codes(wrong_value))
        unknown_ref = build_canonical_report(
            internal_report(),
            inputs=inputs(hypotheses=[canonical_hypothesis(supporting_evidence_ids=["evidence_unknown"])]))
        self.assertEqual(unknown_ref.status, "blocked")
        self.assertIn("unknown_hypothesis_evidence", self.codes(unknown_ref))
        wrong_id = build_canonical_report(internal_report(), inputs=inputs(investigation_id="inv_other"))
        self.assertEqual(wrong_id.status, "blocked")
        self.assertIn("investigation_identity_mismatch", self.codes(wrong_id))
        wrong_episode = build_canonical_report(internal_report(), inputs=inputs(episode_id="episode_other"))
        self.assertEqual(wrong_episode.status, "blocked")
        self.assertIn("episode_identity_mismatch", self.codes(wrong_episode))
        invalid = build_canonical_report(internal_report(), inputs={})
        self.assertEqual(invalid.status, "blocked")
        self.assertEqual(invalid.diagnostics[0].code, "canonical_inputs_invalid")

    def test_non_numeric_facts_are_not_recast_as_numeric(self):
        boolean = MetricBinding(
            evidence_id="evidence_test", field="overlap_detected", value=True,
            calculation_method="synthetic_identity", calculation_version="test",
            provenance_ids=["PROV-TEST-001"], scope={})
        publication = build_canonical_report(internal_report(metric=boolean), inputs=inputs())
        self.assertEqual(publication.status, "blocked")
        self.assertIn("non_numeric_fact_not_canonical", self.codes(publication))
