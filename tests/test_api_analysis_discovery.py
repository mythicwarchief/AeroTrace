"""Persisted analysis discovery with synthetic inputs; no network or model calls."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from ml.data_processing.evidence import AnalysisResult
from ml.data_processing.storage import DataPaths, write_json_atomic
from ml.feature_engineering.analysis import save_analysis_result
from services.api.app.main import create_app
from services.api.app.pagination import encode_cursor
from tests.test_api_investigations import WINDOW, make_settings
from tests.synthetic_fixtures import seed_all


class AnalysisDiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.paths = DataPaths(Path(self.temp.name) / "data")
        self.paths.ensure_directories()
        self.client = TestClient(create_app(make_settings(self.paths)))

    def tearDown(self) -> None:
        self.client.close()
        self.temp.cleanup()

    def seed_runs(self) -> AnalysisResult:
        seed_all(self.paths)
        response = self.client.post("/api/v1/analysis/runs", json=WINDOW)
        self.assertEqual(response.status_code, 201, response.text)
        result = AnalysisResult.model_validate(response.json())
        self.paths.analysis_file(result.analysis_id).unlink()
        for name in ("analysis_a", "analysis_b", "analysis_c"):
            save_analysis_result(self.paths, result.model_copy(update={"analysis_id": name}))
        return result

    def test_empty_discovery_and_openapi(self) -> None:
        response = self.client.get("/api/v1/analysis/runs")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "items": [],
            "pagination": {"limit": 100, "next_cursor": None, "has_more": False},
        })
        self.assertIn("get", self.client.get("/openapi.json").json()["paths"]["/api/v1/analysis/runs"])

    def test_compact_metadata_and_retrievable_ids(self) -> None:
        result = self.seed_runs()
        response = self.client.get("/api/v1/analysis/runs")
        self.assertEqual(response.status_code, 200, response.text)
        items = response.json()["items"]
        self.assertEqual([item["analysis_id"] for item in items], [
            "analysis_a", "analysis_b", "analysis_c",
        ])
        item = items[0]
        self.assertEqual(item["dataset_id"], result.dataset_id)
        self.assertEqual(item["episode_count"], len(result.episodes))
        self.assertEqual(item["metric_count"], len(result.metrics))
        self.assertEqual(item["evidence_count"], len(result.evidence))
        self.assertEqual(item["source_references"], result.source_references)
        self.assertEqual(item["limitations"], result.limitations)
        self.assertEqual(item["data_coverage"], result.model_dump(mode="json")["data_coverage"])
        self.assertEqual(item["data_freshness"], result.model_dump(mode="json")["data_freshness"])
        for field in ("metrics", "episodes", "evidence", "observation_ids", "provenance"):
            self.assertNotIn(field, item)
        full = self.client.get("/api/v1/analysis/runs/analysis_a")
        self.assertEqual(full.status_code, 200)
        self.assertEqual(len(full.json()["episodes"]), item["episode_count"])

    def test_pagination_no_duplicates(self) -> None:
        self.seed_runs()
        ids = []
        cursor = None
        for _ in range(3):
            params = {"limit": 1}
            if cursor:
                params["cursor"] = cursor
            body = self.client.get("/api/v1/analysis/runs", params=params).json()
            ids.extend(item["analysis_id"] for item in body["items"])
            cursor = body["pagination"]["next_cursor"]
        self.assertEqual(ids, ["analysis_a", "analysis_b", "analysis_c"])
        self.assertIsNone(cursor)
        empty = self.client.get("/api/v1/analysis/runs", params={
            "cursor": encode_cursor({"analysis_id": "analysis_z"}),
        })
        self.assertEqual(empty.json()["items"], [])

    def test_region_dataset_and_half_open_window_filters(self) -> None:
        result = self.seed_runs()
        match = self.client.get("/api/v1/analysis/runs", params={
            "region": result.region.swapcase(), "dataset_id": result.dataset_id,
            "start_time": WINDOW["start_time"], "end_time": WINDOW["end_time"],
        })
        self.assertEqual(len(match.json()["items"]), 3)
        for params in (
            {"region": "not this region"}, {"dataset_id": "dataset_missing"},
            {"start_time": WINDOW["end_time"]}, {"end_time": WINDOW["start_time"]},
        ):
            with self.subTest(params=params):
                response = self.client.get("/api/v1/analysis/runs", params=params)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["items"], [])

    def test_invalid_cursors_and_queries(self) -> None:
        for cursor in ("broken", "", encode_cursor({"station_id": "x"}),
                       encode_cursor({"analysis_id": []})):
            with self.subTest(cursor=cursor):
                response = self.client.get("/api/v1/analysis/runs", params={"cursor": cursor})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["code"], "INVALID_CURSOR")
        for params in ({"limit": 0}, {"limit": 501}, {"start_time": "invalid"},
                       {"start_time": "2026-12-15T00:00:00+01:00"},
                       {"start_time": WINDOW["end_time"], "end_time": WINDOW["start_time"]}):
            with self.subTest(params=params):
                response = self.client.get("/api/v1/analysis/runs", params=params)
                self.assertIn(response.status_code, (400, 422))

    def test_corrupt_or_mismatched_results_fail_explicitly(self) -> None:
        self.paths.analysis_file("analysis_bad").write_text("{bad", encoding="utf-8")
        response = self.client.get("/api/v1/analysis/runs")
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.json()["error"]["code"], "DATA_UNAVAILABLE")
        result = self.seed_runs()
        write_json_atomic(self.paths.analysis_file("analysis_bad"), result)
        response = self.client.get("/api/v1/analysis/runs")
        self.assertEqual(response.status_code, 503)

    def test_discovery_does_not_write_results_or_run_analysis(self) -> None:
        self.seed_runs()
        before = {path: path.read_bytes() for path in self.paths.analysis_dir.iterdir()}
        with patch("services.api.app.routers.analysis.run_deterministic_analysis",
                   side_effect=AssertionError("discovery must be read-only")):
            response = self.client.get("/api/v1/analysis/runs")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(before, {path: path.read_bytes() for path in self.paths.analysis_dir.iterdir()})
