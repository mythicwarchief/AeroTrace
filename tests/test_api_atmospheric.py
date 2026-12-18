"""Synthetic API tests for environmental coverage, analysis and ingestion jobs.

All data is seeded synthetic fixture data in temporary directories. No live
network calls are made and no real environmental observations are involved.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from ml.data_processing.era5 import ERA5RequestError
from ml.data_processing.models import IngestionJob, utc_now
from ml.data_processing.storage import DataPaths
from services.api.app.config import Settings, load_settings
from services.api.app.jobs import run_ingestion_job
from services.api.app.main import create_app
from services.api.app.repositories import JobRepository
from tests.synthetic_fixtures import (
    BASE_TIME,
    TEST_BBOX,
    TEST_REGION,
    seed_all,
    seed_observations,
)

WINDOW = {
    "start_time": "2026-12-15T00:00:00Z",
    "end_time": "2026-12-15T04:00:00Z",
}


def make_settings(paths: DataPaths, **overrides) -> Settings:  # type: ignore[no-untyped-def]
    values = dict(
        data_dir=paths.root,
        region=TEST_REGION,
        region_bbox=TEST_BBOX.as_tuple(),
        region_center=(28.6139, 77.2090),
        log_level="CRITICAL",
        firms_map_key=None,
        cdsapi_key=None,
        cdsapi_url=None,
        cdsapi_rc=None,
        openaq_api_key=None,
    )
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


class EnvironmentalCoverageApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()
        self.app = create_app(make_settings(self.paths))
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self._tempdir.cleanup()

    def test_coverage_from_synthetic_local_stores(self) -> None:
        seed_all(self.paths)
        response = self.client.get("/api/v1/environmental/coverage", params=WINDOW)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["region"], TEST_REGION)
        self.assertEqual(body["bbox"], list(TEST_BBOX.as_tuple()))
        self.assertEqual(body["start_time"], "2026-12-15T00:00:00Z")
        self.assertEqual(body["end_time"], "2026-12-15T04:00:00Z")
        sources = body["sources"]
        self.assertEqual(set(sources), {"openaq", "era5", "firms"})
        self.assertEqual(sources["openaq"]["status"], "available")
        self.assertEqual(sources["openaq"]["record_count"], 8)
        self.assertEqual(sources["openaq"]["station_count"], 2)
        self.assertEqual(sources["openaq"]["variables"], ["PM2.5"])
        self.assertEqual(sources["era5"]["status"], "available")
        self.assertEqual(sources["era5"]["record_count"], 80)
        self.assertEqual(sources["era5"]["store_count"], 1)
        self.assertIn("wind_u_10m", sources["era5"]["variables"])
        self.assertEqual(sources["firms"]["status"], "available")
        self.assertEqual(sources["firms"]["record_count"], 2)
        self.assertEqual(sources["firms"]["products"], ["VIIRS_SNPP_NRT"])
        self.assertEqual(body["data_coverage"]["openaq_pm25"]["completeness"], 1.0)
        self.assertEqual(body["data_coverage"]["era5"]["completeness"], 1.0)
        self.assertEqual(body["data_coverage"]["firms"]["observed_records"], 2)
        self.assertTrue(any("not proof" in note for note in sources["firms"]["notes"]))
        self.assertTrue(any("reanalysis" in note for note in sources["era5"]["notes"]))
        self.assertTrue(any("no live upstream check" in note for note in body["data_freshness"]["notes"]))
        self.assertTrue(body["limitations"])

    def test_coverage_empty_store_reports_unavailable_without_fabrication(self) -> None:
        response = self.client.get("/api/v1/environmental/coverage", params=WINDOW)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        for source in ("openaq", "era5", "firms"):
            self.assertEqual(body["sources"][source]["status"], "unavailable")
            self.assertEqual(body["sources"][source]["record_count"], 0)
            self.assertEqual(body["sources"][source]["store_count"], 0)
        self.assertEqual(body["data_coverage"]["openaq_pm25"]["observed_records"], 0)
        self.assertIsNone(body["data_coverage"]["openaq_pm25"]["completeness"])
        self.assertIsNone(body["data_coverage"]["era5"]["completeness"])
        self.assertTrue(
            any("must not be interpreted as zero fires" in note for note in body["sources"]["firms"]["notes"])
        )

    def test_coverage_without_window_returns_summary_only(self) -> None:
        seed_all(self.paths)
        response = self.client.get("/api/v1/environmental/coverage")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIsNone(body["start_time"])
        self.assertIsNone(body["end_time"])
        self.assertEqual(body["data_coverage"], {})
        self.assertEqual(body["sources"]["openaq"]["record_count"], 8)
        self.assertIsNone(body["sources"]["openaq"]["coverage"])

    def test_coverage_validation_errors(self) -> None:
        response = self.client.get(
            "/api/v1/environmental/coverage", params={"start_time": "2026-12-15T00:00:00Z"}
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")

        response = self.client.get(
            "/api/v1/environmental/coverage",
            params={"start_time": "2026-12-15T00:00:00", "end_time": "2026-12-15T01:00:00Z"},
        )
        self.assertEqual(response.status_code, 422)

        response = self.client.get(
            "/api/v1/environmental/coverage",
            params={
                "start_time": "2026-12-15T02:00:00Z",
                "end_time": "2026-12-15T01:00:00Z",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")

        response = self.client.get(
            "/api/v1/environmental/coverage",
            params={**WINDOW, "bbox": "1,2,3"},
        )
        self.assertEqual(response.status_code, 422)

        response = self.client.get(
            "/api/v1/environmental/coverage",
            params={**WINDOW, "bbox": "78.0,29.0,76.5,28.0"},
        )
        self.assertEqual(response.status_code, 422)

    def test_coverage_accepts_pm25_variable_alias(self) -> None:
        seed_observations(self.paths)
        # Rewrite one store using the alternative PM25 spelling to verify alias handling.
        store_path = self.paths.observation_file("station_synth_a")
        payload = json.loads(store_path.read_text(encoding="utf-8"))
        for observation in payload["observations"]:
            observation["variable"] = "pm25"
        store_path.write_text(json.dumps(payload), encoding="utf-8")
        response = self.client.get("/api/v1/environmental/coverage", params=WINDOW)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sources"]["openaq"]["record_count"], 8)
        self.assertEqual(response.json()["sources"]["openaq"]["station_count"], 2)


class AnalysisApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()
        self.app = create_app(make_settings(self.paths))
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.client.close()
        self._tempdir.cleanup()

    def test_analysis_run_lifecycle_and_persistence(self) -> None:
        seed_all(self.paths)
        response = self.client.post("/api/v1/analysis/runs", json=WINDOW)
        self.assertEqual(response.status_code, 201)
        body = response.json()
        analysis_id = body["analysis_id"]
        self.assertTrue(analysis_id.startswith("analysis_"))
        self.assertEqual(response.headers["location"], f"/api/v1/analysis/runs/{analysis_id}")
        self.assertEqual(body["region"], TEST_REGION)
        self.assertEqual(body["start_time"], WINDOW["start_time"])
        self.assertEqual(body["end_time"], WINDOW["end_time"])
        self.assertEqual(len(body["metrics"]), 22)
        self.assertEqual(len(body["episodes"]), 1)
        self.assertEqual(len(body["evidence"]), 22)
        self.assertEqual(len(body["hypothesis_evidence_summaries"]), 3)
        for summary in body["hypothesis_evidence_summaries"]:
            self.assertEqual(summary["outcome"], "inconclusive")
            self.assertIsNone(summary["confidence"])
        for metric in body["metrics"]:
            self.assertIn("metric_name", metric)
            self.assertIn("value", metric)
            self.assertIn("unit", metric)
            self.assertIn("time_window", metric)
            self.assertIn("spatial_scope", metric)
            self.assertIn("input_references", metric)
            self.assertIn("calculation_method", metric)
            self.assertIn("missing_data_limitations", metric)
            self.assertIn("provenance", metric)
            self.assertTrue(metric["missing_data_limitations"])
            self.assertEqual(metric["provenance"]["tool_name"], "aerotrace_deterministic_forensics")

        self.assertTrue(self.paths.analysis_file(analysis_id).is_file())
        self.assertTrue(self.paths.analysis_manifest_file(analysis_id).is_file())
        dataset_id = body["dataset_id"]
        self.assertTrue(self.paths.investigation_dataset_file(dataset_id).is_file())
        self.assertTrue(self.paths.investigation_dataset_metadata_file(dataset_id).is_file())

        fetched = self.client.get(f"/api/v1/analysis/runs/{analysis_id}")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.json()["analysis_id"], analysis_id)

        first_page = self.client.get(
            f"/api/v1/analysis/runs/{analysis_id}/evidence", params={"limit": 5}
        )
        self.assertEqual(first_page.status_code, 200)
        first_body = first_page.json()
        self.assertEqual(first_body["analysis_id"], analysis_id)
        self.assertEqual(first_body["dataset_id"], dataset_id)
        self.assertEqual(len(first_body["items"]), 5)
        self.assertTrue(first_body["pagination"]["has_more"])
        cursor = first_body["pagination"]["next_cursor"]
        self.assertIsNotNone(cursor)

        second_page = self.client.get(
            f"/api/v1/analysis/runs/{analysis_id}/evidence",
            params={"limit": 5, "cursor": cursor},
        )
        self.assertEqual(second_page.status_code, 200)
        second_body = second_page.json()
        self.assertEqual(len(second_body["items"]), 5)
        first_ids = {item["evidence_id"] for item in first_body["items"]}
        second_ids = {item["evidence_id"] for item in second_body["items"]}
        self.assertFalse(first_ids & second_ids)

    def test_analysis_with_custom_config_and_bbox(self) -> None:
        seed_all(self.paths)
        payload = {
            **WINDOW,
            "bbox": [76.5, 28.0, 78.0, 29.0],
            "sources": ["openaq", "era5"],
            "config": {
                "pm25_episode_threshold_ugm3": 70.0,
                "min_affected_stations": 2,
                "low_wind_threshold_ms": 6.0,
                "fire_proximity_radius_km": 25.0,
            },
        }
        response = self.client.post("/api/v1/analysis/runs", json=payload)
        self.assertEqual(response.status_code, 201)
        body = response.json()
        episode = body["episodes"][0]
        self.assertEqual(episode["threshold_value"], 70.0)
        self.assertEqual(episode["minimum_affected_stations"], 2)
        self.assertEqual(episode["duration_hours"], 2)
        metrics = {item["metric_name"]: item for item in body["metrics"]}
        self.assertEqual(metrics["stagnation_low_wind_fraction"]["value"], 1.0)
        # FIRMS was not requested, so fire metrics are null and hypotheses remain inconclusive.
        self.assertIsNone(metrics["fire_detection_count"]["value"])
        self.assertIsNone(metrics["fire_detections_within_proximity_radius"]["value"])
        self.assertEqual(
            body["provenance"]["source_datasets"],
            ["openaq-v3", "reanalysis-era5-single-levels"],
        )
        fire_summary = next(
            item
            for item in body["hypothesis_evidence_summaries"]
            if item["name"] == "Fire or biomass-burning smoke influence"
        )
        self.assertIn("NASA FIRMS was not requested", fire_summary["rationale"])
        self.assertIn("No fire detections are implied", fire_summary["rationale"])
        for summary in body["hypothesis_evidence_summaries"]:
            self.assertEqual(summary["outcome"], "inconclusive")
            self.assertIsNone(summary["confidence"])

    def test_analysis_with_no_local_data_returns_null_diagnostics(self) -> None:
        response = self.client.post("/api/v1/analysis/runs", json=WINDOW)
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["episodes"], [])
        # Per-station trend metrics are absent when no stations are available.
        self.assertEqual(len(body["metrics"]), 19)
        for metric in body["metrics"]:
            if metric["metric_name"] in {
                "pm25_data_completeness",
                "pm25_episode_count",
                "era5_data_completeness",
                "fire_detection_count",
            }:
                self.assertIsNone(metric["value"])
        for summary in body["hypothesis_evidence_summaries"]:
            self.assertEqual(summary["outcome"], "inconclusive")
            self.assertIsNone(summary["confidence"])

    def test_analysis_validation_and_unknown_ids(self) -> None:
        response = self.client.post(
            "/api/v1/analysis/runs",
            json={"start_time": WINDOW["start_time"]},
        )
        self.assertEqual(response.status_code, 422)

        response = self.client.post(
            "/api/v1/analysis/runs",
            json={
                "start_time": WINDOW["end_time"],
                "end_time": WINDOW["start_time"],
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")

        response = self.client.post(
            "/api/v1/analysis/runs",
            json={
                "start_time": "2026-12-15T00:00:00+05:30",
                "end_time": WINDOW["end_time"],
            },
        )
        self.assertEqual(response.status_code, 422)

        response = self.client.post(
            "/api/v1/analysis/runs",
            json={**WINDOW, "sources": []},
        )
        self.assertEqual(response.status_code, 422)

        response = self.client.post(
            "/api/v1/analysis/runs",
            json={**WINDOW, "sources": ["unknown"]},
        )
        self.assertEqual(response.status_code, 422)

        response = self.client.post(
            "/api/v1/analysis/runs",
            json={**WINDOW, "bbox": [1.0, 2.0, 3.0]},
        )
        self.assertEqual(response.status_code, 422)

        response = self.client.post(
            "/api/v1/analysis/runs",
            json={**WINDOW, "config": {"pm25_episode_threshold_ugm3": 0}},
        )
        self.assertEqual(response.status_code, 422)

        response = self.client.post(
            "/api/v1/analysis/runs",
            json={**WINDOW, "unexpected": True},
        )
        self.assertEqual(response.status_code, 422)

        response = self.client.get("/api/v1/analysis/runs/analysis_missing")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "NOT_FOUND")

        response = self.client.get("/api/v1/analysis/runs/..%2Fescape")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "NOT_FOUND")


class IngestionCredentialAndJobApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()

    def tearDown(self) -> None:
        self._tempdir.cleanup()

    def _client(self, **overrides) -> TestClient:  # type: ignore[no-untyped-def]
        return TestClient(create_app(make_settings(self.paths, **overrides)))

    def test_missing_credentials_return_data_unavailable(self) -> None:
        with self._client() as client, mock.patch(
            "services.api.app.routers.ingestion.resolve_cds_config", return_value=None
        ):
            era5 = client.post(
                "/api/v1/ingestion/jobs",
                json={"job_type": "era5", **WINDOW},
            )
            self.assertEqual(era5.status_code, 503)
            self.assertEqual(era5.json()["error"]["code"], "DATA_UNAVAILABLE")
            self.assertIn(
                "CDSAPI_KEY",
                era5.json()["error"]["details"]["required_environment_variables"],
            )

            firms = client.post(
                "/api/v1/ingestion/jobs",
                json={"job_type": "firms", **WINDOW},
            )
            self.assertEqual(firms.status_code, 503)
            self.assertEqual(
                firms.json()["error"]["details"]["required_environment_variable"],
                "FIRMS_MAP_KEY",
            )

            atmospheric = client.post(
                "/api/v1/ingestion/jobs",
                json={"job_type": "atmospheric", "sources": ["era5", "firms"], **WINDOW},
            )
            self.assertEqual(atmospheric.status_code, 503)
            missing = atmospheric.json()["error"]["details"]["missing"]
            self.assertEqual({item["source"] for item in missing}, {"era5", "firms"})

            openaq_atmospheric = client.post(
                "/api/v1/ingestion/jobs",
                json={"job_type": "atmospheric", "sources": ["openaq"], **WINDOW},
            )
            self.assertEqual(openaq_atmospheric.status_code, 503)
            self.assertEqual(
                openaq_atmospheric.json()["error"]["details"]["missing"][0][
                    "required_environment_variable"
                ],
                "OPENAQ_API_KEY",
            )

    def test_configured_atmospheric_jobs_queue_with_normalised_parameters(self) -> None:
        settings = dict(
            firms_map_key="fake-firms-key",
            cdsapi_key="fake-cds-key",
            cdsapi_url="https://cds.example/api",
            openaq_api_key="fake-openaq-key",
        )
        with self._client(**settings) as client, mock.patch(
            "services.api.app.routers.ingestion.run_ingestion_job", return_value=None
        ):
            era5 = client.post(
                "/api/v1/ingestion/jobs",
                json={
                    "job_type": "era5",
                    **WINDOW,
                    "variables": ["10m_u_component_of_wind", "blh"],
                },
            )
            self.assertEqual(era5.status_code, 202)
            self.assertEqual(
                era5.json()["parameters"]["variables"],
                ["wind_u_10m", "boundary_layer_height"],
            )
            self.assertEqual(
                era5.json()["parameters"]["dataset"], "reanalysis-era5-single-levels"
            )

            firms = client.post(
                "/api/v1/ingestion/jobs",
                json={
                    "job_type": "firms",
                    **WINDOW,
                    "products": ["viirs_snpp_nrt"],
                    "check_availability": True,
                },
            )
            self.assertEqual(firms.status_code, 202)
            self.assertEqual(firms.json()["parameters"]["products"], ["VIIRS_SNPP_NRT"])
            self.assertTrue(firms.json()["parameters"]["check_availability"])

            atmospheric = client.post(
                "/api/v1/ingestion/jobs",
                json={"job_type": "atmospheric", **WINDOW},
            )
            self.assertEqual(atmospheric.status_code, 202)
            parameters = atmospheric.json()["parameters"]
            self.assertEqual(parameters["sources"], ["era5", "firms"])
            self.assertIn("era5_variables", parameters)
            self.assertIn("firms_products", parameters)
            self.assertEqual(parameters["region"], TEST_REGION)

    def test_ingestion_validation_errors(self) -> None:
        settings = dict(
            firms_map_key="fake-firms-key",
            cdsapi_key="fake-cds-key",
            cdsapi_url="https://cds.example/api",
        )
        with self._client(**settings) as client, mock.patch(
            "services.api.app.routers.ingestion.run_ingestion_job", return_value=None
        ):
            missing_window = client.post("/api/v1/ingestion/jobs", json={"job_type": "era5"})
            self.assertEqual(missing_window.status_code, 422)
            self.assertEqual(missing_window.json()["error"]["code"], "VALIDATION_ERROR")

            reversed_window = client.post(
                "/api/v1/ingestion/jobs",
                json={
                    "job_type": "firms",
                    "start_time": WINDOW["end_time"],
                    "end_time": WINDOW["start_time"],
                },
            )
            self.assertEqual(reversed_window.status_code, 400)
            self.assertEqual(reversed_window.json()["error"]["code"], "INVALID_REQUEST")

            unknown_variable = client.post(
                "/api/v1/ingestion/jobs",
                json={"job_type": "era5", **WINDOW, "variables": ["not_a_variable"]},
            )
            self.assertEqual(unknown_variable.status_code, 422)
            self.assertEqual(unknown_variable.json()["error"]["code"], "VALIDATION_ERROR")

            unknown_product = client.post(
                "/api/v1/ingestion/jobs",
                json={"job_type": "firms", **WINDOW, "products": ["UNKNOWN"]},
            )
            self.assertEqual(unknown_product.status_code, 422)

            bad_bbox = client.post(
                "/api/v1/ingestion/jobs",
                json={"job_type": "firms", **WINDOW, "bbox": [78.0, 29.0, 76.5, 28.0]},
            )
            self.assertEqual(bad_bbox.status_code, 422)

            unsupported = client.post(
                "/api/v1/ingestion/jobs",
                json={"job_type": "era5", **WINDOW, "products": ["VIIRS_SNPP_NRT"]},
            )
            self.assertEqual(unsupported.status_code, 422)
            self.assertIn(
                "products", unsupported.json()["error"]["details"]["unexpected_fields"]
            )

    def test_atmospheric_job_partial_and_total_failure_status(self) -> None:
        repository = JobRepository(self.paths)
        settings = make_settings(
            self.paths,
            firms_map_key="fake-firms-key",
            cdsapi_key="fake-cds-key",
            cdsapi_url="https://cds.example/api",
        )

        class FakeOutcome:
            def to_dict(self) -> dict[str, object]:
                return {"run_id": "firms_fake_run", "job_type": "firms", "counts": {}}

        job = IngestionJob(
            job_id="job_atmospheric_partial",
            job_type="atmospheric",
            status="queued",
            created_at=utc_now(),
            parameters={
                "region": TEST_REGION,
                "bbox": list(TEST_BBOX.as_tuple()),
                "start_time": WINDOW["start_time"],
                "end_time": WINDOW["end_time"],
                "sources": ["era5", "firms"],
                "era5_variables": ["wind_u_10m"],
                "firms_products": ["VIIRS_SNPP_NRT"],
            },
        )
        repository.save(job)
        with mock.patch(
            "services.api.app.jobs._run_era5_job",
            side_effect=ERA5RequestError("synthetic ERA5 failure"),
        ), mock.patch(
            "services.api.app.jobs._run_firms_job", return_value=FakeOutcome()
        ):
            run_ingestion_job(settings, self.paths, job.job_id, "req_test")
        completed = repository.load(job.job_id)
        assert completed is not None
        self.assertEqual(completed.status, "completed")
        self.assertEqual(completed.result["status"], "completed")
        self.assertEqual(completed.result["source_status"]["era5"], "failed")
        self.assertEqual(completed.result["source_status"]["firms"], "completed")
        self.assertEqual(completed.result["sources"]["firms"]["run_id"], "firms_fake_run")
        self.assertIn("era5", completed.result["partial_failures"])

        failed_job = IngestionJob(
            job_id="job_atmospheric_failed",
            job_type="atmospheric",
            status="queued",
            created_at=utc_now(),
            parameters={
                "region": TEST_REGION,
                "bbox": list(TEST_BBOX.as_tuple()),
                "start_time": WINDOW["start_time"],
                "end_time": WINDOW["end_time"],
                "sources": ["era5", "firms"],
                "era5_variables": ["wind_u_10m"],
                "firms_products": ["VIIRS_SNPP_NRT"],
            },
        )
        repository.save(failed_job)
        with mock.patch(
            "services.api.app.jobs._run_era5_job",
            side_effect=ERA5RequestError("synthetic ERA5 failure"),
        ), mock.patch(
            "services.api.app.jobs._run_firms_job",
            side_effect=ERA5RequestError("synthetic FIRMS failure"),
        ):
            run_ingestion_job(settings, self.paths, failed_job.job_id, "req_test")
        failed = repository.load(failed_job.job_id)
        assert failed is not None
        self.assertEqual(failed.status, "failed")
        self.assertIsNotNone(failed.error)
        assert failed.error is not None
        self.assertEqual(failed.error.code, "ERA5_REQUEST_REJECTED")
        self.assertEqual(
            failed.error.details["failed_sources"], ["era5", "firms"]
        )
        self.assertIn("source_errors", failed.error.details)


class SettingsTests(unittest.TestCase):
    def test_new_atmospheric_settings_parsing(self) -> None:
        env = {
            "FIRMS_MAP_KEY": "firms-key",
            "FIRMS_BASE_URL": "https://firms.example/api",
            "FIRMS_PRODUCTS": "VIIRS_SNPP_NRT, MODIS_NRT",
            "CDSAPI_KEY": "cds-key",
            "CDSAPI_URL": "https://cds.example/api",
            "CDSAPI_RC": "C:/secrets/cdsapirc",
            "ERA5_DATASET": "reanalysis-era5-single-levels",
            "ERA5_VARIABLES": "wind_u_10m, boundary_layer_height",
            "ANALYSIS_PM25_EPISODE_THRESHOLD_UGM3": "75.5",
            "ANALYSIS_MIN_AFFECTED_STATIONS": "2",
            "ANALYSIS_LOW_WIND_THRESHOLD_MS": "2.5",
            "ANALYSIS_SHALLOW_BOUNDARY_LAYER_THRESHOLD_M": "450",
            "ANALYSIS_FIRE_PROXIMITY_RADIUS_KM": "80",
        }
        settings = load_settings(env=env, dotenv_path=None)
        self.assertEqual(settings.firms_map_key, "firms-key")
        self.assertEqual(settings.firms_base_url, "https://firms.example/api")
        self.assertEqual(settings.firms_products, ("VIIRS_SNPP_NRT", "MODIS_NRT"))
        self.assertEqual(settings.cdsapi_key, "cds-key")
        self.assertEqual(settings.cdsapi_url, "https://cds.example/api")
        self.assertEqual(settings.cdsapi_rc, "C:/secrets/cdsapirc")
        self.assertEqual(settings.era5_dataset, "reanalysis-era5-single-levels")
        self.assertEqual(
            settings.era5_variables, ("wind_u_10m", "boundary_layer_height")
        )
        self.assertEqual(settings.analysis_pm25_episode_threshold_ugm3, 75.5)
        self.assertEqual(settings.analysis_min_affected_stations, 2)
        self.assertEqual(settings.analysis_low_wind_threshold_ms, 2.5)
        self.assertEqual(settings.analysis_shallow_boundary_layer_threshold_m, 450.0)
        self.assertEqual(settings.analysis_fire_proximity_radius_km, 80.0)

    def test_defaults_do_not_require_credentials(self) -> None:
        settings = load_settings(env={}, dotenv_path=None)
        self.assertIsNone(settings.firms_map_key)
        self.assertIsNone(settings.cdsapi_key)
        self.assertEqual(settings.era5_dataset, "reanalysis-era5-single-levels")
        self.assertEqual(settings.analysis_pm25_episode_threshold_ugm3, 60.0)
        self.assertEqual(settings.analysis_fire_proximity_radius_km, 100.0)


if __name__ == "__main__":
    unittest.main()
