"""API smoke tests using a temporary data directory and synthetic fixtures.

No real network calls are made. The seeded catalogue and observations are
explicitly synthetic test fixtures.
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from ml.data_processing.models import (
    Location,
    ObservationStoreFile,
    Sensor,
    Station,
    StationCatalogue,
    utc_now,
)
from ml.data_processing.normalisation import build_observation
from ml.data_processing.storage import DataPaths, write_json_atomic
from services.api.app.config import Settings
from services.api.app.main import create_app


def make_settings(paths: DataPaths, api_key: str | None = None) -> Settings:
    return Settings(
        data_dir=paths.root,
        openaq_api_key=api_key,
        log_level="CRITICAL",
    )


def seed_synthetic_fixture(paths: DataPaths) -> None:
    station = Station(
        station_id="station_openaq_1",
        name="Synthetic fixture station",
        region="Delhi-NCR",
        source="Synthetic",
        provider="OpenAQ",
        source_station_id="1",
        location=Location(latitude=28.6139, longitude=77.2090),
        variables=["PM2.5"],
        metadata={"timezone": "Asia/Kolkata", "has_pm25": True},
    )
    sensor = Sensor(
        sensor_id="sensor_openaq_11",
        station_id=station.station_id,
        source_sensor_id="11",
        provider="OpenAQ",
        parameter="PM2.5",
        original_unit="\u00b5g/m\u00b3",
        unit="ug/m3",
        averaging_duration_seconds=3600,
        metadata={"source_parameter_name": "pm25"},
    )
    write_json_atomic(
        paths.catalogue_file,
        StationCatalogue(
            region="Delhi-NCR",
            updated_at=utc_now(),
            run_id="ingest_fixture",
            stations=[station],
            sensors=[sensor],
        ),
    )

    observations = []
    for hour in range(2):
        period_end = datetime(2026, 12, 15, hour, tzinfo=timezone.utc)
        period_start = period_end - timedelta(hours=1)
        raw = {
            "value": 120.0 + hour,
            "datetime": {
                "utc": period_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "local": f"2026-12-15T0{hour + 5}:30:00+05:30",
            },
            "period": {
                "interval": "01:00:00",
                "datetimeFrom": period_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "datetimeTo": period_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            "coverage": {"percentComplete": 100.0},
        }
        observations.append(
            build_observation(
                raw_measurement=raw,
                sensor=sensor,
                station=station,
                run_id="ingest_fixture",
                retrieved_at=datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc),
                endpoint="https://api.openaq.org/v3/sensors/11/measurements",
            )
        )
    write_json_atomic(
        paths.observation_file(station.station_id),
        ObservationStoreFile(
            station_id=station.station_id,
            updated_at=utc_now(),
            ingestion_run_ids=["ingest_fixture"],
            observations=observations,
        ),
    )


class ApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.paths = DataPaths(Path(self._tempdir.name))
        self.paths.ensure_directories()
        self.app = create_app(make_settings(self.paths))
        self.client = TestClient(self.app)
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self._tempdir.cleanup()

    def test_health_endpoint(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["service"], "aerotrace-api")
        self.assertIn("version", body)
        self.assertTrue(response.headers.get("x-request-id"))

    def test_version_endpoint(self) -> None:
        response = self.client.get("/api/v1/version")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["api_version"], "v1")
        self.assertEqual(body["contract_version"], "1.1")

    def test_unknown_route_returns_structured_error(self) -> None:
        response = self.client.get("/api/v1/does-not-exist")
        self.assertEqual(response.status_code, 404)
        body = response.json()
        self.assertEqual(body["error"]["code"], "NOT_FOUND")
        self.assertIn("request_id", body["error"])
        self.assertIn("details", body["error"])

    def test_station_list_is_empty_without_catalogue(self) -> None:
        response = self.client.get("/api/v1/stations")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["items"], [])
        self.assertEqual(
            body["pagination"], {"limit": 100, "next_cursor": None, "has_more": False}
        )

    def test_ingestion_requires_api_key(self) -> None:
        response = self.client.post("/api/v1/ingestion/jobs", json={"job_type": "discover"})
        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["error"]["code"], "DATA_UNAVAILABLE")
        self.assertEqual(
            body["error"]["details"]["required_environment_variable"], "OPENAQ_API_KEY"
        )

    def test_unknown_ingestion_job_returns_not_found(self) -> None:
        response = self.client.get("/api/v1/ingestion/jobs/job_missing")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "NOT_FOUND")

    def test_invalid_cursor_returns_error(self) -> None:
        response = self.client.get("/api/v1/stations", params={"cursor": "not-a-cursor"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "INVALID_CURSOR")

    def test_keyed_ingestion_job_lifecycle(self) -> None:
        app = create_app(make_settings(self.paths, api_key="test-key"))
        with TestClient(app) as client, mock.patch(
            "services.api.app.routers.ingestion.run_ingestion_job", return_value=None
        ):
            response = client.post("/api/v1/ingestion/jobs", json={"job_type": "discover"})
            self.assertEqual(response.status_code, 202)
            body = response.json()
            self.assertEqual(body["status"], "queued")
            self.assertEqual(body["job_type"], "discover")
            location = response.headers.get("location")
            self.assertEqual(location, f"/api/v1/ingestion/jobs/{body['job_id']}")

            job_response = client.get(location)
            self.assertEqual(job_response.status_code, 200)
            self.assertEqual(job_response.json()["status"], "queued")

    def test_measurement_job_validation(self) -> None:
        app = create_app(make_settings(self.paths, api_key="test-key"))
        with TestClient(app) as client, mock.patch(
            "services.api.app.routers.ingestion.run_ingestion_job", return_value=None
        ):
            missing_times = client.post(
                "/api/v1/ingestion/jobs", json={"job_type": "measurements"}
            )
            self.assertEqual(missing_times.status_code, 422)
            self.assertEqual(missing_times.json()["error"]["code"], "VALIDATION_ERROR")

            reversed_window = client.post(
                "/api/v1/ingestion/jobs",
                json={
                    "job_type": "measurements",
                    "start_time": "2026-12-15T00:00:00Z",
                    "end_time": "2026-12-14T00:00:00Z",
                },
            )
            self.assertEqual(reversed_window.status_code, 400)
            self.assertEqual(reversed_window.json()["error"]["code"], "INVALID_REQUEST")

            non_utc = client.post(
                "/api/v1/ingestion/jobs",
                json={
                    "job_type": "measurements",
                    "start_time": "2026-12-15T00:00:00+05:30",
                    "end_time": "2026-12-16T00:00:00Z",
                },
            )
            self.assertEqual(non_utc.status_code, 422)

            no_catalogue = client.post(
                "/api/v1/ingestion/jobs",
                json={
                    "job_type": "measurements",
                    "start_time": "2026-12-15T00:00:00Z",
                    "end_time": "2026-12-16T00:00:00Z",
                },
            )
            self.assertEqual(no_catalogue.status_code, 503)
            self.assertEqual(no_catalogue.json()["error"]["code"], "DATA_UNAVAILABLE")

    def test_fixture_station_sensor_and_observation_reads(self) -> None:
        seed_synthetic_fixture(self.paths)

        stations = self.client.get("/api/v1/stations")
        self.assertEqual(stations.status_code, 200)
        items = stations.json()["items"]
        self.assertEqual(len(items), 1)
        station = items[0]
        self.assertEqual(station["station_id"], "station_openaq_1")
        self.assertEqual(station["variables"], ["PM2.5"])
        self.assertIsNotNone(station["data_coverage"]["available_start"])
        self.assertEqual(station["data_freshness"]["freshness_status"], "unknown")

        sensors = self.client.get("/api/v1/stations/station_openaq_1/sensors")
        self.assertEqual(sensors.status_code, 200)
        self.assertEqual(len(sensors.json()["items"]), 1)
        self.assertEqual(sensors.json()["items"][0]["parameter"], "PM2.5")

        observations = self.client.get(
            "/api/v1/stations/station_openaq_1/observations",
            params={
                "start_time": "2026-12-15T00:00:00Z",
                "end_time": "2026-12-15T02:00:00Z",
            },
        )
        self.assertEqual(observations.status_code, 200)
        payload = observations.json()
        self.assertEqual(payload["station_id"], "station_openaq_1")
        self.assertEqual(len(payload["items"]), 2)
        self.assertEqual(payload["data_coverage"]["expected_records"], 2)
        self.assertEqual(payload["data_coverage"]["observed_records"], 2)
        self.assertEqual(payload["data_coverage"]["completeness"], 1.0)
        self.assertEqual(payload["pagination"]["has_more"], False)

    def test_observations_pagination_and_validation(self) -> None:
        seed_synthetic_fixture(self.paths)
        first = self.client.get(
            "/api/v1/stations/station_openaq_1/observations",
            params={
                "start_time": "2026-12-15T00:00:00Z",
                "end_time": "2026-12-15T02:00:00Z",
                "limit": 1,
            },
        )
        self.assertEqual(first.status_code, 200)
        body = first.json()
        self.assertEqual(len(body["items"]), 1)
        self.assertTrue(body["pagination"]["has_more"])
        cursor = body["pagination"]["next_cursor"]
        self.assertIsNotNone(cursor)

        second = self.client.get(
            "/api/v1/stations/station_openaq_1/observations",
            params={
                "start_time": "2026-12-15T00:00:00Z",
                "end_time": "2026-12-15T02:00:00Z",
                "limit": 1,
                "cursor": cursor,
            },
        )
        self.assertEqual(second.status_code, 200)
        second_body = second.json()
        self.assertEqual(len(second_body["items"]), 1)
        self.assertNotEqual(
            body["items"][0]["observation_id"], second_body["items"][0]["observation_id"]
        )

        bad_window = self.client.get(
            "/api/v1/stations/station_openaq_1/observations",
            params={
                "start_time": "2026-12-15T02:00:00Z",
                "end_time": "2026-12-15T00:00:00Z",
            },
        )
        self.assertEqual(bad_window.status_code, 400)
        self.assertEqual(bad_window.json()["error"]["code"], "INVALID_REQUEST")

        daily = self.client.get(
            "/api/v1/stations/station_openaq_1/observations",
            params={
                "start_time": "2026-12-15T00:00:00Z",
                "end_time": "2026-12-15T02:00:00Z",
                "interval": "daily",
            },
        )
        self.assertEqual(daily.status_code, 400)
        self.assertEqual(daily.json()["error"]["code"], "INVALID_REQUEST")

        missing_station = self.client.get(
            "/api/v1/stations/station_openaq_999/observations",
            params={
                "start_time": "2026-12-15T00:00:00Z",
                "end_time": "2026-12-15T02:00:00Z",
            },
        )
        self.assertEqual(missing_station.status_code, 404)


if __name__ == "__main__":
    unittest.main()
