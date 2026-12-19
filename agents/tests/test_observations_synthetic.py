"""Synthetic gate-to-evidence tests. Fixtures have no observational significance."""

import json
import unittest
from copy import deepcopy

from agents.sensor_integrity_gate import assess_observations, sensor_integrity_gate
from agents.tests.synthetic_tools import context, hour, stream
from agents.tools.observations import (
    Compare, Select, compare_periods, meteorology_summary, pollution_summary,
)


def summary(data):
    return pollution_summary(context({"p": data}), Select(series="p"))


def met(data, **other):
    return meteorology_summary(context({"m": data, **other}), Select(series="m"))


def comparison(before, after):
    return compare_periods(context({"a": before, "b": after}), Compare(baseline="a", current="b"))


def facts(result):
    return {v.field: v.value for v in result.evidence[0].structured_values}


class EligibilityTests(unittest.TestCase):
    def test_same_gate_exact_selection_and_excluded_positions(self):
        batch = stream([0, 6, 200, None, 300])
        rows = batch["observations"]
        rows[2]["quality"]["status"] = "invalid"
        rows.extend([deepcopy(rows[1]), dict(rows[4], value=10), {}])
        saved = deepcopy(rows)
        gate = assess_observations(rows, expected_records=5)
        self.assertEqual(gate.report, sensor_integrity_gate(rows, expected_records=5))
        self.assertEqual(gate.excluded, {2: "invalid", 3: "missing", 4: "conflict",
                                         5: "duplicate", 6: "conflict", 7: "invalid_record"})
        self.assertEqual([r.value for r in gate.eligible], [0, 6])
        result = summary(batch)
        self.assertEqual(facts(result)["sample_mean"], 3)
        self.assertEqual(facts(result)["count"], 2)
        self.assertEqual(result.evidence[0].observation_ids, ["obs_PM2.5_0", "obs_PM2.5_1"])
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.details["gate"]["completeness"], 0.4)
        self.assertTrue(set(gate.report.limitations) <= set(result.evidence[0].limitations))
        self.assertEqual(saved, rows)

    def test_policy_block_empties_usable_view(self):
        batch = stream([0, None])
        batch["policy"] = {"minimum_completeness": 1}
        typed = context({"p": batch}).series["p"]
        gate = assess_observations(typed.observations, expected_records=2, policy=typed.policy)
        self.assertEqual(gate.eligible, ())
        self.assertEqual(gate.excluded[0], "gate_blocked")
        self.assertEqual(summary(batch).evidence, [])

    def test_permutation_with_aliased_duplicate(self):
        batch = stream([10, 1, 10])
        rows = batch["observations"]
        rows.append(dict(rows[0], observation_id="obs_alias"))
        first = summary(batch)
        rows.reverse()
        self.assertEqual(first.model_dump_json(), summary(batch).model_dump_json())
        self.assertEqual(first.details["peak_timestamp"], hour(0))
        self.assertEqual(facts(first)["count"], 3)

    def test_reused_id_and_mixed_units_do_not_survive(self):
        batch = stream([10, 2])
        rows = batch["observations"]
        rows[0]["observation_id"] = rows[1]["observation_id"]
        self.assertFalse(summary(batch).evidence)
        batch = stream([10, 2])
        batch["observations"][0].update(unit="mg/m3", original_unit="mg/m3")
        self.assertFalse(summary(batch).evidence)


class PollutionTests(unittest.TestCase):
    def test_summary_and_lineage(self):
        result = summary(stream([0, 8, 1, 3]))
        self.assertEqual(facts(result), dict(count=4, minimum=0, maximum=8, sample_mean=3, median=2))
        self.assertEqual(result.details["peak_timestamp"], hour(1))
        self.assertEqual(result.details["peak_observation_id"], "obs_PM2.5_1")
        item = result.evidence[0]
        self.assertEqual(item.source, "Synthetic")
        self.assertEqual(item.evidence_type, "derived_calculation")
        self.assertEqual(item.provenance.ingestion_run_id, "ingest_test")
        self.assertEqual(item.provenance.tool_name, "pollution_summary")
        self.assertEqual(item.interpretation, "")
        for value in item.structured_values:
            self.assertEqual(value.unit, "samples" if value.field == "count" else "ug/m3")
            self.assertEqual(value.source_observation_ids, [f"obs_PM2.5_{i}" for i in range(4)])
            self.assertEqual(value.time_interval.end_time, item.timestamp_end)

    def test_temporal_boundaries_and_irregular_samples(self):
        batch = stream([4, 6, 8, 900])
        batch["observations"][2]["timestamp"] = hour(4)
        batch["observations"][3]["timestamp"] = hour(5)
        batch["window"] = dict(start_time=hour(1), end_time=hour(5))
        result = summary(batch)
        self.assertEqual(result.details["sample_timestamps"], [hour(1), hour(4)])
        self.assertEqual(facts(result)["sample_mean"], 7)
        self.assertTrue(any("not time-weighted" in x for x in result.limitations))

    def test_single_empty_missing_and_nonfinite(self):
        self.assertEqual(facts(summary(stream([0])))["median"], 0)
        for values in ([], [None], [float("inf")], [float("nan")]):
            result = summary(stream(values))
            self.assertEqual(result.evidence, [])
            json.dumps(result.model_dump(mode="json"), allow_nan=False)

    def test_incompatible_streams(self):
        for change in [dict(station_id="station_other"), dict(variable="PM10"),
                       dict(averaging_duration_seconds=60), dict(timestamp_semantics="period_end"),
                       dict(location=dict(latitude=3, longitude=0))]:
            with self.subTest(change=change):
                batch = stream([1, 2])
                batch["observations"][1].update(change)
                self.assertEqual(summary(batch).status, "incompatible")
        self.assertFalse(summary(stream([2], unit="mg/m3")).evidence)
        unknown = stream([2])
        unknown["observations"][0]["averaging_duration_seconds"] = None
        self.assertEqual(summary(unknown).status, "incompatible")

    def test_id_binds_inputs_even_when_statistics_match(self):
        first = summary(stream([1, 2, 3]))
        second = summary(stream([2, 1, 3]))
        self.assertEqual(facts(first), facts(second))
        self.assertNotEqual(first.evidence[0].evidence_id, second.evidence[0].evidence_id)

    def test_comparison(self):
        result = comparison(stream([2, 6]), stream([1, 5], start=2))
        self.assertEqual(facts(result), dict(change=-1, absolute_change=1, percentage_change=-25))
        self.assertEqual(len(result.evidence[0].observation_ids), 4)
        result = comparison(stream([0]), stream([8], start=1))
        self.assertNotIn("percentage_change", facts(result))
        self.assertEqual(facts(result)["change"], 8)
        self.assertIn("zero baseline", str(result.limitations))

    def test_partial_overlapping_and_unequal_periods(self):
        a = stream([None, 2])
        result = comparison(a, stream([2, 6], start=2))
        self.assertEqual(result.status, "partial")
        self.assertEqual(facts(result)["percentage_change"], 100)
        self.assertEqual(comparison(a, stream([2, 4], start=1)).status, "incompatible")
        self.assertEqual(comparison(a, stream([4], start=2)).status, "incompatible")
        self.assertEqual(comparison(a, stream([None, None], start=2)).status, "blocked")

    def test_large_finite_values(self):
        result = summary(stream([1e308, 1e308]))
        self.assertEqual(facts(result)["median"], 1e308)
        result = comparison(stream([1e-300]), stream([1e300], start=1))
        self.assertNotIn("percentage_change", facts(result))
        json.dumps(result.model_dump(mode="json"), allow_nan=False)


def wind(angles, start=0):
    return stream(angles, "wind_direction", "degrees", start)


class MeteorologyTests(unittest.TestCase):
    def test_wind_wraparound(self):
        for angles, expected in [([350, 10], 0), ([360, 20], 10), ([270, 0], 315)]:
            result = facts(met(wind(angles)))
            self.assertAlmostEqual(result["circular_mean"], expected)
            self.assertNotIn("sample_mean", result)

    def test_cancellation_and_missing(self):
        result = met(wind([90, 270]))
        self.assertNotIn("circular_mean", facts(result))
        self.assertAlmostEqual(facts(result)["resultant_length"], 0)
        self.assertIn("undefined", str(result.limitations))
        self.assertEqual(facts(met(wind([None, 90])))["circular_mean"], 90)
        self.assertFalse(met(wind([None])).evidence)
        self.assertFalse(met(wind([361])).evidence)

    def test_calm_speed_pairing_and_lineage(self):
        batch = dict(wind([20, 130, 90]), speed_series="speed")
        speeds = stream([0, 2, None], "wind_speed", "m/s")
        result = met(batch, speed=speeds)
        self.assertAlmostEqual(facts(result)["circular_mean"], 130)
        self.assertEqual(result.evidence[0].observation_ids, ["obs_wind_direction_1", "obs_wind_speed_1"])
        self.assertEqual(result.status, "partial")
        self.assertFalse(met(batch, speed=stream([0, 0, 0], "wind_speed", "m/s")).evidence)
        self.assertFalse(met(batch, speed=stream([1], "wind_speed", "m/s")).evidence)
        self.assertFalse(met(batch).evidence)

    def test_scalar_meteorology(self):
        for variable, unit in [("temperature", "K"), ("boundary_layer_height", "m"),
                               ("relative_humidity", "percent"), ("wind_speed", "m/s")]:
            with self.subTest(variable=variable):
                self.assertEqual(facts(met(stream([2, 4], variable, unit)))["sample_mean"], 3)
                self.assertFalse(met(stream([1], variable, "unknown")).evidence)
        self.assertEqual(meteorology_summary(context(), Select(series="missing")).status, "missing")

    def test_angular_comparison(self):
        self.assertEqual(facts(comparison(wind([355]), wind([5], start=1))), {"absolute_change": 10})

    def test_relative_humidity_comparison_units(self):
        result = comparison(stream([40], "relative_humidity", "percent"),
                            stream([60], "relative_humidity", "percent", start=1))
        quantities = {v.field: (v.value, v.unit) for v in result.evidence[0].structured_values}
        self.assertEqual(quantities["change"], (20, "percentage points"))
        self.assertEqual(quantities["percentage_change"], (50, "percent"))

    def test_wind_pair_requires_spatial_and_temporal_alignment(self):
        for change in (dict(station_id="station_other"), dict(timestamp_semantics="period_end"),
                       dict(averaging_duration_seconds=60)):
            speeds = stream([2], "wind_speed", "m/s")
            speeds["observations"][0].update(change)
            self.assertEqual(met(dict(wind([30]), speed_series="s"), s=speeds).status, "incompatible")

    def test_reanalysis_and_scope(self):
        batch = stream([2], "wind_speed", "m/s")
        batch["observations"][0]["source"] = "ERA5"
        self.assertEqual(met(batch).status, "incompatible")
        result = met(dict(batch, model_run_id="run_synthetic"))
        self.assertEqual(result.evidence[0].model_run_ids, ["run_synthetic"])
        self.assertIn("reanalysis", result.evidence[0].description)
        ctx = context({"m": batch}, investigation_scope=dict(region="Synthetic", include_meteorology=False))
        self.assertFalse(meteorology_summary(ctx, Select(series="m")).evidence)
