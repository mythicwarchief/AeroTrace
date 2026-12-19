"""Precomputed synthetic variations only. No actual fire or pathway observations."""

from typing import Literal

from agents.common import Contract
from agents.tests.synthetic_atmospheric import atmospheric_fixture


class SyntheticPath(Contract):
    """Local test input, not a HYSPLIT or backend wire contract."""

    compatibility: Literal["compatible", "contradictory"]

    def attach(self, data):
        ref = "EVD-PATH-SYNTHETIC"
        data["trajectory_analysis"] = dict(
            status="available", evidence_ids=[ref], coverage="partial",
            metrics={"trajectory_id": {"value": "synthetic-path"},
                     "pathway_compatibility": {"value": self.compatibility}},
            limitations=["Synthetic modeled pathway only. No source contribution estimate."])
        data["evidence_registry"].append(dict(
            evidence_id=ref, provenance_ref="PROV-PATH-SYNTHETIC", model_run_ids=["synthetic-run"],
            trajectory_ids=["synthetic-path"], description="Local synthetic pathway evidence"))
        data["provenance_registry"].append(dict(
            provenance_id="PROV-PATH-SYNTHETIC", dataset="Synthetic modeled pathway",
            provider="Local synthetic test", processing_method="precomputed", processing_version="test"))
        if self.compatibility == "contradictory":
            data["contradictions"] = {"hyp_regional_transport": [ref]}


def transport_fixture(case="standard"):
    if case == "original":
        return atmospheric_fixture("original")
    data = atmospheric_fixture(case if case in ("time", "region", "missing_pm") else "complete")
    data["episode_id"] = None
    wind = data["meteorological_analysis"]["wind"]
    wind["mean_speed"].update(calculation={"method": "vector_mean_wind_speed", "version": "1.0.0"},
                              provenance_refs=["PROV-ERA5-001"])
    overlap = data["temporal_overlap_analysis"]
    overlap["overlap_duration"]["provenance_refs"] = ["PROV-PM25-001", "PROV-FIRMS-001"]
    fire = data["fire_analysis"]
    if case in ("compatible", "contradictory"):
        SyntheticPath(compatibility=case).attach(data)
    elif case == "zero":
        fire.update(detection_count=0, nearest_detection=None)
        overlap.update(overlap_detected=False, overlapping_fire_detections=0,
                       overlap_duration={"value": 0, "unit": "hours"})
    elif case == "no_firms":
        fire.update(status="unavailable", detection_count=None, nearest_detection=None,
                    unavailability_reason="SOURCE_NOT_CONFIGURED")
        overlap.update(status="unavailable", overlap_detected=None, overlap_duration=None,
                       overlapping_fire_detections=None, unavailability_reason="FIRMS_UNAVAILABLE")
    elif case == "partial":
        fire.update(coverage="partial", warnings=["Partial synthetic fire coverage"])
    elif case == "no_wind":
        data["meteorological_analysis"].pop("wind")
    elif case == "false":
        overlap.update(overlap_detected=False, overlapping_fire_detections=0,
                       overlap_duration={"value": 0, "unit": "hours"})
    elif case == "unknown":
        overlap.update(status="unavailable", overlap_detected=None, overlap_duration=None,
                       overlapping_fire_detections=None, unavailability_reason="ASSESSMENT_UNAVAILABLE")
    elif case not in ("standard", "time", "region", "missing_pm"):
        raise ValueError("unknown synthetic scenario")
    return data
