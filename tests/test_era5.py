"""Synthetic tests for ERA5/CDS configuration, requests and ingestion.

No live CDS requests are made. All NetCDF files are synthetic test fixtures
created inside temporary directories.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import netCDF4
import numpy as np

from ml.data_processing.era5 import (
    CDSConfig,
    ERA5AuthenticationError,
    ERA5Client,
    ERA5ConfigurationError,
    ERA5IncompleteDownloadError,
    ERA5Ingestion,
    ERA5IngestionError,
    ERA5LocalFileError,
    ERA5RequestConfig,
    ERA5RequestError,
    ERA5ResponseError,
    build_era5_request,
    build_era5_requests,
    normalise_variable_names,
    resolve_cds_config,
)
from ml.data_processing.era5.client import _classify_exception
from ml.data_processing.spatial import BoundingBox
from ml.data_processing.storage import DataPaths


def _write_synthetic_netcdf(
    path: Path,
    *,
    times: list[datetime],
    latitudes: list[float] | None = None,
    longitudes: list[float] | None = None,
    variables: dict[str, dict[str, object]] | None = None,
) -> None:
    """Write a small synthetic ERA5-like NetCDF file for tests only."""
    latitudes = latitudes or [28.0, 28.25]
    longitudes = longitudes or [77.0, 77.25]
    base_time = times[0]
    variables = variables or {}
    with netCDF4.Dataset(path, "w") as ds:
        ds.createDimension("time", len(times))
        ds.createDimension("latitude", len(latitudes))
        ds.createDimension("longitude", len(longitudes))
        time_var = ds.createVariable("time", "f8", ("time",))
        time_var.units = f"hours since {base_time.strftime('%Y-%m-%d %H:%M:%S')}"
        time_var.calendar = "standard"
        time_var[:] = [(item - base_time).total_seconds() / 3600.0 for item in times]
        lat_var = ds.createVariable("latitude", "f8", ("latitude",))
        lat_var.units = "degrees_north"
        lat_var[:] = latitudes
        lon_var = ds.createVariable("longitude", "f8", ("longitude",))
        lon_var.units = "degrees_east"
        lon_var[:] = longitudes
        for name, info in variables.items():
            dtype = info.get("dtype", "f4")
            data = info["data"]
            var = ds.createVariable(
                name, dtype, ("time", "latitude", "longitude"), fill_value=info.get("fill")
            )
            var.units = info.get("units", "")
            if "long_name" in info:
                var.long_name = info["long_name"]
            var[:] = data


def _default_variable_data(times: int, lats: int = 2, lons: int = 2) -> dict[str, dict[str, object]]:
    shape = (times, lats, lons)
    return {
        "u10": {"data": np.full(shape, 3.0, dtype="f4"), "units": "m s**-1"},
        "v10": {"data": np.full(shape, 4.0, dtype="f4"), "units": "m s**-1"},
        "t2m": {"data": np.full(shape, 290.0, dtype="f4"), "units": "K"},
        "blh": {"data": np.full(shape, 500.0, dtype="f4"), "units": "m"},
        "sp": {"data": np.full(shape, 100000.0, dtype="f4"), "units": "Pa"},
    }


class FakeCDSClient:
    """Deterministic test double for the CDS retrieve call."""

    def __init__(self, source_file: Path, *, fail: Exception | None = None) -> None:
        self.source_file = source_file
        self.fail = fail
        self.requests: list[dict[str, object]] = []

    def retrieve(self, request, target, dataset=None):  # type: ignore[no-untyped-def]
        self.requests.append({"request": dict(request), "dataset": dataset, "target": str(target)})
        if self.fail is not None:
            raise self.fail
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.source_file.read_bytes())
        return {
            "dataset": dataset,
            "bytes": target.stat().st_size,
            "sha256": "synthetic-test-sha",
            "retrieved_at": datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc),
        }


class ERA5ConfigAndRequestTests(unittest.TestCase):
    def test_cds_config_precedence_and_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            rc = Path(td) / "cdsapirc"
            rc.write_text("url: https://rc.example/api\nkey: rc-key\n", encoding="utf-8")
            env = {"CDSAPI_KEY": "env-key", "CDSAPI_URL": "https://env.example/api"}
            resolved = resolve_cds_config(api_key="explicit-key", api_url="https://explicit/api", rc_path=rc, env=env)
            self.assertEqual(resolved, CDSConfig(url="https://explicit/api", key="explicit-key"))
            resolved_env = resolve_cds_config(rc_path=rc, env=env)
            self.assertEqual(resolved_env, CDSConfig(url="https://env.example/api", key="env-key"))
            resolved_rc = resolve_cds_config(rc_path=rc, env={})
            self.assertEqual(resolved_rc, CDSConfig(url="https://rc.example/api", key="rc-key"))
            self.assertIsNone(resolve_cds_config(rc_path=Path(td) / "missing", env={}))

    def test_missing_credentials_raise_and_do_not_leak(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            # An empty environment prevents a developer's ~/.cdsapirc or env from affecting the test.
            with mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ERA5ConfigurationError):
                    ERA5Client(rc_path=Path(td) / "absent-rc")

    def test_error_classification_never_includes_key(self) -> None:
        secret = "super-secret-cds-key-123"
        exc = RuntimeError(f"401 Unauthorized using key {secret}")
        mapped = _classify_exception(exc)
        self.assertIsInstance(mapped, ERA5AuthenticationError)
        self.assertNotIn(secret, mapped.message)
        self.assertNotIn(secret, json.dumps(mapped.details))
        licence = _classify_exception(RuntimeError("403 licence not accepted for dataset"))
        self.assertIsInstance(licence, ERA5RequestError)
        self.assertIn("licence", licence.message.lower())

    def test_variable_normalisation_and_errors(self) -> None:
        self.assertEqual(
            normalise_variable_names(["10m_u_component_of_wind", "u10", "blh"]),
            ["wind_u_10m", "boundary_layer_height"],
        )
        with self.assertRaises(ERA5IngestionError):
            normalise_variable_names(["not_a_variable"])
        with self.assertRaises(ERA5IngestionError):
            normalise_variable_names([])

    def test_request_builder_exact_hours_and_cds_area(self) -> None:
        bbox = BoundingBox(west=76.5, south=28.0, east=78.0, north=29.0)
        start = datetime(2026, 12, 15, 0, tzinfo=timezone.utc)
        end = datetime(2026, 12, 15, 3, tzinfo=timezone.utc)
        request = build_era5_request(
            start_time=start, end_time=end, bbox=bbox, variables=["u10", "v10", "blh"]
        )
        self.assertEqual(request["product_type"], ["reanalysis"])
        self.assertEqual(request["year"], ["2026"])
        self.assertEqual(request["month"], ["12"])
        self.assertEqual(request["day"], ["15"])
        self.assertEqual(request["time"], ["00:00", "01:00", "02:00"])
        self.assertEqual(request["area"], [29.0, 76.5, 28.0, 78.0])
        self.assertEqual(
            request["variable"],
            ["10m_u_component_of_wind", "10m_v_component_of_wind", "boundary_layer_height"],
        )
        self.assertEqual(request["data_format"], "netcdf")

    def test_request_builder_splits_partial_days_and_months(self) -> None:
        bbox = BoundingBox(west=76.5, south=28.0, east=78.0, north=29.0)
        start = datetime(2026, 12, 14, 22, tzinfo=timezone.utc)
        end = datetime(2026, 12, 15, 2, tzinfo=timezone.utc)
        requests = build_era5_requests(start_time=start, end_time=end, bbox=bbox, variables=["u10"])
        self.assertEqual(len(requests), 2)
        self.assertEqual([req["time"] for req in requests], [["22:00", "23:00"], ["00:00", "01:00"]])
        self.assertEqual([req["day"] for req in requests], [["14"], ["15"]])
        with self.assertRaises(ERA5IngestionError):
            build_era5_request(start_time=start, end_time=end, bbox=bbox)

        month_requests = build_era5_requests(
            start_time=datetime(2026, 11, 30, 23, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 1, 1, tzinfo=timezone.utc),
            bbox=bbox,
            variables=["u10"],
        )
        self.assertEqual(len(month_requests), 2)
        self.assertEqual({req["month"][0] for req in month_requests}, {"11", "12"})


class ERA5IngestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()
        self.bbox = BoundingBox(west=76.5, south=28.0, east=78.0, north=29.0)
        self.start = datetime(2026, 12, 15, 0, tzinfo=timezone.utc)
        self.end = datetime(2026, 12, 15, 2, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self._tempdir.cleanup()

    def test_ingestion_preserves_units_missing_values_and_provenance(self) -> None:
        netcdf = self.root / "synthetic_era5.nc"
        variables = _default_variable_data(2)
        blh = variables["blh"]["data"]
        assert isinstance(blh, np.ndarray)
        blh[0, 0, 0] = -1.0  # invalid negative boundary-layer height
        variables["sp"] = {"data": np.full((2, 2, 2), 100000.0, dtype="f4"), "units": "hPa"}
        # Introduce a masked missing value in t2m.
        t2m = variables["t2m"]["data"].copy()
        assert isinstance(t2m, np.ndarray)
        t2m[1, 1, 1] = np.nan
        variables["t2m"] = {
            "data": t2m,
            "units": "K",
            "fill": np.nan,
        }
        _write_synthetic_netcdf(netcdf, times=[self.start, self.start + timedelta(hours=1)], variables=variables)

        client = FakeCDSClient(netcdf)
        ingestion = ERA5Ingestion(client, self.paths)  # type: ignore[arg-type]
        outcome = ingestion.ingest(
            ERA5RequestConfig(
                region="Synthetic Test Region",
                bbox=self.bbox,
                start_time=self.start,
                end_time=self.end,
                variables=("u10", "v10", "t2m", "blh", "sp"),
            )
        )
        self.assertEqual(outcome.counts["cds_requests"], 1)
        self.assertEqual(outcome.counts["observations_created"], 40)
        self.assertEqual(len(client.requests), 1)

        raw_file = self.paths.raw_era5_dir / outcome.run_id / "era5_request_0001.nc"
        self.assertTrue(raw_file.is_file())
        self.assertTrue(raw_file.read_bytes() == netcdf.read_bytes())

        store_payload = json.loads(self.paths.era5_run_file(outcome.run_id).read_text(encoding="utf-8"))
        self.assertEqual(store_payload["data_nature"], "reanalysed")
        self.assertEqual(store_payload["dataset"], "reanalysis-era5-single-levels")
        self.assertTrue(store_payload["warnings"])
        self.assertTrue(any("unexpected unit" in item for item in store_payload["warnings"]))

        observations = store_payload["observations"]
        self.assertTrue(all(item["data_nature"] == "reanalysed" for item in observations))
        self.assertTrue(all(item["provider"].startswith("Copernicus") for item in observations))

        bad_blh = [
            item
            for item in observations
            if item["variable"] == "boundary_layer_height" and item["timestamp"].startswith("2026-12-15T00:00")
            and item["grid_cell"]["latitude"] == 28.0
            and item["grid_cell"]["longitude"] == 77.0
        ]
        self.assertEqual(len(bad_blh), 1)
        self.assertIsNone(bad_blh[0]["value"])
        self.assertEqual(bad_blh[0]["original_value"], -1.0)
        self.assertEqual(bad_blh[0]["quality"]["status"], "invalid")
        self.assertIn("negative_value", bad_blh[0]["quality"]["flags"])

        missing_t2m = [
            item
            for item in observations
            if item["variable"] == "temperature_2m"
            and item["timestamp"].startswith("2026-12-15T01:00")
            and item["grid_cell"]["latitude"] == 28.25
            and item["grid_cell"]["longitude"] == 77.25
        ]
        self.assertEqual(len(missing_t2m), 1)
        self.assertIsNone(missing_t2m[0]["value"])
        self.assertEqual(missing_t2m[0]["quality"]["status"], "missing")
        self.assertIn("missing_value", missing_t2m[0]["quality"]["flags"])

        pressure_records = [item for item in observations if item["variable"] == "surface_pressure"]
        self.assertTrue(pressure_records)
        self.assertTrue(all(item["quality"]["status"] == "suspect" for item in pressure_records))
        self.assertTrue(all("unit_inconsistent" in item["quality"]["flags"] for item in pressure_records))
        self.assertTrue(all(item["original_unit"] == "hPa" for item in pressure_records))
        self.assertTrue(all(item["value"] == 100000.0 for item in pressure_records))

        self.assertTrue(self.paths.era5_index_file.is_file())
        manifest_path = self.root / "data" / outcome.manifest
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "completed")
        self.assertEqual(manifest["counts"]["cds_requests_completed"], 1)

    def test_missing_hours_and_unavailable_variable_are_reported_not_fabricated(self) -> None:
        netcdf = self.root / "partial_era5.nc"
        variables = _default_variable_data(2)
        del variables["sp"]
        _write_synthetic_netcdf(netcdf, times=[self.start, self.start + timedelta(hours=1)], variables=variables)
        client = FakeCDSClient(netcdf)
        outcome = ERA5Ingestion(client, self.paths).ingest(  # type: ignore[arg-type]
            ERA5RequestConfig(
                region="Synthetic Test Region",
                bbox=self.bbox,
                start_time=self.start,
                end_time=self.end + timedelta(hours=1),  # 3 requested hours, only 2 in file
                variables=("u10", "v10", "t2m", "blh", "sp"),
            )
        )
        self.assertTrue(any("surface_pressure" in warning for warning in outcome.warnings))
        self.assertTrue(any("did not contain" in warning for warning in outcome.warnings))
        self.assertEqual(outcome.counts["variables_available"], 4)
        store = json.loads(self.paths.era5_run_file(outcome.run_id).read_text(encoding="utf-8"))
        self.assertEqual(store["coverage"]["expected_records"], 5 * 3 * 4)
        self.assertEqual(store["coverage"]["observed_records"], 4 * 2 * 4)
        self.assertAlmostEqual(store["coverage"]["completeness"], (4 * 2 * 4) / (5 * 3 * 4))
        self.assertEqual(store["coverage"]["variables"]["surface_pressure"]["observed_records"], 0)
        self.assertEqual(store["coverage"]["variables"]["surface_pressure"]["completeness"], 0.0)
        self.assertTrue(store["coverage"]["gaps"])
        self.assertEqual(store["coverage"]["gaps"][0]["reason"], "source_missing")
        self.assertFalse(any(item["variable"] == "surface_pressure" for item in store["observations"]))
        self.assertFalse(any(item["timestamp"].startswith("2026-12-15T02:00") for item in store["observations"]))

    def test_failed_download_writes_failed_manifest_and_raises(self) -> None:
        netcdf = self.root / "unused.nc"
        netcdf.write_bytes(b"not-relevant")
        client = FakeCDSClient(netcdf, fail=ERA5IncompleteDownloadError("CDS download incomplete"))
        with self.assertRaises(ERA5IncompleteDownloadError):
            ERA5Ingestion(client, self.paths).ingest(  # type: ignore[arg-type]
                ERA5RequestConfig(
                    region="Synthetic Test Region",
                    bbox=self.bbox,
                    start_time=self.start,
                    end_time=self.end,
                    variables=("u10",),
                )
            )
        manifests = list(self.paths.era5_runs_dir.glob("*.json"))
        self.assertEqual(len(manifests), 1)
        payload = json.loads(manifests[0].read_text(encoding="utf-8"))
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(payload["error"]["code"], "ERA5_INCOMPLETE_DOWNLOAD")
        self.assertFalse(list(self.paths.processed_era5_dir.glob("era5_*.json")))

    def test_malformed_netcdf_is_rejected(self) -> None:
        corrupt = self.root / "corrupt.nc"
        corrupt.write_bytes(b"this is not a netcdf file")
        client = FakeCDSClient(corrupt)
        with self.assertRaises(ERA5ResponseError):
            ERA5Ingestion(client, self.paths).ingest(  # type: ignore[arg-type]
                ERA5RequestConfig(
                    region="Synthetic Test Region",
                    bbox=self.bbox,
                    start_time=self.start,
                    end_time=self.end,
                    variables=("u10",),
                )
            )
        manifests = list(self.paths.era5_runs_dir.glob("*.json"))
        self.assertEqual(len(manifests), 1)
        payload = json.loads(manifests[0].read_text(encoding="utf-8"))
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(payload["error"]["code"], "ERA5_INVALID_RESPONSE")


class ERA5LocalFileIngestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tempdir.name)
        self.paths = DataPaths(self.root / "data")
        self.paths.ensure_directories()
        self.bbox = BoundingBox(west=76.5, south=28.0, east=78.0, north=29.0)
        self.start = datetime(2026, 12, 8, tzinfo=timezone.utc)
        self.end = datetime(2026, 12, 11, tzinfo=timezone.utc)
        self.latitudes = [29.0, 28.75, 28.5, 28.25, 28.0]
        self.longitudes = [76.5, 76.75, 77.0, 77.25, 77.5, 77.75, 78.0]

    def tearDown(self) -> None:
        self._tempdir.cleanup()

    def _config(self) -> ERA5RequestConfig:
        return ERA5RequestConfig(
            region="Delhi-NCR",
            bbox=self.bbox,
            start_time=self.start,
            end_time=self.end,
            variables=("u10", "v10", "t2m", "blh", "sp"),
        )

    def _make_full_netcdf(self) -> Path:
        path = self.root / "manual_era5.nc"
        times = [self.start + timedelta(hours=index) for index in range(72)]
        variables = _default_variable_data(72, lats=5, lons=7)
        _write_synthetic_netcdf(
            path,
            times=times,
            latitudes=self.latitudes,
            longitudes=self.longitudes,
            variables=variables,
        )
        return path

    def test_local_file_ingestion_produces_full_store_without_cds_calls(self) -> None:
        netcdf = self._make_full_netcdf()
        expected_sha = hashlib.sha256(netcdf.read_bytes()).hexdigest()
        client = mock.Mock()
        client.retrieve.side_effect = AssertionError("CDS must not be called for local files")

        outcome = ERA5Ingestion(client, self.paths).ingest(
            self._config(), local_file=netcdf
        )

        client.retrieve.assert_not_called()
        self.assertEqual(outcome.counts["observations_created"], 12600)
        self.assertEqual(outcome.counts["valid_observations"], 12600)
        self.assertEqual(outcome.counts["variables_requested"], 5)
        self.assertEqual(outcome.counts["variables_available"], 5)
        self.assertEqual(outcome.counts["grid_cells"], 35)
        self.assertEqual(outcome.counts["hours_requested"], 72)
        self.assertEqual(outcome.counts["cds_requests"], 1)
        self.assertEqual(outcome.counts["cds_requests_completed"], 0)
        self.assertEqual(outcome.counts["local_files_ingested"], 1)

        raw_file = self.paths.raw_era5_dir / outcome.run_id / "era5_request_0001.nc"
        self.assertTrue(raw_file.is_file())
        self.assertEqual(hashlib.sha256(raw_file.read_bytes()).hexdigest(), expected_sha)

        manifest_path = self.paths.root / outcome.manifest
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["status"], "completed")
        self.assertEqual(manifest["parameters"]["acquisition_mode"], "local_file")
        acquisition = manifest["acquisition"]
        self.assertEqual(acquisition["acquisition_mode"], "local_file")
        self.assertEqual(acquisition["source_file_name"], netcdf.name)
        self.assertEqual(acquisition["sha256"], expected_sha)
        self.assertEqual(acquisition["bytes"], netcdf.stat().st_size)
        self.assertTrue(acquisition["source_file_modified_at"].endswith("Z"))
        self.assertTrue(acquisition["local_processing_at"].endswith("Z"))
        manifest_text = json.dumps(manifest)
        self.assertNotIn(str(netcdf.parent), manifest_text)
        self.assertNotIn(str(netcdf), manifest_text)

        raw_entry = manifest["raw_files"][0]
        self.assertEqual(raw_entry["path"], f"raw/era5/{outcome.run_id}/era5_request_0001.nc")
        self.assertEqual(raw_entry["sha256"], expected_sha)
        self.assertEqual(raw_entry["bytes"], netcdf.stat().st_size)
        self.assertEqual(raw_entry["acquisition"], "local_file")
        self.assertEqual(raw_entry["source_file_name"], netcdf.name)
        self.assertEqual(
            raw_entry["retrieved_at_semantics"], "local_file_processing_time"
        )
        self.assertEqual(manifest["counts"]["cds_requests_completed"], 0)
        self.assertEqual(manifest["counts"]["local_files_ingested"], 1)

        store = json.loads(
            self.paths.era5_run_file(outcome.run_id).read_text(encoding="utf-8")
        )
        self.assertEqual(len(store["observations"]), 12600)
        self.assertEqual(
            store["variables"],
            [
                "boundary_layer_height",
                "surface_pressure",
                "temperature_2m",
                "wind_u_10m",
                "wind_v_10m",
            ],
        )
        self.assertEqual(len(store["latitudes"]), 5)
        self.assertEqual(len(store["longitudes"]), 7)
        self.assertEqual(store["grid_resolution_degrees"], 0.25)
        self.assertEqual(store["coverage"]["expected_records"], 12600)
        self.assertEqual(store["coverage"]["observed_records"], 12600)
        self.assertEqual(store["coverage"]["completeness"], 1.0)
        self.assertEqual(store["coverage"]["gaps"], [])
        self.assertEqual(len({item["timestamp"] for item in store["observations"]}), 72)
        self.assertTrue(
            all(item["quality"]["status"] == "valid" for item in store["observations"])
        )
        self.assertEqual(
            store["source_metadata"]["acquisition"], acquisition
        )
        self.assertTrue(
            any("local NetCDF file" in warning for warning in store["warnings"])
        )

    def test_missing_and_invalid_local_files_are_rejected(self) -> None:
        missing = self.root / "does_not_exist.nc"
        with self.assertRaises(ERA5LocalFileError) as missing_ctx:
            ERA5Ingestion(None, self.paths).ingest(
                self._config(), local_file=missing
            )
        self.assertEqual(missing_ctx.exception.code, "ERA5_LOCAL_FILE_NOT_FOUND")

        invalid = self.root / "not_netcdf.nc"
        invalid.write_bytes(b"this is not a netcdf file")
        with self.assertRaises(ERA5LocalFileError) as invalid_ctx:
            ERA5Ingestion(None, self.paths).ingest(
                self._config(), local_file=invalid
            )
        self.assertEqual(invalid_ctx.exception.code, "ERA5_LOCAL_FILE_INVALID")
        self.assertFalse(list(self.paths.processed_era5_dir.glob("*.json")))
        failed_manifests = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in self.paths.era5_runs_dir.glob("*.json")
        ]
        self.assertEqual(len(failed_manifests), 2)
        for manifest in failed_manifests:
            self.assertEqual(manifest["status"], "failed")
            self.assertEqual(manifest["acquisition"]["acquisition_mode"], "local_file")
            self.assertIn("source_file_name", manifest["acquisition"])
            self.assertNotIn(str(self.root), json.dumps(manifest))

    def test_multiple_expected_requests_reject_single_local_file(self) -> None:
        netcdf = self.root / "placeholder.nc"
        netcdf.write_bytes(b"placeholder")
        config = ERA5RequestConfig(
            region="Delhi-NCR",
            bbox=self.bbox,
            start_time=datetime(2026, 12, 8, 22, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 9, 2, tzinfo=timezone.utc),
            variables=("u10",),
        )
        with self.assertRaises(ERA5LocalFileError) as ctx:
            ERA5Ingestion(None, self.paths).ingest(config, local_file=netcdf)
        self.assertEqual(ctx.exception.code, "ERA5_LOCAL_FILE_REQUEST_MISMATCH")
        self.assertEqual(ctx.exception.details["request_count"], 2)
        self.assertFalse(list(self.paths.processed_era5_dir.glob("*.json")))


_REAL_ERA5_FILE = Path(
    os.environ.get("AEROTRACE_ERA5_FILE")
    or (Path.home() / "Downloads" / "b722d4f93e1dc50e8a64ebbdb064bcf.nc")
)
_REAL_ERA5_SHA256 = "bac6c619409d812e907c4d613d0df1e496097fe55cdff4aa544623571f8d62a1"


@unittest.skipUnless(_REAL_ERA5_FILE.is_file(), "real ERA5 NetCDF file is not available")
class ERA5RealLocalFileIntegrationTests(unittest.TestCase):
    def test_supplied_real_file_ingests_expected_observations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            paths = DataPaths(Path(td) / "data")
            paths.ensure_directories()
            outcome = ERA5Ingestion(None, paths).ingest(
                ERA5RequestConfig(
                    region="Delhi-NCR",
                    bbox=BoundingBox(west=76.5, south=28.0, east=78.0, north=29.0),
                    start_time=datetime(2026, 12, 8, tzinfo=timezone.utc),
                    end_time=datetime(2026, 12, 11, tzinfo=timezone.utc),
                    variables=("u10", "v10", "t2m", "blh", "sp"),
                ),
                local_file=_REAL_ERA5_FILE,
            )
            self.assertEqual(outcome.counts["observations_created"], 12600)
            self.assertEqual(outcome.counts["valid_observations"], 12600)
            self.assertEqual(outcome.counts["grid_cells"], 35)
            self.assertEqual(outcome.counts["hours_requested"], 72)
            self.assertEqual(outcome.counts["local_files_ingested"], 1)
            manifest = json.loads(
                (paths.root / outcome.manifest).read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["acquisition"]["sha256"], _REAL_ERA5_SHA256)
            self.assertEqual(manifest["acquisition"]["bytes"], 90453)
            self.assertEqual(
                manifest["acquisition"]["source_file_name"], _REAL_ERA5_FILE.name
            )
            store = json.loads(
                paths.era5_run_file(outcome.run_id).read_text(encoding="utf-8")
            )
            self.assertEqual(store["coverage"]["completeness"], 1.0)
            self.assertEqual(store["coverage"]["gaps"], [])
            self.assertEqual(
                store["source_metadata"]["acquisition"]["acquisition_mode"],
                "local_file",
            )


if __name__ == "__main__":
    unittest.main()
