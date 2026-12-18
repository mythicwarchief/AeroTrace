"""Unit tests for normalisation, validation and coverage helpers.

All fixtures here are synthetic and are used only to exercise code paths; they
are not environmental observations.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from ml.data_processing.coverage import compute_coverage
from ml.data_processing.models import (
    Location,
    Sensor,
    Station,
)
from ml.data_processing.normalisation import (
    build_observation,
    normalise_pollutant_name,
    normalise_unit,
    parse_duration_seconds,
    parse_utc_datetime,
)


def make_station() -> Station:
    return Station(
        station_id="station_openaq_1",
        name="Synthetic test station",
        region="Delhi-NCR",
        source="Synthetic",
        provider="OpenAQ",
        source_station_id="1",
        location=Location(latitude=28.6139, longitude=77.2090),
        variables=["PM2.5"],
        metadata={"timezone": "Asia/Kolkata"},
    )


def make_sensor(**overrides) -> Sensor:
    values = {
        "sensor_id": "sensor_openaq_11",
        "station_id": "station_openaq_1",
        "source_sensor_id": "11",
        "provider": "OpenAQ",
        "parameter": "PM2.5",
        "original_unit": "\u00b5g/m\u00b3",
        "unit": "ug/m3",
        "averaging_duration_seconds": 3600,
        "metadata": {"source_parameter_name": "pm25"},
    }
    values.update(overrides)
    return Sensor(**values)


def raw_measurement(value=100.0, utc="2026-12-15T00:00:00Z") -> dict:
    end = parse_utc_datetime(utc)
    start = end - timedelta(hours=1)
    return {
        "value": value,
        "datetime": {"utc": utc, "local": "2026-12-15T05:30:00+05:30"},
        "coordinates": {"latitude": 28.6139, "longitude": 77.2090},
        "period": {
            "label": "1hour",
            "interval": "01:00:00",
            "datetimeFrom": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "datetimeTo": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "coverage": {"percentComplete": 100.0},
        "sensorsId": 11,
        "locationsId": 1,
    }


class NormalisationTests(unittest.TestCase):
    def test_pollutant_alias_mapping(self) -> None:
        self.assertEqual(normalise_pollutant_name("pm25"), ("PM2.5", True))
        self.assertEqual(normalise_pollutant_name("PM10"), ("PM10", True))
        self.assertEqual(normalise_pollutant_name("mystery"), ("mystery", False))
        self.assertEqual(normalise_pollutant_name(None), ("", False))

    def test_unit_notation_normalisation(self) -> None:
        self.assertEqual(normalise_unit("\u00b5g/m\u00b3"), ("ug/m3", True))
        self.assertEqual(normalise_unit("ug/m3"), ("ug/m3", True))
        self.assertEqual(normalise_unit("ppm"), ("ppm", True))
        self.assertEqual(normalise_unit("furlongs"), ("furlongs", False))
        self.assertEqual(normalise_unit(None), (None, False))

    def test_duration_parsing(self) -> None:
        self.assertEqual(parse_duration_seconds("01:00:00"), 3600)
        self.assertEqual(parse_duration_seconds("PT15M"), 900)
        self.assertEqual(parse_duration_seconds("P1D"), 86400)
        self.assertIsNone(parse_duration_seconds("not-a-duration"))

    def test_timestamp_parsing_requires_timezone(self) -> None:
        parsed = parse_utc_datetime("2026-12-15T05:30:00+05:30")
        self.assertEqual(parsed, datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc))
        with self.assertRaises(ValueError):
            parse_utc_datetime("2026-12-15T00:00:00")

    def test_build_observation_preserves_provenance_and_units(self) -> None:
        observation = build_observation(
            raw_measurement=raw_measurement(),
            sensor=make_sensor(),
            station=make_station(),
            run_id="ingest_test",
            retrieved_at=datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc),
            endpoint="https://api.openaq.org/v3/sensors/11/measurements",
        )
        self.assertEqual(observation.variable, "PM2.5")
        self.assertEqual(observation.unit, "ug/m3")
        self.assertEqual(observation.original_unit, "\u00b5g/m\u00b3")
        self.assertEqual(observation.value, 100.0)
        self.assertEqual(observation.timestamp_semantics, "period_end")
        self.assertEqual(observation.averaging_duration_seconds, 3600)
        self.assertEqual(observation.quality.status, "valid")
        self.assertEqual(observation.quality.flags, [])
        self.assertEqual(observation.provenance.source_record_id, "1:11:2026-12-15T00:00:00Z")
        self.assertEqual(observation.provenance.source_local_timestamp, "2026-12-15T05:30:00+05:30")
        self.assertTrue(observation.observation_id.startswith("obs_"))

    def test_null_measurement_is_missing_not_zero(self) -> None:
        observation = build_observation(
            raw_measurement=raw_measurement(value=None),
            sensor=make_sensor(),
            station=make_station(),
            run_id="ingest_test",
            retrieved_at=datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc),
            endpoint="https://api.openaq.org/v3/sensors/11/measurements",
        )
        self.assertIsNone(observation.value)
        self.assertEqual(observation.quality.status, "missing")
        self.assertIn("missing_value", observation.quality.flags)

    def test_negative_concentration_is_invalid(self) -> None:
        observation = build_observation(
            raw_measurement=raw_measurement(value=-5.0),
            sensor=make_sensor(),
            station=make_station(),
            run_id="ingest_test",
            retrieved_at=datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc),
            endpoint="https://api.openaq.org/v3/sensors/11/measurements",
        )
        self.assertEqual(observation.quality.status, "invalid")
        self.assertIn("negative_value", observation.quality.flags)
        # The value is retained for audit rather than deleted.
        self.assertEqual(observation.value, -5.0)

    def test_unknown_unit_is_preserved(self) -> None:
        observation = build_observation(
            raw_measurement=raw_measurement(),
            sensor=make_sensor(original_unit="mystery-unit", unit="mystery-unit"),
            station=make_station(),
            run_id="ingest_test",
            retrieved_at=datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc),
            endpoint="https://api.openaq.org/v3/sensors/11/measurements",
        )
        self.assertEqual(observation.unit, "mystery-unit")
        self.assertEqual(observation.original_unit, "mystery-unit")


class CoverageTests(unittest.TestCase):
    def _observations(self):
        station = make_station()
        sensor = make_sensor()
        base = datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc)
        observations = []
        for hour in range(2):
            utc = base.replace(hour=hour).strftime("%Y-%m-%dT%H:%M:%SZ")
            observations.append(
                build_observation(
                    raw_measurement=raw_measurement(value=80.0 + hour, utc=utc),
                    sensor=sensor,
                    station=station,
                    run_id="ingest_test",
                    retrieved_at=datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc),
                    endpoint="https://api.openaq.org/v3/sensors/11/measurements",
                )
            )
        return observations

    def test_complete_window(self) -> None:
        coverage = compute_coverage(
            observations=self._observations(),
            start=datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc),
            end=datetime(2026, 12, 15, 2, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(coverage.expected_records, 2)
        self.assertEqual(coverage.observed_records, 2)
        self.assertEqual(coverage.completeness, 1.0)
        self.assertEqual(coverage.gaps, [])

    def test_partial_window_reports_gap(self) -> None:
        coverage = compute_coverage(
            observations=self._observations(),
            start=datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc),
            end=datetime(2026, 12, 15, 4, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(coverage.expected_records, 4)
        self.assertEqual(coverage.observed_records, 2)
        self.assertEqual(coverage.completeness, 0.5)
        self.assertEqual(len(coverage.gaps), 1)
        self.assertEqual(coverage.gaps[0].missing_records, 2)
        self.assertEqual(coverage.gaps[0].reason, "source_missing")


if __name__ == "__main__":
    unittest.main()
