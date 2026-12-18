"""End-to-end pipeline tests using a mocked OpenAQ transport.

All data in this file is synthetic and exists only to exercise code paths. No
real API calls are made and no real environmental observations are involved.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from ml.data_processing.models import (
    Location,
    Sensor,
    Station,
    StationCatalogue,
)
from ml.data_processing.normalisation import build_observation
from ml.data_processing.openaq import OpenAQClient, OpenAQIngestion, OpenAQError
from ml.data_processing.openaq.ingestion import DiscoveryConfig, MeasurementConfig
from ml.data_processing.storage import DataPaths, read_json


def v3_measurement(value: float, *, hour: int = 0, duplicate: bool = False) -> dict:
    start = datetime(2026, 12, 15, hour, tzinfo=timezone.utc)
    end = datetime(2026, 12, 15, hour + 1, tzinfo=timezone.utc)
    local_end = (end + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%dT%H:%M:%S+05:30")
    return {
        "value": value,
        "flagInfo": {"hasFlags": False},
        "parameter": {
            "id": 2,
            "name": "pm25",
            "units": "\u00b5g/m\u00b3",
            "displayName": "PM2.5",
        },
        "period": {
            "label": "1hour",
            "interval": "01:00:00",
            "datetimeFrom": {"utc": start.strftime("%Y-%m-%dT%H:%M:%SZ")},
            "datetimeTo": {
                "utc": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "local": local_end,
            },
        },
        "coordinates": {"latitude": 28.6139, "longitude": 77.2090},
        "coverage": {"expectedCount": 60, "observedCount": 60, "percentComplete": 100},
        "sensorsId": 201,
        "locationsId": 101,
        "duplicate_marker": "duplicate" if duplicate else "unique",
    }


def make_handler(measurement_pages: list[list[dict]] | None = None):
    state = {"measurement_page": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/v3/locations":
            return httpx.Response(
                200,
                json={
                    "meta": {"page": 1, "limit": 100, "found": 2},
                    "results": [
                        {
                            "id": 101,
                            "name": "Synthetic OpenAQ site",
                            "coordinates": {"latitude": 28.6139, "longitude": 77.2090},
                            "country": "IN",
                            "locality": "Synthetic locality",
                            "timezone": "Asia/Kolkata",
                            "owner": {"id": 1, "name": "Synthetic owner"},
                            "provider": {"id": 2, "name": "Synthetic provider"},
                            "datetimeFirst": "2026-01-01T00:00:00Z",
                            "datetimeLast": "2026-12-15T01:00:00Z",
                            "distance": 100.0,
                        },
                        {
                            "id": 999,
                            "name": "Outside region",
                            "coordinates": {"latitude": 10.0, "longitude": 10.0},
                            "timezone": "UTC",
                        },
                    ],
                },
            )
        if path == "/v3/locations/101/sensors":
            return httpx.Response(
                200,
                json={
                    "meta": {"page": 1, "limit": 100, "found": 1},
                    "results": [
                        {
                            "id": 201,
                            "name": "pm25",
                            "parameter": {
                                "id": 2,
                                "name": "pm25",
                                "units": "\u00b5g/m\u00b3",
                                "displayName": "PM2.5",
                            },
                            "period": {
                                "label": "1hour",
                                "interval": "01:00:00",
                                "datetimeFrom": "2026-01-01T00:00:00Z",
                                "datetimeTo": "2026-12-15T01:00:00Z",
                            },
                        }
                    ],
                },
            )
        if path == "/v3/sensors/201/measurements":
            pages = measurement_pages or [[]]
            page = state["measurement_page"]
            state["measurement_page"] += 1
            results = pages[page] if page < len(pages) else []
            return httpx.Response(
                200,
                json={"meta": {"page": page + 1, "limit": 1000}, "results": results},
            )
        return httpx.Response(404, json={"detail": "not found"})

    return handler


class IngestionPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.paths = DataPaths(Path(self._tempdir.name))
        self.paths.ensure_directories()
        self._clients: list[OpenAQClient] = []

    def tearDown(self) -> None:
        for client in self._clients:
            client.close()
        self._tempdir.cleanup()

    def _client(self, handler) -> OpenAQClient:
        client = OpenAQClient(
            "test-secret-key",
            transport=httpx.MockTransport(handler),
            sleep=lambda _seconds: None,
            monotonic=lambda: 0.0,
            min_interval_seconds=0.0,
        )
        self._clients.append(client)
        return client

    def _discovery_config(self) -> DiscoveryConfig:
        return DiscoveryConfig(
            region="Delhi-NCR",
            bbox=(76.5, 28.0, 78.0, 29.0),
            search_center=(28.6139, 77.2090),
            search_radius_m=25_000,
        )

    def _measurement_config(self, **overrides) -> MeasurementConfig:
        values = {
            "start_time": datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc),
            "end_time": datetime(2026, 12, 15, 2, 0, tzinfo=timezone.utc),
            "max_pages_per_sensor": 5,
            "page_limit": 10,
            # Existing fixtures exercise the raw /measurements resource
            # explicitly; hourly /hours parsing has dedicated tests below.
            "aggregation": "raw",
        }
        values.update(overrides)
        return MeasurementConfig(**values)

    def test_discover_filters_bbox_and_writes_raw_manifest_and_catalogue(self) -> None:
        ingestion = OpenAQIngestion(self._client(make_handler()), self.paths)
        outcome = ingestion.discover(self._discovery_config())

        self.assertEqual(outcome.counts["locations_found"], 2)
        self.assertEqual(outcome.counts["locations_in_region"], 1)
        self.assertEqual(outcome.counts["stations_saved"], 1)
        self.assertEqual(outcome.counts["sensors_saved"], 1)
        self.assertEqual(outcome.counts["pm25_sensors"], 1)

        catalogue = StationCatalogue.model_validate(read_json(self.paths.catalogue_file))
        self.assertEqual(len(catalogue.stations), 1)
        station = catalogue.stations[0]
        self.assertEqual(station.station_id, "station_openaq_101")
        self.assertEqual(station.variables, ["PM2.5"])
        self.assertEqual(station.metadata["timezone"], "Asia/Kolkata")
        self.assertTrue(station.metadata["has_pm25"])
        sensor = catalogue.sensors[0]
        self.assertEqual(sensor.sensor_id, "sensor_openaq_201")
        self.assertEqual(sensor.unit, "ug/m3")
        self.assertEqual(sensor.original_unit, "\u00b5g/m\u00b3")
        self.assertEqual(sensor.averaging_duration_seconds, 3600)

        manifest = read_json(self.paths.run_manifest_file(outcome.run_id))
        self.assertEqual(manifest["status"], "completed")
        self.assertIsNone(manifest["error"])
        self.assertEqual(manifest["source"], "OpenAQ")
        self.assertEqual(len(manifest["raw_files"]), 2)

        raw_location = self.paths.root / manifest["raw_files"][0]["path"]
        raw_payload = read_json(raw_location)
        self.assertIn("retrieval", raw_payload)
        self.assertIn("body", raw_payload)
        self.assertEqual(
            raw_payload["retrieval"]["query_parameters"]["limit"],
            100,
        )
        self.assertEqual(raw_payload["retrieval"]["endpoint"], "https://api.openaq.org/v3/locations")

        for path in [self.paths.catalogue_file, self.paths.run_manifest_file(outcome.run_id), raw_location]:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("test-secret-key", text)
            self.assertNotIn("X-API-Key", text)

    def test_empty_location_response_writes_no_fabricated_stations(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"meta": {"found": 0}, "results": []})

        ingestion = OpenAQIngestion(self._client(handler), self.paths)
        outcome = ingestion.discover(self._discovery_config())

        self.assertEqual(outcome.counts["locations_found"], 0)
        self.assertEqual(outcome.counts["stations_saved"], 0)
        self.assertTrue(any("No OpenAQ locations" in warning for warning in outcome.warnings))
        catalogue = StationCatalogue.model_validate(read_json(self.paths.catalogue_file))
        self.assertEqual(catalogue.stations, [])
        self.assertEqual(catalogue.sensors, [])

    def test_measurements_ingestion_and_deduplication(self) -> None:
        pages = [
            [
                v3_measurement(80.0, hour=0),
                v3_measurement(80.0, hour=0),  # exact duplicate
                v3_measurement(120.0, hour=1),
                {"value": "not-a-number", "period": {"datetimeTo": {"utc": "2026-12-15T02:00:00Z"}}},
            ]
        ]
        ingestion = OpenAQIngestion(
            self._client(make_handler(measurement_pages=pages)), self.paths
        )
        ingestion.discover(self._discovery_config())
        outcome = ingestion.ingest_measurements(self._measurement_config())

        self.assertEqual(outcome.counts["sensors_selected"], 1)
        self.assertEqual(outcome.counts["measurements_fetched"], 4)
        self.assertEqual(outcome.counts["observations_created"], 2)
        self.assertEqual(outcome.counts["duplicates_skipped"], 1)
        self.assertEqual(outcome.counts["records_rejected"], 1)
        self.assertEqual(outcome.counts["stations_updated"], 1)

        store = read_json(self.paths.observation_file("station_openaq_101"))
        self.assertEqual(len(store["observations"]), 2)
        first = store["observations"][0]
        self.assertEqual(first["variable"], "PM2.5")
        self.assertEqual(first["unit"], "ug/m3")
        self.assertEqual(first["original_unit"], "\u00b5g/m\u00b3")
        self.assertEqual(first["timestamp"], "2026-12-15T01:00:00Z")
        self.assertEqual(first["timestamp_semantics"], "period_end")
        self.assertEqual(first["averaging_duration_seconds"], 3600)
        self.assertEqual(first["aggregation"], "raw")
        self.assertEqual(first["quality"]["status"], "valid")
        self.assertEqual(first["source_station_id"], "101")
        self.assertEqual(first["station_id"], "station_openaq_101")
        self.assertEqual(first["provenance"]["source_local_timestamp"], "2026-12-15T06:30:00+05:30")
        self.assertEqual(first["provenance"]["ingestion_run_id"], outcome.run_id)
        self.assertEqual(first["source"], "Synthetic owner")
        self.assertEqual(first["provider"], "OpenAQ")

        manifest = read_json(self.paths.run_manifest_file(outcome.run_id))
        self.assertEqual(manifest["job_type"], "measurements")
        self.assertEqual(manifest["status"], "completed")
        self.assertNotIn("test-secret-key", json.dumps(manifest))
        self.assertEqual(len(manifest["sensor_results"]), 1)
        sensor_result = manifest["sensor_results"][0]
        self.assertEqual(sensor_result["sensor_id"], "sensor_openaq_201")
        self.assertEqual(sensor_result["source_sensor_id"], "201")
        self.assertEqual(sensor_result["station_id"], "station_openaq_101")
        self.assertEqual(sensor_result["status"], "observations_created")
        self.assertEqual(sensor_result["records_fetched"], 4)
        self.assertEqual(sensor_result["observations_created"], 2)
        self.assertEqual(sensor_result["records_rejected"], 1)
        self.assertEqual(sensor_result["duplicates_skipped"], 1)
        self.assertIsNone(sensor_result["error"])

    def test_measurements_without_catalogue_fails_explicitly(self) -> None:
        from ml.data_processing.openaq import IngestionError

        ingestion = OpenAQIngestion(self._client(make_handler()), self.paths)
        with self.assertRaises(IngestionError) as context:
            ingestion.ingest_measurements(self._measurement_config())
        self.assertEqual(context.exception.code, "CATALOGUE_UNAVAILABLE")

    def test_measuring_empty_window_writes_no_observations(self) -> None:
        ingestion = OpenAQIngestion(self._client(make_handler(measurement_pages=[[]])), self.paths)
        ingestion.discover(self._discovery_config())
        outcome = ingestion.ingest_measurements(self._measurement_config())

        self.assertEqual(outcome.counts["measurements_fetched"], 0)
        self.assertTrue(any("no measurements" in warning for warning in outcome.warnings))
        self.assertIsNone(read_json(self.paths.observation_file("station_openaq_101")))

    def test_discover_prefers_embedded_sensors_when_sensors_endpoint_fails(self) -> None:
        # Mirrors the IIT Delhi case: location detail embeds PM2.5 sensor
        # 14769474 while /locations/6148686/sensors returns HTTP 500.
        requested_paths: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            requested_paths.append(path)
            if path == "/v3/locations":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 6148686,
                                "name": "IIT Delhi",
                                "coordinates": {"latitude": 28.5450, "longitude": 77.1926},
                                "timezone": "Asia/Kolkata",
                                "owner": {"id": 1, "name": "Synthetic owner"},
                                "provider": {"id": 2, "name": "Synthetic provider"},
                            }
                        ],
                    },
                )
            if path == "/v3/locations/6148686":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 6148686,
                                "name": "IIT Delhi",
                                "coordinates": {"latitude": 28.5450, "longitude": 77.1926},
                                "timezone": "Asia/Kolkata",
                                "sensors": [
                                    {
                                        "id": 14769474,
                                        "name": "pm25",
                                        "parameter": {
                                            "id": 2,
                                            "name": "pm25",
                                            "units": "\u00b5g/m\u00b3",
                                            "displayName": "PM2.5",
                                        },
                                        "period": {"label": "1hour", "interval": "01:00:00"},
                                    }
                                ],
                            }
                        ],
                    },
                )
            if path == "/v3/locations/6148686/sensors":
                return httpx.Response(500, json={"detail": "upstream failure"})
            return httpx.Response(404, json={"detail": "not found"})

        ingestion = OpenAQIngestion(self._client(handler), self.paths)
        outcome = ingestion.discover(self._discovery_config())

        self.assertNotIn("/v3/locations/6148686/sensors", requested_paths)
        self.assertEqual(outcome.counts["locations_in_region"], 1)
        self.assertEqual(outcome.counts["stations_saved"], 1)
        self.assertEqual(outcome.counts["sensors_saved"], 1)
        self.assertEqual(outcome.counts["pm25_sensors"], 1)
        self.assertEqual(outcome.counts["sensor_discovery_embedded_locations"], 1)
        self.assertEqual(outcome.counts["sensor_discovery_fallback_locations"], 0)
        catalogue = StationCatalogue.model_validate(read_json(self.paths.catalogue_file))
        self.assertEqual(
            [sensor.sensor_id for sensor in catalogue.sensors],
            ["sensor_openaq_14769474"],
        )
        self.assertEqual(catalogue.sensors[0].source_sensor_id, "14769474")
        self.assertEqual(catalogue.sensors[0].parameter, "PM2.5")
        self.assertEqual(catalogue.stations[0].variables, ["PM2.5"])
        self.assertTrue(catalogue.stations[0].metadata["has_pm25"])
        manifest = read_json(self.paths.run_manifest_file(outcome.run_id))
        self.assertEqual(len(manifest["raw_files"]), 2)  # location list + detail
        detail_raw = self.paths.root / manifest["raw_files"][1]["path"]
        detail_payload = read_json(detail_raw)
        self.assertEqual(detail_payload["body"]["results"][0]["sensors"][0]["id"], 14769474)

    def test_discover_falls_back_when_embedded_sensors_are_empty(self) -> None:
        requested_paths: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            requested_paths.append(path)
            if path == "/v3/locations":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 101,
                                "name": "Synthetic OpenAQ site",
                                "coordinates": {"latitude": 28.6139, "longitude": 77.2090},
                                "timezone": "Asia/Kolkata",
                                "owner": {"name": "Synthetic owner"},
                            }
                        ],
                    },
                )
            if path == "/v3/locations/101":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 101,
                                "name": "Synthetic OpenAQ site",
                                "coordinates": {"latitude": 28.6139, "longitude": 77.2090},
                                "timezone": "Asia/Kolkata",
                                "sensors": [],
                            }
                        ],
                    },
                )
            if path == "/v3/locations/101/sensors":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 201,
                                "parameter": {
                                    "id": 2,
                                    "name": "pm25",
                                    "units": "\u00b5g/m\u00b3",
                                    "displayName": "PM2.5",
                                },
                                "period": {"label": "1hour", "interval": "01:00:00"},
                            }
                        ],
                    },
                )
            return httpx.Response(404, json={"detail": "not found"})

        ingestion = OpenAQIngestion(self._client(handler), self.paths)
        outcome = ingestion.discover(self._discovery_config())

        self.assertIn("/v3/locations/101", requested_paths)
        self.assertIn("/v3/locations/101/sensors", requested_paths)
        self.assertEqual(outcome.counts["sensor_discovery_embedded_locations"], 0)
        self.assertEqual(outcome.counts["sensor_discovery_fallback_locations"], 1)
        self.assertTrue(
            any("no usable embedded sensors" in warning for warning in outcome.warnings)
        )
        catalogue = StationCatalogue.model_validate(read_json(self.paths.catalogue_file))
        self.assertEqual([sensor.source_sensor_id for sensor in catalogue.sensors], ["201"])
        self.assertTrue(catalogue.stations[0].metadata["has_pm25"])
        manifest = read_json(self.paths.run_manifest_file(outcome.run_id))
        self.assertEqual(len(manifest["raw_files"]), 3)  # list + detail + fallback pages

    def test_hourly_aggregate_ingestion_preserves_period_and_metadata(self) -> None:
        requested_paths: list[str] = []

        def hourly_record(
            value: float, *, hour: int, percent_complete: float
        ) -> dict:
            start = datetime(2026, 12, 15, hour, tzinfo=timezone.utc)
            end = start + timedelta(hours=1)
            local_end = (end + timedelta(hours=5, minutes=30)).strftime(
                "%Y-%m-%dT%H:%M:%S+05:30"
            )
            return {
                "value": value,
                "flagInfo": {"hasFlags": False},
                "parameter": {
                    "id": 2,
                    "name": "pm25",
                    "units": "\u00b5g/m\u00b3",
                    "displayName": "PM2.5",
                },
                "period": {
                    "label": "1hour",
                    "interval": "01:00:00",
                    "datetimeFrom": {"utc": start.strftime("%Y-%m-%dT%H:%M:%SZ")},
                    "datetimeTo": {
                        "utc": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "local": local_end,
                    },
                },
                "coordinates": {"latitude": 28.6139, "longitude": 77.2090},
                "summary": {
                    "min": value - 5.0,
                    "q02": value - 4.0,
                    "q25": value - 2.0,
                    "median": value,
                    "q75": value + 2.0,
                    "q98": value + 4.0,
                    "max": value + 5.0,
                    "avg": value,
                    "sd": 1.5,
                },
                "coverage": {
                    "expectedCount": 60,
                    "expectedInterval": "60:00:00",
                    "observedCount": 60 if percent_complete == 100 else 57,
                    "observedInterval": (
                        "60:00:00" if percent_complete == 100 else "57:00:00"
                    ),
                    "percentComplete": percent_complete,
                    "percentCoverage": percent_complete,
                    "datetimeFrom": {"utc": start.strftime("%Y-%m-%dT%H:%M:%SZ")},
                    "datetimeTo": {"utc": end.strftime("%Y-%m-%dT%H:%M:%SZ")},
                },
                "sensorsId": 201,
                "locationsId": 101,
            }

        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            requested_paths.append(path)
            if path == "/v3/locations":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 101,
                                "name": "Synthetic OpenAQ site",
                                "coordinates": {"latitude": 28.6139, "longitude": 77.2090},
                                "timezone": "Asia/Kolkata",
                                "owner": {"name": "Synthetic owner"},
                            }
                        ],
                    },
                )
            if path == "/v3/locations/101":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 101,
                                "name": "Synthetic OpenAQ site",
                                "coordinates": {"latitude": 28.6139, "longitude": 77.2090},
                                "timezone": "Asia/Kolkata",
                                "sensors": [
                                    {
                                        "id": 201,
                                        "parameter": {
                                            "id": 2,
                                            "name": "pm25",
                                            "units": "\u00b5g/m\u00b3",
                                            "displayName": "PM2.5",
                                        },
                                        "period": {"label": "1hour", "interval": "01:00:00"},
                                    }
                                ],
                            }
                        ],
                    },
                )
            if path == "/v3/sensors/201/hours":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 10, "found": 2},
                        "results": [
                            hourly_record(87.5, hour=0, percent_complete=95.0),
                            hourly_record(92.0, hour=1, percent_complete=100.0),
                        ],
                    },
                )
            if path == "/v3/sensors/201/measurements":
                raise AssertionError("hourly ingestion must use /hours, not /measurements")
            return httpx.Response(404, json={"detail": "not found"})

        ingestion = OpenAQIngestion(self._client(handler), self.paths)
        ingestion.discover(self._discovery_config())
        outcome = ingestion.ingest_measurements(
            self._measurement_config(aggregation="hourly")
        )

        self.assertIn("/v3/sensors/201/hours", requested_paths)
        self.assertNotIn("/v3/sensors/201/measurements", requested_paths)
        self.assertEqual(outcome.counts["measurements_fetched"], 2)
        self.assertEqual(outcome.counts["observations_created"], 2)
        store = read_json(self.paths.observation_file("station_openaq_101"))
        self.assertEqual(len(store["observations"]), 2)
        first, second = store["observations"]

        self.assertEqual(first["value"], 87.5)
        self.assertEqual(first["variable"], "PM2.5")
        self.assertEqual(first["unit"], "ug/m3")
        self.assertEqual(first["timestamp"], "2026-12-15T01:00:00Z")
        self.assertEqual(first["timestamp_semantics"], "period_end")
        self.assertEqual(first["averaging_duration_seconds"], 3600)
        self.assertEqual(first["aggregation"], "hourly")
        self.assertEqual(first["provenance"]["dataset"], "openaq-v3-hours")
        self.assertEqual(
            first["provenance"]["source_local_timestamp"],
            "2026-12-15T06:30:00+05:30",
        )
        self.assertEqual(first["quality"]["status"], "suspect")
        self.assertIn("incomplete_averaging_window", first["quality"]["flags"])
        self.assertEqual(first["source_coverage"]["percentComplete"], 95.0)
        self.assertEqual(first["source_coverage"]["expectedCount"], 60)
        self.assertEqual(first["source_coverage"]["observedCount"], 57)
        self.assertEqual(first["source_summary"]["avg"], 87.5)
        self.assertEqual(first["source_summary"]["median"], 87.5)

        self.assertEqual(second["value"], 92.0)
        self.assertEqual(second["timestamp"], "2026-12-15T02:00:00Z")
        self.assertEqual(second["timestamp_semantics"], "period_end")
        self.assertEqual(second["averaging_duration_seconds"], 3600)
        self.assertEqual(second["aggregation"], "hourly")
        self.assertEqual(second["provenance"]["dataset"], "openaq-v3-hours")
        self.assertEqual(
            second["provenance"]["source_local_timestamp"],
            "2026-12-15T07:30:00+05:30",
        )
        self.assertEqual(second["quality"]["status"], "valid")
        self.assertEqual(second["quality"]["flags"], [])
        self.assertEqual(second["source_summary"]["avg"], 92.0)

        manifest = read_json(self.paths.run_manifest_file(outcome.run_id))
        self.assertEqual(manifest["parameters"]["aggregation"], "hourly")
        self.assertEqual(manifest["status"], "completed")
        self.assertEqual(len(manifest["sensor_results"]), 1)
        hourly_sensor_result = manifest["sensor_results"][0]
        self.assertEqual(hourly_sensor_result["sensor_id"], "sensor_openaq_201")
        self.assertEqual(hourly_sensor_result["station_id"], "station_openaq_101")
        self.assertEqual(hourly_sensor_result["status"], "observations_created")
        self.assertEqual(hourly_sensor_result["records_fetched"], 2)
        self.assertEqual(hourly_sensor_result["observations_created"], 2)
        self.assertTrue(
            any("/hours/" in raw_file["path"] for raw_file in manifest["raw_files"])
        )

    def test_hourly_observation_keeps_canonical_value_and_coverage_bounds(self) -> None:
        station = Station(
            station_id="station_openaq_101",
            name="Synthetic OpenAQ site",
            region="Synthetic Test Region",
            source="Synthetic owner",
            provider="OpenAQ",
            source_station_id="101",
            location=Location(latitude=28.6139, longitude=77.2090),
            metadata={"timezone": "Asia/Kolkata"},
        )
        sensor = Sensor(
            sensor_id="sensor_openaq_201",
            station_id="station_openaq_101",
            source_sensor_id="201",
            provider="OpenAQ",
            parameter="PM2.5",
            original_unit="\u00b5g/m\u00b3",
            unit="ug/m3",
            averaging_duration_seconds=3600,
            metadata={"source_parameter_name": "pm25"},
        )
        raw = {
            "value": 87.5,
            "flagInfo": {"hasFlags": False},
            "parameter": {
                "id": 2,
                "name": "pm25",
                "units": "\u00b5g/m\u00b3",
                "displayName": "PM2.5",
            },
            "period": {
                "label": "1hour",
                "interval": "01:00:00",
                "datetimeFrom": {"utc": "2026-12-15T00:00:00Z"},
                "datetimeTo": {
                    "utc": "2026-12-15T01:00:00Z",
                    "local": "2026-12-15T06:30:00+05:30",
                },
            },
            "coordinates": {"latitude": 28.6139, "longitude": 77.2090},
            "coverage": {
                "expectedCount": 60,
                "observedCount": 30,
                "percentComplete": 50.0,
                "datetimeFrom": {"utc": "2026-12-15T00:00:00Z"},
                # Source coverage bounds can end before the nominal hourly
                # period end when fewer raw measurements cover the hour.
                "datetimeTo": {"utc": "2026-12-15T00:30:00Z"},
            },
            "summary": {
                "avg": 87.0,
                "median": 87.0,
                "min": 80.0,
                "max": 94.0,
            },
        }

        observation = build_observation(
            raw_measurement=raw,
            sensor=sensor,
            station=station,
            run_id="run_synthetic_hourly",
            retrieved_at=datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc),
            endpoint="https://api.openaq.org/v3/sensors/201/hours",
            min_coverage_percent=100.0,
            dataset="openaq-v3-hours",
        )
        # Canonical value stays the OpenAQ record `value`, not summary.avg.
        self.assertEqual(observation.value, 87.5)
        self.assertEqual(observation.original_value, 87.5)
        self.assertIsNotNone(observation.source_summary)
        assert observation.source_summary is not None
        self.assertEqual(observation.source_summary["avg"], 87.0)
        self.assertNotEqual(observation.value, observation.source_summary["avg"])
        # Period-end timestamp and averaging duration are preserved.
        self.assertEqual(
            observation.timestamp,
            datetime(2026, 12, 15, 1, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(observation.timestamp_semantics, "period_end")
        self.assertEqual(observation.averaging_duration_seconds, 3600)
        self.assertEqual(observation.aggregation, "hourly")
        self.assertEqual(observation.provenance.dataset, "openaq-v3-hours")
        # Verbatim coverage bounds are retained even though datetimeTo precedes
        # the nominal period end.
        self.assertIsNotNone(observation.source_coverage)
        assert observation.source_coverage is not None
        self.assertEqual(
            observation.source_coverage["datetimeTo"]["utc"],
            "2026-12-15T00:30:00Z",
        )
        self.assertLess(
            observation.source_coverage["datetimeTo"]["utc"],
            observation.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        self.assertEqual(observation.quality.status, "suspect")
        self.assertIn("incomplete_averaging_window", observation.quality.flags)
        dumped = observation.model_dump(mode="json")
        self.assertEqual(dumped["aggregation"], "hourly")
        self.assertEqual(dumped["value"], 87.5)
        self.assertEqual(dumped["source_summary"]["avg"], 87.0)

    def test_empty_sensor_is_recorded_separately_from_failure(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path == "/v3/locations":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 101,
                                "name": "Synthetic OpenAQ site",
                                "coordinates": {
                                    "latitude": 28.6139,
                                    "longitude": 77.2090,
                                },
                                "timezone": "Asia/Kolkata",
                                "owner": {"name": "Synthetic owner"},
                            }
                        ],
                    },
                )
            if path == "/v3/locations/101":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 101,
                                "name": "Synthetic OpenAQ site",
                                "coordinates": {
                                    "latitude": 28.6139,
                                    "longitude": 77.2090,
                                },
                                "timezone": "Asia/Kolkata",
                                "sensors": [
                                    {
                                        "id": 201,
                                        "parameter": {
                                            "id": 2,
                                            "name": "pm25",
                                            "units": "\u00b5g/m\u00b3",
                                            "displayName": "PM2.5",
                                        },
                                        "period": {
                                            "label": "1hour",
                                            "interval": "01:00:00",
                                        },
                                    },
                                    {
                                        "id": 202,
                                        "parameter": {
                                            "id": 2,
                                            "name": "pm25",
                                            "units": "\u00b5g/m\u00b3",
                                            "displayName": "PM2.5",
                                        },
                                        "period": {
                                            "label": "1hour",
                                            "interval": "01:00:00",
                                        },
                                    },
                                ],
                            }
                        ],
                    },
                )
            if path == "/v3/sensors/201/hours":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 10, "found": 1},
                        "results": [v3_measurement(75.0, hour=0)],
                    },
                )
            if path == "/v3/sensors/202/hours":
                return httpx.Response(
                    200,
                    json={"meta": {"page": 1, "limit": 10, "found": 0}, "results": []},
                )
            return httpx.Response(404, json={"detail": "not found"})

        ingestion = OpenAQIngestion(self._client(handler), self.paths)
        ingestion.discover(self._discovery_config())
        outcome = ingestion.ingest_measurements(
            self._measurement_config(aggregation="hourly")
        )
        self.assertEqual(outcome.counts["sensors_selected"], 2)
        self.assertEqual(outcome.counts["measurements_fetched"], 1)
        self.assertEqual(outcome.counts["observations_created"], 1)
        self.assertEqual(outcome.counts["sensors_with_observations"], 1)
        self.assertEqual(outcome.counts["sensors_empty"], 1)
        manifest = read_json(self.paths.run_manifest_file(outcome.run_id))
        self.assertEqual(manifest["status"], "completed")
        self.assertIsNone(manifest["error"])
        results = {item["sensor_id"]: item for item in manifest["sensor_results"]}
        self.assertEqual(
            set(results),
            {"sensor_openaq_201", "sensor_openaq_202"},
        )
        self.assertEqual(results["sensor_openaq_201"]["status"], "observations_created")
        self.assertEqual(results["sensor_openaq_201"]["station_id"], "station_openaq_101")
        empty = results["sensor_openaq_202"]
        self.assertEqual(empty["station_id"], "station_openaq_101")
        self.assertEqual(empty["source_sensor_id"], "202")
        self.assertEqual(empty["status"], "empty")
        self.assertEqual(empty["pages_fetched"], 1)
        self.assertEqual(empty["records_fetched"], 0)
        self.assertEqual(empty["observations_created"], 0)
        self.assertIsNone(empty["error"])
        self.assertTrue(
            any("zero records for sensor sensor_openaq_202" in warning for warning in manifest["warnings"])
        )

    def test_sensor_request_failure_is_recorded_in_manifest_diagnostics(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path == "/v3/locations":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 101,
                                "name": "Synthetic OpenAQ site",
                                "coordinates": {
                                    "latitude": 28.6139,
                                    "longitude": 77.2090,
                                },
                                "timezone": "Asia/Kolkata",
                                "owner": {"name": "Synthetic owner"},
                            }
                        ],
                    },
                )
            if path == "/v3/locations/101":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 100, "found": 1},
                        "results": [
                            {
                                "id": 101,
                                "name": "Synthetic OpenAQ site",
                                "coordinates": {
                                    "latitude": 28.6139,
                                    "longitude": 77.2090,
                                },
                                "timezone": "Asia/Kolkata",
                                "sensors": [
                                    {
                                        "id": 201,
                                        "parameter": {
                                            "id": 2,
                                            "name": "pm25",
                                            "units": "\u00b5g/m\u00b3",
                                            "displayName": "PM2.5",
                                        },
                                        "period": {
                                            "label": "1hour",
                                            "interval": "01:00:00",
                                        },
                                    },
                                    {
                                        "id": 202,
                                        "parameter": {
                                            "id": 2,
                                            "name": "pm25",
                                            "units": "\u00b5g/m\u00b3",
                                            "displayName": "PM2.5",
                                        },
                                        "period": {
                                            "label": "1hour",
                                            "interval": "01:00:00",
                                        },
                                    },
                                ],
                            }
                        ],
                    },
                )
            if path == "/v3/sensors/201/hours":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"page": 1, "limit": 10, "found": 1},
                        "results": [v3_measurement(75.0, hour=0)],
                    },
                )
            if path == "/v3/sensors/202/hours":
                return httpx.Response(500, json={"detail": "synthetic upstream error"})
            return httpx.Response(404, json={"detail": "not found"})

        ingestion = OpenAQIngestion(self._client(handler), self.paths)
        ingestion.discover(self._discovery_config())
        with self.assertRaises(OpenAQError):
            ingestion.ingest_measurements(
                self._measurement_config(aggregation="hourly")
            )
        manifests = [
            read_json(path)
            for path in sorted(
                (self.paths.metadata_dir / "openaq" / "runs").glob("*.json")
            )
        ]
        measurement_manifests = [
            manifest for manifest in manifests if manifest.get("job_type") == "measurements"
        ]
        self.assertEqual(len(measurement_manifests), 1)
        failed_manifest = measurement_manifests[0]
        self.assertEqual(failed_manifest["status"], "failed")
        self.assertEqual(failed_manifest["error"]["code"], "OPENAQ_UPSTREAM_ERROR")
        results = {item["sensor_id"]: item for item in failed_manifest["sensor_results"]}
        self.assertEqual(results["sensor_openaq_201"]["status"], "observations_created")
        failed = results["sensor_openaq_202"]
        self.assertEqual(failed["sensor_id"], "sensor_openaq_202")
        self.assertEqual(failed["station_id"], "station_openaq_101")
        self.assertEqual(failed["status"], "failed")
        self.assertIsNotNone(failed["error"])
        self.assertEqual(failed["error"]["code"], "OPENAQ_UPSTREAM_ERROR")
        self.assertNotIn("test-secret-key", json.dumps(failed_manifest))


if __name__ == "__main__":
    unittest.main()
