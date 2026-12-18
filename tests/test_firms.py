"""Synthetic tests for the NASA FIRMS client and ingestion pipeline.

All HTTP traffic is served by ``httpx.MockTransport``; no live NASA FIRMS
requests are made. CSV bodies are synthetic test fixtures.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from ml.data_processing.firms import (
    FIRMSAuthenticationError,
    FIRMSClient,
    FIRMSConfigurationError,
    FIRMSIngestion,
    FIRMSIngestionConfig,
    FIRMSIngestionError,
    FIRMSRateLimitError,
    FIRMSRequestError,
    FIRMSServerError,
    resolve_products,
    validate_firms_product,
)
from ml.data_processing.spatial import BoundingBox
from ml.data_processing.storage import DataPaths

MAP_KEY = "testmapkey1234567890abcdefghijkl"
BBOX = BoundingBox(west=76.5, south=28.0, east=78.0, north=29.0)
BASE = datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc)

CSV_HEADER = (
    "country_id,latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,"
    "satellite,instrument,confidence,version,bright_ti5,frp,daynight\n"
)
CSV_ROW_NEAR = (
    "IND,28.62,77.21,310.1,0.5,0.4,2026-12-15,0530,N20,VIIRS,high,2.0NRT,295.0,12.5,N\n"
)
CSV_ROW_DUPLICATE = CSV_ROW_NEAR
CSV_ROW_OUTSIDE_BBOX = (
    "IND,30.00,70.00,305.0,0.5,0.4,2026-12-15,0630,N20,VIIRS,nominal,2.0NRT,290.0,5.0,D\n"
)
CSV_ROW_OUTSIDE_WINDOW = (
    "IND,28.70,77.30,300.0,0.5,0.4,2026-12-14,2300,N20,VIIRS,low,2.0NRT,290.0,1.0,N\n"
)
CSV_ROW_SECOND = (
    "IND,28.64,77.24,315.0,0.5,0.4,2026-12-20,1200,N20,VIIRS,75,2.0NRT,298.0,20.0,D\n"
)


class FIRMSClientTests(unittest.TestCase):
    def _client(self, handler, **kwargs) -> FIRMSClient:  # type: ignore[no-untyped-def]
        defaults = dict(
            base_url="https://firms.example/api",
            max_retries=2,
            backoff_base_seconds=0.0,
            min_interval_seconds=0.0,
            sleep=lambda _seconds: None,
            monotonic=lambda: 0.0,
        )
        defaults.update(kwargs)
        return FIRMSClient(MAP_KEY, transport=httpx.MockTransport(handler), **defaults)

    def test_configuration_and_validation_errors(self) -> None:
        with self.assertRaises(FIRMSConfigurationError):
            FIRMSClient(None)
        with self.assertRaises(FIRMSRequestError):
            validate_firms_product("UNKNOWN_PRODUCT")
        self.assertEqual(validate_firms_product("viirs_snpp_nrt"), "VIIRS_SNPP_NRT")
        self.assertEqual(resolve_products(["VIIRS_SNPP_NRT", "viirs_snpp_nrt"]), ["VIIRS_SNPP_NRT"])
        with self.assertRaises(FIRMSIngestionError):
            resolve_products([])
        client = self._client(lambda request: httpx.Response(200, text=CSV_HEADER))
        try:
            with self.assertRaises(FIRMSRequestError):
                client.fetch_area_csv(product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=6)
            with self.assertRaises(FIRMSRequestError):
                client.fetch_area_csv(
                    product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1, date="15-12-2026"
                )
        finally:
            client.close()

    def test_area_request_url_and_verbatim_response(self) -> None:
        captured: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured.append(request)
            return httpx.Response(200, text=CSV_HEADER + CSV_ROW_NEAR, headers={"content-type": "text/csv"})

        client = self._client(handler)
        try:
            response = client.fetch_area_csv(
                product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1, date="2026-12-15"
            )
        finally:
            client.close()
        self.assertEqual(len(captured), 1)
        request = captured[0]
        expected_path = (
            f"/api/area/csv/{MAP_KEY}/VIIRS_SNPP_NRT/76.5,28.0,78.0,29.0/1/2026-12-15"
        )
        self.assertEqual(request.url.path, expected_path)
        self.assertNotIn(MAP_KEY, response.endpoint)
        self.assertEqual(response.text, CSV_HEADER + CSV_ROW_NEAR)
        self.assertEqual(response.sha256, hashlib.sha256((CSV_HEADER + CSV_ROW_NEAR).encode("utf-8")).hexdigest())
        self.assertFalse(response.empty_marker)
        self.assertEqual(response.http_status, 200)

    def test_empty_and_no_data_markers(self) -> None:
        bodies = ["", "No data\n", "No fires detected in the requested area\n"]
        for body in bodies:
            client = self._client(lambda request, body=body: httpx.Response(200, text=body))
            try:
                response = client.fetch_area_csv(
                    product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1, date="2026-12-15"
                )
            finally:
                client.close()
            self.assertTrue(response.empty_marker, msg=repr(body))
            self.assertEqual(response.text, body)

    def test_data_availability_csv_with_different_header_is_accepted(self) -> None:
        availability_csv = "sensor,date,available\nVIIRS_SNPP_NRT,2026-12-15,true\n"
        client = self._client(lambda request: httpx.Response(200, text=availability_csv))
        try:
            response = client.fetch_data_availability("VIIRS_SNPP_NRT")
        finally:
            client.close()
        self.assertEqual(response.text, availability_csv)
        self.assertFalse(response.empty_marker)

    def test_authentication_errors_redact_map_key(self) -> None:
        def unauthorized(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, text=f"Unauthorized MAP_KEY {MAP_KEY}")

        client = self._client(unauthorized, max_retries=1)
        try:
            with self.assertRaises(FIRMSAuthenticationError) as ctx:
                client.fetch_area_csv(product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1)
        finally:
            client.close()
        serialized = json.dumps({"message": ctx.exception.message, "details": ctx.exception.details})
        self.assertNotIn(MAP_KEY, serialized)

        def bad_request(request: httpx.Request) -> httpx.Response:
            return httpx.Response(400, text=f"Invalid MAP_KEY: {MAP_KEY}")

        client = self._client(bad_request, max_retries=1)
        try:
            with self.assertRaises(FIRMSAuthenticationError) as ctx2:
                client.fetch_area_csv(product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1)
        finally:
            client.close()
        serialized2 = json.dumps({"message": ctx2.exception.message, "details": ctx2.exception.details})
        self.assertNotIn(MAP_KEY, serialized2)
        self.assertIn("[REDACTED_MAP_KEY]", ctx2.exception.details["body_excerpt"])

    def test_body_containing_map_key_detected_as_auth_error_on_200(self) -> None:
        client = self._client(
            lambda request: httpx.Response(200, text="Invalid MAP_KEY provided"),
            max_retries=1,
        )
        try:
            with self.assertRaises(FIRMSAuthenticationError):
                client.fetch_area_csv(product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1)
        finally:
            client.close()

    def test_rate_limit_retry_and_exhaustion(self) -> None:
        calls = {"n": 0}
        sleeps: list[float] = []

        def flaky(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            if calls["n"] == 1:
                return httpx.Response(429, headers={"retry-after": "0"}, text="Rate limit exceeded")
            return httpx.Response(200, text=CSV_HEADER + CSV_ROW_NEAR)

        client = self._client(flaky, max_retries=2, sleep=sleeps.append, monotonic=lambda: 0.0)
        try:
            response = client.fetch_area_csv(product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1)
        finally:
            client.close()
        self.assertEqual(calls["n"], 2)
        self.assertEqual(response.http_status, 200)
        self.assertEqual(sleeps, [0.0])

        client = self._client(
            lambda request: httpx.Response(429, headers={"retry-after": "999"}, text="Rate limit exceeded"),
            max_retries=2,
        )
        try:
            with self.assertRaises(FIRMSRateLimitError):
                client.fetch_area_csv(product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1)
        finally:
            client.close()

    def test_server_error_retried_then_succeeds(self) -> None:
        calls = {"n": 0}

        def flaky(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            if calls["n"] == 1:
                return httpx.Response(503, text="Unavailable")
            return httpx.Response(200, text=CSV_HEADER + CSV_ROW_NEAR)

        client = self._client(flaky, max_retries=2)
        try:
            response = client.fetch_area_csv(product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1)
        finally:
            client.close()
        self.assertEqual(calls["n"], 2)
        self.assertEqual(response.http_status, 200)

    def test_exhausted_server_errors_raise(self) -> None:
        client = self._client(
            lambda request: httpx.Response(500, text="Server error"),
            max_retries=2,
        )
        try:
            with self.assertRaises(FIRMSServerError):
                client.fetch_area_csv(product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1)
        finally:
            client.close()

    def test_unexpected_200_body_is_rejected(self) -> None:
        client = self._client(
            lambda request: httpx.Response(200, text="<html>maintenance</html>"),
            max_retries=1,
        )
        try:
            with self.assertRaises(Exception) as ctx:
                client.fetch_area_csv(product="VIIRS_SNPP_NRT", bbox=BBOX, day_range=1)
        finally:
            client.close()
        self.assertEqual(getattr(ctx.exception, "code", None), "FIRMS_INVALID_RESPONSE")

    def test_redact_handles_raw_and_url_encoded_key(self) -> None:
        special_key = "abc+def/ghi="
        client = FIRMSClient(special_key, transport=httpx.MockTransport(lambda r: httpx.Response(200, text="")))
        try:
            encoded = "abc%2Bdef%2Fghi%3D"
            redacted = client.redact(f"raw={special_key} encoded={encoded}")
            self.assertNotIn(special_key, redacted)
            self.assertNotIn(encoded, redacted)
        finally:
            client.close()


class FIRMSIngestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()
        self.start = BASE
        self.end = BASE + timedelta(days=7)

    def tearDown(self) -> None:
        self._tempdir.cleanup()

    def _client(self, handler) -> FIRMSClient:  # type: ignore[no-untyped-def]
        return FIRMSClient(
            MAP_KEY,
            base_url="https://firms.example/api",
            max_retries=1,
            min_interval_seconds=0.0,
            sleep=lambda _seconds: None,
            monotonic=lambda: 0.0,
            transport=httpx.MockTransport(handler),
        )

    def test_chunking_filtering_dedupe_store_and_manifest(self) -> None:
        requested_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requested_urls.append(str(request.url))
            path = request.url.path
            if path.endswith("/2026-12-15"):
                body = (
                    CSV_HEADER
                    + CSV_ROW_NEAR
                    + CSV_ROW_DUPLICATE
                    + CSV_ROW_OUTSIDE_BBOX
                    + CSV_ROW_OUTSIDE_WINDOW
                )
                return httpx.Response(200, text=body, headers={"content-type": "text/csv"})
            return httpx.Response(200, text="No data", headers={"content-type": "text/plain"})

        client = self._client(handler)
        ingestion = FIRMSIngestion(client, self.paths)
        outcome = ingestion.ingest(
            FIRMSIngestionConfig(
                region="Synthetic Test Region",
                bbox=BBOX,
                start_time=self.start,
                end_time=self.end,
                products=("VIIRS_SNPP_NRT",),
            )
        )
        # 7 calendar dates split into two consecutive chunks of at most 5 days.
        self.assertEqual(len(requested_urls), 2)
        self.assertIn("/5/2026-12-15", requested_urls[0])
        self.assertIn("/2/2026-12-20", requested_urls[1])
        self.assertEqual(outcome.counts["requests_attempted"], 2)
        self.assertEqual(outcome.counts["requests_completed"], 2)
        self.assertEqual(outcome.counts["empty_response_chunks"], 1)
        self.assertEqual(outcome.counts["rows_received"], 4)
        self.assertEqual(outcome.counts["rows_rejected"], 0)
        self.assertEqual(outcome.counts["rows_outside_window"], 1)
        self.assertEqual(outcome.counts["duplicates_skipped"], 1)
        self.assertEqual(outcome.counts["detections_created"], 1)
        self.assertTrue(any("outside the requested bounding box" in warning for warning in outcome.warnings))
        self.assertTrue(any("empty/no-data response" in warning for warning in outcome.warnings))

        # Raw CSV files are preserved verbatim and manifest records hashes.
        raw_files = sorted((self.paths.raw_firms_dir / outcome.run_id).glob("*.csv"))
        self.assertEqual(len(raw_files), 2)
        expected_body = (
            CSV_HEADER
            + CSV_ROW_NEAR
            + CSV_ROW_DUPLICATE
            + CSV_ROW_OUTSIDE_BBOX
            + CSV_ROW_OUTSIDE_WINDOW
        )
        self.assertEqual(raw_files[0].read_text(encoding="utf-8"), expected_body)
        self.assertEqual(raw_files[1].read_text(encoding="utf-8"), "No data")
        manifest_path = self.paths.root / outcome.manifest
        manifest_text = manifest_path.read_text(encoding="utf-8")
        self.assertNotIn(MAP_KEY, manifest_text)
        self.assertNotIn(MAP_KEY, json.dumps(outcome.to_dict()))
        manifest = json.loads(manifest_text)
        self.assertEqual(manifest["status"], "completed")
        self.assertEqual(manifest["raw_files"][0]["sha256"], hashlib.sha256(expected_body.encode("utf-8")).hexdigest())
        self.assertNotIn(MAP_KEY, manifest["raw_files"][0]["endpoint"])
        self.assertTrue(any("FIRMS" in note for note in [manifest["scientific_note"]]))

        store = json.loads(self.paths.firms_store_file.read_text(encoding="utf-8"))
        self.assertEqual(len(store["detections"]), 1)
        detection = store["detections"][0]
        self.assertEqual(detection["data_nature"], "observed")
        self.assertAlmostEqual(detection["location"]["latitude"], 28.62)
        self.assertAlmostEqual(detection["location"]["longitude"], 77.21)
        self.assertEqual(detection["confidence_raw"], "high")
        self.assertEqual(detection["confidence_category"], "high")
        self.assertIsNone(detection["confidence_numeric"])
        self.assertEqual(detection["fire_radiative_power_mw"], 12.5)
        self.assertEqual(detection["source_acquisition_date"], "2026-12-15")
        self.assertEqual(detection["source_acquisition_time"], "0530")
        self.assertEqual(detection["timestamp"], "2026-12-15T05:30:00Z")
        self.assertEqual(detection["provenance"]["ingestion_run_id"], outcome.run_id)
        self.assertEqual(detection["source_fields"]["acq_time"], "0530")

    def test_second_run_merges_store_and_parses_numeric_confidence(self) -> None:
        state = {"second": False}

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith("/2026-12-15"):
                return httpx.Response(200, text=CSV_HEADER + CSV_ROW_NEAR)
            if state["second"]:
                return httpx.Response(200, text=CSV_HEADER + CSV_ROW_SECOND)
            return httpx.Response(200, text="")

        config = FIRMSIngestionConfig(
            region="Synthetic Test Region",
            bbox=BBOX,
            start_time=self.start,
            end_time=self.end,
            products=("VIIRS_SNPP_NRT",),
        )
        client = self._client(handler)
        first = FIRMSIngestion(client, self.paths).ingest(config)
        client.close()
        state["second"] = True
        client = self._client(handler)
        second = FIRMSIngestion(client, self.paths).ingest(config)
        client.close()

        store = json.loads(self.paths.firms_store_file.read_text(encoding="utf-8"))
        self.assertEqual(len(store["detections"]), 2)
        self.assertEqual(set(store["ingestion_run_ids"]), {first.run_id, second.run_id})
        numeric = [item for item in store["detections"] if item["confidence_raw"] == "75"][0]
        self.assertEqual(numeric["confidence_numeric"], 75.0)
        self.assertIsNone(numeric["confidence_category"])
        self.assertEqual(numeric["timestamp"], "2026-12-20T12:00:00Z")

    def test_missing_coordinates_and_bad_timestamps_are_rejected(self) -> None:
        body = (
            CSV_HEADER
            + "IND,,77.21,310.1,0.5,0.4,2026-12-15,0530,N20,VIIRS,high,2.0NRT,295.0,12.5,N\n"
            + "IND,28.62,77.21,310.1,0.5,0.4,2026-12-15,9999,N20,VIIRS,high,2.0NRT,295.0,12.5,N\n"
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text=body)

        client = self._client(handler)
        outcome = FIRMSIngestion(client, self.paths).ingest(
            FIRMSIngestionConfig(
                region="Synthetic Test Region",
                bbox=BBOX,
                start_time=self.start,
                end_time=self.start + timedelta(days=1),
                products=("VIIRS_SNPP_NRT",),
            )
        )
        client.close()
        self.assertEqual(outcome.counts["rows_rejected"], 2)
        self.assertEqual(outcome.counts["detections_created"], 0)
        self.assertEqual(outcome.counts["rows_received"], 2)

    def test_missing_required_csv_columns_raises_and_marks_manifest_failed(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text="latitude,longitude\n28.62,77.21\n")

        client = self._client(handler)
        with self.assertRaises(Exception) as ctx:
            FIRMSIngestion(client, self.paths).ingest(
                FIRMSIngestionConfig(
                    region="Synthetic Test Region",
                    bbox=BBOX,
                    start_time=self.start,
                    end_time=self.start + timedelta(days=1),
                    products=("VIIRS_SNPP_NRT",),
                )
            )
        client.close()
        self.assertEqual(getattr(ctx.exception, "code", None), "FIRMS_CSV_SCHEMA_ERROR")
        manifests = list(self.paths.firms_runs_dir.glob("*.json"))
        self.assertEqual(len(manifests), 1)
        payload = json.loads(manifests[0].read_text(encoding="utf-8"))
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(payload["error"]["code"], "FIRMS_CSV_SCHEMA_ERROR")

    def test_check_availability_restricts_requested_dates_and_warns(self) -> None:
        requested_paths: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            requested_paths.append(path)
            if "/data_availability/" in path:
                return httpx.Response(
                    200,
                    text="sensor,date,available\nVIIRS_SNPP_NRT,2026-12-15,true\n",
                )
            return httpx.Response(200, text=CSV_HEADER + CSV_ROW_NEAR)

        client = self._client(handler)
        outcome = FIRMSIngestion(client, self.paths).ingest(
            FIRMSIngestionConfig(
                region="Synthetic Test Region",
                bbox=BBOX,
                start_time=self.start,
                end_time=self.start + timedelta(days=2),
                products=("VIIRS_SNPP_NRT",),
                check_availability=True,
            )
        )
        client.close()
        self.assertEqual(len(requested_paths), 2)
        self.assertIn("/data_availability/csv/", requested_paths[0])
        self.assertTrue(requested_paths[1].endswith("/1/2026-12-15"))
        self.assertTrue(any("data availability does not list" in warning for warning in outcome.warnings))

    def test_body_containing_map_key_redacted_before_raw_persistence(self) -> None:
        body = f"{CSV_HEADER}# echoed key {MAP_KEY}\n"

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text=body)

        client = self._client(handler)
        outcome = FIRMSIngestion(client, self.paths).ingest(
            FIRMSIngestionConfig(
                region="Synthetic Test Region",
                bbox=BBOX,
                start_time=self.start,
                end_time=self.start + timedelta(days=1),
                products=("VIIRS_SNPP_NRT",),
            )
        )
        client.close()
        raw_files = list((self.paths.raw_firms_dir / outcome.run_id).glob("*.csv"))
        self.assertEqual(len(raw_files), 1)
        self.assertNotIn(MAP_KEY, raw_files[0].read_text(encoding="utf-8"))
        self.assertTrue(any("redacted" in warning for warning in outcome.warnings))


if __name__ == "__main__":
    unittest.main()
