"""NASA FIRMS active-fire ingestion and normalisation.

Raw CSV responses are stored verbatim under ``data/raw/firms/``; normalised
:class:`FireDetection` records are merged into
``data/processed/firms/detections.json`` and a run manifest is written under
``data/metadata/firms/runs/``. A FIRMS detection is an observed thermal
anomaly, not proof of smoke transport or PM2.5 source contribution.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..environmental import FireDetection, FireDetectionStoreFile
from ..models import Location, Provenance, Quality, format_utc, utc_now
from ..provenance import new_run_id
from ..spatial import BoundingBox
from ..storage import DataPaths, read_json, write_json_atomic, write_text_atomic
from ..temporal import date_range_inclusive
from .client import (
    DEFAULT_FIRMS_PRODUCTS,
    FIRMS_PRODUCT_METADATA,
    FIRMSClient,
    FIRMSError,
    FIRMSRequestError,
    FIRMSResponseError,
    MAX_FIRMS_DAY_RANGE,
    validate_firms_product,
)

PROCESSING_VERSION = "1.1"
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


class FIRMSIngestionError(FIRMSError):
    code = "FIRMS_INGESTION_ERROR"


@dataclass(frozen=True)
class FIRMSIngestionConfig:
    region: str
    bbox: BoundingBox
    start_time: datetime
    end_time: datetime
    products: Sequence[str] = DEFAULT_FIRMS_PRODUCTS
    check_availability: bool = False


@dataclass(frozen=True)
class FIRMSIngestionOutcome:
    run_id: str
    job_type: str
    counts: dict[str, int]
    warnings: list[str]
    manifest: str
    outputs: list[str]
    raw_files: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "job_type": self.job_type,
            "counts": dict(self.counts),
            "warnings": list(self.warnings),
            "manifest": self.manifest,
            "outputs": list(self.outputs),
            "raw_files": list(self.raw_files),
        }


def resolve_products(products: Sequence[str] | None) -> list[str]:
    requested = list(DEFAULT_FIRMS_PRODUCTS) if products is None else [str(item) for item in products]
    resolved: list[str] = []
    for item in requested:
        if not str(item).strip():
            continue
        product = validate_firms_product(item)
        if product not in resolved:
            resolved.append(product)
    if not resolved:
        raise FIRMSIngestionError(
            "At least one NASA FIRMS product must be selected.",
            code="FIRMS_NO_PRODUCTS_SELECTED",
        )
    return resolved


def parse_availability_dates(text: str) -> list[str]:
    """Extract ISO dates from a FIRMS data-availability CSV response."""
    return sorted(set(_DATE_RE.findall(text or "")))


def _validate_window(start_time: datetime, end_time: datetime) -> tuple[datetime, datetime]:
    if start_time.tzinfo is None or end_time.tzinfo is None:
        raise FIRMSIngestionError(
            "FIRMS start_time and end_time must be timezone-aware UTC timestamps.",
            code="FIRMS_INVALID_WINDOW",
        )
    start = start_time.astimezone(timezone.utc)
    end = end_time.astimezone(timezone.utc)
    if end <= start:
        raise FIRMSIngestionError(
            "FIRMS end_time must be after start_time.",
            code="FIRMS_INVALID_WINDOW",
        )
    return start, end


def _chunk_consecutive_dates(dates: Sequence[str]) -> list[list[str]]:
    if not dates:
        return []
    parsed = sorted({date.fromisoformat(item) for item in dates})
    runs: list[list[date]] = []
    for item in parsed:
        if runs and item == runs[-1][-1] + timedelta(days=1):
            runs[-1].append(item)
        else:
            runs.append([item])
    chunks: list[list[str]] = []
    for run in runs:
        for index in range(0, len(run), MAX_FIRMS_DAY_RANGE):
            chunks.append([item.isoformat() for item in run[index : index + MAX_FIRMS_DAY_RANGE]])
    return chunks


def _parse_acq_time(raw_time: Any) -> str | None:
    if raw_time is None:
        return None
    text = str(raw_time).strip()
    if not text:
        return None
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    if not text.isdigit():
        return None
    text = text.zfill(4)
    if len(text) != 4:
        return None
    hour, minute = int(text[:2]), int(text[2:])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return text


def _parse_acquisition_timestamp(raw_date: Any, raw_time: Any) -> tuple[datetime | None, str | None, str | None]:
    date_text = str(raw_date).strip() if raw_date is not None else ""
    time_text = _parse_acq_time(raw_time)
    if not date_text or time_text is None:
        return None, None, None
    try:
        parsed_date = datetime.strptime(date_text, "%Y-%m-%d")
    except ValueError:
        return None, None, None
    timestamp = parsed_date.replace(
        hour=int(time_text[:2]),
        minute=int(time_text[2:]),
        tzinfo=timezone.utc,
    )
    return timestamp, date_text, time_text


def _parse_optional_float(raw_value: Any) -> float | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, bool):
        return None
    text = str(raw_value).strip()
    if text.lower() in {"", "-", "na", "n/a", "nan", "null", "none"}:
        return None
    if text.endswith("%"):
        text = text[:-1].strip()
    try:
        number = float(text)
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return number


def _parse_confidence(raw_value: Any) -> tuple[str | None, float | None, str | None]:
    if raw_value is None:
        return None, None, None
    raw_text = str(raw_value).strip()
    if not raw_text:
        return None, None, None
    lowered = raw_text.lower()
    category: str | None = None
    if lowered in {"l", "low"}:
        category = "low"
    elif lowered in {"n", "nominal"}:
        category = "nominal"
    elif lowered in {"h", "high"}:
        category = "high"
    numeric: float | None = None
    candidate = raw_text[:-1].strip() if raw_text.endswith("%") else raw_text
    try:
        value = float(candidate)
        if math.isfinite(value):
            numeric = value
    except ValueError:
        numeric = None
    return raw_text, numeric, category


def make_fire_detection_id(
    *,
    product: str,
    timestamp: datetime,
    latitude: float,
    longitude: float,
    satellite: str | None,
    instrument: str | None,
) -> str:
    digest = hashlib.sha256(
        (
            f"FIRMS|{product}|{format_utc(timestamp)}|{latitude:.4f}|{longitude:.4f}|"
            f"{satellite or ''}|{instrument or ''}"
        ).encode("utf-8")
    ).hexdigest()[:16]
    return f"fire_{digest}"


def _normalise_row(
    row: Mapping[str, Any],
    *,
    product: str,
    run_id: str,
    retrieved_at: datetime,
) -> tuple[FireDetection | None, str | None]:
    lookup = {str(key).strip().lower(): value for key, value in row.items() if key is not None}
    raw_latitude = lookup.get("latitude")
    raw_longitude = lookup.get("longitude")
    latitude = _parse_optional_float(raw_latitude)
    longitude = _parse_optional_float(raw_longitude)
    if latitude is None or longitude is None:
        return None, "missing or non-numeric coordinates"
    if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
        return None, "coordinates outside valid WGS84 bounds"

    raw_date = lookup.get("acq_date")
    raw_time = lookup.get("acq_time")
    timestamp, acquisition_date, acquisition_time = _parse_acquisition_timestamp(raw_date, raw_time)
    if timestamp is None:
        return None, "missing or invalid acq_date/acq_time"

    confidence_raw, confidence_numeric, confidence_category = _parse_confidence(
        lookup.get("confidence")
    )
    frp_raw = lookup.get("frp")
    frp = _parse_optional_float(frp_raw)
    brightness = _parse_optional_float(
        lookup.get("bright_ti4")
        if lookup.get("bright_ti4") is not None
        else lookup.get("brightness")
        if lookup.get("brightness") is not None
        else lookup.get("bright_ti5")
    )
    scan = _parse_optional_float(lookup.get("scan"))
    track = _parse_optional_float(lookup.get("track"))
    satellite_value = lookup.get("satellite")
    instrument_value = lookup.get("instrument")
    product_meta = FIRMS_PRODUCT_METADATA.get(product, {})
    satellite = (
        str(satellite_value).strip()
        if satellite_value is not None and str(satellite_value).strip()
        else product_meta.get("satellite")
    )
    instrument = (
        str(instrument_value).strip()
        if instrument_value is not None and str(instrument_value).strip()
        else product_meta.get("instrument")
    )
    daynight = str(lookup.get("daynight")).strip() if lookup.get("daynight") is not None else None
    if daynight == "":
        daynight = None

    flags: list[str] = []
    source_flags: list[str] = []
    status = "valid"
    if frp is not None and frp < 0:
        source_flags.append(f"source_reported_negative_frp={frp_raw}")
        flags.append("source_flagged")
        status = "suspect"

    source_fields = {str(key): ("" if value is None else str(value)) for key, value in row.items()}
    fire_id = make_fire_detection_id(
        product=product,
        timestamp=timestamp,
        latitude=latitude,
        longitude=longitude,
        satellite=satellite,
        instrument=instrument,
    )
    provenance = Provenance(
        dataset=f"nasa-firms-{product.lower()}",
        source_record_id=(
            f"{product}:{acquisition_date}:{acquisition_time}:"
            f"{latitude:.4f}:{longitude:.4f}:{satellite or ''}:{instrument or ''}"
        ),
        ingestion_run_id=run_id,
        retrieved_at=retrieved_at,
        processing_version=PROCESSING_VERSION,
        source_url="https://firms.modaps.eosdis.nasa.gov/api/area/",
        licence="NASA FIRMS data use policy/attribution (recorded_in_manifest)",
        source_parameter_name=product,
    )
    return (
        FireDetection(
            fire_detection_id=fire_id,
            data_nature="observed",
            source="NASA FIRMS",
            provider="NASA FIRMS",
            product=product,
            satellite=satellite,
            instrument=instrument,
            timestamp=timestamp,
            timestamp_semantics="instantaneous",
            source_acquisition_date=acquisition_date,
            source_acquisition_time=acquisition_time,
            source_timestamp_text=f"{acquisition_date} {acquisition_time} UTC",
            source_timestamp_timezone="UTC",
            location=Location(latitude=latitude, longitude=longitude),
            confidence_raw=confidence_raw,
            confidence_numeric=confidence_numeric,
            confidence_category=confidence_category,
            fire_radiative_power_mw=frp,
            brightness_temperature_k=brightness,
            daynight=daynight,
            scan=scan,
            track=track,
            units={
                "latitude": "degrees_north",
                "longitude": "degrees_east",
                "fire_radiative_power": "MW",
                "brightness_temperature": "K",
            },
            source_fields=source_fields,
            quality=Quality(
                status=status,
                flags=list(dict.fromkeys(flags)),
                source_quality_flags=source_flags,
            ),
            provenance=provenance,
        ),
        None,
    )


def _parse_csv_detections(
    text: str,
    *,
    product: str,
    run_id: str,
    retrieved_at: datetime,
) -> tuple[list[FireDetection], list[str], int]:
    warnings: list[str] = []
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    fieldnames = [
        str(name).strip().lower() for name in (reader.fieldnames or []) if name is not None
    ]
    required = {"latitude", "longitude", "acq_date", "acq_time"}
    missing = sorted(required - set(fieldnames))
    if missing:
        raise FIRMSResponseError(
            "NASA FIRMS CSV response is missing required columns.",
            code="FIRMS_CSV_SCHEMA_ERROR",
            details={"product": product, "missing_columns": missing},
        )
    detections: list[FireDetection] = []
    rejected = 0
    for row in reader:
        if not any(str(value).strip() for value in row.values() if value is not None):
            continue
        detection, reason = _normalise_row(
            row,
            product=product,
            run_id=run_id,
            retrieved_at=retrieved_at,
        )
        if detection is None:
            rejected += 1
            if reason and reason not in warnings:
                warnings.append(f"FIRMS {product}: skipped row with {reason}.")
            continue
        detections.append(detection)
    return detections, warnings, rejected


@dataclass
class _FIRMSRun:
    paths: DataPaths
    config: FIRMSIngestionConfig
    products: list[str]
    run_id: str = field(default_factory=lambda: new_run_id("firms"))
    started_at: datetime = field(default_factory=utc_now)
    raw_files: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    outputs: list[str] = field(default_factory=list)

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    def add_output(self, path: Path) -> None:
        relative = self.paths.relative(path)
        if relative not in self.outputs:
            self.outputs.append(relative)

    def finish(self, *, status: str = "completed", error: FIRMSError | None = None) -> FIRMSIngestionOutcome:
        completed_at = utc_now()
        manifest = {
            "run_id": self.run_id,
            "job_type": "firms",
            "status": status,
            "source": "NASA FIRMS",
            "started_at": format_utc(self.started_at),
            "completed_at": format_utc(completed_at),
            "parameters": {
                "region": self.config.region,
                "bbox": list(self.config.bbox.as_tuple()),
                "start_time": format_utc(self.config.start_time),
                "end_time": format_utc(self.config.end_time),
                "products": list(self.products),
                "check_availability": self.config.check_availability,
            },
            "product_metadata": {
                product: FIRMS_PRODUCT_METADATA[product] for product in self.products
            },
            "counts": dict(self.counts),
            "warnings": list(self.warnings),
            "raw_files": list(self.raw_files),
            "outputs": list(self.outputs),
            "scientific_note": (
                "NASA FIRMS active-fire detections indicate satellite-observed thermal "
                "anomalies. They do not establish smoke transport or PM2.5 source contribution."
            ),
            "error": (
                {"code": error.code, "message": error.message, "details": error.details}
                if error is not None
                else None
            ),
        }
        manifest_path = self.paths.firms_manifest_file(self.run_id)
        write_json_atomic(manifest_path, manifest)
        return FIRMSIngestionOutcome(
            run_id=self.run_id,
            job_type="firms",
            counts=dict(self.counts),
            warnings=list(self.warnings),
            manifest=self.paths.relative(manifest_path),
            outputs=list(self.outputs),
            raw_files=[str(item["path"]) for item in self.raw_files],
        )


class FIRMSIngestion:
    """Coordinate FIRMS retrieval, parsing, normalisation and persistence."""

    def __init__(self, client: FIRMSClient, paths: DataPaths) -> None:
        self.client = client
        self.paths = paths

    def ingest(self, config: FIRMSIngestionConfig) -> FIRMSIngestionOutcome:
        start, end = _validate_window(config.start_time, config.end_time)
        products = resolve_products(config.products)
        resolved = FIRMSIngestionConfig(
            region=config.region,
            bbox=config.bbox,
            start_time=start,
            end_time=end,
            products=tuple(products),
            check_availability=config.check_availability,
        )
        run = _FIRMSRun(paths=self.paths, config=resolved, products=products)
        try:
            requested_dates = date_range_inclusive(start, end)
            run.counts.update(
                {
                    "requests_attempted": 0,
                    "requests_completed": 0,
                    "rows_received": 0,
                    "detections_created": 0,
                    "rows_rejected": 0,
                    "rows_outside_window": 0,
                    "duplicates_skipped": 0,
                    "empty_response_chunks": 0,
                }
            )
            all_detections: list[FireDetection] = []
            products_queried: list[str] = []

            for product in products:
                product_dates = list(requested_dates)
                if config.check_availability:
                    try:
                        availability = self.client.fetch_data_availability(product)
                    except FIRMSError as exc:
                        run.warn(
                            f"FIRMS data availability check failed for {product} "
                            f"({exc.code}); historical coverage could not be verified."
                        )
                    else:
                        available_dates = parse_availability_dates(availability.text)
                        if not available_dates:
                            run.warn(
                                f"FIRMS data availability response for {product} contained no parseable dates; "
                                "coverage could not be verified."
                            )
                        else:
                            available_set = set(available_dates)
                            missing_dates = [
                                item for item in requested_dates if item not in available_set
                            ]
                            if missing_dates:
                                run.warn(
                                    f"FIRMS {product} data availability does not list "
                                    f"{len(missing_dates)} requested date(s) in "
                                    f"{products_availability_range(available_dates)}; "
                                    "missing coverage is not treated as proof of zero fires."
                                )
                            product_dates = [item for item in requested_dates if item in available_set]
                            if not product_dates:
                                run.warn(
                                    f"FIRMS {product} has no listed data availability for the requested dates; "
                                    "no detections were requested for this product."
                                )
                                continue

                chunks = _chunk_consecutive_dates(product_dates)
                if not chunks:
                    continue
                products_queried.append(product)
                for chunk_index, chunk in enumerate(chunks, start=1):
                    day_range = len(chunk)
                    date_value = chunk[0]
                    run.counts["requests_attempted"] += 1
                    response = self.client.fetch_area_csv(
                        product=product,
                        bbox=resolved.bbox,
                        day_range=day_range,
                        date=date_value,
                    )
                    run.counts["requests_completed"] += 1
                    raw_relative = (
                        self.paths.raw_firms_dir
                        / run.run_id
                        / f"{run.run_id}_{product}_{chunk_index:03d}_{date_value}.csv"
                    )
                    persisted_text = self.client.redact(response.text)
                    if persisted_text != response.text:
                        run.warn(
                            "A FIRMS response body contained the configured MAP_KEY; the key was "
                            "redacted before raw persistence while the HTTP response hash refers to "
                            "the original response bytes."
                        )
                    write_text_atomic(raw_relative, persisted_text)
                    raw_entry = {
                        "path": self.paths.relative(raw_relative),
                        "product": product,
                        "date": date_value,
                        "dates_covered": chunk,
                        "day_range": day_range,
                        "endpoint": response.endpoint,
                        "retrieved_at": format_utc(response.retrieved_at),
                        "http_status": response.http_status,
                        "content_type": response.content_type,
                        "bytes": len(persisted_text.encode("utf-8")),
                        "sha256": response.sha256,
                    }
                    run.raw_files.append(raw_entry)

                    if response.empty_marker:
                        run.counts["empty_response_chunks"] += 1
                        run.warn(
                            f"NASA FIRMS returned an empty/no-data response for {product} "
                            f"for {date_value} (range {day_range} day(s)); zero detections recorded "
                            "for that request, subject to product coverage limitations."
                        )
                        continue

                    detections, parse_warnings, rejected = _parse_csv_detections(
                        response.text,
                        product=product,
                        run_id=run.run_id,
                        retrieved_at=response.retrieved_at,
                    )
                    for message in parse_warnings:
                        run.warn(message)
                    run.counts["rows_rejected"] += rejected
                    for detection in detections:
                        if not (start <= detection.timestamp < end):
                            run.counts["rows_outside_window"] += 1
                            continue
                        if detection.location is None or not resolved.bbox.contains(
                            detection.location.latitude, detection.location.longitude
                        ):
                            run.warn(
                                f"NASA FIRMS returned a detection outside the requested bounding box "
                                f"for {product}; it was preserved in raw data and excluded from the "
                                "normalised output."
                            )
                            continue
                        all_detections.append(detection)
                    # Count rows received from parsed CSV data, excluding blank lines.
                    run.counts["rows_received"] += len(detections) + rejected

            deduped: dict[str, FireDetection] = {}
            for detection in all_detections:
                if detection.fire_detection_id in deduped:
                    run.counts["duplicates_skipped"] += 1
                    continue
                deduped[detection.fire_detection_id] = detection
            ordered = sorted(
                deduped.values(),
                key=lambda item: (
                    item.timestamp,
                    item.product,
                    item.location.latitude if item.location else 0.0,
                    item.location.longitude if item.location else 0.0,
                    item.fire_detection_id,
                ),
            )
            run.counts["detections_created"] = len(ordered)

            store_path = self.paths.firms_store_file
            existing_payload = read_json(store_path)
            if existing_payload is None:
                store = FireDetectionStoreFile(
                    updated_at=utc_now(),
                    ingestion_run_ids=[],
                    detections=[],
                )
            else:
                store = FireDetectionStoreFile.model_validate(existing_payload)
            merged = {item.fire_detection_id: item for item in store.detections}
            for detection in ordered:
                merged[detection.fire_detection_id] = detection
            run_ids = list(dict.fromkeys([*store.ingestion_run_ids, run.run_id]))
            updated_store = FireDetectionStoreFile(
                updated_at=utc_now(),
                ingestion_run_ids=run_ids,
                detections=sorted(
                    merged.values(),
                    key=lambda item: (
                        item.timestamp,
                        item.product,
                        item.location.latitude if item.location else 0.0,
                        item.location.longitude if item.location else 0.0,
                        item.fire_detection_id,
                    ),
                ),
            )
            write_json_atomic(store_path, updated_store)
            run.add_output(store_path)
            run.counts["detections_in_store"] = len(updated_store.detections)
            run.counts["products_queried"] = len(products_queried)
            if run.counts["rows_received"] == 0:
                run.warn(
                    "No NASA FIRMS detection rows were returned for the requested products and window. "
                    "This does not by itself establish that no fires occurred because satellite "
                    "coverage and product availability vary."
                )
            return run.finish()
        except FIRMSError as exc:
            run.finish(status="failed", error=exc)
            raise
        except Exception as exc:  # noqa: BLE001
            wrapped = FIRMSIngestionError(
                "FIRMS ingestion failed unexpectedly.",
                details={"reason": type(exc).__name__},
            )
            run.finish(status="failed", error=wrapped)
            raise wrapped from exc


def products_availability_range(dates: Sequence[str]) -> str:
    if not dates:
        return "no listed dates"
    ordered = sorted(dates)
    return f"{ordered[0]} to {ordered[-1]}"
