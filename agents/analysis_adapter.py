"""Read-only bridge to Task 02's actual models, not its former illustrative JSON.

AnalysisEvidence implements the BackendEvidence read interface without converting
native records to the older public Evidence schema (which loses meteorological
references). Full native models stay in the audit; tools receive scalar projections.
"""

import asyncio
from collections import Counter
from collections.abc import Callable
import re

from ml.data_processing.environmental import InvestigationDataset
from ml.data_processing.evidence import AnalysisResult, AnalysisMetric

from .backend import BackendEvidence, CHANNELS, READABLE
from .execution import InvestigationLimits
from .provider import LocalConfig, build_model
from .workflow import Analysis, SpecialistFinding
from .pipeline import CompleteInvestigation, run_complete_investigation


def _index(items, field):
    result = {}
    for item in items:
        key = getattr(item, field)
        if key in result and result[key] != item:
            raise ValueError(f"conflicting {field}: {key}")
        result[key] = item
    return result


def _channel(metric: AnalysisMetric, record) -> str | None:
    if record.source == "OpenAQ":
        return "pollution"
    if record.source == "ERA5":
        return "stagnation" if record.evidence_type == "stagnation_indicator" else "meteorology"
    if record.source == "NASA FIRMS":
        return "overlap" if "overlap" in metric.metric_name else "fire"
    return None  # Unknown diagnostics are retained in audit, not interpreted.


# Read-only vocabulary aliases for existing specialist tools, never for fact claims.
# Do not infer a qualitative trend, flags, or an overlap boolean from numeric metrics.
ALIASES = {"era5_mean_wind_speed": "mean_wind_speed",
           "era5_mean_wind_direction": "wind_direction",
           "boundary_layer_height_mean": "boundary_layer_height",
           "fire_detection_count": "detection_count"}
SOURCES = {"pollution": ("openaq",), "meteorology": ("era5",),
           "stagnation": ("era5",), "fire": ("firms",),
           "overlap": ("firms", "openaq"), "trajectory": ()}


class AnalysisEvidence(BackendEvidence):
    """Native Task 02 implementation of the trusted BackendEvidence read interface.

    No base snapshot conversion or scientific preparation is performed. Supplied
    models are copied, not modified. An episode binding selects identity only:
    analytical facts retain their original investigation-wide windows.
    """

    def __init__(self, dataset: InvestigationDataset, analysis: AnalysisResult, *,
                 investigation_id: str | None = None, episode_id: str | None = None):
        if not isinstance(dataset, InvestigationDataset) or not isinstance(analysis, AnalysisResult):
            raise TypeError("expected InvestigationDataset and AnalysisResult model instances")
        if (analysis.dataset_id != dataset.dataset_id or analysis.region != dataset.region
                or analysis.bbox != dataset.bbox
                or (analysis.start_time, analysis.end_time) != (dataset.start_time, dataset.end_time)
                or dataset.start_time >= dataset.end_time):
            raise ValueError("dataset/analysis identity or scope mismatch")
        # Reversible documented namespace mapping, not a fabricated backend ID.
        self._id = investigation_id if investigation_id is not None else f"inv_{analysis.analysis_id}"
        if not re.fullmatch(r"inv_\S+", self._id):
            raise ValueError("trusted investigation_id must use inv_ prefix")
        self._dataset = dataset.model_copy(deep=True)
        self._analysis = analysis.model_copy(deep=True)
        self._records = _index(self._analysis.evidence, "evidence_id")
        self._metrics = _index(self._analysis.metrics, "metric_id")
        episodes = _index(self._analysis.episodes, "episode_id")
        if episode_id is not None and episode_id not in episodes:
            raise ValueError("selected episode not found in analysis")
        self._episode = episode_id
        self._hypotheses = _index(self._analysis.hypothesis_evidence_summaries, "hypothesis_id")
        self._routes = {}
        self._joined = {}
        source_ids = (
            ("observation_ids", {o.observation_id for o in dataset.air_quality_observations}),
            ("meteorological_observation_ids",
             {o.meteorological_observation_id for o in dataset.meteorological_observations}),
            ("fire_detection_ids", {o.fire_detection_id for o in dataset.fire_detections}),
        )
        for evidence in self._records.values():
            self._window(evidence.timestamp_start, evidence.timestamp_end)
            self._spatial(evidence.geographic_scope)
            for field, available in source_ids:
                if not set(getattr(evidence, field)) <= available:
                    raise ValueError(f"unresolved {field} in {evidence.evidence_id}")
            for value in evidence.structured_values:
                for field in ("observation_ids", "meteorological_observation_ids", "fire_detection_ids",
                              "trajectory_ids", "model_run_ids", "satellite_product_ids"):
                    if not set(getattr(value, "source_" + field)) <= set(getattr(evidence, field)):
                        raise ValueError("structured value cites undeclared source references")
        for metric in self._metrics.values():
            record = self._records.get(metric.evidence_id)
            if record is None:
                raise ValueError(f"unresolved metric evidence_id: {metric.evidence_id}")
            self._window(metric.time_window.start_time, metric.time_window.end_time)
            self._spatial(metric.spatial_scope)
            if (metric.spatial_scope != record.geographic_scope
                    or (metric.time_window.start_time, metric.time_window.end_time)
                    != (record.timestamp_start, record.timestamp_end)):
                raise ValueError("metric/evidence scope mismatch")
            if metric.value is not None:
                matches = [v for v in record.structured_values
                           if v.field == metric.metric_name and v.value == metric.value
                           and v.unit == metric.unit and v.computation_method == metric.calculation_method
                           and v.computation_version == metric.method_version
                           and v.time_interval is not None
                           and (v.time_interval.start_time, v.time_interval.end_time)
                           == (metric.time_window.start_time, metric.time_window.end_time)]
                if len(matches) != 1:
                    raise ValueError("metric/evidence value or methodology mismatch")
            self._joined.setdefault(record.evidence_id, []).append(metric)
            channel = _channel(metric, record)
            if record.evidence_id in self._routes and self._routes[record.evidence_id] != channel:
                raise ValueError("ambiguous evidence routing")
            self._routes[record.evidence_id] = channel
        for episode in episodes.values():
            self._window(episode.start_time, episode.end_time)
            if episode.evidence_id not in self._records:
                raise ValueError("unresolved episode evidence")
        for hypothesis in self._hypotheses.values():
            for refs in (hypothesis.supporting_evidence_ids, hypothesis.contradictory_evidence_ids,
                         hypothesis.context_evidence_ids):
                if not set(refs) <= self._records.keys():
                    raise ValueError("unresolved hypothesis evidence")

    def _window(self, start, end):
        if not self._analysis.start_time <= start < end <= self._analysis.end_time:
            raise ValueError("record time window outside analysis")

    def _spatial(self, scope):
        if not set(scope.station_ids) <= set(self._dataset.station_ids):
            raise ValueError("record cites station outside dataset")
        values = (scope.west, scope.south, scope.east, scope.north)
        if any(v is not None for v in values):
            if any(v is None for v in values):
                raise ValueError("incomplete spatial bounds")
            box = self._analysis.bbox
            if not (box.west <= scope.west <= scope.east <= box.east
                    and box.south <= scope.south <= scope.north <= box.north):
                raise ValueError("record spatial scope outside analysis")
        elif scope.scope_type in ("bounding_box", "point", "grid_cell"):
            raise ValueError("spatial bounds missing")

    @property
    def investigation_id(self):
        return self._id

    @property
    def duplicate_ids(self):
        return frozenset()

    def _available(self, channel):
        return bool(SOURCES[channel]) and all(
            s in self._dataset.sources_requested and self._dataset.source_status.get(s) == "available"
            for s in SOURCES[channel])

    def _eligible(self, eid):
        channel = self._routes.get(eid)
        record = self._records[eid]
        return (channel is not None and self._available(channel)
                and record.quality.status == "valid"
                and any(m.value is not None for m in self._joined.get(eid, [])))

    def _read(self, channel, only=None):
        metrics = sorted((m for m in self._metrics.values()
                          if self._routes[m.evidence_id] == channel
                          and (only is None or only == m.evidence_id)
                          and self._eligible(m.evidence_id) and m.value is not None),
                         key=lambda m: m.metric_id)
        ids = sorted({m.evidence_id for m in metrics})
        names = Counter(m.metric_name for m in metrics)
        facts = {}
        for metric in metrics:
            name = ALIASES.get(metric.metric_name, metric.metric_name)
            if names[metric.metric_name] != 1:
                name = metric.metric_id
            facts[name] = dict(value=metric.value, unit=metric.unit,
                               evidence_id=metric.evidence_id, metric_id=metric.metric_id,
                               field=metric.metric_name)
        status = "partial" if metrics else "unavailable"
        notes = ["Scoped backend diagnostics only; methods, input references and limitations are retained in the native audit."]
        if channel in ("meteorology", "stagnation"):
            notes.append("ERA5 is reanalysis, not a direct station measurement.")
        if not self._available(channel):
            notes.append(f"{channel}: source unavailable or not requested.")
        if channel == "overlap":
            notes.append("Overlap counts are not an overlap boolean or proof of source contribution.")
        if channel == "trajectory":
            notes.append("No trajectory analysis supplied.")
        return Analysis(status=status, evidence=[], limitations=notes,
                        details=dict(evidence_ids=ids, metrics=facts,
                                     provenance_ids=sorted({r for m in metrics for r in m.provenance.ingestion_run_ids})))

    def channel(self, key):
        if key not in CHANNELS:
            raise ValueError("unknown channel")
        return self._read(key)

    def context(self):
        a = self._analysis
        return Analysis(status="available", evidence=[], limitations=[], details=dict(
            investigation_id=self._id, episode_id=self._episode, dataset_id=a.dataset_id,
            analysis_id=a.analysis_id, region=a.region, bbox=a.bbox.model_dump(mode="json"),
            time_window=dict(start_time=a.start_time.isoformat(), end_time=a.end_time.isoformat()),
            interval="[start, end)", scope_binding="Investigation-wide metrics; episode binding does not rescope facts.",
            sources_requested=self._dataset.sources_requested,
            source_status=self._dataset.source_status))

    def by_id(self, evidence_id, channels=None):
        channel = self._routes.get(evidence_id)
        if channel is None or (channels is not None and channel not in channels):
            return Analysis(status="missing", evidence=[], limitations=["No eligible evidence in scope."])
        return self._read(channel, evidence_id)

    def provenance(self, provenance_id, channels):
        return Analysis(status="unavailable", evidence=[],
                        limitations=["Native evidence provenance is embedded; no separate provenance registry."])

    def contradictions(self, hypothesis_id, channels):
        # No heuristic mapping of three native hypotheses onto the two specialist roles.
        hypothesis = self._hypotheses.get(hypothesis_id)
        refs = [eid for eid in hypothesis.contradictory_evidence_ids
                if self._eligible(eid) and self._routes[eid] in channels] if hypothesis else []
        return Analysis(status="available" if refs else "missing", evidence=[], limitations=[],
                        details={"contradictory_evidence_ids": refs})

    def quality(self, allowed=None):
        channels = {key: dict(status=self.channel(key).status,
                              limitations=self.channel(key).limitations, observation_gate=None)
                    for key in CHANNELS if allowed is None or key in allowed}
        return Analysis(status="partial" if any(c["status"] in READABLE for c in channels.values()) else "missing",
                        evidence=[], limitations=["Backend quality supplied; raw observations not re-assessed."],
                        details={"channels": channels})

    def validate_finding(self, draft):
        finding = SpecialistFinding.model_validate(
            draft.model_dump() if isinstance(draft, SpecialistFinding) else draft)
        if finding.investigation_id != self._id:
            raise ValueError("foreign investigation")
        if any(eid not in self._records or not self._eligible(eid)
               for eid in finding.supporting_evidence_ids + finding.contradictory_evidence_ids):
            raise ValueError("unknown or ineligible evidence")
        return finding

    def audit(self):
        """Detached, complete analysis plus dataset metadata, without raw observations."""
        return dict(analysis=self._analysis.model_dump(mode="json"),
                    dataset=self._dataset.model_dump(mode="json", exclude={
                        "air_quality_observations", "meteorological_observations",
                        "fire_detections", "temporal_alignment"}),
                    investigation_id=self._id, episode_id=self._episode)

    def report_metadata(self):
        """Native backend assessments stay separate from agent hypotheses."""
        a = self._analysis
        return dict(dataset_id=a.dataset_id, analysis_id=a.analysis_id,
                    source_references=a.source_references,
                    sources_requested=self._dataset.sources_requested,
                    source_status=self._dataset.source_status, source_notes=self._dataset.source_notes,
                    data_coverage={k: v.model_dump(mode="json") for k, v in a.data_coverage.items()},
                    data_freshness=a.data_freshness.model_dump(mode="json"),
                    hypotheses=[h.model_dump(mode="json") for h in a.hypothesis_evidence_summaries],
                    episodes=[e.model_dump(mode="json") for e in a.episodes],
                    context_evidence_ids=sorted(eid for eid in self._records if not self._eligible(eid)),
                    limitations=list(dict.fromkeys(self._dataset.limitations + a.limitations)))

    def verification_catalog(self, scope):
        """Exact per-record joins; null/quality-ineligible facts never enter the catalog."""
        from .strands_tools import compact
        from .tools.registry import CHANNEL_TOOLS
        from .verifier import EvidenceReference, MetricBinding

        references, bindings = {}, {}
        for eid in sorted(self._records):
            if not self._eligible(eid):
                continue
            record = self._records[eid]
            channel = self._routes[eid]
            record_scope = {**scope, "geographic_scope": record.geographic_scope.model_dump(mode="json"),
                            "start": record.timestamp_start.isoformat(), "end": record.timestamp_end.isoformat()}
            references[eid] = EvidenceReference(
                evidence_id=eid, channel=channel, evidence_type=record.evidence_type,
                source_category="reanalysis" if record.source == "ERA5" else record.evidence_type,
                status="partial", scope=record_scope, provenance_ids=[],
                provenance=[record.provenance.model_dump(mode="json")], retrieved_by=[])
            for metric in self._joined[eid]:
                if metric.value is None:
                    continue
                key = (eid, metric.metric_name)
                binding = MetricBinding(
                    evidence_id=eid, field=metric.metric_name, value=metric.value, unit=metric.unit,
                    calculation_method=metric.calculation_method, calculation_version=metric.method_version,
                    provenance_ids=[], scope={**record_scope, "metric_id": metric.metric_id,
                        "computation_interval": metric.time_window.model_dump(mode="json")})
                if key in bindings and bindings[key] != binding:
                    raise ValueError("ambiguous metric binding")
                bindings[key] = binding
        rows = [{"tool": name, **compact(self.channel(channel))}
                for name, (channel, _) in CHANNEL_TOOLS.items()
                if self.channel(channel).status in READABLE]
        return references, bindings, rows


def adapt_analysis_result(dataset: InvestigationDataset, analysis: AnalysisResult, *,
                          investigation_id: str | None = None,
                          episode_id: str | None = None) -> AnalysisEvidence:
    return AnalysisEvidence(dataset, analysis, investigation_id=investigation_id, episode_id=episode_id)


async def investigate_analysis(
    dataset: InvestigationDataset, analysis: AnalysisResult, *, question: str | None = None,
    config: LocalConfig | None = None, factory: Callable = build_model,
    limits: InvestigationLimits | None = None, investigation_id: str | None = None,
    episode_id: str | None = None, synthetic: bool = False,
) -> CompleteInvestigation:
    """Adapt supplied analysis off-loop and run once. Never rerun deterministic analysis."""
    backend = await asyncio.to_thread(adapt_analysis_result, dataset, analysis,
                                      investigation_id=investigation_id, episode_id=episode_id)
    return await run_complete_investigation(backend, question, config=config,
                                            factory=factory, limits=limits, synthetic=synthetic)
