"""Dataset assembly, spatial/temporal alignment and source coverage summaries.

All helpers read only locally persisted, provenance-bearing data.  Missing
source data stays missing; no values are interpolated or zero-filled.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .environmental import (
    FireDetection,
    FireDetectionStoreFile,
    InvestigationDataset,
    MeteorologicalObservation,
    MeteorologicalObservationStoreFile,
    TemporalAlignmentSlot,
)
from .evidence import SpatialScope
from .models import (
    CoverageGap,
    DataCoverage,
    DataFreshness,
    Observation,
    ObservationStoreFile,
    Provenance,
    VariableCoverage,
    format_utc,
    utc_now,
)
from .provenance import new_run_id
from .spatial import BoundingBox
from .storage import DataPaths, read_json, write_json_atomic
from .temporal import floor_to_hour, hour_label, iter_hours

PROCESSING_VERSION = "1.1"
DEFAULT_DATA_SOURCES: tuple[str, ...] = ("openaq", "era5", "firms")


def load_observation_stores(paths: DataPaths) -> list[ObservationStoreFile]:
    if not paths.observations_dir.exists():
        return []
    stores: list[ObservationStoreFile] = []
    for path in sorted(paths.observations_dir.glob("*.json")):
        payload = read_json(path)
        if payload is None:
            continue
        try:
            stores.append(ObservationStoreFile.model_validate(payload))
        except Exception:  # noqa: BLE001 - invalid store is skipped, not invented
            continue
    return stores


def load_era5_stores(paths: DataPaths) -> list[MeteorologicalObservationStoreFile]:
    if not paths.processed_era5_dir.exists():
        return []
    stores: list[MeteorologicalObservationStoreFile] = []
    for path in sorted(paths.processed_era5_dir.glob("era5_*.json")):
        payload = read_json(path)
        if payload is None:
            continue
        try:
            stores.append(MeteorologicalObservationStoreFile.model_validate(payload))
        except Exception:  # noqa: BLE001
            continue
    return stores


def load_firms_store(paths: DataPaths) -> FireDetectionStoreFile | None:
    payload = read_json(paths.firms_store_file)
    if payload is None:
        return None
    try:
        return FireDetectionStoreFile.model_validate(payload)
    except Exception:  # noqa: BLE001
        return None


def _location_in_bbox(latitude: float | None, longitude: float | None, bbox: BoundingBox) -> bool:
    if latitude is None or longitude is None:
        return False
    return bbox.contains(float(latitude), float(longitude))


def _observation_in_bbox(observation: Observation, bbox: BoundingBox) -> bool:
    location = observation.location
    if location is None:
        return True  # no coordinates available; retained and documented as a limitation
    return _location_in_bbox(location.latitude, location.longitude, bbox)


def load_air_quality_observations(
    paths: DataPaths,
    *,
    start_time: datetime,
    end_time: datetime,
    bbox: BoundingBox,
    variable: str = "PM2.5",
) -> tuple[list[Observation], list[str]]:
    observations: list[Observation] = []
    notes: list[str] = []
    deduped: dict[str, Observation] = {}
    for store in load_observation_stores(paths):
        for observation in store.observations:
            reviewed_variable = variable.strip().lower()
            candidate_variable = observation.variable.strip().lower()
            aliases = {"pm2.5", "pm25"} if reviewed_variable == "pm2.5" else {reviewed_variable}
            if candidate_variable not in aliases:
                continue
            if not (start_time <= observation.timestamp < end_time):
                continue
            if not _observation_in_bbox(observation, bbox):
                continue
            deduped.setdefault(observation.observation_id, observation)
    observations = sorted(
        deduped.values(),
        key=lambda item: (item.timestamp, item.station_id, item.observation_id),
    )
    if any(item.location is None for item in observations):
        notes.append(
            "One or more air-quality observations had no coordinates; they were retained because "
            "spatial filtering could not be applied, and are reported as a limitation."
        )
    return observations, notes


def load_meteorological_observations(
    paths: DataPaths,
    *,
    start_time: datetime,
    end_time: datetime,
    bbox: BoundingBox,
) -> tuple[list[MeteorologicalObservation], list[str]]:
    notes: list[str] = []
    deduped: dict[str, MeteorologicalObservation] = {}
    for store in load_era5_stores(paths):
        for observation in store.observations:
            if not (start_time <= observation.timestamp < end_time):
                continue
            cell = observation.grid_cell
            if not _location_in_bbox(cell.latitude, cell.longitude, bbox):
                continue
            deduped[observation.meteorological_observation_id] = observation
    observations = sorted(
        deduped.values(),
        key=lambda item: (
            item.timestamp,
            item.grid_cell.latitude,
            item.grid_cell.longitude,
            item.variable,
        ),
    )
    return observations, notes


def load_fire_detections(
    paths: DataPaths,
    *,
    start_time: datetime,
    end_time: datetime,
    bbox: BoundingBox,
) -> tuple[list[FireDetection], bool, list[str]]:
    notes: list[str] = []
    store = load_firms_store(paths)
    if store is None:
        return [], False, notes
    selected: list[FireDetection] = []
    for detection in store.detections:
        if not (start_time <= detection.timestamp < end_time):
            continue
        if detection.location is None:
            notes.append(
                "A FIRMS detection without coordinates was excluded from spatial analysis."
            )
            continue
        if not _location_in_bbox(
            detection.location.latitude, detection.location.longitude, bbox
        ):
            continue
        selected.append(detection)
    selected.sort(key=lambda item: (item.timestamp, item.fire_detection_id))
    return selected, True, notes


def compute_pm25_region_coverage(
    observations: Sequence[Observation],
    *,
    start_time: datetime,
    end_time: datetime,
    variable: str = "PM2.5",
) -> DataCoverage:
    """Compute station-hour PM2.5 coverage for a region and window.

    A station-hour is counted as observed only when the record is quality
    ``valid`` and has a non-null value.  Missing station-hours are classified
    before grouping:

    - ``quality_rejected``: a record exists for that station-hour but is not
      usable (for example suspect, invalid, or a null value);
    - ``source_missing``: no record exists for that station-hour.

    ``DataCoverage.gaps`` is a regional hourly summary.  Contiguous UTC hours
    with the same reason are grouped, and ``missing_records`` counts the
    station-hours in that interval with that reason.  Because different
    stations can have different reasons in the same hour, gap intervals may
    overlap; they must not be interpreted as mutually exclusive time ranges.
    """
    start = start_time.astimezone(timezone.utc)
    end = end_time.astimezone(timezone.utc)
    hours = iter_hours(floor_to_hour(start), end)
    reviewed_variable = variable.strip().lower()
    aliases = {"pm2.5", "pm25"} if reviewed_variable == "pm2.5" else {reviewed_variable}
    window = [
        item
        for item in observations
        if start <= item.timestamp < end
        and item.variable.strip().lower() in aliases
    ]
    stations = {item.station_id for item in window}
    expected = len(hours) * len(stations) if stations and hours else None
    records_by_slot = {
        (item.station_id, floor_to_hour(item.timestamp)) for item in window
    }
    valid_slots = {
        (item.station_id, floor_to_hour(item.timestamp))
        for item in window
        if item.quality.status == "valid" and item.value is not None
    }
    observed = len(valid_slots)
    timestamps = [item.timestamp for item in window]
    gaps: list[CoverageGap] = []
    if stations and hours:
        groups: list[tuple[datetime, datetime, str, int]] = []
        for hour in hours:
            missing_by_reason: dict[str, int] = {}
            for station_id in sorted(stations):
                slot = (station_id, hour)
                if slot in valid_slots:
                    continue
                reason = (
                    "quality_rejected"
                    if slot in records_by_slot
                    else "source_missing"
                )
                missing_by_reason[reason] = missing_by_reason.get(reason, 0) + 1
            for reason in sorted(missing_by_reason):
                missing_count = missing_by_reason[reason]
                previous_index = next(
                    (
                        index
                        for index, group in enumerate(groups)
                        if group[1] == hour and group[2] == reason
                    ),
                    None,
                )
                if previous_index is not None:
                    group_start, _group_end, _group_reason, previous_count = groups[
                        previous_index
                    ]
                    groups[previous_index] = (
                        group_start,
                        hour + timedelta(hours=1),
                        reason,
                        previous_count + missing_count,
                    )
                else:
                    groups.append(
                        (hour, hour + timedelta(hours=1), reason, missing_count)
                    )
        for gap_start, gap_end, reason, missing_records in groups:
            gaps.append(
                CoverageGap(
                    start_time=gap_start,
                    end_time=gap_end,
                    missing_records=missing_records,
                    reason=reason,  # type: ignore[arg-type]
                )
            )
    variables: dict[str, VariableCoverage] = {}
    if variable or window:
        variables[variable] = VariableCoverage(
            expected_records=expected,
            observed_records=observed,
            missing_records=max(expected - observed, 0) if expected is not None else None,
            completeness=min(observed / expected, 1.0) if expected else None,
        )
    return DataCoverage(
        requested_start=start,
        requested_end=end,
        available_start=min(timestamps) if timestamps else None,
        available_end=max(timestamps) if timestamps else None,
        expected_records=expected,
        observed_records=observed,
        missing_records=max(expected - observed, 0) if expected is not None else None,
        completeness=min(observed / expected, 1.0) if expected else None,
        gaps=gaps,
        variables=variables,
    )


def compute_era5_region_coverage(
    observations: Sequence[MeteorologicalObservation],
    *,
    start_time: datetime,
    end_time: datetime,
    variables: Sequence[str] | None = None,
) -> DataCoverage:
    start = start_time.astimezone(timezone.utc)
    end = end_time.astimezone(timezone.utc)
    hours = iter_hours(floor_to_hour(start), end)
    window = [item for item in observations if start <= item.timestamp < end]
    cells = {
        (item.grid_cell.latitude, item.grid_cell.longitude)
        for item in window
    }
    variables_present = sorted({item.variable for item in window})
    if variables is not None:
        variables_present = sorted(set(variables_present) | set(variables))
    variable_coverage: dict[str, VariableCoverage] = {}
    expected_total: int | None = 0
    observed_total = 0
    for variable in variables_present:
        records = [item for item in window if item.variable == variable]
        variable_cells = {
            (item.grid_cell.latitude, item.grid_cell.longitude) for item in records
        }
        cell_count = len(variable_cells) if variable_cells else len(cells)
        expected = len(hours) * cell_count if cell_count else None
        observed = sum(1 for item in records if item.quality.status == "valid")
        variable_coverage[variable] = VariableCoverage(
            expected_records=expected,
            observed_records=observed,
            missing_records=max(expected - observed, 0) if expected is not None else None,
            completeness=min(observed / expected, 1.0) if expected else None,
        )
        observed_total += observed
        if expected_total is not None:
            if expected is None:
                expected_total = None
            else:
                expected_total += expected
    if not variables_present:
        expected_total = None
    timestamps = [item.timestamp for item in window]
    return DataCoverage(
        requested_start=start,
        requested_end=end,
        available_start=min(timestamps) if timestamps else None,
        available_end=max(timestamps) if timestamps else None,
        expected_records=expected_total,
        observed_records=observed_total,
        missing_records=max(expected_total - observed_total, 0) if expected_total is not None else None,
        completeness=min(observed_total / expected_total, 1.0) if expected_total else None,
        gaps=[],
        variables=variable_coverage,
    )


def compute_firms_coverage(
    detections: Sequence[FireDetection],
    *,
    start_time: datetime,
    end_time: datetime,
) -> DataCoverage:
    start = start_time.astimezone(timezone.utc)
    end = end_time.astimezone(timezone.utc)
    window = [item for item in detections if start <= item.timestamp < end]
    timestamps = [item.timestamp for item in window]
    return DataCoverage(
        requested_start=start,
        requested_end=end,
        available_start=min(timestamps) if timestamps else None,
        available_end=max(timestamps) if timestamps else None,
        expected_records=None,
        observed_records=len(window),
        missing_records=None,
        completeness=None,
        gaps=[],
        variables={},
    )


def _temporal_alignment(
    *,
    start_time: datetime,
    end_time: datetime,
    observations: Sequence[Observation],
    meteorology: Sequence[MeteorologicalObservation],
    fires: Sequence[FireDetection],
) -> list[TemporalAlignmentSlot]:
    pm25_by_hour: dict[datetime, list[Observation]] = {}
    valid_station_by_hour: dict[datetime, set[str]] = {}
    for item in observations:
        hour = floor_to_hour(item.timestamp)
        pm25_by_hour.setdefault(hour, []).append(item)
        if item.quality.status == "valid" and item.value is not None:
            valid_station_by_hour.setdefault(hour, set()).add(item.station_id)
    era5_valid_cells_by_hour: dict[datetime, set[tuple[float, float]]] = {}
    all_era5_cells = {
        (item.grid_cell.latitude, item.grid_cell.longitude) for item in meteorology
    }
    for item in meteorology:
        hour = floor_to_hour(item.timestamp)
        if item.quality.status == "valid" and item.value is not None:
            era5_valid_cells_by_hour.setdefault(hour, set()).add(
                (item.grid_cell.latitude, item.grid_cell.longitude)
            )
    fire_by_hour: dict[datetime, list[str]] = {}
    for detection in fires:
        fire_by_hour.setdefault(floor_to_hour(detection.timestamp), []).append(
            detection.fire_detection_id
        )
    slots: list[TemporalAlignmentSlot] = []
    for hour in iter_hours(floor_to_hour(start_time), end_time):
        valid_records = [
            item
            for item in pm25_by_hour.get(hour, [])
            if item.quality.status == "valid" and item.value is not None
        ]
        invalid_or_missing = [
            item
            for item in pm25_by_hour.get(hour, [])
            if item.quality.status != "valid"
        ]
        slots.append(
            TemporalAlignmentSlot(
                timestamp=hour,
                station_ids_with_valid_pm25=sorted(valid_station_by_hour.get(hour, set())),
                pm25_observation_ids=[item.observation_id for item in valid_records],
                pm25_invalid_or_missing_observation_ids=[
                    item.observation_id for item in invalid_or_missing
                ],
                pm25_valid_station_count=len(valid_station_by_hour.get(hour, set())),
                era5_grid_cells_with_any_valid_variable=len(
                    era5_valid_cells_by_hour.get(hour, set())
                ),
                era5_expected_grid_cells=len(all_era5_cells),
                fire_detection_ids=sorted(fire_by_hour.get(hour, [])),
            )
        )
    return slots


def infer_source_status(
    paths: DataPaths,
    *,
    sources_requested: Sequence[str],
) -> dict[str, str]:
    status: dict[str, str] = {}
    requested = set(sources_requested)
    openaq_available = any(load_observation_stores(paths)) or paths.catalogue_file.exists()
    era5_available = bool(load_era5_stores(paths))
    firms_available = paths.firms_store_file.exists()
    for source, available in (
        ("openaq", openaq_available),
        ("era5", era5_available),
        ("firms", firms_available),
    ):
        if source not in requested:
            status[source] = "not_requested"
        else:
            status[source] = "available" if available else "unavailable"
    return status


def build_investigation_dataset(
    paths: DataPaths,
    *,
    region: str,
    bbox: BoundingBox,
    start_time: datetime,
    end_time: datetime,
    sources: Sequence[str] = DEFAULT_DATA_SOURCES,
    source_status: Mapping[str, str] | None = None,
    source_notes: Mapping[str, Sequence[str]] | None = None,
    dataset_id: str | None = None,
) -> InvestigationDataset:
    if start_time.tzinfo is None or end_time.tzinfo is None:
        raise ValueError("start_time and end_time must be timezone-aware")
    start = start_time.astimezone(timezone.utc)
    end = end_time.astimezone(timezone.utc)
    if end <= start:
        raise ValueError("end_time must be after start_time")
    requested_sources = []
    unsupported: list[str] = []
    for source in sources:
        key = str(source).strip().lower()
        if key not in DEFAULT_DATA_SOURCES:
            unsupported.append(str(source))
            continue
        if key not in requested_sources:
            requested_sources.append(key)
    if unsupported:
        raise ValueError(
            "Unsupported data source(s): "
            + ", ".join(sorted(set(unsupported)))
            + ". Supported sources: "
            + ", ".join(DEFAULT_DATA_SOURCES)
            + "."
        )
    if not requested_sources:
        raise ValueError("At least one supported data source is required.")

    generated_at = utc_now()
    resolved_dataset_id = dataset_id or new_run_id("dataset")
    notes: dict[str, list[str]] = {
        "openaq": [],
        "era5": [],
        "firms": [],
    }
    for key, messages in (source_notes or {}).items():
        if key in notes:
            notes[key].extend(str(message) for message in messages)
        else:
            notes.setdefault(str(key), []).extend(str(message) for message in messages)

    status = infer_source_status(paths, sources_requested=requested_sources)
    for key, value in (source_status or {}).items():
        if key in status:
            status[key] = str(value)

    observations: list[Observation] = []
    meteorology: list[MeteorologicalObservation] = []
    fires: list[FireDetection] = []
    ingestion_run_ids: list[str] = []
    coverage: dict[str, DataCoverage] = {}
    limitations: list[str] = []
    last_ingested_candidates: list[datetime] = []

    if "openaq" in requested_sources:
        aq_observations, aq_notes = load_air_quality_observations(
            paths, start_time=start, end_time=end, bbox=bbox
        )
        observations = aq_observations
        notes["openaq"].extend(aq_notes)
        coverage["openaq_pm25"] = compute_pm25_region_coverage(
            observations, start_time=start, end_time=end
        )
        for store in load_observation_stores(paths):
            if any(item.station_id == store.station_id for item in observations):
                ingestion_run_ids.extend(store.ingestion_run_ids)
                last_ingested_candidates.append(store.updated_at)
        if status.get("openaq") == "unavailable":
            notes["openaq"].append(
                "No local OpenAQ observations or catalogue are available; PM2.5 analysis is limited."
            )
        elif not observations:
            notes["openaq"].append(
                "No PM2.5 observations are available in the requested region and UTC window."
            )
    else:
        coverage["openaq_pm25"] = DataCoverage(requested_start=start, requested_end=end)

    if "era5" in requested_sources:
        era5_observations, era5_notes = load_meteorological_observations(
            paths, start_time=start, end_time=end, bbox=bbox
        )
        meteorology = era5_observations
        notes["era5"].extend(era5_notes)
        coverage["era5"] = compute_era5_region_coverage(
            meteorology, start_time=start, end_time=end
        )
        for store in load_era5_stores(paths):
            if any(
                item.provenance.ingestion_run_id == store.run_id for item in meteorology
            ):
                ingestion_run_ids.append(store.run_id)
                last_ingested_candidates.append(store.retrieved_at)
        if status.get("era5") == "unavailable":
            notes["era5"].append(
                "No local ERA5 store is available; meteorological diagnostics are omitted."
            )
        elif not meteorology:
            notes["era5"].append(
                "No ERA5 variables are available in the requested region and UTC window; "
                "missing meteorology was not replaced."
            )
    else:
        coverage["era5"] = DataCoverage(requested_start=start, requested_end=end)

    if "firms" in requested_sources:
        firms_detections, firms_available, firms_notes = load_fire_detections(
            paths, start_time=start, end_time=end, bbox=bbox
        )
        fires = firms_detections
        notes["firms"].extend(firms_notes)
        if not firms_available:
            status["firms"] = "unavailable" if status.get("firms") != "not_requested" else status.get("firms", "unavailable")
        coverage["firms"] = compute_firms_coverage(fires, start_time=start, end_time=end)
        store = load_firms_store(paths)
        if store is not None:
            ingestion_run_ids.extend(store.ingestion_run_ids)
            last_ingested_candidates.append(store.updated_at)
        if status.get("firms") == "unavailable":
            notes["firms"].append(
                "No local NASA FIRMS store is available; absence of fire detection data cannot "
                "be interpreted as zero fires."
            )
        elif not fires:
            notes["firms"].append(
                "No FIRMS detections are present in the requested region and UTC window. "
                "This is not proof that no fires occurred."
            )
    else:
        coverage["firms"] = DataCoverage(requested_start=start, requested_end=end)

    for source, source_status_value in status.items():
        if source_status_value == "unavailable":
            limitations.append(
                f"Source {source} is unavailable locally; related diagnostics are reported as missing."
            )
        elif source_status_value == "failed":
            limitations.append(
                f"Source {source} ingestion failed or could not be completed; related diagnostics "
                "are reported as missing."
            )
    limitations.extend(
        [
            "Deterministic diagnostics identify co-occurrence and meteorological conditions; they do "
            "not establish source contribution or causation.",
            "ERA5 values are reanalysis outputs, not direct ground-station observations.",
            "NASA FIRMS detections are observed thermal anomalies; they do not establish smoke "
            "transport or PM2.5 source contribution.",
        ]
    )
    if notes.get("openaq") or notes.get("era5") or notes.get("firms"):
        # Avoid duplicating limitations already recorded in source notes.
        pass

    temporal_alignment = _temporal_alignment(
        start_time=start,
        end_time=end,
        observations=observations,
        meteorology=meteorology,
        fires=fires,
    )
    provenance = Provenance(
        dataset="aerotrace-investigation-dataset",
        source_record_id=None,
        ingestion_run_id=resolved_dataset_id,
        retrieved_at=generated_at,
        processing_version=PROCESSING_VERSION,
        licence="composite_dataset_provenance_included_per_record",
    )
    data_freshness = DataFreshness(
        source_latest_observation_at=max(
            [item.timestamp for item in observations]
            + [item.timestamp for item in meteorology]
            + [item.timestamp for item in fires],
            default=None,
        ),
        last_ingested_at=max(last_ingested_candidates, default=None),
        last_verified_at=None,
        freshness_status="not_applicable",
        staleness_seconds=None,
        notes=[
            "Historical investigation window; live freshness is not applicable.",
            "Ingestion timestamps are preserved in record provenance and dataset metadata.",
        ],
    )
    return InvestigationDataset(
        dataset_id=resolved_dataset_id,
        region=region,
        bbox=bbox,
        start_time=start,
        end_time=end,
        generated_at=generated_at,
        sources_requested=requested_sources,
        source_status=status,
        source_notes=notes,
        ingestion_run_ids=sorted(set(ingestion_run_ids)),
        station_ids=sorted({item.station_id for item in observations}),
        air_quality_observations=observations,
        meteorological_observations=meteorology,
        fire_detections=fires,
        coverage=coverage,
        data_freshness=data_freshness,
        temporal_alignment=temporal_alignment,
        provenance=provenance,
        limitations=limitations,
    )


def save_investigation_dataset(
    paths: DataPaths, dataset: InvestigationDataset
) -> tuple[Path, Path]:
    dataset_path = paths.investigation_dataset_file(dataset.dataset_id)
    write_json_atomic(dataset_path, dataset)
    metadata = {
        "dataset_id": dataset.dataset_id,
        "region": dataset.region,
        "bbox": list(dataset.bbox.as_tuple()),
        "start_time": format_utc(dataset.start_time),
        "end_time": format_utc(dataset.end_time),
        "generated_at": format_utc(dataset.generated_at),
        "sources_requested": dataset.sources_requested,
        "source_status": dataset.source_status,
        "source_notes": dataset.source_notes,
        "ingestion_run_ids": dataset.ingestion_run_ids,
        "station_ids": dataset.station_ids,
        "counts": {
            "air_quality_observations": len(dataset.air_quality_observations),
            "meteorological_observations": len(dataset.meteorological_observations),
            "fire_detections": len(dataset.fire_detections),
            "temporal_alignment_hours": len(dataset.temporal_alignment),
        },
        "coverage": {
            key: value.model_dump(mode="json") for key, value in dataset.coverage.items()
        },
        "data_freshness": dataset.data_freshness.model_dump(mode="json"),
        "limitations": dataset.limitations,
        "provenance": dataset.provenance.model_dump(mode="json"),
        "dataset_path": paths.relative(dataset_path),
    }
    metadata_path = paths.investigation_dataset_metadata_file(dataset.dataset_id)
    write_json_atomic(metadata_path, metadata)
    return dataset_path, metadata_path


def default_spatial_scope(
    bbox: BoundingBox,
    *,
    station_ids: Sequence[str] | None = None,
    description: str | None = None,
) -> SpatialScope:
    return SpatialScope(
        scope_type="bounding_box",
        west=bbox.west,
        south=bbox.south,
        east=bbox.east,
        north=bbox.north,
        station_ids=list(station_ids or []),
        description=description,
    )
