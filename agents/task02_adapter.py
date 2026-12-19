"""Provisional Task 02 v1 projection. Never synthesize canonical measurements or IDs."""

from copy import deepcopy
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, ConfigDict, Field, JsonValue, model_validator

from .backend import CHANNELS, READABLE
from .common import Contract, Text, TimeRange, Identifier, Latitude, Longitude, Count
from .workflow import Analysis, Availability, SpecialistFinding

ExternalInvestigationId = Annotated[str, Field(pattern=r"^INV-[A-Za-z0-9_-]+$")]
ExternalEvidenceId = Annotated[str, Field(pattern=r"^EVD-[A-Za-z0-9_-]+$")]
ProvenanceId = Annotated[str, Field(pattern=r"^PROV-[A-Za-z0-9_-]+$")]
ObservationRef = Annotated[str, Field(pattern=r"^OBS-[A-Za-z0-9_-]+$")]


class Task02Finding(SpecialistFinding):
    """External IDs only here; v1.1 public contracts retain their own prefixes."""

    investigation_id: ExternalInvestigationId
    supporting_evidence_ids: list[ExternalEvidenceId]
    contradictory_evidence_ids: list[ExternalEvidenceId]


class _External(Contract):
    # Retain unmapped backend metadata for audit, not for model access.
    model_config = ConfigDict(extra="allow")


def _utc(value: object) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("expected timezone-aware timestamp")
    return value.astimezone(UTC)


ExternalTime = Annotated[datetime, BeforeValidator(_utc)]


class Calculation(_External):
    method: Text | None = None
    version: Text | None = None


class Metric(_External):
    value: int | float | str | bool | None
    unit: Text | None = None
    method: Text | None = None
    version: Text | None = None
    calculation: Calculation | None = None
    # Resolve each reference against the strictly typed registry per channel.
    # A bad link must not invalidate unrelated sections in partial mode.
    provenance_refs: list[Text] = Field(default_factory=list)
    convention: Text | None = None


class Section(_External):
    unavailability_reason: Text | None = None
    provenance_ids: list[ProvenanceId] | None = None
    data_quality: dict[str, JsonValue] | None = None
    observation_count: Count | None = None
    station_count: Count | None = None
    proximity_method: Text | None = None
    investigation_id: ExternalInvestigationId | None = None
    status: Availability
    evidence_ids: list[ExternalEvidenceId] = Field(default_factory=list)
    metrics: dict[Text, Metric] = Field(default_factory=dict)
    coverage: Literal["complete", "partial", "unknown", "unavailable"] | None = None
    warnings: list[Text] = Field(default_factory=list)
    limitations: list[Text] = Field(default_factory=list)
    direction_convention: Text | None = None
    nearest_detection: dict[str, JsonValue] | None = None


class Record(_External):
    source: Text | None = None
    evidence_type: Text | None = None
    evidence_id: ExternalEvidenceId
    investigation_id: ExternalInvestigationId | None = None
    provenance_ids: list[ProvenanceId] = Field(default_factory=list)
    observation_ids: list[ObservationRef] = Field(default_factory=list)
    fire_detection_ids: list[Identifier] = Field(default_factory=list)
    model_run_ids: list[Identifier] = Field(default_factory=list)
    trajectory_ids: list[Identifier] = Field(default_factory=list)
    quality_flags: list[Text] = Field(default_factory=list)
    limitations: list[Text] = Field(default_factory=list)
    status: Availability | None = None
    description: Text | None = None


class Provenance(_External):
    provenance_id: ProvenanceId
    investigation_id: ExternalInvestigationId | None = None
    source: Text | None = None
    dataset: Text | None = None
    retrieved_at: ExternalTime | None = None
    processing_method: Text | None = None
    source_endpoint: Text | None = None
    source_record_count: Count | None = None
    provider: Text | None = None
    processing_version: Text | None = None
    method: Text | None = None


class Bounds(Contract):
    south: Latitude
    west: Longitude
    north: Latitude
    east: Longitude

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.south > self.north:
            raise ValueError("invalid latitude bounds")
        return self


class Region(Contract):
    name: Text
    country: Text
    bounding_box: Bounds


class Window(Contract):
    start: ExternalTime
    end: ExternalTime
    timezone: Literal["UTC"]

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.start >= self.end:
            raise ValueError("invalid investigation window")
        return self

    def contains(self, instant: str | datetime) -> bool:
        return self.start <= _utc(instant) < self.end


def _refs(item):
    if "provenance_ref" in item and "provenance_refs" in item:
        raise ValueError("ambiguous provenance")
    return [item["provenance_ref"]] if "provenance_ref" in item else item.get("provenance_refs", [])


def _nested(raw):
    """Project the supplied v1 names, retaining the original nested fields for audit."""
    for record in raw["evidence_registry"]:
        record["provenance_ids"] = _refs(record)
    for name in ("pm25", "meteorological", "stagnation", "fire", "temporal_overlap"):
        section = raw.get(name + "_analysis")
        if section is None:
            continue
        section["evidence_ids"] = [section["evidence_id"]] if section.get("evidence_id") else []
        section["provenance_ids"] = _refs(section)
        metrics = section["metrics"] = {}
        quality = section.get("data_quality") or {}
        section["warnings"] = list(dict.fromkeys([*section.get("warnings", []), *quality.get("quality_flags", []),
                                                  *quality.get("warnings", [])]))
        if name == "pm25":
            statistics = section.get("statistics") or {}
            for key in ("mean", "maximum", "minimum"):
                if key in statistics:
                    metrics[key + "_pm25"] = statistics[key]
            trend = section.get("trend") or {}
            if "direction" in trend:
                metrics["trend"] = {"value": trend["direction"], "method": trend.get("method")}
            if trend.get("slope") is not None:
                metrics["slope"] = {"method": trend.get("method"), **trend["slope"]}
        elif name == "meteorological":
            wind = section.get("wind") or {}
            for field, key in (("mean_speed", "mean_wind_speed"), ("mean_direction", "wind_direction"),
                               ("u_component", "wind_u"), ("v_component", "wind_v")):
                if field in wind:
                    metrics[key] = wind[field]
            section["direction_convention"] = (wind.get("mean_direction") or {}).get("convention")
            for key in ("temperature", "relative_humidity", "boundary_layer_height"):
                values = section.get(key) or {}
                if "value" in values:
                    metrics[key] = values
                for field in ("mean", "minimum", "maximum"):
                    if field in values:
                        metrics[key if field == "mean" else field + "_" + key] = values[field]
        elif name == "stagnation":
            indicators = section.get("indicators") or {}
            for key in ("low_wind_condition", "low_boundary_layer_condition", "persistence_hours", "assessment"):
                source = section if key == "assessment" else indicators
                if key in source:
                    metrics[key] = (source[key] if isinstance(source[key], dict) else
                                    {"value": source[key], "method": section.get("method")})
                    if key == "persistence_hours" and not isinstance(source[key], dict):
                        metrics[key]["unit"] = "hours"  # explicit in the backend field name
        elif name == "fire":
            if "detection_count" in section:
                metrics["detection_count"] = {"value": section["detection_count"]}
            nearest = section.get("nearest_detection") or {}
            if nearest.get("fire_radiative_power") is not None:
                metrics["fire_radiative_power"] = nearest["fire_radiative_power"]
            if nearest.get("distance_km") is not None:
                distance = nearest["distance_km"]
                metrics["nearest_distance"] = (distance if isinstance(distance, dict) else
                                               {"value": distance, "unit": "km",
                                                "method": section.get("proximity_method")})
        else:
            for field in ("overlap_detected", "overlapping_fire_detections"):
                if field in section:
                    metrics[field] = {"value": section[field]}
            if "overlap_duration" in section:
                metrics["overlap_duration"] = section["overlap_duration"]
            if section.get("interpretation_limit") and section["interpretation_limit"] not in section.get("limitations", []):
                section.setdefault("limitations", []).append(section["interpretation_limit"])
        for key, value in metrics.items():
            if value is None:
                metrics[key] = {"value": None}
                continue
            scalar = value.get("value")
            if scalar is None:
                continue
            if key in ("detection_count", "overlap_detected", "overlapping_fire_detections"):
                continue  # checked with status and other fields during channel validation
            if key in ("low_wind_condition", "low_boundary_layer_condition"):
                if type(scalar) is not bool:
                    raise ValueError("invalid diagnostic flag")
            elif key in ("assessment", "trend"):
                if not isinstance(scalar, str) or not scalar.strip():
                    raise ValueError("invalid supplied interpretation")
            elif type(scalar) not in (float, int):
                raise ValueError("invalid numerical measurement")
    return raw


class InvestigationAnalysis(_External):
    schema_version: Literal["1.0"]
    investigation_id: ExternalInvestigationId
    episode_id: Identifier | None = None
    region: Text | Region
    time_window: TimeRange | Window
    analysis_metadata: dict[str, JsonValue]
    pm25_analysis: Section | None = None
    meteorological_analysis: Section | None = None
    stagnation_analysis: Section | None = None
    fire_analysis: Section | None = None
    temporal_overlap_analysis: Section | None = None
    trajectory_analysis: Section | None = None
    evidence_registry: list[Record]
    provenance_registry: list[Provenance]
    overall_data_quality: dict[str, JsonValue]
    contradictions: dict[Text, list[ExternalEvidenceId]] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def project_nested(cls, raw):
        if isinstance(raw, dict) and isinstance(raw.get("region"), dict):
            try:
                return _nested(deepcopy(raw))
            except (KeyError, AttributeError, TypeError) as exc:
                raise ValueError("malformed nested Task 02 payload") from exc
        return raw

    @model_validator(mode="after")
    def check_ownership(self) -> Self:
        for record in [*self.evidence_registry, *self.provenance_registry, self.pm25_analysis,
                       self.meteorological_analysis, self.stagnation_analysis, self.fire_analysis,
                       self.temporal_overlap_analysis, self.trajectory_analysis]:
            if record and record.investigation_id not in (None, self.investigation_id):
                raise ValueError("foreign registry entry")
        return self


class Diagnostic(Contract):
    channel: str
    code: str
    reference: str


class ReferenceError(ValueError):
    def __init__(self, diagnostics: list[Diagnostic]):
        self.diagnostics = diagnostics
        super().__init__("Task 02 reference validation failed")


def _index(records: list, key: str) -> dict:
    result = {}
    for record in records:
        identifier = getattr(record, key)
        if identifier in result and record != result[identifier]:
            raise ValueError(f"conflicting {key}")
        result[identifier] = record
    return result


def _empty(status: Availability, note: str) -> Analysis:
    return Analysis(status=status, evidence=[], limitations=[note])


RECORD_CHANNELS = {
    "ground_observation_analysis": "pollution", "meteorological_analysis": "meteorology",
    "satellite_fire_detection": "fire", "temporal_overlap_analysis": "overlap",
    "stagnation_analysis": "stagnation",
}


def _state_issue(key: str, section: Section) -> str | None:
    values = {name: metric.value for name, metric in section.metrics.items()}
    readable = section.status in READABLE
    if key == "fire":
        count = values.get("detection_count")
        nearest = section.nearest_detection
        if not readable:
            if count is not None or nearest is not None:
                return "unavailable_with_detections"
        elif type(count) is not int or count < 0:
            return "invalid_detection_count"
        elif count == 0 and (nearest is not None or values.get("nearest_distance") is not None):
            return "zero_with_nearest_detection"
        elif section.coverage == "unavailable":
            return "unavailable_coverage_with_count"
    if key == "overlap":
        flag = values.get("overlap_detected")
        count = values.get("overlapping_fire_detections")
        duration = values.get("overlap_duration")
        if count is not None and (type(count) is not int or count < 0):
            return "invalid_overlap_count"
        if duration is not None and (type(duration) not in (float, int) or duration < 0):
            return "invalid_overlap_duration"
        if not readable and any(v is not None for v in (flag, count, duration)):
            return "unavailable_with_overlap_result"
        if flag is not None and type(flag) is not bool:
            return "invalid_overlap_flag"
        if flag is False and (duration or count):
            return "conflicting_overlap"
        if flag is True and (count == 0 or duration == 0):
            return "conflicting_overlap"
        if flag is None and (duration is not None or count is not None):
            return "unknown_with_overlap_result"
    return None


class Task02Evidence:
    """BackendEvidence-compatible read interface without v1.1 completeness claims."""

    def __init__(self, payload: InvestigationAnalysis, *, strict: bool, episode_id: str | None):
        self._payload = payload
        if episode_id is not None and (not isinstance(episode_id, str) or not episode_id or
                                       any(c.isspace() for c in episode_id)):
            raise ValueError("invalid trusted episode")
        if episode_id is not None and "episode_id" in payload.model_fields_set and episode_id != payload.episode_id:
            raise ValueError("episode mismatch")
        self._episode = payload.episode_id if episode_id is None else episode_id
        self._records = _index(payload.evidence_registry, "evidence_id")
        self._provenance = _index(payload.provenance_registry, "provenance_id")
        self.diagnostics: list[Diagnostic] = []
        self._channels: dict[str, Analysis] = {}
        self._index: dict[str, str] = {}
        self._sources: dict[str, set[str]] = {}
        sections = {
            "pollution": payload.pm25_analysis, "meteorology": payload.meteorological_analysis,
            "stagnation": payload.stagnation_analysis, "fire": payload.fire_analysis,
            "overlap": payload.temporal_overlap_analysis, "trajectory": payload.trajectory_analysis,
        }
        owners = {}
        for key, section in sections.items():
            for ref in section.evidence_ids if section else ():
                if owners.setdefault(ref, key) != key:
                    raise ValueError("ambiguous evidence routing")
            self._channels[key] = self._project(key, section)
        for ids in payload.contradictions.values():
            for ref in ids:
                if ref not in self._index:
                    self._issue("contradictions", "unusable_evidence", ref)
        for ref, record in self._records.items():
            if ref not in owners or sections[owners[ref]].status not in READABLE:
                for source in record.provenance_ids:
                    if source not in self._provenance:
                        self._issue("registry", "missing_provenance", source)
        if strict and self.diagnostics:
            raise ReferenceError(self.diagnostics)

    @property
    def investigation_id(self) -> str:
        return self._payload.investigation_id

    @property
    def episode_id(self) -> str | None:
        return self._episode

    def _issue(self, channel: str, code: str, ref: str) -> None:
        self.diagnostics.append(Diagnostic(channel=channel, code=code, reference=ref))

    def _project(self, key: str, section: Section | None) -> Analysis:
        if section is None:
            absent = _empty("unavailable", "Source not supplied.")
            absent.details["source_state"] = "missing"
            return absent
        start = len(self.diagnostics)
        reason = _state_issue(key, section)
        if key == "overlap" and not reason:
            # Only compare counts for the same usable, explicitly shared fire source.
            fire = self._channels["fire"]
            count = fire.details.get("detection_count")
            shared = set(fire.details.get("provenance_ids", [])) & set(section.provenance_ids or [])
            flag = section.metrics.get("overlap_detected")
            subset = section.metrics.get("overlapping_fire_detections")
            if shared and count is not None and flag and flag.value is True and (
                count == 0 or (subset and subset.value is not None and subset.value > count)
            ):
                reason = "overlap_exceeds_detections"
        if reason:
            self._issue(key, reason, key)
        metric_sources = {ref for metric in section.metrics.values() for ref in metric.provenance_refs}
        for ref in sorted(metric_sources | set(section.provenance_ids or [])):
            if ref not in self._provenance:
                self._issue(key, "missing_provenance", ref)
        if section.nearest_detection and isinstance(self._payload.time_window, Window):
            acquisition = section.nearest_detection.get("acquisition_time")
            if acquisition is not None:
                try:
                    if not self._payload.time_window.contains(acquisition):
                        self._issue(key, "acquisition_outside_window", key)
                except ValueError:
                    self._issue(key, "invalid_acquisition_time", key)
        if section.status not in READABLE:
            for ref in section.evidence_ids:
                if ref not in self._records:
                    self._issue(key, "missing_evidence", ref)
            if reason:
                return self._blocked(start, section.limitations + section.warnings)
            result = _empty(section.status, "Backend did not supply usable evidence.")
            result.limitations.extend(section.limitations + section.warnings)
            if len(self.diagnostics) > start:
                result.details["diagnostics"] = [d.model_dump() for d in self.diagnostics[start:]]
            if section.unavailability_reason:
                result.details["unavailability_reason"] = section.unavailability_reason
                result.limitations.append(section.unavailability_reason)
            if key == "fire":
                result.details.update(detection_count=None, nearest_detection=None)
            if key == "overlap":
                result.details["overlap_detected"] = None
            return result
        notes = section.limitations + section.warnings
        refs = list(dict.fromkeys(section.evidence_ids))
        sources = set()
        if not refs:
            self._issue(key, "missing_evidence", key)
        for ref in refs:
            record = self._records.get(ref)
            if not record:
                self._issue(key, "missing_evidence", ref)
                continue
            if record.evidence_type in RECORD_CHANNELS and RECORD_CHANNELS[record.evidence_type] != key:
                self._issue(key, "incompatible_evidence_type", ref)
            if record.status is not None and record.status not in READABLE:
                self._issue(key, "unusable_evidence", ref)
            if not record.provenance_ids:
                self._issue(key, "missing_provenance", ref)
            notes.extend(record.limitations + record.quality_flags)
            for source in record.provenance_ids:
                if source not in self._provenance and source not in (section.provenance_ids or []):
                    self._issue(key, "missing_provenance", source)
                sources.add(source)
        if (section.provenance_ids is not None and set(section.provenance_ids) != sources
                and len(self.diagnostics) == start):
            self._issue(key, "provenance_mismatch", key)
        # Never expand channel lookup permissions to an unrelated registry
        # source merely because it was named in one metric.
        for source in sorted(metric_sources - sources):
            if source in self._provenance:
                self._issue(key, "metric_source_outside_record", source)
        for source in sorted(sources.intersection(self._provenance)):
            provenance = self._provenance[source]
            if not (provenance.source or provenance.dataset):
                self._issue(key, "incomplete_provenance", source)
        if len(self.diagnostics) > start:
            return self._blocked(start, notes)
        scope = self._payload.model_dump(mode="json", include={"region", "time_window"})
        for item in [section, *(self._records[ref] for ref in refs), *section.metrics.values()]:
            for field, expected in scope.items():
                if field not in item.model_extra:
                    continue
                supplied = item.model_extra[field]
                if field == "time_window" and isinstance(self._payload.time_window, Window):
                    try:
                        supplied = Window.model_validate(supplied).model_dump(mode="json")
                    except ValueError:
                        return _empty("incompatible", "Invalid time_window scope.")
                if supplied != expected:
                    return _empty("incompatible", f"Different {field} scope.")
        if not section.metrics:
            return _empty("incompatible", "No mapped Task 02 metrics.")
        if section.coverage == "unavailable":
            return _empty("unavailable", "No usable source coverage.")
        if key == "overlap" and "overlap_detected" in section.metrics and section.metrics["overlap_detected"].value is None:
            return Analysis(status="unavailable", evidence=[], details={"overlap_detected": None},
                            limitations=notes + ["Overlap assessment unavailable."])
        trajectory = section.metrics.get("trajectory_id")
        if key == "trajectory" and not (trajectory and isinstance(trajectory.value, str)
                                        and trajectory.value.strip()):
            return _empty("unavailable", "No trajectory identifier supplied.")
        status = section.status
        if section.coverage != "complete" or any(self._records[r].status == "partial" for r in refs):
            status = "partial"
            notes.append("Coverage or upstream evidence is not confirmed complete.")
        for name, metric in section.metrics.items():
            if metric.value is None:
                notes.append(f"{name} not supplied.")
                status = "partial"
            elif name in ("detection_count", "overlapping_fire_detections", "trajectory_id",
                          "pathway_compatibility") or type(metric.value) is bool:
                continue
            elif not (metric.calculation.method and metric.calculation.version if metric.calculation
                      else metric.method and metric.version):
                notes.append(f"{name}: incomplete methodology.")
                status = "partial"
            if type(metric.value) in (float, int) and not metric.unit:
                notes.append(f"{name}: unit not supplied.")
                status = "partial"
            if isinstance(self._payload.region, Region) and type(metric.value) in (float, int) and not metric.provenance_refs:
                notes.append(f"{name}: metric provenance not supplied.")
                status = "partial"
        if any("era5" in f"{self._provenance[s].source} {self._provenance[s].dataset}".lower() for s in sources):
            notes.append("ERA5 is reanalysis, not a station measurement.")
        if any(not (self._provenance[s].method or self._provenance[s].processing_method)
               or not self._provenance[s].processing_version for s in sources):
            notes.append("Incomplete provenance methodology.")
            status = "partial"
        for ref in refs:
            self._index[ref] = key
        for source in sources:
            self._sources.setdefault(source, set()).add(key)
        details = {
            "evidence_ids": refs, "provenance_ids": sorted(sources),
            "metrics": {k: v.model_dump(mode="json", exclude_unset=True)
                        for k, v in section.metrics.items()},
            "coverage": section.coverage,
        }
        for field in ("observation_ids", "fire_detection_ids", "model_run_ids", "trajectory_ids"):
            related = sorted({i for r in refs for i in getattr(self._records[r], field)})
            if related:
                details[field] = related
        details.update(section.model_dump(include={"data_quality", "observation_count", "station_count",
                                                    "proximity_method"}, exclude_none=True))
        if isinstance(self._payload.region, Region):
            details["origins"] = [self._records[r].model_dump(include={"source", "evidence_type"},
                                                              exclude_none=True) for r in refs]
        if section.direction_convention:
            details["direction_convention"] = section.direction_convention
        if key == "fire":
            details["nearest_detection"] = section.nearest_detection
            details["detection_count"] = section.metrics["detection_count"].value
            details["reported_status"] = section.status
        if key == "overlap" and "overlap_detected" in section.metrics:
            details["overlap_detected"] = section.metrics["overlap_detected"].value
        return Analysis(status=status, evidence=[], limitations=list(dict.fromkeys(notes)), details=details)

    def _blocked(self, start, notes):
        return Analysis(status="blocked", evidence=[], limitations=notes + ["Invalid analysis or registry references."],
                        details={"diagnostics": [d.model_dump() for d in self.diagnostics[start:]]})

    def channel(self, key: str) -> Analysis:
        return self._channels[key].model_copy(deep=True)

    def context(self) -> Analysis:
        scope = self._payload.model_dump(mode="json", include={"region", "time_window"})
        metadata = self._payload.analysis_metadata
        scope["analysis_metadata"] = {k: metadata[k] for k in ("generated_at", "analysis_version", "synthetic")
                                      if k in metadata}
        scope["interval"] = "[start, end)"
        return Analysis(status="available" if self._episode else "partial", evidence=[],
                        limitations=[] if self._episode else ["Episode-linked publication blocked: episode_id missing."],
                        details={"investigation_id": self.investigation_id, "episode_id": self._episode, **scope})

    def by_id(self, evidence_id: str, channels: set[str]) -> Analysis:
        key = self._index.get(evidence_id)
        if key not in channels:
            return _empty("missing", "No eligible record in scope.")
        result = self.channel(key)
        result.details["record"] = self._records[evidence_id].model_dump(
            include=set(Record.model_fields), exclude_unset=True)
        return result

    def provenance(self, provenance_id: str, channels: set[str]) -> Analysis:
        if not channels.intersection(self._sources.get(provenance_id, set())):
            return _empty("missing", "No eligible provenance in scope.")
        item = self._provenance[provenance_id]
        notes = [] if (item.method or item.processing_method) and item.processing_version else ["Incomplete provenance methodology."]
        return Analysis(status="partial" if notes else "available", limitations=notes, evidence=[],
                        details=item.model_dump(mode="json", include=set(Provenance.model_fields), exclude_unset=True))

    def contradictions(self, hypothesis_id: str, channels: set[str]) -> Analysis:
        refs = [i for i in self._payload.contradictions.get(hypothesis_id, [])
                if self._index.get(i) in channels]
        if not refs:
            return _empty("missing", "No explicit contradiction links in scope.")
        return Analysis(status="available", evidence=[], limitations=[],
                        details={"contradictory_evidence_ids": refs})

    def quality(self, channels: set[str]) -> Analysis:
        scoped = {key: {"status": result.status, "limitations": result.limitations,
                        "coverage": result.details.get("coverage"), "data_quality": result.details.get("data_quality")}
                  for key, result in self._channels.items() if key in channels}
        details = {"channels": scoped}
        if set(CHANNELS) <= channels:
            details["overall"] = deepcopy(self._payload.overall_data_quality)
        states = {item["status"] for item in scoped.values()}
        status = "available" if states == {"available"} else "partial"
        if not states & READABLE:
            status = "blocked" if "blocked" in states else "missing"
        return Analysis(status=status, evidence=[], details=details,
                        limitations=["Aggregate only; no raw observations assessed."])

    def validate_finding(self, draft: SpecialistFinding | dict) -> Task02Finding:
        finding = Task02Finding.model_validate(draft.model_dump() if isinstance(draft, SpecialistFinding) else draft)
        if finding.investigation_id != self.investigation_id:
            raise ValueError("foreign investigation")
        if not set(finding.supporting_evidence_ids + finding.contradictory_evidence_ids) <= self._index.keys():
            raise ValueError("unknown or quarantined evidence")
        return finding


def adapt_task02(payload: dict | InvestigationAnalysis, *, strict: bool = True,
                 episode_id: str | None = None, investigation_id: str | None = None) -> Task02Evidence:
    """Validate one trusted backend snapshot; reject scope mismatch even in partial mode."""
    raw = payload.model_dump(mode="json", exclude_unset=True) if isinstance(payload, InvestigationAnalysis) else payload
    parsed = InvestigationAnalysis.model_validate(raw)
    if investigation_id is not None and parsed.investigation_id != investigation_id:
        raise ValueError("wrong investigation")
    return Task02Evidence(parsed, strict=strict, episode_id=episode_id)
