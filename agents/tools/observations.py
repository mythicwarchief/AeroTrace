"""Gate-backed summaries and period comparisons, one compatible stream at a time."""

from dataclasses import dataclass
from typing import Literal

from ..common import BoundingBox, Contract, Identifier, Observation, TimeRange
from ..sensor_integrity_gate import Assessment, assess_observations
from ..workflow import ToolInput
from .evidence import Analysis, References, absent, record
from .sources import Series, ToolContext
from .statistics import change, circular, scalar


class Select(Contract):
    series: Identifier


class Compare(Contract):
    baseline: Identifier
    current: Identifier


UNITS = {
    "PM2.5": "ug/m3", "wind_speed": "m/s", "wind_direction": "degrees",
    "temperature": "K", "relative_humidity": "percent", "boundary_layer_height": "m",
}


def _sampling_scope(row: Observation) -> tuple:
    """Fields that must agree even when pairing two different variables."""
    return (
        row.source, row.provider, row.station_id, row.source_station_id, row.location,
        row.timestamp_semantics, row.averaging_duration_seconds,
        row.provenance.dataset, row.provenance.ingestion_run_id, row.provenance.processing_version,
    )


def _signature(row: Observation) -> tuple:
    return row.variable, row.unit, _sampling_scope(row)


def _assess(batch: Series) -> Assessment:
    return assess_observations(
        batch.observations, window=batch.window,
        expected_records=batch.expected_records, policy=batch.policy,
    )


@dataclass
class _Samples:
    batch: Series
    rows: list[Observation]
    sources: list[Observation]
    notes: list[str]
    metadata: dict
    partial: bool


def _select(ctx: ToolContext, name: str, family: str) -> _Samples | Analysis:
    batch = ctx.series.get(name)
    if batch is None:
        return absent("missing", "Requested stream is not available.")
    assessment = _assess(batch)
    report = assessment.report
    rows = list(assessment.eligible)
    metadata = {
        "gate": report.model_dump(mode="json"), "expected_records": batch.expected_records,
        "policy": batch.policy.model_dump(mode="json"),
    }
    notes = list(report.limitations)
    if not rows:
        return Analysis(status="blocked", evidence=[], limitations=notes, details=metadata)
    first = rows[0]
    variable = first.variable
    if (variable not in UNITS or first.unit != UNITS[variable]
            or any(_signature(r) != _signature(first) for r in rows)
            or not first.location or not ctx.contains(first.location)):
        return absent("incompatible", "Expected one supported, co-located, uniform series in scope.")
    if variable == "PM2.5":
        if family == "meteorology" or not first.station_id or batch.model_run_id:
            return absent("incompatible", "PM2.5 requires a ground station stream.")
    elif family == "pollution" or not ctx.investigation_scope.include_meteorology:
        return absent("unavailable", "Meteorology not enabled for this request.")
    if any("era5" in v.lower() for v in (first.source, first.provider, first.provenance.dataset)):
        if not batch.model_run_id:
            return absent("incompatible", "ERA5 requires a documented reanalysis model run.")
    if batch.model_run_id:
        notes.append("Model/reanalysis inputs, not direct station measurements.")
    if first.timestamp_semantics == "unknown":
        notes.append("Timestamp semantics unknown; grouped only by recorded timestamps.")
    if first.timestamp_semantics.startswith("period_") and first.averaging_duration_seconds is None:
        return absent("incompatible", "Period samples require a documented averaging duration.")
    if variable == "wind_speed" and any(r.value < 0 for r in rows):
        return absent("incompatible", "Wind speed must be nonnegative.")
    if variable == "wind_direction" and any(not 0 <= r.value <= 360 for r in rows):
        return absent("incompatible", "Wind-from directions must be in [0, 360] degrees.")
    metadata.update({
        "variable": variable, "provider": first.provider, "station_id": first.station_id,
        "timestamp_semantics": first.timestamp_semantics,
        "averaging_duration_seconds": first.averaging_duration_seconds,
    })
    return _Samples(batch, rows, list(rows), notes, metadata,
                    report.decision == "qualify" or first.timestamp_semantics == "unknown")


def _prepare(ctx: ToolContext, name: str, family: str) -> _Samples | Analysis:
    sample = _select(ctx, name, family)
    if isinstance(sample, Analysis):
        return sample
    first = sample.rows[0]
    if first.variable == "wind_direction":
        if not sample.batch.speed_series:
            sample.notes.append("No paired speed; calm conditions cannot be screened.")
            sample.partial = True
        else:
            speeds = _select(ctx, sample.batch.speed_series, "meteorology")
            if isinstance(speeds, Analysis):
                return speeds
            speed = speeds.rows[0]
            if (speed.variable != "wind_speed" or speeds.batch.window != sample.batch.window
                    or speeds.batch.model_run_id != sample.batch.model_run_id
                    or first.timestamp_semantics == "unknown"
                    or _sampling_scope(speed) != _sampling_scope(first)
                    or {r.observation_id for r in sample.rows} & {r.observation_id for r in speeds.rows}):
                return absent("incompatible", "Cannot align wind speed and direction.")
            sample.notes.extend(speeds.notes)
            sample.metadata["speed_gate"] = speeds.metadata["gate"]
            sample.metadata["speed_expected_records"] = speeds.batch.expected_records
            sample.metadata["speed_policy"] = speeds.metadata["policy"]
            sample.partial |= speeds.partial
            paired = {r.timestamp: r for r in speeds.rows}
            sample.rows = [r for r in sample.rows if r.timestamp in paired and paired[r.timestamp].value > 0]
            if len(sample.rows) != len(sample.sources):
                sample.notes.append("Zero-speed or unpaired directions omitted.")
                sample.partial = True
            if not sample.rows:
                return Analysis(status="missing", limitations=sample.notes, evidence=[], details=sample.metadata)
            sample.sources = sample.rows + [paired[r.timestamp] for r in sample.rows]
    else:
        sample.notes.append("Sample statistics; not time-weighted averages.")
    sample.metadata["input"] = ToolInput(
        **sample.batch.window.model_dump(), observation_ids=[r.observation_id for r in sample.sources]
    ).model_dump(mode="json")
    sample.metadata["provenance"] = {
        r.observation_id: r.provenance.model_dump(mode="json", exclude={"source_url"})
        for r in sample.sources
    }
    return sample


def _output(ctx: ToolContext, tool: str, samples: list[_Samples], facts: dict,
            metadata: dict, extra: list[str]) -> Analysis:
    first = samples[0].rows[0]
    point = first.location
    notes = list(dict.fromkeys([note for s in samples for note in s.notes] + extra))
    bounds = BoundingBox(type="bounding_box", west=point.longitude, east=point.longitude,
                         north=point.latitude, south=point.latitude)
    refs = References(
        observation_ids=[r.observation_id for s in samples for r in s.sources],
        model_run_ids=sorted({s.batch.model_run_id for s in samples if s.batch.model_run_id}),
    )
    evidence = record(
        ctx, tool=tool, kind="derived_calculation", source=first.source,
        description=f"{first.variable} {tool} from " + (
            "model/reanalysis outputs" if refs.model_run_ids else "observations"
        ),
        window=TimeRange(start_time=samples[0].batch.window.start_time,
                         end_time=samples[-1].batch.window.end_time),
        bounds=bounds, refs=refs, ingestion_run_id=first.provenance.ingestion_run_id,
        processing_version=first.provenance.processing_version, facts=facts,
        limitations=notes, lineage={
            "metadata": metadata,
            "inputs": [r.model_dump(mode="json") for s in samples for r in s.sources],
        },
    )
    partial = any(s.partial for s in samples) or bool(extra)
    return Analysis(status="partial" if partial else "available", evidence=[evidence],
                    limitations=notes, details=metadata)


def _summary(ctx: ToolContext, args: Select, family: Literal["pollution", "meteorology"]) -> Analysis:
    sample = _prepare(ctx, args.series, family)
    if isinstance(sample, Analysis):
        return sample
    first = sample.rows[0]
    values = [r.value for r in sample.rows]
    facts: dict[str, tuple[float, str, str]] = {"count": (len(values), "samples", "eligible_sample_count")}
    extra = []
    if first.variable == "wind_direction":
        bearing, length = circular(values)
        facts["resultant_length"] = (length, "1", "mean_unit_vector_length")
        if bearing is None:
            extra.append("Mean direction undefined: resultant cancels to numerical precision.")
        else:
            facts["circular_mean"] = (bearing, first.unit, "equal_weight_wind_from")
    else:
        for key, value in scalar(values).items():
            facts[key] = (value, first.unit, key)
        peak = max(sample.rows, key=lambda r: r.value)
        sample.metadata.update(peak_observation_id=peak.observation_id,
                               peak_timestamp=peak.model_dump(mode="json")["timestamp"])
    sample.metadata["sample_timestamps"] = [r.timestamp.isoformat().replace("+00:00", "Z")
                                            for r in sample.rows]
    return _output(ctx, family + "_summary", [sample], facts, sample.metadata, extra)


def pollution_summary(ctx: ToolContext, args: Select) -> Analysis:
    return _summary(ctx, args, "pollution")


def meteorology_summary(ctx: ToolContext, args: Select) -> Analysis:
    return _summary(ctx, args, "meteorology")


def compare_periods(ctx: ToolContext, args: Compare) -> Analysis:
    before = _prepare(ctx, args.baseline, "comparison")
    after = _prepare(ctx, args.current, "comparison")
    for sample in (before, after):
        if isinstance(sample, Analysis):
            return sample
    first = before.rows[0]
    a, b = before.batch.window, after.batch.window
    if (a.end_time > b.start_time or a.end_time - a.start_time != b.end_time - b.start_time
            or first.timestamp_semantics == "unknown"
            or _signature(first) != _signature(after.rows[0])
            or before.batch.model_run_id != after.batch.model_run_id
            or bool(before.batch.speed_series) != bool(after.batch.speed_series)
            or {r.observation_id for r in before.sources} & {r.observation_id for r in after.sources}):
        return absent("incompatible", "Require disjoint, ordered, equal-duration compatible periods.")
    angular = first.variable == "wind_direction"
    means = []
    for sample in (before, after):
        values = [r.value for r in sample.rows]
        value = circular(values)[0] if angular else scalar(values)["sample_mean"]
        if value is None:
            return absent("missing", "Comparison needs two defined mean directions.")
        means.append(value)
    differences, notes = change(*means, angular=angular)
    if not differences:
        return absent("incompatible", notes[0])
    difference_unit = "percentage points" if first.variable == "relative_humidity" else first.unit
    facts = {
        key: (value, "percent" if key == "percentage_change" else difference_unit,
              "shortest_circular_arc" if angular else "sample_mean_" + key)
        for key, value in differences.items()
    }
    details = {"baseline": before.metadata, "current": after.metadata,
               "baseline_mean": means[0], "current_mean": means[1], "unit": first.unit}
    return _output(ctx, "compare_periods", [before, after], facts, details, notes)
