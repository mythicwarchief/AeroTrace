"""Synthetic local-store fixtures for tests.

Every record created here is explicitly synthetic test data. No real
environmental observations, reanalysis values or satellite detections are
involved and no network calls are made.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable, Mapping, Sequence

from ml.data_processing.environmental import (
    FireDetection,
    FireDetectionStoreFile,
    MeteorologicalObservation,
    MeteorologicalObservationStoreFile,
)
from ml.data_processing.models import (
    DataCoverage,
    Location,
    Observation,
    ObservationStoreFile,
    Provenance,
    Quality,
    VariableCoverage,
)
from ml.data_processing.spatial import BoundingBox, make_grid_cell
from ml.data_processing.storage import DataPaths, write_json_atomic

TEST_REGION = "Synthetic Test Region"
TEST_BBOX = BoundingBox(west=76.5, south=28.0, east=78.0, north=29.0)
BASE_TIME = datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc)
STATION_LOCATIONS = {
    "station_synth_a": (28.6139, 77.2090),
    "station_synth_b": (28.6500, 77.2500),
}
DEFAULT_PM25 = {
    "station_synth_a": [50.0, 80.0, 90.0, 70.0],
    "station_synth_b": [40.0, 70.0, 85.0, 60.0],
}


def seed_observations(
    paths: DataPaths,
    *,
    run_id: str = "openaq_synthetic_run",
    values: Mapping[str, Sequence[float | None]] | None = None,
    invalid_slots: set[tuple[str, int]] | None = None,
    base_time: datetime = BASE_TIME,
) -> None:
    values = values or DEFAULT_PM25
    invalid_slots = invalid_slots or set()
    for station_id, station_values in values.items():
        latitude, longitude = STATION_LOCATIONS.get(station_id, (28.6139, 77.2090))
        location = Location(latitude=latitude, longitude=longitude)
        observations: list[Observation] = []
        for hour, value in enumerate(station_values):
            timestamp = base_time + timedelta(hours=hour)
            is_invalid = (station_id, hour) in invalid_slots
            quality = (
                Quality(status="missing", flags=["missing_value"])
                if is_invalid
                else Quality(status="valid", flags=[])
            )
            observations.append(
                Observation(
                    observation_id=f"obs_synth_{station_id}_{hour}",
                    data_nature="observed",
                    source="Synthetic test fixture",
                    provider="Synthetic",
                    source_station_id=station_id,
                    station_id=station_id,
                    timestamp=timestamp,
                    timestamp_semantics="period_end",
                    location=location,
                    variable="PM2.5",
                    value=None if is_invalid else value,
                    unit="ug/m3",
                    original_value=value,
                    original_unit="ug/m3",
                    averaging_duration_seconds=3600,
                    quality=quality,
                    provenance=Provenance(
                        dataset="synthetic-test-observations",
                        source_record_id=f"{station_id}:{hour}",
                        ingestion_run_id=run_id,
                        retrieved_at=datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc),
                        processing_version="1.1",
                        source_url="https://example.invalid/synthetic",
                        licence="synthetic test fixture",
                    ),
                )
            )
        write_json_atomic(
            paths.observation_file(station_id),
            ObservationStoreFile(
                station_id=station_id,
                updated_at=datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc),
                ingestion_run_ids=[run_id],
                observations=observations,
            ),
        )


def seed_era5(
    paths: DataPaths,
    *,
    run_id: str = "era5_synthetic_run",
    hours: int = 4,
    values: Mapping[str, Sequence[float] | float] | None = None,
    cells: Sequence[tuple[float, float]] = (
        (28.0, 77.0),
        (28.0, 77.25),
        (28.25, 77.0),
        (28.25, 77.25),
    ),
    omitted_variables: set[str] | None = None,
    base_time: datetime = BASE_TIME,
) -> None:
    """Seed a synthetic ERA5 standardised store.

    Defaults: u=3 m/s, v=4 m/s (speed 5, direction ~216.87 deg), BLH per hour
    [400, 800, 600, 300] m, t2m 290 K, sp 100000 Pa.
    """
    omitted_variables = omitted_variables or set()
    default_values: dict[str, Sequence[float] | float] = {
        "wind_u_10m": 3.0,
        "wind_v_10m": 4.0,
        "temperature_2m": 290.0,
        "boundary_layer_height": [400.0, 800.0, 600.0, 300.0],
        "surface_pressure": 100000.0,
    }
    if values:
        default_values.update(values)
    units = {
        "wind_u_10m": "m/s",
        "wind_v_10m": "m/s",
        "temperature_2m": "K",
        "boundary_layer_height": "m",
        "surface_pressure": "Pa",
    }
    cds_names = {
        "wind_u_10m": "10m_u_component_of_wind",
        "wind_v_10m": "10m_v_component_of_wind",
        "temperature_2m": "2m_temperature",
        "boundary_layer_height": "boundary_layer_height",
        "surface_pressure": "surface_pressure",
    }
    retrieved_at = datetime(2026, 12, 17, 9, 5, tzinfo=timezone.utc)
    observations: list[MeteorologicalObservation] = []
    variables: list[str] = []
    for variable, base_value in default_values.items():
        if variable in omitted_variables:
            continue
        variables.append(variable)
        for hour in range(hours):
            timestamp = base_time + timedelta(hours=hour)
            value = (
                float(base_value[hour])
                if isinstance(base_value, Sequence) and not isinstance(base_value, (str, bytes))
                else float(base_value)  # type: ignore[arg-type]
            )
            for latitude, longitude in cells:
                observations.append(
                    MeteorologicalObservation(
                        meteorological_observation_id=f"met_synth_{variable}_{hour}_{latitude:.2f}_{longitude:.2f}",
                        data_nature="reanalysed",
                        dataset="reanalysis-era5-single-levels",
                        provider="Synthetic test fixture (ERA5 schema)",
                        variable=variable,
                        source_variable_name=cds_names[variable],
                        timestamp=timestamp,
                        timestamp_semantics="instantaneous",
                        source_timestamp_numeric=float(hour),
                        source_time_units=f"hours since {base_time.strftime('%Y-%m-%d %H:%M:%S')}",
                        grid_cell=make_grid_cell(latitude, longitude, 0.25),
                        value=value,
                        unit=units[variable],
                        original_value=value,
                        original_unit=units[variable],
                        averaging_duration_seconds=None,
                        quality=Quality(status="valid", flags=[]),
                        provenance=Provenance(
                            dataset="reanalysis-era5-single-levels",
                            source_record_id=f"{variable}:{hour}:{latitude:.2f}:{longitude:.2f}",
                            ingestion_run_id=run_id,
                            retrieved_at=retrieved_at,
                            processing_version="1.1",
                            source_url="https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels",
                            licence="synthetic test fixture",
                            source_parameter_name=cds_names[variable],
                        ),
                    )
                )
    observations.sort(
        key=lambda item: (
            item.timestamp,
            item.grid_cell.latitude,
            item.grid_cell.longitude,
            item.variable,
        )
    )
    expected_per_variable = hours * len(cells)
    observed_per_variable = expected_per_variable
    coverage = DataCoverage(
        requested_start=base_time,
        requested_end=base_time + timedelta(hours=hours),
        available_start=base_time,
        available_end=base_time + timedelta(hours=hours - 1),
        expected_records=expected_per_variable * len(variables) if variables else None,
        observed_records=observed_per_variable * len(variables),
        missing_records=0 if variables else None,
        completeness=1.0 if variables else None,
        gaps=[],
        variables={
            variable: VariableCoverage(
                expected_records=expected_per_variable,
                observed_records=expected_per_variable,
                missing_records=0,
                completeness=1.0,
            )
            for variable in variables
        },
    )
    store = MeteorologicalObservationStoreFile(
        run_id=run_id,
        dataset="reanalysis-era5-single-levels",
        product_type="reanalysis",
        region=TEST_REGION,
        bbox=TEST_BBOX,
        requested_start=base_time,
        requested_end=base_time + timedelta(hours=hours),
        retrieved_at=retrieved_at,
        data_nature="reanalysed",
        grid_resolution_degrees=0.25,
        latitudes=sorted({cell[0] for cell in cells}, reverse=True),
        longitudes=sorted({cell[1] for cell in cells}),
        variables=sorted(variables),
        units={variable: units[variable] for variable in sorted(variables)},
        source_metadata={"note": "synthetic test fixture; not real ERA5 data"},
        warnings=[],
        coverage=coverage,
        observations=observations,
    )
    write_json_atomic(paths.era5_run_file(run_id), store)


def seed_firms(
    paths: DataPaths,
    *,
    run_id: str = "firms_synthetic_run",
    detections: Sequence[Mapping[str, object]] | None = None,
    base_time: datetime = BASE_TIME,
) -> None:
    retrieved_at = datetime(2026, 12, 17, 9, 10, tzinfo=timezone.utc)
    specs = list(
        detections
        if detections is not None
        else [
            {
                "id": "fire_synth_near",
                "latitude": 28.62,
                "longitude": 77.21,
                "timestamp": base_time + timedelta(hours=1, minutes=30),
                "confidence_raw": "high",
                "confidence_category": "high",
                "frp": 12.5,
            },
            {
                "id": "fire_synth_far",
                "latitude": 28.0,
                "longitude": 78.0,
                "timestamp": base_time + timedelta(minutes=30),
                "confidence_raw": "nominal",
                "confidence_category": "nominal",
                "frp": 5.0,
            },
        ]
    )
    records: list[FireDetection] = []
    for spec in specs:
        timestamp = spec["timestamp"]
        assert isinstance(timestamp, datetime)
        records.append(
            FireDetection(
                fire_detection_id=str(spec["id"]),
                data_nature="observed",
                source="NASA FIRMS",
                provider="Synthetic test fixture (FIRMS schema)",
                product=str(spec.get("product", "VIIRS_SNPP_NRT")),
                satellite=str(spec.get("satellite", "N20")),
                instrument=str(spec.get("instrument", "VIIRS")),
                timestamp=timestamp,
                timestamp_semantics="instantaneous",
                source_acquisition_date=timestamp.strftime("%Y-%m-%d"),
                source_acquisition_time=timestamp.strftime("%H%M"),
                source_timestamp_text=f"{timestamp.strftime('%Y-%m-%d %H:%M')} UTC",
                source_timestamp_timezone="UTC",
                location=Location(
                    latitude=float(spec["latitude"]), longitude=float(spec["longitude"])
                ),
                confidence_raw=str(spec.get("confidence_raw", "high")),
                confidence_numeric=None,
                confidence_category=spec.get("confidence_category"),  # type: ignore[arg-type]
                fire_radiative_power_mw=float(spec.get("frp", 10.0)),
                brightness_temperature_k=310.0,
                daynight="N",
                scan=0.5,
                track=0.4,
                units={"fire_radiative_power": "MW", "brightness_temperature": "K"},
                source_fields={"synthetic": "true"},
                quality=Quality(status="valid", flags=[]),
                provenance=Provenance(
                    dataset="nasa-firms-viirs_snpp_nrt",
                    source_record_id=str(spec["id"]),
                    ingestion_run_id=run_id,
                    retrieved_at=retrieved_at,
                    processing_version="1.1",
                    source_url="https://firms.modaps.eosdis.nasa.gov/api/area/",
                    licence="synthetic test fixture",
                    source_parameter_name=str(spec.get("product", "VIIRS_SNPP_NRT")),
                ),
            )
        )
    records.sort(key=lambda item: (item.timestamp, item.fire_detection_id))
    write_json_atomic(
        paths.firms_store_file,
        FireDetectionStoreFile(
            updated_at=retrieved_at,
            ingestion_run_ids=[run_id],
            detections=records,
        ),
    )


def seed_all(paths: DataPaths, **kwargs: object) -> None:
    seed_observations(paths, **kwargs)  # type: ignore[arg-type]
    seed_era5(paths)
    seed_firms(paths)
