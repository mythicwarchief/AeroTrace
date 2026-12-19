"""Actual backend models and its seeded synthetic fixtures; never network data."""

from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from ml.data_processing.investigation import build_investigation_dataset
from ml.data_processing.storage import DataPaths
from ml.feature_engineering.analysis import run_deterministic_analysis
from tests.synthetic_fixtures import BASE_TIME, TEST_BBOX, TEST_REGION, seed_all, seed_observations


def native_fixture(*, firms=False, multiple=False):
    with TemporaryDirectory(prefix="aerotrace-agent-") as tmp:
        paths = DataPaths(Path(tmp) / "data")
        paths.ensure_directories()
        seed_all(paths)
        if multiple:
            seed_observations(paths, values={"station_synth_a": [80., 20., 90., 20.],
                                            "station_synth_b": [80., 20., 90., 20.]})
        dataset = build_investigation_dataset(
            paths, region=TEST_REGION, bbox=TEST_BBOX, start_time=BASE_TIME,
            end_time=BASE_TIME + timedelta(hours=4),
            sources=["openaq", "era5", "firms"] if firms else ["openaq", "era5"])
        return dataset, run_deterministic_analysis(dataset)
