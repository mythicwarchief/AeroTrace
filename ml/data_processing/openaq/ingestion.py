"""OpenAQ discovery and measurement ingestion pipeline.

The pipeline persists three separate artefacts for every run:

1. Verbatim raw API pages with retrieval metadata (``data/raw/openaq/``).
2. Normalised canonical observations (``data/processed/observations/``).
3. A run manifest describing parameters, counts, warnings and outputs
   (``data/metadata/openaq/runs/``).

No station or measurement is invented: if OpenAQ returns no locations or no
coverage, the run records that fact explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence

from ..models import (
    Location,
    Observation,
    ObservationStoreFile,
    Sensor,
    Station,
    StationCatalogue,
    format_utc,
    utc_now,
)
from ..normalisation import (
    normalise_pollutant_name,
    normalise_unit,
    parse_duration_seconds,
    parse_optional_datetime,
)
from ..provenance import new_run_id, write_raw_response
from ..storage import DataPaths, read_json, write_json_atomic
from ..validation import DEFAULT_MIN_COVERAGE_PERCENT, RecordValidationError
from .client import (
    OpenAQAuthenticationError,
    OpenAQClient,
    OpenAQConfigurationError,
    OpenAQError,
    OpenAQRateLimitError,
    PageResult,
)


class IngestionError(Exception):
    """Raised when an ingestion run cannot proceed."""

    def __init__(self, message: str, *, code: str = "INGESTION_ERROR", details: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details: dict[str, Any] = dict(details or {})


@dataclass(frozen=True)
class DiscoveryConfig:
    """Parameters controlling a station/sensor discovery run."""

    region: str
    bbox: tuple[float, float, float, float]
    search_center: tuple[float, float]
    search_radius_m: int
    max_pages_locations: int = 5
    max_pages_sensors: int = 10
    page_limit: int = 100


@dataclass(frozen=True)
class MeasurementConfig:
    """Parameters controlling a historical measurement retrieval run."""

    start_time: datetime
    end_time: datetime
    sensor_ids: Sequence[str] | None = None
    location_ids: Sequence[str] | None = None
    max_pages_per_sensor: int = 20
    page_limit: int = 1000
    min_coverage_percent: float = DEFAULT_MIN_COVERAGE_PERCENT
    # ``hourly`` uses the OpenAQ v3 ``/sensors/{id}/hours`` hourly-mean
    # aggregates; ``raw`` uses the original ``/measurements`` resource.
    aggregation: Literal["hourly", "raw"] = "hourly"


@dataclass(frozen=True)
class IngestionOutcome:
    """Summary of a completed ingestion run."""

    run_id: str
    job_type: str
    counts: dict[str, int]
    warnings: list[str]
    manifest: str
    outputs: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "job_type": self.job_type,
            "counts": dict(self.counts),
            "warnings": list(self.warnings),
            "manifest": self.manifest,
            "outputs": list(self.outputs),
        }


@dataclass
class _IngestionRun:
    paths: DataPaths
    job_type: str
    parameters: dict[str, Any]
    base_url: str
    run_id: str = field(default_factory=lambda: new_run_id("ingest"))
    started_at: datetime = field(default_factory=utc_now)
    raw_files: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    outputs: list[str] = field(default_factory=list)
    # Structured per-sensor measurement diagnostics.  Entries distinguish a
    # successful empty response (``status="empty"``) from request failures
    # (``status="failed"``), no-valid-record runs and created observations.
    sensor_results: list[dict[str, Any]] = field(default_factory=list)

    def save_page(self, page: PageResult, relative_path: Path) -> None:
        metadata = write_raw_response(
            self.paths,
            relative_path=relative_path,
            source="OpenAQ",
            endpoint=page.endpoint,
            query_parameters=page.query_parameters,
            retrieved_at=page.retrieved_at,
            http_status=page.http_status,
            payload=page.payload,
        )
        self.raw_files.append(metadata)

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    def add_output(self, path: Path) -> None:
        relative = self.paths.relative(path)
        if relative not in self.outputs:
            self.outputs.append(relative)

    def finish(self, *, status: str = "completed", error: OpenAQError | IngestionError | None = None) -> IngestionOutcome:
        completed_at = utc_now()
        manifest = {
            "run_id": self.run_id,
            "job_type": self.job_type,
            "status": status,
            "source": "OpenAQ",
            "base_url": self.base_url,
            "started_at": format_utc(self.started_at),
            "completed_at": format_utc(completed_at),
            "parameters": self.parameters,
            "counts": dict(self.counts),
            "warnings": list(self.warnings),
            "raw_files": list(self.raw_files),
            "outputs": list(self.outputs),
            "sensor_results": list(self.sensor_results),
            "error": (
                {"code": error.code, "message": error.message, "details": error.details}
                if error is not None
                else None
            ),
        }
        manifest_path = self.paths.run_manifest_file(self.run_id)
        write_json_atomic(manifest_path, manifest)
        return IngestionOutcome(
            run_id=self.run_id,
            job_type=self.job_type,
            counts=dict(self.counts),
            warnings=list(self.warnings),
            manifest=self.paths.relative(manifest_path),
            outputs=list(self.outputs),
        )


def _in_bbox(latitude: float, longitude: float, bbox: tuple[float, float, float, float]) -> bool:
    west, south, east, north = bbox
    return west <= longitude <= east and south <= latitude <= north


def _as_mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _build_station(raw_location: Mapping[str, Any], *, region: str, station_id: str) -> Station:
    coordinates = _as_mapping(raw_location.get("coordinates"))
    latitude = float(coordinates["latitude"])
    longitude = float(coordinates["longitude"])
    owner = _as_mapping(raw_location.get("owner"))
    provider = _as_mapping(raw_location.get("provider"))
    source_name = owner.get("name") or provider.get("name") or "Unknown"
    location_id = str(raw_location.get("id"))

    metadata: dict[str, Any] = {
        "openaq_location_id": raw_location.get("id"),
        "locality": raw_location.get("locality"),
        "country": raw_location.get("country"),
        "owner": owner,
        "provider": provider,
        "timezone": raw_location.get("timezone"),
        "is_mobile": raw_location.get("isMobile"),
        "is_monitor": raw_location.get("isMonitor"),
        "datetime_first": raw_location.get("datetimeFirst"),
        "datetime_last": raw_location.get("datetimeLast"),
        "distance_m": raw_location.get("distance"),
        "bounds": raw_location.get("bounds"),
        "instruments": raw_location.get("instruments"),
    }

    return Station(
        station_id=station_id,
        name=str(raw_location.get("name") or f"OpenAQ location {location_id}"),
        region=region,
        source=str(source_name),
        provider="OpenAQ",
        source_station_id=location_id,
        location=Location(latitude=latitude, longitude=longitude),
        variables=[],
        metadata=metadata,
    )


def _embedded_sensor_records(raw_location: Mapping[str, Any]) -> list[Mapping[str, Any]] | None:
    """Return embedded location sensor records when the source supplied them.

    ``None`` means the ``sensors`` field was absent or not a list; an empty
    list means the source explicitly supplied an empty embedded array.  Both
    are treated as missing/insufficient by the discovery pipeline.
    """
    sensors = raw_location.get("sensors")
    if not isinstance(sensors, list):
        return None
    return [item for item in sensors if isinstance(item, Mapping)]


def _build_sensor(raw_sensor: Mapping[str, Any], *, station_id: str) -> Sensor | None:
    source_sensor_id = raw_sensor.get("id")
    if source_sensor_id is None:
        return None

    parameter = _as_mapping(raw_sensor.get("parameter"))
    source_name = parameter.get("name") if isinstance(parameter.get("name"), str) else None
    canonical_parameter, _known = normalise_pollutant_name(source_name)
    if not canonical_parameter:
        return None

    raw_unit = parameter.get("units")
    original_unit = raw_unit.strip() if isinstance(raw_unit, str) and raw_unit.strip() else None
    canonical_unit, _recognised = normalise_unit(original_unit)

    period = _as_mapping(raw_sensor.get("period"))
    averaging_seconds = parse_duration_seconds(period.get("interval"))
    if averaging_seconds is None:
        period_start = parse_optional_datetime(period.get("datetimeFrom"))
        period_end = parse_optional_datetime(period.get("datetimeTo"))
        if period_start is not None and period_end is not None:
            averaging_seconds = int((period_end - period_start).total_seconds()) or None

    metadata: dict[str, Any] = {
        "source_parameter_name": source_name,
        "parameter": parameter,
        "period": period,
        "coverage": raw_sensor.get("coverage"),
        "latest": raw_sensor.get("latest"),
    }

    return Sensor(
        sensor_id=f"sensor_openaq_{source_sensor_id}",
        station_id=station_id,
        source_sensor_id=str(source_sensor_id),
        provider="OpenAQ",
        parameter=canonical_parameter,
        original_unit=original_unit,
        unit=canonical_unit,
        averaging_duration_seconds=averaging_seconds,
        metadata=metadata,
    )


class OpenAQIngestion:
    """Coordinates OpenAQ discovery and historical measurement ingestion."""

    def __init__(self, client: OpenAQClient, paths: DataPaths) -> None:
        self.client = client
        self.paths = paths

    # -- discovery ---------------------------------------------------------
    def discover(self, config: DiscoveryConfig) -> IngestionOutcome:
        parameters = {
            "region": config.region,
            "bbox": list(config.bbox),
            "search_center": list(config.search_center),
            "search_radius_m": config.search_radius_m,
            "max_pages_locations": config.max_pages_locations,
            "max_pages_sensors": config.max_pages_sensors,
            "page_limit": config.page_limit,
        }
        run = _IngestionRun(
            paths=self.paths,
            job_type="discover",
            parameters=parameters,
            base_url=self.client.base_url,
        )

        try:
            locations_raw: list[dict[str, Any]] = []
            pages_fetched = 0
            for page in self.client.iter_locations(
                coordinates=config.search_center,
                radius_m=config.search_radius_m,
                limit=config.page_limit,
                max_pages=config.max_pages_locations,
            ):
                pages_fetched += 1
                run.save_page(
                    page,
                    Path("locations") / f"{run.run_id}_page_{pages_fetched:04d}.json",
                )
                locations_raw.extend(page.results)

            run.counts["location_pages_fetched"] = pages_fetched
            run.counts["locations_found"] = len(locations_raw)

            in_region: list[Mapping[str, Any]] = []
            seen_ids: set[str] = set()
            for raw_location in locations_raw:
                location_id = raw_location.get("id")
                if location_id is None:
                    run.warn("Skipped an OpenAQ location that has no identifier.")
                    continue
                coordinates = _as_mapping(raw_location.get("coordinates"))
                latitude = coordinates.get("latitude")
                longitude = coordinates.get("longitude")
                if not isinstance(latitude, (int, float)) or not isinstance(longitude, (int, float)):
                    run.warn(f"OpenAQ location {location_id} has no usable coordinates and was skipped.")
                    continue
                if not _in_bbox(float(latitude), float(longitude), config.bbox):
                    continue
                key = str(location_id)
                if key in seen_ids:
                    continue
                seen_ids.add(key)
                in_region.append(raw_location)

            run.counts["locations_in_region"] = len(in_region)
            if not in_region:
                run.warn(
                    "No OpenAQ locations were returned inside the configured region bounding box. "
                    "No stations were written."
                )

            stations: list[Station] = []
            sensors: list[Sensor] = []
            sensors_skipped = 0
            detail_pages = 0
            embedded_locations = 0
            fallback_locations = 0

            for raw_location in in_region:
                location_id = str(raw_location["id"])
                station_id = f"station_openaq_{location_id}"
                raw_station_location = raw_location
                embedded_records = _embedded_sensor_records(raw_location)

                if not embedded_records:
                    # Prefer the embedded sensors from the location detail
                    # response; the separate /sensors collection endpoint is a
                    # fallback only (it can be unreliable upstream).
                    try:
                        detail_page = self.client.get_location(location_id)
                    except (
                        OpenAQAuthenticationError,
                        OpenAQRateLimitError,
                        OpenAQConfigurationError,
                    ):
                        raise
                    except OpenAQError as exc:
                        run.warn(
                            f"OpenAQ location {location_id} detail could not be retrieved "
                            f"({exc.code}); falling back to /locations/{location_id}/sensors."
                        )
                        detail_page = None
                    else:
                        detail_pages += 1
                        run.save_page(
                            detail_page,
                            Path("locations") / f"{run.run_id}_location_{location_id}.json",
                        )
                        detail_result = next(
                            (
                                item
                                for item in detail_page.results
                                if str(item.get("id")) == location_id
                            ),
                            detail_page.results[0] if detail_page.results else None,
                        )
                        if detail_result is not None:
                            raw_station_location = {**raw_location, **detail_result}
                            embedded_records = _embedded_sensor_records(detail_result)

                station = _build_station(
                    raw_station_location, region=config.region, station_id=station_id
                )

                location_sensors: list[Sensor] = []
                if embedded_records:
                    for raw_sensor in embedded_records:
                        sensor = _build_sensor(raw_sensor, station_id=station_id)
                        if sensor is None:
                            sensors_skipped += 1
                            continue
                        location_sensors.append(sensor)
                    if location_sensors:
                        embedded_locations += 1

                if not location_sensors:
                    fallback_locations += 1
                    run.warn(
                        f"OpenAQ location {location_id} had no usable embedded sensors; "
                        f"falling back to /locations/{location_id}/sensors."
                    )
                    sensor_pages = 0
                    for page in self.client.iter_sensors(
                        location_id,
                        limit=config.page_limit,
                        max_pages=config.max_pages_sensors,
                    ):
                        sensor_pages += 1
                        run.save_page(
                            page,
                            Path("sensors")
                            / f"location_{location_id}"
                            / f"{run.run_id}_page_{sensor_pages:04d}.json",
                        )
                        for raw_sensor in page.results:
                            sensor = _build_sensor(raw_sensor, station_id=station_id)
                            if sensor is None:
                                sensors_skipped += 1
                                continue
                            location_sensors.append(sensor)

                station.variables = sorted({sensor.parameter for sensor in location_sensors})
                station.metadata["has_pm25"] = "PM2.5" in station.variables
                station.metadata["sensor_count"] = len(location_sensors)
                stations.append(station)
                sensors.extend(location_sensors)

            catalogue = StationCatalogue(
                region=config.region,
                updated_at=utc_now(),
                run_id=run.run_id,
                stations=stations,
                sensors=sensors,
            )
            write_json_atomic(self.paths.catalogue_file, catalogue)
            run.add_output(self.paths.catalogue_file)

            run.counts.update(
                {
                    "stations_saved": len(stations),
                    "sensors_saved": len(sensors),
                    "pm25_sensors": sum(1 for sensor in sensors if sensor.parameter == "PM2.5"),
                    "stations_with_pm25": sum(
                        1 for station in stations if station.metadata.get("has_pm25")
                    ),
                    "sensors_skipped": sensors_skipped,
                    "location_detail_pages_fetched": detail_pages,
                    "sensor_discovery_embedded_locations": embedded_locations,
                    "sensor_discovery_fallback_locations": fallback_locations,
                }
            )
            if sensors_skipped:
                run.warn(
                    f"{sensors_skipped} OpenAQ sensor record(s) were skipped because they had no "
                    "identifier or no recognised parameter name."
                )
            return run.finish()
        except (OpenAQError, IngestionError) as exc:
            run.finish(status="failed", error=exc)
            raise

    # -- measurements ------------------------------------------------------
    def ingest_measurements(self, config: MeasurementConfig) -> IngestionOutcome:
        catalogue = self._load_catalogue()
        stations_by_id = {station.station_id: station for station in catalogue.stations}
        selected = self._resolve_sensors(catalogue, config)

        parameters = {
            "start_time": format_utc(config.start_time),
            "end_time": format_utc(config.end_time),
            "sensor_ids": [sensor.sensor_id for sensor in selected],
            "location_ids": list(config.location_ids or []),
            "max_pages_per_sensor": config.max_pages_per_sensor,
            "page_limit": config.page_limit,
            "min_coverage_percent": config.min_coverage_percent,
            "aggregation": config.aggregation,
        }
        run = _IngestionRun(
            paths=self.paths,
            job_type="measurements",
            parameters=parameters,
            base_url=self.client.base_url,
        )

        try:
            run.counts["sensors_selected"] = len(selected)
            totals = {
                "measurements_fetched": 0,
                "observations_created": 0,
                "duplicates_skipped": 0,
                "records_rejected": 0,
            }
            stations_updated: set[str] = set()

            for sensor in selected:
                station = stations_by_id.get(sensor.station_id)
                if station is None:
                    run.warn(f"Sensor {sensor.sensor_id} references an unknown station and was skipped.")
                    run.sensor_results.append(
                        {
                            "sensor_id": sensor.sensor_id,
                            "source_sensor_id": sensor.source_sensor_id,
                            "station_id": sensor.station_id,
                            "status": "station_missing",
                            "pages_fetched": 0,
                            "records_fetched": 0,
                            "observations_created": 0,
                            "records_rejected": 0,
                            "duplicates_skipped": 0,
                            "error": None,
                        }
                    )
                    continue

                pages_fetched = 0
                fetched = 0
                rejected = 0
                duplicates = 0
                built: dict[str, Observation] = {}

                if config.aggregation == "hourly":
                    page_iter = self.client.iter_hours(
                        sensor.source_sensor_id,
                        datetime_from=config.start_time,
                        datetime_to=config.end_time,
                        limit=config.page_limit,
                        max_pages=config.max_pages_per_sensor,
                    )
                    dataset_name = "openaq-v3-hours"
                    raw_dir = "hours"
                else:
                    page_iter = self.client.iter_measurements(
                        sensor.source_sensor_id,
                        datetime_from=config.start_time,
                        datetime_to=config.end_time,
                        limit=config.page_limit,
                        max_pages=config.max_pages_per_sensor,
                    )
                    dataset_name = "openaq-v3-measurements"
                    raw_dir = "measurements"

                try:
                    for page in page_iter:
                        pages_fetched += 1
                        run.save_page(
                            page,
                            Path(raw_dir)
                            / f"sensor_{sensor.source_sensor_id}"
                            / f"{run.run_id}_page_{pages_fetched:04d}.json",
                        )
                        for raw_measurement in page.results:
                            fetched += 1
                            try:
                                observation = build_observation_for_ingestion(
                                    raw_measurement=raw_measurement,
                                    sensor=sensor,
                                    station=station,
                                    run_id=run.run_id,
                                    retrieved_at=page.retrieved_at,
                                    endpoint=page.endpoint,
                                    min_coverage_percent=config.min_coverage_percent,
                                    dataset=dataset_name,
                                )
                            except RecordValidationError:
                                rejected += 1
                                continue
                            if observation.observation_id in built:
                                duplicates += 1
                                continue
                            built[observation.observation_id] = observation
                except OpenAQError as exc:
                    # Preserve the failing sensor identity and partial counts in
                    # the manifest before the run-level failure is recorded.
                    run.sensor_results.append(
                        {
                            "sensor_id": sensor.sensor_id,
                            "source_sensor_id": sensor.source_sensor_id,
                            "station_id": station.station_id,
                            "status": "failed",
                            "pages_fetched": pages_fetched,
                            "records_fetched": fetched,
                            "observations_created": len(built),
                            "records_rejected": rejected,
                            "duplicates_skipped": duplicates,
                            "error": {
                                "code": exc.code,
                                "message": exc.message,
                                "details": dict(exc.details),
                            },
                        }
                    )
                    raise

                if built:
                    self._merge_station_observations(
                        station_id=station.station_id,
                        run_id=run.run_id,
                        observations=built.values(),
                    )
                    stations_updated.add(station.station_id)
                    run.add_output(self.paths.observation_file(station.station_id))
                    sensor_status = "observations_created"
                elif fetched:
                    sensor_status = "no_valid_records"
                else:
                    sensor_status = "empty"
                    run.warn(
                        f"OpenAQ returned zero records for sensor {sensor.sensor_id} "
                        f"(station {station.station_id}); the request succeeded with an "
                        "empty result set."
                    )

                run.sensor_results.append(
                    {
                        "sensor_id": sensor.sensor_id,
                        "source_sensor_id": sensor.source_sensor_id,
                        "station_id": station.station_id,
                        "status": sensor_status,
                        "pages_fetched": pages_fetched,
                        "records_fetched": fetched,
                        "observations_created": len(built),
                        "records_rejected": rejected,
                        "duplicates_skipped": duplicates,
                        "error": None,
                    }
                )
                if rejected:
                    run.warn(
                        f"Sensor {sensor.sensor_id}: {rejected} measurement(s) could not be converted "
                        "to canonical observations and were skipped."
                    )
                if duplicates:
                    run.warn(
                        f"Sensor {sensor.sensor_id}: {duplicates} duplicate measurement(s) were skipped "
                        "because their deterministic observation ID was already seen in this run."
                    )

                totals["measurements_fetched"] += fetched
                totals["observations_created"] += len(built)
                totals["duplicates_skipped"] += duplicates
                totals["records_rejected"] += rejected

            run.counts.update(totals)
            run.counts["stations_updated"] = len(stations_updated)
            sensor_statuses = [item["status"] for item in run.sensor_results]
            run.counts["sensors_with_observations"] = sensor_statuses.count("observations_created")
            run.counts["sensors_empty"] = sensor_statuses.count("empty")
            run.counts["sensors_no_valid_records"] = sensor_statuses.count("no_valid_records")
            if totals["measurements_fetched"] == 0:
                run.warn(
                    "OpenAQ returned no measurements for the selected sensors and time window. "
                    "No observations were written."
                )
            return run.finish()
        except (OpenAQError, IngestionError) as exc:
            run.finish(status="failed", error=exc)
            raise

    # -- helpers -----------------------------------------------------------
    def _load_catalogue(self) -> StationCatalogue:
        payload = read_json(self.paths.catalogue_file)
        if payload is None:
            raise IngestionError(
                "Monitoring station catalogue is not available; run a discover job first.",
                code="CATALOGUE_UNAVAILABLE",
                details={"catalogue_path": self.paths.relative(self.paths.catalogue_file)},
            )
        try:
            return StationCatalogue.model_validate(payload)
        except Exception as exc:  # noqa: BLE001 - surface a clear ingestion error
            raise IngestionError(
                "The monitoring station catalogue could not be read.",
                code="CATALOGUE_UNREADABLE",
                details={"reason": type(exc).__name__},
            ) from exc

    def _resolve_sensors(
        self,
        catalogue: StationCatalogue,
        config: MeasurementConfig,
    ) -> list[Sensor]:
        if config.sensor_ids:
            selected: list[Sensor] = []
            unknown: list[str] = []
            for requested in config.sensor_ids:
                key = str(requested).strip()
                match = next(
                    (
                        sensor
                        for sensor in catalogue.sensors
                        if sensor.sensor_id == key or sensor.source_sensor_id == key
                    ),
                    None,
                )
                if match is None:
                    unknown.append(key)
                else:
                    selected.append(match)
            if unknown:
                raise IngestionError(
                    "One or more sensor identifiers are not present in the local catalogue.",
                    code="UNKNOWN_SENSOR",
                    details={"unknown_sensor_ids": sorted(set(unknown))},
                )
            return _dedupe_sensors(selected)

        selected = [sensor for sensor in catalogue.sensors if sensor.parameter == "PM2.5"]
        if config.location_ids:
            allowed: set[str] = set()
            for location_id in config.location_ids:
                key = str(location_id).strip()
                allowed.add(key)
                allowed.add(f"station_openaq_{key}")
            selected = [
                sensor
                for sensor in selected
                if sensor.station_id in allowed
                or sensor.station_id.removeprefix("station_openaq_") in allowed
            ]

        selected = _dedupe_sensors(selected)
        if not selected:
            raise IngestionError(
                "No PM2.5 sensors are available in the local catalogue for the requested selection. "
                "Run a discover job first or provide explicit sensor identifiers.",
                code="NO_SENSORS_AVAILABLE",
            )
        return selected

    def _merge_station_observations(
        self,
        *,
        station_id: str,
        run_id: str,
        observations: Sequence[Observation],
    ) -> Path:
        path = self.paths.observation_file(station_id)
        payload = read_json(path)
        if payload is None:
            store = ObservationStoreFile(
                station_id=station_id,
                updated_at=utc_now(),
                ingestion_run_ids=[],
                observations=[],
            )
        else:
            store = ObservationStoreFile.model_validate(payload)

        merged = {observation.observation_id: observation for observation in store.observations}
        for observation in observations:
            merged[observation.observation_id] = observation

        run_ids = list(dict.fromkeys([*store.ingestion_run_ids, run_id]))
        updated = ObservationStoreFile(
            station_id=station_id,
            updated_at=utc_now(),
            ingestion_run_ids=run_ids,
            observations=sorted(merged.values(), key=lambda item: (item.timestamp, item.observation_id)),
        )
        write_json_atomic(path, updated)
        return path


def _dedupe_sensors(sensors: Sequence[Sensor]) -> list[Sensor]:
    seen: set[str] = set()
    ordered: list[Sensor] = []
    for sensor in sensors:
        if sensor.sensor_id in seen:
            continue
        seen.add(sensor.sensor_id)
        ordered.append(sensor)
    return ordered


def build_observation_for_ingestion(**kwargs: Any) -> Observation:
    """Thin indirection so tests can monkeypatch observation construction."""
    from ..normalisation import build_observation

    return build_observation(**kwargs)
