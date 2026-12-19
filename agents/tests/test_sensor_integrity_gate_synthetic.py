"""Synthetic sensor data only. No live observations or external services."""

import unittest
from copy import deepcopy
from itertools import permutations

from pydantic import ValidationError

from agents.common import Observation, TimeRange
from agents.sensor_integrity_gate import GatePolicy, sensor_integrity_gate
from agents.tests import synthetic as s

METADATA = {"synthetic": True, "purpose": "sensor integrity tests only"}


def sample(hour: int = 0, **changes: object) -> dict:
    row = deepcopy(s.OBSERVATION)
    row.update(observation_id=f"obs_test_{hour}", timestamp=f"2026-01-01T{hour:02}:00:00Z")
    row["provenance"]["source_record_id"] = f"record_{hour}"
    row.update(changes)
    return row


def missing(hour: int, *, absent: bool) -> dict:
    row = sample(hour, value=None, original_value=None)
    flag = "missing_source_record" if absent else "missing_value"
    row["quality"].update(status="missing", flags=[flag])
    if absent:
        row["provenance"]["source_record_id"] = None
    return row


class SyntheticGateTests(unittest.TestCase):
    def test_healthy_zero_and_documented_conversion(self):
        zero = sample(value=0, original_value=0)
        converted = sample(1, original_value=7.2, original_unit="km/h")
        converted["quality"]["flags"] = ["unit_converted"]
        result = sensor_integrity_gate([Observation.model_validate(zero), converted], expected_records=2)
        self.assertEqual(result.decision, "pass")
        self.assertEqual(result.completeness, 1)
        self.assertEqual(result.flags, ["unit_converted"])
        self.assertEqual(result.limitations, [])

    def test_missing_preserves_flags_and_inputs(self):
        rows = [sample(), missing(1, absent=True), missing(2, absent=False)]
        rows[2]["quality"]["source_quality_flags"] = ["synthetic-null"]
        original = deepcopy(rows)
        result = sensor_integrity_gate(rows, expected_records=3)
        self.assertEqual(rows, original)
        self.assertEqual(result.decision, "qualify")
        self.assertEqual(result.completeness, 1 / 3)
        self.assertEqual(result.flags, ["missing_source_record", "missing_value"])
        self.assertTrue(result.limitations)

    def test_malformed_records_do_not_abort_batch(self):
        for change, reason in [
            ({"timestamp": "2026-01-01T00:00:00"}, "timestamp"),
            ({"timestamp": "2026-02-30T00:00:00Z"}, "timestamp"),
            ({"location": {"latitude": -91, "longitude": 0}}, "location"),
            ({"location": {"latitude": 0, "longitude": 181}}, "location"),
            ({"provenance": None}, "provenance"),
            ({"value": float("nan")}, "Non-finite"),
            ({"original_value": float("inf")}, "Non-finite"),
            ({"unit": None}, "unit"),
            ({"value": None}, "null"),
            ({"quality": {**s.OBSERVATION["quality"], "flags": ["unknown"]}}, "quality"),
        ]:
            with self.subTest(change=change):
                bad = sample(1, **change)
                result = sensor_integrity_gate([sample(), bad], expected_records=2)
                self.assertEqual((result.decision, result.completeness), ("qualify", 0.5))
                self.assertIn(reason, str(result.reasons))
                self.assertEqual(sensor_integrity_gate([bad], expected_records=1).decision, "block")

    def test_mutated_model_is_revalidated(self):
        parsed = Observation.model_validate(sample())
        parsed.value = float("-inf")
        self.assertEqual(sensor_integrity_gate([parsed], expected_records=1).decision, "block")

    def test_missing_provenance_preserves_quality_flags(self):
        row = missing(0, absent=True)
        del row["provenance"]
        result = sensor_integrity_gate([row], expected_records=1)
        self.assertEqual(result.decision, "block")
        self.assertEqual(result.flags, ["missing_source_record"])
        self.assertIn("provenance", str(result.reasons))

    def test_unusable_statuses(self):
        for status in ("invalid", "suspect", "unverified"):
            with self.subTest(status=status):
                row = sample()
                row["quality"]["status"] = status
                result = sensor_integrity_gate([row], expected_records=1)
                self.assertEqual((result.decision, result.completeness), ("block", 0))
                self.assertIn(status, str(result.reasons))

    def test_concerning_flags(self):
        for flag in ("impossible_value", "source_flagged", "unit_inconsistent", "timestamp_ambiguous"):
            with self.subTest(flag=flag):
                row = sample()
                row["quality"]["flags"] = [flag]
                result = sensor_integrity_gate([row], expected_records=1)
                self.assertEqual(result.decision, "block")
                self.assertIn(flag, result.flags)

    def test_duplicates_count_once(self):
        for duplicate in (sample(), sample(observation_id="obs_alias")):
            result = sensor_integrity_gate([sample(), duplicate], expected_records=2)
            self.assertEqual((result.decision, result.completeness), ("qualify", 0.5))
            self.assertIn("duplicate_record", result.flags)

    def test_duplicate_original_units_are_order_independent(self):
        pair = [sample(), sample(original_unit="km/h")]
        result = sensor_integrity_gate(pair, expected_records=1)
        self.assertEqual(result.decision, "block")
        self.assertIn("unit_inconsistent", result.flags)
        self.assertEqual(result, sensor_integrity_gate(reversed(pair), expected_records=1))

    def test_upstream_duplicate_marker_does_not_discard_original(self):
        duplicate = sample()
        duplicate["quality"]["flags"] = ["duplicate_record"]
        pair = [sample(), duplicate]
        result = sensor_integrity_gate(pair, expected_records=1)
        self.assertEqual((result.decision, result.completeness), ("qualify", 1))
        self.assertEqual(result, sensor_integrity_gate(reversed(pair), expected_records=1))

    def test_conflicts_do_not_select_a_winner(self):
        for conflict in (sample(value=3, original_value=3), sample(1, observation_id="obs_test_0")):
            result = sensor_integrity_gate([sample(), conflict], expected_records=2)
            self.assertEqual((result.decision, result.completeness), ("block", 0))
            self.assertIn("Conflicting", str(result.reasons))
            mixed = sensor_integrity_gate([sample(), conflict, sample(2)], expected_records=3)
            self.assertEqual((mixed.decision, mixed.completeness), ("qualify", 1 / 3))

    def test_station_identity(self):
        other = sample(station_id="station_other", observation_id="obs_other")
        result = sensor_integrity_gate([sample(), other], expected_records=2)
        self.assertEqual(result.decision, "pass")

    def test_units(self):
        rows = [sample(), sample(1, unit="km/h", original_unit="km/h")]
        result = sensor_integrity_gate(rows, expected_records=2)
        self.assertEqual(result.decision, "block")
        self.assertIn("unit_inconsistent", result.flags)
        policy = GatePolicy(expected_units={"wind_speed": "m/s"})
        result = sensor_integrity_gate(rows, expected_records=2, policy=policy)
        self.assertEqual((result.decision, result.completeness), ("qualify", 0.5))
        undocumented = sample(unit="m/s", original_unit="km/h")
        self.assertEqual(sensor_integrity_gate([undocumented], expected_records=1).decision, "block")

    def test_unknown_and_impossible_denominators(self):
        result = sensor_integrity_gate([sample()])
        self.assertIsNone(result.completeness)
        self.assertEqual(result.decision, "qualify")
        for count in (0, 1):
            result = sensor_integrity_gate([sample(), sample(1)], expected_records=count)
            self.assertIsNone(result.completeness)
            self.assertEqual(result.decision, "block")
        for rows in ([], [missing(0, absent=False)], [{}]):
            self.assertEqual(sensor_integrity_gate(rows).decision, "block")

    def test_temporal_coverage_and_configured_minimum(self):
        window = TimeRange(**s.INTERVAL)
        rows = [sample(), sample(1)]  # The end of the requested range is exclusive.
        policy = GatePolicy(minimum_completeness=0.5)  # Synthetic policy only.
        result = sensor_integrity_gate(rows, expected_records=2, policy=policy, window=window)
        self.assertEqual((result.decision, result.completeness), ("qualify", 0.5))
        self.assertIn("Outside", str(result.reasons))
        for count in (3, None):
            result = sensor_integrity_gate(rows, expected_records=count, policy=policy, window=window)
            self.assertEqual(result.decision, "block")
        with self.assertRaises(ValidationError):
            GatePolicy(minimum_completeness=1.5)
        with self.assertRaises(ValidationError):
            sensor_integrity_gate(rows, expected_records=-1)

    def test_repeated_and_permuted_inputs(self):
        rows = [sample(), missing(1, absent=True), sample(2), sample(2, value=4)]
        expected = sensor_integrity_gate(rows, expected_records=3).model_dump_json()
        for order in permutations(rows):
            self.assertEqual(sensor_integrity_gate(order, expected_records=3).model_dump_json(), expected)
