"""Synthetic tests for the investigation dataset and deterministic analysis.

All inputs are seeded synthetic fixture records inside temporary directories.
No real observations, reanalysis values, satellite detections or network calls
are involved.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ml.data_processing.investigation import (
    build_investigation_dataset,
    compute_era5_region_coverage,
    compute_firms_coverage,
    compute_pm25_region_coverage,
    load_air_quality_observations,
    load_era5_stores,
    load_fire_detections,
    save_investigation_dataset,
)
from ml.data_processing.models import Location, Observation, Provenance, Quality
from ml.data_processing.spatial import BoundingBox
from ml.data_processing.storage import DataPaths, write_json_atomic
from ml.feature_engineering.analysis import (
    AnalysisConfig,
    load_analysis_result,
    run_deterministic_analysis,
    save_analysis_result,
)
from tests.synthetic_fixtures import (
    BASE_TIME,
    DEFAULT_PM25,
    STATION_LOCATIONS,
    TEST_BBOX,
    TEST_REGION,
    seed_all,
    seed_era5,
    seed_firms,
    seed_observations,
)


class InvestigationDatasetTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()
        self.start = BASE_TIME
        self.end = BASE_TIME + timedelta(hours=4)

    def tearDown(self) -> None:
        self._tempdir.cleanup()

    def _build(self, **kwargs):  # type: ignore[no-untyped-def]
        defaults = dict(
            paths=self.paths,
            region=TEST_REGION,
            bbox=TEST_BBOX,
            start_time=self.start,
            end_time=self.end,
        )
        defaults.update(kwargs)
        return build_investigation_dataset(**defaults)

    def test_dataset_alignment_coverage_and_data_nature(self) -> None:
        seed_all(self.paths)
        ds = self._build()
        self.assertEqual(ds.source_status, {
            "openaq": "available",
            "era5": "available",
            "firms": "available",
        })
        self.assertEqual(len(ds.air_quality_observations), 8)
        self.assertEqual(len(ds.meteorological_observations), 80)
        self.assertEqual(len(ds.fire_detections), 2)
        self.assertEqual(ds.station_ids, ["station_synth_a", "station_synth_b"])
        self.assertIn("openaq_synthetic_run", ds.ingestion_run_ids)
        self.assertIn("era5_synthetic_run", ds.ingestion_run_ids)
        self.assertIn("firms_synthetic_run", ds.ingestion_run_ids)

        self.assertTrue(all(item.data_nature == "observed" for item in ds.air_quality_observations))
        self.assertTrue(all(item.data_nature == "reanalysed" for item in ds.meteorological_observations))
        self.assertTrue(all(item.data_nature == "observed" for item in ds.fire_detections))

        self.assertEqual(ds.coverage["openaq_pm25"].completeness, 1.0)
        self.assertEqual(ds.coverage["openaq_pm25"].expected_records, 8)
        self.assertEqual(ds.coverage["era5"].completeness, 1.0)
        self.assertEqual(ds.coverage["era5"].observed_records, 80)
        self.assertEqual(ds.coverage["firms"].observed_records, 2)
        self.assertIsNone(ds.coverage["firms"].completeness)

        self.assertEqual(len(ds.temporal_alignment), 4)
        slots = ds.temporal_alignment
        self.assertTrue(all(slot.pm25_valid_station_count == 2 for slot in slots))
        self.assertTrue(all(slot.era5_grid_cells_with_any_valid_variable == 4 for slot in slots))
        self.assertEqual(slots[0].fire_detection_ids, ["fire_synth_far"])
        self.assertEqual(slots[1].fire_detection_ids, ["fire_synth_near"])
        self.assertEqual(slots[2].fire_detection_ids, [])
        self.assertEqual(slots[3].fire_detection_ids, [])
        self.assertIn(
            "Deterministic diagnostics identify co-occurrence",
            " ".join(ds.limitations),
        )
        self.assertTrue(any("reanalysis" in text.lower() for text in ds.limitations))

    def test_invalid_and_empty_source_selection_rejected(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            self._build(sources=["openaq", "synthetic_unknown"])
        self.assertIn("Unsupported data source", str(ctx.exception))
        with self.assertRaises(ValueError):
            self._build(sources=[])
        with self.assertRaises(ValueError):
            build_investigation_dataset(
                self.paths,
                region=TEST_REGION,
                bbox=TEST_BBOX,
                start_time=self.end,
                end_time=self.start,
            )

    def test_missing_local_sources_stay_missing(self) -> None:
        ds = self._build()
        self.assertEqual(ds.source_status, {
            "openaq": "unavailable",
            "era5": "unavailable",
            "firms": "unavailable",
        })
        self.assertEqual(ds.air_quality_observations, [])
        self.assertEqual(ds.meteorological_observations, [])
        self.assertEqual(ds.fire_detections, [])
        self.assertIsNone(ds.coverage["openaq_pm25"].completeness)
        self.assertIsNone(ds.coverage["era5"].completeness)
        self.assertIsNone(ds.coverage["firms"].completeness)
        self.assertEqual(ds.coverage["firms"].observed_records, 0)
        self.assertTrue(all(slot.pm25_valid_station_count == 0 for slot in ds.temporal_alignment))
        self.assertTrue(all(slot.era5_expected_grid_cells == 0 for slot in ds.temporal_alignment))
        self.assertTrue(any("unavailable" in item for item in ds.limitations))

    def test_partial_sources_marked_not_requested(self) -> None:
        seed_all(self.paths)
        ds = self._build(sources=["openaq"])
        self.assertEqual(ds.sources_requested, ["openaq"])
        self.assertEqual(ds.source_status["openaq"], "available")
        self.assertEqual(ds.source_status["era5"], "not_requested")
        self.assertEqual(ds.source_status["firms"], "not_requested")
        self.assertEqual(len(ds.air_quality_observations), 8)
        self.assertEqual(ds.meteorological_observations, [])
        self.assertEqual(ds.fire_detections, [])
        self.assertNotIn("era5", {key for key, status in ds.source_status.items() if status == "available"})

    def test_missing_values_not_imputed_and_coverage_gaps_reported(self) -> None:
        seed_observations(
            self.paths,
            values={"station_synth_a": [50.0, 80.0, 90.0, 70.0], "station_synth_b": [40.0, 70.0, None, 60.0]},
        )
        obs, notes = load_air_quality_observations(
            self.paths, start_time=self.start, end_time=self.end, bbox=TEST_BBOX
        )
        self.assertEqual(len(obs), 8)
        self.assertEqual(notes, [])
        coverage = compute_pm25_region_coverage(obs, start_time=self.start, end_time=self.end)
        self.assertEqual(coverage.expected_records, 8)
        # station_synth_b hour 2 has a valid-quality record with value None, not counted as valid.
        self.assertEqual(coverage.observed_records, 7)
        self.assertAlmostEqual(coverage.completeness or 0.0, 7 / 8)
        self.assertEqual(len(coverage.gaps), 1)
        # A record is present for the station-hour but cannot be used, so the
        # station-hour-level reason is quality_rejected rather than source_missing.
        self.assertEqual(coverage.gaps[0].reason, "quality_rejected")
        self.assertEqual(coverage.gaps[0].missing_records, 1)
        self.assertEqual(coverage.gaps[0].start_time, BASE_TIME + timedelta(hours=2))

        invalid_slots = {("station_synth_a", 0)}
        paths2 = DataPaths(self.root / "data2")
        paths2.ensure_directories()
        seed_observations(paths2, values=DEFAULT_PM25, invalid_slots=invalid_slots)
        obs2, _ = load_air_quality_observations(
            paths2, start_time=self.start, end_time=self.end, bbox=TEST_BBOX
        )
        coverage2 = compute_pm25_region_coverage(obs2, start_time=self.start, end_time=self.end)
        self.assertEqual(coverage2.observed_records, 7)
        self.assertEqual(coverage2.gaps[0].reason, "quality_rejected")

    def test_region_filters_and_spatial_matching(self) -> None:
        seed_all(self.paths)
        # A dataset window that only overlaps 1 hour retains only matching records.
        ds = self._build(
            start_time=self.start,
            end_time=self.start + timedelta(hours=1),
            bbox=TEST_BBOX,
        )
        self.assertEqual(len(ds.air_quality_observations), 2)
        self.assertEqual(len(ds.meteorological_observations), 20)
        # A distant bbox excludes all seeded records but stays valid.
        distant = BoundingBox(west=0.0, south=0.0, east=1.0, north=1.0)
        ds_distant = self._build(
            bbox=distant,
            start_time=self.start,
            end_time=self.start + timedelta(hours=1),
        )
        self.assertEqual(ds_distant.air_quality_observations, [])
        self.assertEqual(ds_distant.meteorological_observations, [])
        self.assertEqual(ds_distant.fire_detections, [])
        self.assertEqual(ds_distant.coverage["openaq_pm25"].completeness, None)

    def test_coverage_gap_reasons_classify_pm25_station_hours(self) -> None:
        # Synthetic 3-station x 72-hour grid mirroring the audited shape:
        # 188 valid, 25 quality-rejected and 3 source-absent station-hours
        # (expected 216, missing 28).  Six contiguous all-suspect hours account
        # for 18 quality rejections; the remaining 7 rejected and 3 absent
        # station-hours are distributed across otherwise valid hours.
        stations = ["station_a", "station_b", "station_c"]
        end = BASE_TIME + timedelta(hours=72)
        rejected: set[tuple[str, int]] = {
            (station, hour)
            for hour in range(6)
            for station in stations
        }
        rejected.update(
            {
                ("station_a", 10),
                ("station_b", 12),
                ("station_a", 14),
                ("station_c", 14),
                ("station_c", 16),
                ("station_a", 18),
                ("station_b", 20),
            }
        )
        absent: set[tuple[str, int]] = {
            ("station_c", 10),
            ("station_c", 24),
            ("station_c", 25),
        }
        self.assertTrue(rejected.isdisjoint(absent))
        self.assertEqual(len(rejected), 25)
        self.assertEqual(len(absent), 3)

        observations: list[Observation] = []
        for station_id in stations:
            for hour in range(72):
                if (station_id, hour) in absent:
                    continue
                timestamp = BASE_TIME + timedelta(hours=hour)
                is_rejected = (station_id, hour) in rejected
                observations.append(
                    Observation(
                        observation_id=f"obs_cov_{station_id}_{hour}",
                        source="Synthetic test fixture",
                        provider="Synthetic",
                        source_station_id=station_id,
                        station_id=station_id,
                        timestamp=timestamp,
                        timestamp_semantics="period_end",
                        location=Location(latitude=28.6139, longitude=77.2090),
                        variable="PM2.5",
                        value=100.0,
                        unit="ug/m3",
                        original_value=100.0,
                        original_unit="ug/m3",
                        averaging_duration_seconds=3600,
                        aggregation="hourly",
                        quality=Quality(
                            status="suspect" if is_rejected else "valid",
                            flags=(
                                ["incomplete_averaging_window"] if is_rejected else []
                            ),
                        ),
                        provenance=Provenance(
                            dataset="openaq-v3-hours",
                            source_record_id=f"{station_id}:{hour}",
                            ingestion_run_id="synthetic_coverage_run",
                            retrieved_at=datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc),
                        ),
                    )
                )
        coverage = compute_pm25_region_coverage(
            observations, start_time=BASE_TIME, end_time=end
        )
        self.assertEqual(coverage.expected_records, 216)
        self.assertEqual(coverage.observed_records, 188)
        self.assertEqual(coverage.missing_records, 28)
        self.assertAlmostEqual(coverage.completeness or 0.0, 188 / 216)
        self.assertEqual(
            sum(
                gap.missing_records
                for gap in coverage.gaps
                if gap.reason == "quality_rejected"
            ),
            25,
        )
        self.assertEqual(
            sum(
                gap.missing_records
                for gap in coverage.gaps
                if gap.reason == "source_missing"
            ),
            3,
        )
        self.assertEqual(sum(gap.missing_records for gap in coverage.gaps), 28)
        # Contiguous all-suspect hours are grouped and retain their true reason.
        all_suspect_gap = next(
            gap
            for gap in coverage.gaps
            if gap.start_time == BASE_TIME and gap.end_time == BASE_TIME + timedelta(hours=6)
        )
        self.assertEqual(all_suspect_gap.reason, "quality_rejected")
        self.assertEqual(all_suspect_gap.missing_records, 18)
        # Hour 10 has one quality-rejected and one absent station-hour, so two
        # reason-specific gaps overlap on the same hourly interval.
        hour10 = BASE_TIME + timedelta(hours=10)
        hour10_gaps = [
            gap for gap in coverage.gaps if gap.start_time == hour10
        ]
        self.assertEqual(
            {(gap.reason, gap.missing_records) for gap in hour10_gaps},
            {("quality_rejected", 1), ("source_missing", 1)},
        )

    def test_coverage_helpers_edge_cases(self) -> None:
        self.assertEqual(compute_pm25_region_coverage([], start_time=self.start, end_time=self.end).completeness, None)
        self.assertEqual(compute_era5_region_coverage([], start_time=self.start, end_time=self.end).completeness, None)
        firms_empty = compute_firms_coverage([], start_time=self.start, end_time=self.end)
        self.assertEqual(firms_empty.observed_records, 0)
        self.assertIsNone(firms_empty.completeness)

    def test_save_investigation_dataset_outputs(self) -> None:
        seed_all(self.paths)
        ds = self._build()
        dataset_path, metadata_path = save_investigation_dataset(self.paths, ds)
        self.assertEqual(
            dataset_path,
            self.paths.processed_dir / "investigation_datasets" / f"{ds.dataset_id}.json",
        )
        self.assertEqual(
            metadata_path,
            self.paths.metadata_dir / "investigation_datasets" / f"{ds.dataset_id}.json",
        )
        payload = json.loads(dataset_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["dataset_id"], ds.dataset_id)
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(metadata["counts"]["air_quality_observations"], 8)
        self.assertEqual(metadata["dataset_path"], self.paths.relative(dataset_path))


class DeterministicAnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()
        self.start = BASE_TIME
        self.end = BASE_TIME + timedelta(hours=4)

    def tearDown(self) -> None:
        self._tempdir.cleanup()

    def _dataset(self, **kwargs):  # type: ignore[no-untyped-def]
        defaults = dict(
            paths=self.paths,
            region=TEST_REGION,
            bbox=TEST_BBOX,
            start_time=self.start,
            end_time=self.end,
        )
        defaults.update(kwargs)
        return build_investigation_dataset(**defaults)

    def _metric(self, result, name: str, **details):  # type: ignore[no-untyped-def]
        matches = [item for item in result.metrics if item.metric_name == name]
        for key, value in details.items():
            matches = [item for item in matches if item.details.get(key) == value]
        self.assertEqual(len(matches), 1, msg=f"{name} {details} -> {len(matches)}")
        return matches[0]

    def test_full_dataset_metric_values_and_evidence_metadata(self) -> None:
        seed_all(self.paths)
        ds = self._dataset()
        generated = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
        result = run_deterministic_analysis(
            ds, analysis_id="analysis_synthetic_fixed", generated_at=generated
        )
        self.assertEqual(result.analysis_id, "analysis_synthetic_fixed")
        self.assertEqual(result.dataset_id, ds.dataset_id)
        self.assertEqual(result.generated_at, generated)
        self.assertEqual(result.analysis_version, "1.1")

        self.assertEqual(len(result.metrics), 22)
        self.assertEqual(len(result.evidence), 22)
        self.assertEqual(len({metric.metric_id for metric in result.metrics}), 22)
        self.assertEqual(len({metric.evidence_id for metric in result.metrics}), 22)
        evidence_by_id = {item.evidence_id: item for item in result.evidence}
        for metric in result.metrics:
            self.assertIn(metric.evidence_id, evidence_by_id)
            self.assertEqual(metric.time_window.start_time, self.start)
            self.assertEqual(metric.time_window.end_time, self.end)
            self.assertEqual(metric.method_version, "1.1")
            self.assertTrue(metric.calculation_method)
            self.assertTrue(metric.missing_data_limitations)
            self.assertIsNotNone(metric.provenance)
            self.assertEqual(metric.provenance.tool_name, "aerotrace_deterministic_forensics")
            evidence = evidence_by_id[metric.evidence_id]
            self.assertEqual(evidence.timestamp_start, self.start)
            self.assertEqual(evidence.timestamp_end, self.end)
            self.assertEqual(evidence.provenance.computed_at, generated)
            if metric.value is not None and not isinstance(metric.value, bool):
                self.assertEqual(len(evidence.structured_values), 1)
                structured = evidence.structured_values[0]
                self.assertEqual(structured.value, metric.value)
                self.assertEqual(structured.unit, metric.unit)
                self.assertEqual(structured.value_nature, "derived")
                self.assertTrue(
                    structured.source_observation_ids
                    or structured.source_meteorological_observation_ids
                    or structured.source_fire_detection_ids
                    or structured.source_metadata_refs
                )

        # PM2.5 metrics.
        observations = ds.air_quality_observations
        self.assertEqual(
            self._metric(result, "pm25_data_completeness").value, 1.0
        )
        self.assertEqual(
            self._metric(result, "pm25_data_completeness").input_references,
            [item.observation_id for item in observations],
        )
        self.assertEqual(self._metric(result, "pm25_episode_count").value, 1)
        self.assertEqual(len(result.episodes), 1)
        episode = result.episodes[0]
        self.assertEqual(episode.start_time, BASE_TIME + timedelta(hours=1))
        self.assertEqual(episode.end_time, BASE_TIME + timedelta(hours=4))
        self.assertEqual(episode.duration_hours, 3)
        self.assertEqual(episode.affected_station_ids, ["station_synth_a", "station_synth_b"])
        self.assertEqual(episode.peak_hourly_station_count, 2)
        self.assertAlmostEqual(episode.peak_hourly_mean_ugm3 or 0.0, 87.5)
        self.assertIsNone(episode.severity)
        self.assertEqual(episode.threshold_value, 60.0)
        self.assertEqual(episode.minimum_affected_stations, 1)
        self.assertEqual(self._metric(result, "pm25_screening_episode").value, 3.0)
        self.assertAlmostEqual(self._metric(result, "pm25_regional_linear_trend").value, 7.25)
        self.assertAlmostEqual(self._metric(result, "pm25_regional_mean_hourly").value, 68.125)
        self.assertAlmostEqual(
            self._metric(result, "station_pm25_linear_trend", station_id="station_synth_a").value,
            7.0,
        )
        self.assertAlmostEqual(
            self._metric(result, "station_pm25_linear_trend", station_id="station_synth_b").value,
            7.5,
        )
        trend_series = self._metric(result, "pm25_regional_mean_hourly").series
        self.assertEqual([point.value for point in trend_series], [45.0, 75.0, 87.5, 65.0])

        # ERA5 wind/BLH/stagnation metrics.
        self.assertEqual(self._metric(result, "era5_data_completeness").value, 1.0)
        self.assertAlmostEqual(self._metric(result, "era5_mean_wind_speed").value, 5.0)
        # u=3 eastward, v=4 northward => wind FROM atan2(3,4)+180 = 216.87 deg.
        self.assertAlmostEqual(
            self._metric(result, "era5_mean_wind_direction").value, 216.86989764584402
        )
        self.assertEqual(self._metric(result, "era5_mean_wind_direction").unit, "degrees_from_north")
        self.assertAlmostEqual(self._metric(result, "boundary_layer_height_mean").value, 525.0)
        self.assertEqual(self._metric(result, "boundary_layer_height_min").value, 300.0)
        self.assertEqual(self._metric(result, "boundary_layer_height_max").value, 800.0)
        self.assertAlmostEqual(self._metric(result, "ventilation_coefficient_mean").value, 2625.0)
        self.assertEqual(self._metric(result, "stagnation_low_wind_fraction").value, 0.0)
        self.assertEqual(self._metric(result, "stagnation_shallow_boundary_layer_fraction").value, 0.5)
        self.assertEqual(self._metric(result, "stagnation_cooccurrence_fraction").value, 0.0)

        # FIRMS metrics.
        self.assertEqual(self._metric(result, "fire_detection_count").value, 2)
        nearest = self._metric(result, "fire_detection_nearest_station_distance_km")
        self.assertAlmostEqual(nearest.value, 0.685277565, places=5)
        self.assertEqual(nearest.details["nearest_detection_id"], "fire_synth_near")
        self.assertEqual(self._metric(result, "fire_detections_within_proximity_radius").value, 1)
        self.assertEqual(self._metric(result, "fire_detection_episode_overlap_count").value, 1)
        self.assertEqual(
            self._metric(result, "fire_detection_proximate_episode_overlap_count").value, 1
        )

        # Hypotheses remain inconclusive with null confidence.
        self.assertEqual(len(result.hypothesis_evidence_summaries), 3)
        for summary in result.hypothesis_evidence_summaries:
            self.assertEqual(summary.outcome, "inconclusive")
            self.assertIsNone(summary.confidence)
            self.assertEqual(summary.supporting_evidence_ids, [])
            self.assertEqual(summary.contradictory_evidence_ids, [])
            self.assertTrue(summary.context_evidence_ids)
            for evidence_id in summary.context_evidence_ids:
                self.assertIn(evidence_id, evidence_by_id)
            self.assertTrue(summary.missing_evidence)
            self.assertTrue(summary.rationale)

        self.assertEqual(result.data_coverage["openaq_pm25"].completeness, 1.0)
        self.assertEqual(len(result.limitations), 4)

    def test_reproducible_for_fixed_ids_and_inputs(self) -> None:
        seed_all(self.paths)
        ds = self._dataset()
        generated = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
        first = run_deterministic_analysis(ds, analysis_id="a1", generated_at=generated)
        second = run_deterministic_analysis(ds, analysis_id="a1", generated_at=generated)
        self.assertEqual(first.model_dump(mode="json"), second.model_dump(mode="json"))

    def test_configurable_thresholds_change_screening_and_are_recorded(self) -> None:
        seed_all(self.paths)
        ds = self._dataset()
        default = run_deterministic_analysis(ds, analysis_id="a_default")
        self.assertEqual(default.episodes[0].duration_hours, 3)
        config = AnalysisConfig(
            pm25_episode_threshold_ugm3=70.0,
            min_affected_stations=2,
            low_wind_threshold_ms=6.0,
            shallow_boundary_layer_threshold_m=700.0,
            fire_proximity_radius_km=0.1,
        )
        result = run_deterministic_analysis(ds, config=config, analysis_id="a_config")
        self.assertEqual(len(result.episodes), 1)
        episode = result.episodes[0]
        self.assertEqual(episode.start_time, BASE_TIME + timedelta(hours=1))
        self.assertEqual(episode.end_time, BASE_TIME + timedelta(hours=3))
        self.assertEqual(episode.duration_hours, 2)
        self.assertEqual(episode.threshold_value, 70.0)
        self.assertEqual(episode.minimum_affected_stations, 2)
        # Wind speed 5 < 6 => low-wind fraction 1.0; BLH 400/300 < 700 => 0.5.
        self.assertEqual(self._metric(result, "stagnation_low_wind_fraction").value, 1.0)
        self.assertEqual(self._metric(result, "stagnation_shallow_boundary_layer_fraction").value, 0.75)
        # Co-occurrence is evaluated per matched wind/BLH grid-time pair.
        self.assertEqual(self._metric(result, "stagnation_cooccurrence_fraction").value, 0.75)
        # Radius 0.1 km excludes nearest fire (0.685 km).
        self.assertEqual(self._metric(result, "fire_detections_within_proximity_radius").value, 0)
        self.assertEqual(
            self._metric(result, "fire_detection_proximate_episode_overlap_count").value, 0
        )
        params = self._metric(result, "pm25_data_completeness").provenance.parameters
        self.assertEqual(params["pm25_episode_threshold_ugm3"], 70.0)
        self.assertEqual(params["fire_proximity_radius_km"], 0.1)
        self.assertIn("CPCB 24-hour PM2.5 standard", params["pm25_episode_threshold_documentation"])
        with self.assertRaises(ValueError):
            AnalysisConfig(pm25_episode_threshold_ugm3=0).validate()
        with self.assertRaises(ValueError):
            AnalysisConfig(min_affected_stations=0).validate()

    def test_missing_pm25_values_are_excluded_not_imputed(self) -> None:
        seed_observations(
            self.paths,
            values={
                "station_synth_a": [None, 80.0, 90.0, 70.0],
                "station_synth_b": [40.0, 70.0, 85.0, 60.0],
            },
        )
        seed_era5(self.paths)
        seed_firms(self.paths)
        ds = self._dataset()
        self.assertEqual(len(ds.air_quality_observations), 8)
        result = run_deterministic_analysis(ds, analysis_id="a_missing")
        completeness = self._metric(result, "pm25_data_completeness")
        self.assertAlmostEqual(completeness.value, 7 / 8)
        self.assertTrue(
            any("excluded from deterministic calculations" in item for item in completeness.missing_data_limitations)
        )
        regional = self._metric(result, "pm25_regional_mean_hourly")
        # Hour 0 has only station_synth_b = 40.0 because station_synth_a is missing.
        self.assertEqual(regional.series[0].value, 40.0)
        self.assertEqual(len(regional.series), 4)
        self.assertAlmostEqual(regional.value, (40.0 + 75.0 + 87.5 + 65.0) / 4)
        self.assertAlmostEqual(
            self._metric(result, "station_pm25_linear_trend", station_id="station_synth_a").value,
            -5.0,
        )
        self.assertEqual(len(ds.temporal_alignment[0].pm25_observation_ids), 1)
        self.assertEqual(len(ds.source_notes["openaq"]), 0)

    def test_missing_sources_produce_null_metrics_and_missing_evidence(self) -> None:
        ds = self._dataset()
        result = run_deterministic_analysis(ds, analysis_id="a_empty")
        expected_null = {
            "pm25_data_completeness",
            "pm25_episode_count",
            "pm25_regional_linear_trend",
            "pm25_regional_mean_hourly",
            "era5_data_completeness",
            "era5_mean_wind_speed",
            "era5_mean_wind_direction",
            "boundary_layer_height_mean",
            "boundary_layer_height_min",
            "boundary_layer_height_max",
            "ventilation_coefficient_mean",
            "stagnation_low_wind_fraction",
            "stagnation_shallow_boundary_layer_fraction",
            "stagnation_cooccurrence_fraction",
            "fire_detection_count",
            "fire_detection_nearest_station_distance_km",
            "fire_detections_within_proximity_radius",
            "fire_detection_episode_overlap_count",
            "fire_detection_proximate_episode_overlap_count",
        }
        names = {metric.metric_name for metric in result.metrics}
        self.assertTrue(expected_null.issubset(names))
        for name in expected_null:
            metric = self._metric(result, name)
            self.assertIsNone(metric.value, msg=name)
        self.assertEqual(result.episodes, [])
        missing_evidence = [
            item for item in result.evidence if item.quality.status == "missing"
        ]
        self.assertEqual(len(missing_evidence), len(expected_null))
        self.assertTrue(
            all("missing_source_data" in item.quality.flags for item in missing_evidence)
        )
        self.assertTrue(all(item.structured_values == [] for item in missing_evidence))
        for summary in result.hypothesis_evidence_summaries:
            self.assertEqual(summary.outcome, "inconclusive")
            self.assertIsNone(summary.confidence)
        self.assertGreaterEqual(len(result.limitations), 7)
        self.assertTrue(any("OpenAQ/PM2.5 evidence is unavailable" in item for item in result.limitations))

    def test_empty_available_firms_store_reports_zero_detections(self) -> None:
        seed_observations(self.paths)
        seed_firms(self.paths, detections=[])
        ds = self._dataset(sources=["openaq", "firms"])
        result = run_deterministic_analysis(ds, analysis_id="a_zero_fires")
        self.assertEqual(self._metric(result, "fire_detection_count").value, 0)
        self.assertEqual(self._metric(result, "fire_detections_within_proximity_radius").value, 0)
        self.assertIsNone(
            self._metric(result, "fire_detection_nearest_station_distance_km").value
        )
        # With no fires in the store, temporal overlap must be zero, not null.
        self.assertEqual(self._metric(result, "fire_detection_episode_overlap_count").value, 0)
        # ERA5 was not requested, so meteorological diagnostics remain null.
        self.assertIsNone(self._metric(result, "era5_mean_wind_speed").value)

    def test_analysis_provenance_lists_only_contributing_sources(self) -> None:
        seed_all(self.paths)
        result = run_deterministic_analysis(
            self._dataset(), analysis_id="a_all_sources"
        )
        self.assertEqual(
            result.provenance.source_datasets,
            ["openaq-v3", "reanalysis-era5-single-levels", "nasa-firms"],
        )
        # Per-metric provenance still names the source metric family it describes.
        self.assertEqual(
            self._metric(result, "pm25_data_completeness").provenance.source_datasets,
            ["openaq-v3"],
        )
        self.assertEqual(
            self._metric(result, "era5_mean_wind_speed").provenance.source_datasets,
            ["reanalysis-era5-single-levels"],
        )
        self.assertEqual(
            self._metric(result, "fire_detection_count").provenance.source_datasets,
            ["nasa-firms"],
        )

    def test_openaq_only_provenance_and_conditional_hypothesis_rationales(self) -> None:
        seed_observations(self.paths)
        ds = self._dataset(sources=["openaq"])
        self.assertEqual(
            ds.source_status,
            {"openaq": "available", "era5": "not_requested", "firms": "not_requested"},
        )
        result = run_deterministic_analysis(ds, analysis_id="a_openaq_only")
        self.assertEqual(result.provenance.source_datasets, ["openaq-v3"])
        summaries = {item.name: item for item in result.hypothesis_evidence_summaries}
        for summary in summaries.values():
            self.assertEqual(summary.outcome, "inconclusive")
            self.assertIsNone(summary.confidence)
            self.assertEqual(summary.supporting_evidence_ids, [])
            self.assertEqual(summary.contradictory_evidence_ids, [])

        accumulation = summaries[
            "Local accumulation under stagnant meteorological conditions"
        ]
        transport = summaries["Regional advection or transport"]
        fire = summaries["Fire or biomass-burning smoke influence"]
        self.assertIn("ERA5 was not requested", accumulation.rationale)
        self.assertIn("ERA5 was not requested", transport.rationale)
        self.assertIn("NASA FIRMS was not requested", fire.rationale)
        self.assertIn("No fire detections are implied", fire.rationale)
        self.assertNotIn("Where FIRMS detections are present", fire.rationale)
        self.assertTrue(
            any(
                "ERA5 meteorological evidence is unavailable" in item
                and "source was not requested" in item
                for item in result.limitations
            )
        )
        self.assertTrue(
            any(
                "NASA FIRMS evidence is unavailable" in item
                and "source was not requested" in item
                for item in result.limitations
            )
        )

    def test_requested_unavailable_or_failed_sources_are_distinct_from_not_requested(self) -> None:
        seed_observations(self.paths)
        ds = self._dataset(sources=["openaq", "era5", "firms"])
        self.assertEqual(
            ds.source_status,
            {"openaq": "available", "era5": "unavailable", "firms": "unavailable"},
        )
        result = run_deterministic_analysis(ds, analysis_id="a_requested_unavailable")
        self.assertEqual(result.provenance.source_datasets, ["openaq-v3"])
        summaries = {item.name: item for item in result.hypothesis_evidence_summaries}
        self.assertIn(
            "ERA5 was unavailable locally",
            summaries["Local accumulation under stagnant meteorological conditions"].rationale,
        )
        self.assertIn(
            "ERA5 was unavailable locally",
            summaries["Regional advection or transport"].rationale,
        )
        fire = summaries["Fire or biomass-burning smoke influence"]
        self.assertIn("NASA FIRMS was unavailable locally", fire.rationale)
        self.assertIn("No fire detections are implied", fire.rationale)
        self.assertNotIn(
            "ERA5 was not requested",
            summaries["Regional advection or transport"].rationale,
        )
        self.assertIn(
            "ERA5 meteorological evidence is unavailable for this analysis.",
            result.limitations,
        )
        self.assertIn(
            "NASA FIRMS evidence is unavailable; fire count and proximity cannot be "
            "distinguished from missing data.",
            result.limitations,
        )

        failed_ds = self._dataset(
            sources=["openaq", "era5", "firms"],
            source_status={
                "openaq": "available",
                "era5": "failed",
                "firms": "unavailable",
            },
        )
        failed_result = run_deterministic_analysis(failed_ds, analysis_id="a_failed")
        self.assertEqual(failed_result.provenance.source_datasets, ["openaq-v3"])
        failed_summaries = {
            item.name: item for item in failed_result.hypothesis_evidence_summaries
        }
        self.assertIn(
            "ERA5 ingestion failed for this investigation dataset",
            failed_summaries["Regional advection or transport"].rationale,
        )
        self.assertIn(
            "NASA FIRMS was unavailable locally",
            failed_summaries["Fire or biomass-burning smoke influence"].rationale,
        )

    def test_persistence_round_trip(self) -> None:
        seed_all(self.paths)
        ds = self._dataset()
        result = run_deterministic_analysis(ds, analysis_id="analysis_round_trip")
        result_path, metadata_path = save_analysis_result(self.paths, result)
        self.assertEqual(
            result_path, self.paths.processed_dir / "analysis" / "analysis_round_trip.json"
        )
        self.assertEqual(
            metadata_path,
            self.paths.metadata_dir / "analysis" / "runs" / "analysis_round_trip.json",
        )
        loaded = load_analysis_result(self.paths, "analysis_round_trip")
        self.assertIsNotNone(loaded)
        assert loaded is not None
        self.assertEqual(loaded.model_dump(mode="json"), result.model_dump(mode="json"))
        self.assertIsNone(load_analysis_result(self.paths, "analysis_missing"))
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(metadata["metric_count"], 22)
        self.assertEqual(metadata["episode_count"], 1)
        self.assertEqual(metadata["evidence_count"], 22)
        self.assertEqual(metadata["result_path"], self.paths.relative(result_path))
        self.assertIn("stagnation_low_wind_fraction", metadata["metric_names"])


if __name__ == "__main__":
    unittest.main()
