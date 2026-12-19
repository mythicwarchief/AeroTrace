"""Synthetic regression checks for the revised external agreement."""

from datetime import UTC, datetime, timedelta, timezone
from unittest import TestCase

from agents.task02_adapter import InvestigationAnalysis, ReferenceError, Window, adapt_task02
from agents.tests.synthetic_transport import transport_fixture
from agents.tests.synthetic_task02 import OVERLAP, STAG


class RevisedContractTests(TestCase):
    def test_episode_identity(self):
        data = transport_fixture()
        self.assertIsNone(adapt_task02(data).episode_id)
        with self.assertRaises(ValueError):
            adapt_task02(data, episode_id="EP-foreign")
        data["episode_id"] = "EP-North.A"
        self.assertEqual(adapt_task02(data).context().details["episode_id"], "EP-North.A")
        with self.assertRaises(ValueError):
            adapt_task02(data, episode_id="EP-Other")
        del data["episode_id"]
        self.assertIsNone(adapt_task02(data).episode_id)
        self.assertEqual(adapt_task02(data, episode_id="episode_x").episode_id, "episode_x")

    def test_historical_negative_and_complete(self):
        data = transport_fixture("original")
        with self.assertRaises(ReferenceError) as caught:
            adapt_task02(data)
        self.assertEqual([x.reference for x in caught.exception.diagnostics], [STAG, OVERLAP])
        b = adapt_task02(data, strict=False)
        self.assertEqual(b.channel("overlap").status, "blocked")
        self.assertEqual(b.context().details["time_window"], data["time_window"])
        self.assertFalse(adapt_task02(transport_fixture()).diagnostics)

    def test_window_boundaries(self):
        data = transport_fixture()
        w = Window.model_validate(data["time_window"])
        self.assertTrue(w.contains(w.start))
        self.assertTrue(w.contains(w.end - timedelta(microseconds=1)))
        self.assertFalse(w.contains(w.end))
        self.assertFalse(w.contains(w.start - timedelta(microseconds=1)))
        self.assertTrue(w.contains(w.start.astimezone(timezone(timedelta(hours=4)))))
        self.assertFalse(w.contains("2026-12-03T23:59:59Z"))
        with self.assertRaises(ValueError):
            w.contains(datetime(2026, 12, 1))

    def test_normalized_scope(self):
        data = transport_fixture()
        data["time_window"]["start"] = "2026-12-01T05:30:00+05:30"
        data["fire_analysis"]["time_window"] = dict(data["time_window"], start="2026-12-01T00:00:00Z")
        parsed = InvestigationAnalysis.model_validate(data)
        self.assertEqual(parsed.time_window.start, datetime(2026, 12, 1, tzinfo=UTC))
        self.assertEqual(adapt_task02(parsed).channel("fire").status, "partial")
        for case in ("time", "region"):
            self.assertEqual(adapt_task02(transport_fixture(case)).channel("meteorology").status, "incompatible")

    def test_invalid_windows(self):
        data = transport_fixture()
        for start in (data["time_window"]["end"], "2026-12-04T00:00:00Z", "2026-12-01T00:00:00", ""):
            data["time_window"]["start"] = start
            with self.assertRaises(ValueError):
                adapt_task02(data)

    def test_foreign_metric_scope_is_not_usable(self):
        data = transport_fixture()
        data["meteorological_analysis"]["wind"]["mean_speed"]["time_window"] = dict(
            data["time_window"], end="2026-12-02T00:00:00Z")
        b = adapt_task02(data)
        self.assertEqual(b.channel("meteorology").status, "incompatible")
        self.assertEqual(b.by_id("EVD-MET-001", {"meteorology"}).status, "missing")

    def test_fire_acquisition_boundary(self):
        data = transport_fixture()
        nearest = data["fire_analysis"]["nearest_detection"]
        nearest["acquisition_time"] = data["time_window"]["start"]
        self.assertEqual(adapt_task02(data).channel("fire").status, "partial")
        nearest["acquisition_time"] = data["time_window"]["end"]
        self.assertEqual(adapt_task02(data, strict=False).channel("fire").status, "blocked")

    def test_metric_metadata(self):
        data = transport_fixture()
        wind = data["meteorological_analysis"]["wind"]["mean_speed"]
        wind["measurement_note"] = "synthetic supplied metadata"
        b = adapt_task02(data)
        self.assertEqual(b.channel("meteorology").details["metrics"]["mean_wind_speed"], wind)
        self.assertEqual(b.channel("overlap").details["metrics"]["overlap_duration"]["provenance_refs"],
                         ["PROV-PM25-001", "PROV-FIRMS-001"])
        self.assertNotIn("calculation", b.channel("meteorology").details["metrics"]["temperature"])
        self.assertIn("temperature: incomplete methodology.", b.channel("meteorology").limitations)
        self.assertNotIn("mean_wind_speed: incomplete methodology.", b.channel("meteorology").limitations)
        self.assertNotIn("detection_count: incomplete methodology.", b.channel("fire").limitations)

    def test_unresolved_metric_provenance(self):
        data = transport_fixture()
        data["meteorological_analysis"]["wind"]["mean_speed"]["provenance_refs"].append("PROV-unknown")
        with self.assertRaises(ReferenceError):
            adapt_task02(data)
        b = adapt_task02(data, strict=False)
        self.assertEqual(b.channel("meteorology").status, "blocked")
        self.assertEqual(b.channel("fire").details["detection_count"], 12)
        self.assertEqual(b.diagnostics[0].reference, "PROV-unknown")

    def test_incomplete_provenance(self):
        data = transport_fixture()
        data["provenance_registry"][2].pop("dataset")
        b = adapt_task02(data, strict=False)
        self.assertEqual(b.channel("fire").status, "blocked")
        self.assertEqual(b.channel("overlap").status, "blocked")
        self.assertEqual(b.channel("pollution").status, "partial")

    def test_metric_cannot_widen_source_access(self):
        for ref in ("bad-prefix", "PROV-FIRMS-001"):
            data = transport_fixture()
            data["meteorological_analysis"]["wind"]["mean_speed"]["provenance_refs"] = [ref]
            b = adapt_task02(data, strict=False)
            self.assertEqual(b.channel("meteorology").status, "blocked")
            self.assertEqual(b.provenance("PROV-FIRMS-001", {"meteorology"}).status, "missing")
            self.assertEqual(b.channel("fire").status, "partial")

    def test_non_numeric_suffix(self):
        data = transport_fixture()
        data["investigation_id"] = "INV-regional_North"
        data["fire_analysis"]["evidence_id"] = "EVD-anomaly_North"
        data["evidence_registry"][2]["evidence_id"] = "EVD-anomaly_North"
        b = adapt_task02(data)
        self.assertEqual(b.channel("fire").details["evidence_ids"], ["EVD-anomaly_North"])
        self.assertEqual(b.investigation_id, "INV-regional_North")

    def test_reported_zero(self):
        fire = adapt_task02(transport_fixture("zero")).channel("fire")
        self.assertEqual(fire.details["detection_count"], 0)
        self.assertIsNone(fire.details["nearest_detection"])
        self.assertIsNone(fire.details["coverage"])
        self.assertNotIn("fire_detection_ids", fire.details)
        self.assertEqual(fire.details["provenance_ids"], ["PROV-FIRMS-001"])

    def test_unavailable_or_missing_fire(self):
        data = transport_fixture("no_firms")
        fire = adapt_task02(data).channel("fire")
        self.assertEqual(fire.status, "unavailable")
        self.assertIsNone(fire.details["detection_count"])
        self.assertEqual(fire.details["unavailability_reason"], "SOURCE_NOT_CONFIGURED")
        data.pop("fire_analysis")
        self.assertIn("Source not supplied.", adapt_task02(data).channel("fire").limitations)

    def test_valid_positive_without_nearest(self):
        data = transport_fixture()
        data["fire_analysis"]["nearest_detection"] = None
        self.assertEqual(adapt_task02(data).channel("fire").details["detection_count"], 12)

    def test_overlap_three_states(self):
        for case, expected in (("standard", True), ("false", False), ("unknown", None)):
            result = adapt_task02(transport_fixture(case)).channel("overlap")
            self.assertIs(result.details["overlap_detected"], expected)
        data = transport_fixture("unknown")
        data["temporal_overlap_analysis"]["status"] = "available"
        self.assertEqual(adapt_task02(data).channel("overlap").status, "unavailable")

    def test_overlap_cannot_exceed_same_source_count(self):
        for count in (0, 2):
            data = transport_fixture()
            data["fire_analysis"].update(detection_count=count, nearest_detection=None)
            with self.assertRaises(ReferenceError):
                adapt_task02(data)
            b = adapt_task02(data, strict=False)
            self.assertEqual(b.channel("overlap").status, "blocked")
            self.assertEqual(b.channel("fire").details["detection_count"], count)

    def test_conflicting_states_quarantined(self):
        for channel, patch in [
            ("fire", {"detection_count": -1}), ("fire", {"detection_count": 0}),
            ("fire", {"status": "unavailable"}), ("fire", {"detection_count": None}),
            ("overlap", {"status": "unavailable"}), ("overlap", {"overlap_detected": False}),
            ("overlap", {"overlap_detected": None}), ("overlap", {"overlap_detected": 1})
        ]:
            with self.subTest(channel=channel, patch=patch):
                data = transport_fixture()
                data["fire_analysis" if channel == "fire" else "temporal_overlap_analysis"].update(patch)
                with self.assertRaises(ReferenceError):
                    adapt_task02(data)
                b = adapt_task02(data, strict=False)
                self.assertEqual(b.channel(channel).status, "blocked")
                self.assertTrue(b.channel(channel).details["diagnostics"])
                self.assertEqual(b.channel("pollution").status, "partial")
