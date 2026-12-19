"""Entirely synthetic source fixtures. No FIRMS or HYSPLIT requests."""

import unittest

from pydantic import ValidationError

from agents.tests.synthetic import OBSERVATION
from agents.tests.synthetic_tools import context, hour
from agents.tools.external import InScope, fire_detections, transport_paths
from agents.tools.legacy import LegacyRegistry as Registry


def detection(i, time=0, lat=0):
    return dict(detection_id=f"fire_{i}", source_record_id=f"synthetic_{i}",
                instrument="Synthetic", product="Synthetic", timestamp=hour(time),
                latitude=lat, longitude=0, confidence="synthetic_quality")


def fires(*rows, coverage="complete"):
    return dict(coverage=coverage, detections=list(rows), provenance=OBSERVATION["provenance"])


def trajectory():
    return dict(
        trajectory_id="traj_synthetic", model=dict(name="NOAA HYSPLIT", version="synthetic"),
        direction="backward", duration_hours=1, output_interval_minutes=60,
        vertical_motion_method="synthetic",
        start=dict(latitude=0, longitude=0, start_time=hour(5), height_agl_m=500, height_reference="AGL"),
        meteorology=dict(dataset="synthetic", source="synthetic", spatial_resolution="synthetic",
                         temporal_resolution="synthetic", archive_or_forecast="archive", model_run_time=None),
        configuration=dict(control_file="synthetic", setup_cfg="synthetic", options={}),
        request=dict(method="synthetic", endpoint="https://example.invalid", api_version="synthetic",
                     request_id="synthetic", submitted_at=hour(6), completed_at=hour(7)),
        provenance=dict(ingestion_run_id="ingest_synthetic", retrieved_at=hour(8), processing_version="test",
                        use_agreement="synthetic only",
                        raw_artifacts=[dict(name="synthetic", storage_ref="synthetic", checksum_sha256="a" * 64)]),
        points=[dict(timestamp=hour(5), latitude=0, longitude=0, height_agl_m=500, pressure_hpa=None),
                dict(timestamp=hour(4), latitude=0.5, longitude=0, height_agl_m=600, pressure_hpa=None)],
        limitations=["Synthetic trajectory; no real model output."],
    )


class FireTests(unittest.TestCase):
    def test_time_and_space_confidence_and_count(self):
        ctx = context(fires=fires(detection(2, 20), detection(1), detection(3, lat=2), detection(4, lat=1)))
        result = fire_detections(ctx, InScope())
        self.assertEqual(result.details["detection_count"], 2)
        self.assertEqual(result.details["detections"][0]["confidence"], "synthetic_quality")
        item = result.evidence[0]
        self.assertEqual(item.fire_detection_ids, ["fire_1", "fire_4"])
        self.assertEqual(item.structured_values[0].source_fire_detection_ids, ["fire_1", "fire_4"])
        self.assertEqual(item.structured_values[0].value, 2)
        self.assertIn("not unique fires", str(result.limitations))

    def test_zero_missing_unavailable_partial(self):
        zero = fire_detections(context(fires=fires(detection(1, 20))), InScope())
        self.assertEqual(zero.details["detection_count"], 0)
        self.assertEqual(zero.evidence, [])
        self.assertIn("provenance", zero.details)
        for state in ("missing", "unavailable"):
            result = fire_detections(context(fires=dict(coverage=state)), InScope())
            self.assertEqual(result.status, state)
            self.assertIsNone(result.details.get("detection_count"))
        incomplete = fire_detections(context(fires=fires(coverage="partial")), InScope())
        self.assertEqual(incomplete.status, "partial")
        self.assertIsNone(incomplete.details["detection_count"])
        positive = fire_detections(context(fires=fires(detection(1), coverage="partial")), InScope())
        self.assertEqual(positive.details["detection_count"], 1)
        self.assertEqual(positive.status, "partial")

    def test_bad_data_rejected_at_trusted_boundary(self):
        for batch in (fires(detection(1, lat=95)), fires(detection(1), detection(1)),
                      fires(detection(1, time=26)), fires(detection(1), coverage="missing"),
                      fires(dict(detection(1), confidence=None)), dict(coverage="complete"),
                      dict(coverage="complete", provenance=OBSERVATION["provenance"])):
            with self.assertRaises(ValidationError):
                context(fires=batch)


class TransportTests(unittest.TestCase):
    def test_unavailable_and_outside(self):
        self.assertEqual(transport_paths(context(), InScope()).status, "unavailable")
        path = trajectory()
        path["start"]["longitude"] = path["points"][0]["longitude"] = 110
        result = transport_paths(context(trajectories=[path]), InScope())
        self.assertEqual(result.status, "missing")
        self.assertFalse(result.evidence)

    def test_metadata_and_evidence(self):
        registry = Registry(context(trajectories=[trajectory()]))
        result = registry.execute("transport_paths", {}).result
        item = result.evidence[0]
        self.assertEqual(item.trajectory_ids, ["traj_synthetic"])
        fact = item.structured_values[0]
        self.assertEqual((fact.value, fact.unit, fact.source_trajectory_ids), (500, "m", ["traj_synthetic"]))
        path = result.details["traj_synthetic"]
        self.assertEqual(path["points"][1]["timestamp"], hour(4))
        self.assertEqual(path["start"]["height_reference"], "AGL")
        self.assertEqual(path["direction"], "backward")
        self.assertNotIn("configuration", path)
        self.assertIn("Modelled", str(result.limitations))
        self.assertEqual(registry.execute("retrieve_evidence", {}).result.evidence, [item])

    def test_invalid_trajectory(self):
        for change in (dict(timestamp=hour(6)), dict(timestamp=hour(3)), dict(longitude=200)):
            path = trajectory()
            path["points"][1].update(change)
            with self.assertRaises(ValidationError):
                context(trajectories=[path])
        with self.assertRaises(ValidationError):
            context(trajectories=[dict(trajectory(), configuration={})])

    def test_incomplete_path_carries_limitations(self):
        path = trajectory()
        path["points"].pop()
        result = transport_paths(context(trajectories=[path]), InScope())
        self.assertEqual(result.status, "partial")
        self.assertIn("cadence", str(result.evidence[0].limitations))

    def test_disabled_channels(self):
        ctx = context(trajectories=[trajectory()], fires=fires(detection(1)),
                      investigation_scope=dict(region="Synthetic", include_fire_evidence=False,
                                               include_transport=False))
        for tool in (transport_paths, fire_detections):
            self.assertEqual(tool(ctx, InScope()).status, "unavailable")
