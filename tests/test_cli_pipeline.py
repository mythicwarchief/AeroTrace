"""Synthetic tests for the reproducible atmospheric pipeline CLI.

The CLI is run in local-only mode (``--no-ingest``) against seeded synthetic
fixture data. No live API calls or real environmental records are involved.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from ml.data_processing.storage import DataPaths
from scripts import run_atmospheric_pipeline as cli
from services.api.app.config import Settings
from tests.synthetic_fixtures import BASE_TIME, TEST_BBOX, TEST_REGION, seed_all
from tests.test_era5 import _default_variable_data, _write_synthetic_netcdf


class AtmosphericCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()
        seed_all(self.paths)
        self.settings = Settings(
            data_dir=self.paths.root,
            region=TEST_REGION,
            region_bbox=TEST_BBOX.as_tuple(),
            region_center=(28.6139, 77.2090),
            log_level="CRITICAL",
        )
        self.start = BASE_TIME.strftime("%Y-%m-%dT%H:%M:%SZ")
        self.end = (BASE_TIME.replace(hour=4)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def tearDown(self) -> None:
        self._tempdir.cleanup()

    def _argv(self, *extra: str) -> list[str]:
        return [
            "--no-ingest",
            "--start",
            self.start,
            "--end",
            self.end,
            "--sources",
            "openaq,era5,firms",
            "--bbox",
            "76.5,28.0,78.0,29.0",
            *extra,
        ]

    def test_local_only_pipeline_writes_dataset_and_analysis_outputs(self) -> None:
        with mock.patch.object(cli, "load_settings", return_value=self.settings):
            output = cli.run_pipeline(self._argv())
        self.assertEqual(output["status"], "completed")
        self.assertEqual(output["region"], TEST_REGION)
        self.assertEqual(output["bbox"], [76.5, 28.0, 78.0, 29.0])
        self.assertEqual(output["sources_requested"], ["openaq", "era5", "firms"])
        self.assertEqual(output["source_status"], {
            "openaq": "available",
            "era5": "available",
            "firms": "available",
        })
        self.assertEqual(output["ingestion"], {})
        self.assertEqual(output["ingestion_errors"], {})
        dataset = output["dataset"]
        self.assertEqual(dataset["counts"]["air_quality_observations"], 8)
        self.assertEqual(dataset["counts"]["meteorological_observations"], 80)
        self.assertEqual(dataset["counts"]["fire_detections"], 2)
        self.assertEqual(dataset["counts"]["temporal_alignment_hours"], 4)
        self.assertTrue((self.paths.root / dataset["path"]).is_file())
        self.assertTrue((self.paths.root / dataset["metadata_path"]).is_file())
        self.assertTrue(dataset["path"].startswith("processed/investigation_datasets/"))
        self.assertTrue(dataset["metadata_path"].startswith("metadata/investigation_datasets/"))

        analysis = output["analysis"]
        self.assertEqual(analysis["metric_count"], 22)
        self.assertEqual(analysis["episode_count"], 1)
        self.assertEqual(analysis["evidence_count"], 22)
        self.assertIn("pm25_episode_count", analysis["metric_names"])
        self.assertIn("fire_detection_count", analysis["metric_names"])
        self.assertTrue((self.paths.root / analysis["path"]).is_file())
        self.assertTrue((self.paths.root / analysis["metadata_path"]).is_file())
        self.assertTrue(analysis["path"].startswith("processed/analysis/"))
        self.assertTrue(analysis["metadata_path"].startswith("metadata/analysis/runs/"))
        self.assertTrue(all(item["outcome"] == "inconclusive" for item in analysis["hypotheses"]))
        self.assertTrue(all(item["confidence"] is None for item in analysis["hypotheses"]))

        analysis_payload = json.loads(
            (self.paths.root / analysis["path"]).read_text(encoding="utf-8")
        )
        self.assertEqual(analysis_payload["analysis_id"], analysis["analysis_id"])
        self.assertEqual(len(analysis_payload["evidence"]), 22)
        for summary in analysis_payload["hypothesis_evidence_summaries"]:
            self.assertEqual(summary["outcome"], "inconclusive")
            self.assertIsNone(summary["confidence"])

    def test_skip_analysis_option(self) -> None:
        with mock.patch.object(cli, "load_settings", return_value=self.settings):
            output = cli.run_pipeline(self._argv("--skip-analysis"))
        self.assertEqual(output["status"], "completed")
        self.assertNotIn("analysis", output)
        self.assertFalse(list(self.paths.analysis_dir.glob("*.json")))

    def test_threshold_overrides_are_applied_and_reproducible(self) -> None:
        argv = self._argv(
            "--pm25-episode-threshold-ugm3",
            "70",
            "--min-affected-stations",
            "2",
            "--low-wind-threshold-ms",
            "6",
            "--fire-proximity-radius-km",
            "0.1",
        )
        with mock.patch.object(cli, "load_settings", return_value=self.settings):
            first = cli.run_pipeline(argv)
        with mock.patch.object(cli, "load_settings", return_value=self.settings):
            second = cli.run_pipeline(argv)
        # Analysis IDs depend on generation time, but metric values must be deterministic.
        first_payload = json.loads(
            (self.paths.root / first["analysis"]["path"]).read_text(encoding="utf-8")
        )
        second_payload = json.loads(
            (self.paths.root / second["analysis"]["path"]).read_text(encoding="utf-8")
        )
        first_values = {
            (item["metric_name"], item["details"].get("station_id")): item["value"]
            for item in first_payload["metrics"]
        }
        second_values = {
            (item["metric_name"], item["details"].get("station_id")): item["value"]
            for item in second_payload["metrics"]
        }
        self.assertEqual(first_values, second_values)
        self.assertEqual(first_payload["episodes"][0]["duration_hours"], 2)
        self.assertEqual(first_payload["episodes"][0]["threshold_value"], 70.0)
        self.assertEqual(first_payload["episodes"][0]["minimum_affected_stations"], 2)
        metrics = {
            item["metric_name"]: item for item in first_payload["metrics"]
        }
        self.assertEqual(metrics["stagnation_low_wind_fraction"]["value"], 1.0)
        self.assertEqual(metrics["fire_detections_within_proximity_radius"]["value"], 0)

    def test_invalid_source_and_window_report_structured_error(self) -> None:
        stdout = io.StringIO()
        with mock.patch.object(cli, "load_settings", return_value=self.settings), contextlib.redirect_stdout(stdout):
            exit_code = cli.main(["--no-ingest", "--start", self.start, "--end", self.end, "--sources", "unknown"])
        self.assertEqual(exit_code, 1)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["status"], "error")
        self.assertEqual(payload["error"]["code"], "INVALID_ARGUMENT")

        stdout = io.StringIO()
        with mock.patch.object(cli, "load_settings", return_value=self.settings), contextlib.redirect_stdout(stdout):
            exit_code = cli.main(["--no-ingest", "--start", self.end, "--end", self.start, "--sources", "openaq"])
        self.assertEqual(exit_code, 1)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["status"], "error")
        self.assertIn("--end must be after --start", payload["error"]["message"])

    def test_missing_local_sources_complete_with_missing_metrics(self) -> None:
        empty_paths = DataPaths(self.root / "empty_data")
        empty_paths.ensure_directories()
        settings = Settings(
            data_dir=empty_paths.root,
            region=TEST_REGION,
            region_bbox=TEST_BBOX.as_tuple(),
            region_center=(28.6139, 77.2090),
            log_level="CRITICAL",
        )
        with mock.patch.object(cli, "load_settings", return_value=settings):
            output = cli.run_pipeline(self._argv())
        self.assertEqual(output["status"], "completed")
        self.assertEqual(output["source_status"], {
            "openaq": "unavailable",
            "era5": "unavailable",
            "firms": "unavailable",
        })
        self.assertEqual(output["dataset"]["counts"]["air_quality_observations"], 0)
        self.assertEqual(output["dataset"]["counts"]["meteorological_observations"], 0)
        self.assertEqual(output["dataset"]["counts"]["fire_detections"], 0)
        self.assertEqual(output["analysis"]["episode_count"], 0)
        self.assertTrue(all(item["outcome"] == "inconclusive" for item in output["analysis"]["hypotheses"]))


    def _local_era5_file(self) -> Path:
        netcdf = self.root / "local_era5.nc"
        times = [BASE_TIME + timedelta(hours=index) for index in range(4)]
        _write_synthetic_netcdf(
            netcdf,
            times=times,
            variables=_default_variable_data(4),
        )
        return netcdf

    def test_era5_file_ingests_local_netcdf_without_live_client(self) -> None:
        netcdf = self._local_era5_file()
        argv = [
            "--start",
            self.start,
            "--end",
            self.end,
            "--sources",
            "era5",
            "--bbox",
            "76.5,28.0,78.0,29.0",
            "--era5-file",
            str(netcdf),
            "--skip-analysis",
        ]
        local_paths = DataPaths(self.root / "local_era5_data")
        local_paths.ensure_directories()
        settings = Settings(
            data_dir=local_paths.root,
            region=TEST_REGION,
            region_bbox=TEST_BBOX.as_tuple(),
            region_center=(28.6139, 77.2090),
            log_level="CRITICAL",
        )
        with mock.patch.object(cli, "load_settings", return_value=settings), mock.patch.object(
            cli,
            "ERA5Client",
            side_effect=AssertionError("live CDS client must not be created"),
        ):
            output = cli.run_pipeline(argv)
        self.assertEqual(output["status"], "completed")
        self.assertEqual(output["sources_requested"], ["era5"])
        self.assertEqual(output["source_status"].get("era5"), "available")
        self.assertEqual(output["ingestion_errors"], {})
        self.assertEqual(
            output["ingestion"]["era5"]["counts"]["observations_created"], 80
        )
        self.assertEqual(
            output["ingestion"]["era5"]["counts"]["local_files_ingested"], 1
        )
        self.assertEqual(
            output["ingestion"]["era5"]["counts"]["cds_requests_completed"], 0
        )
        self.assertEqual(
            output["dataset"]["counts"]["meteorological_observations"], 80
        )
        self.assertNotIn("analysis", output)

    def test_era5_file_option_rejects_invalid_combinations_and_missing_file(
        self,
    ) -> None:
        netcdf = self._local_era5_file()
        cases = [
            (
                [
                    "--start",
                    self.start,
                    "--end",
                    self.end,
                    "--sources",
                    "openaq",
                    "--era5-file",
                    str(netcdf),
                ],
                "requires --sources to include era5",
            ),
            (
                [
                    "--start",
                    self.start,
                    "--end",
                    self.end,
                    "--sources",
                    "era5",
                    "--no-ingest",
                    "--era5-file",
                    str(netcdf),
                ],
                "cannot be combined with --no-ingest",
            ),
            (
                [
                    "--start",
                    self.start,
                    "--end",
                    self.end,
                    "--sources",
                    "era5",
                    "--era5-file",
                    str(self.root / "missing_era5.nc"),
                ],
                "does not exist or is not a file",
            ),
        ]
        with mock.patch.object(cli, "load_settings", return_value=self.settings):
            for argv, expected_message in cases:
                with self.subTest(expected=expected_message):
                    stdout = io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        exit_code = cli.main(argv)
                    self.assertEqual(exit_code, 1)
                    payload = json.loads(stdout.getvalue())
                    self.assertEqual(payload["status"], "error")
                    self.assertIn(
                        expected_message, payload["error"]["message"]
                    )


if __name__ == "__main__":
    unittest.main()
