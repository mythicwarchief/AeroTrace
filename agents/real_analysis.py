"""Opt-in local-file checks and investigation. No retrieval, downloads or writes to data/."""

import asyncio
from dataclasses import fields
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from ml.data_processing.environmental import InvestigationDataset
from ml.data_processing.evidence import AnalysisResult

from .analysis_adapter import adapt_analysis_result
from .pipeline import run_complete_investigation
from .publication import build_canonical_report
from .provider import LocalConfig
from .reporting import render_markdown

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "data/processed/investigation_datasets/dataset_20261218T172523Z_aefddb1a.json"
ANALYSIS = ROOT / "data/processed/analysis/analysis_20261218T172526Z_f6dc90db.json"
ATTEMPTS = Path(__file__).with_name("evaluation") / "real-analysis-attempts.jsonl"


def load_inputs(dataset_path=DATASET, analysis_path=ANALYSIS):
    """Load using native extra-forbid models; files remain read-only."""
    dataset = InvestigationDataset.model_validate_json(Path(dataset_path).read_text(encoding="utf-8"))
    analysis = AnalysisResult.model_validate_json(Path(analysis_path).read_text(encoding="utf-8"))
    return dataset, analysis


def summarize(dataset, analysis):
    return dict(dataset_id=dataset.dataset_id, analysis_id=analysis.analysis_id,
                region=analysis.region, start_time=analysis.start_time.isoformat(),
                end_time=analysis.end_time.isoformat(),
                openaq_observations=len(dataset.air_quality_observations),
                era5_observations=len(dataset.meteorological_observations),
                metrics=len(analysis.metrics), evidence=len(analysis.evidence),
                episodes=len(analysis.episodes), hypotheses=len(analysis.hypothesis_evidence_summaries),
                sources_requested=dataset.sources_requested, source_status=dataset.source_status,
                null_firms_metrics=sum(m.value is None for m in analysis.metrics
                    if next(e for e in analysis.evidence if e.evidence_id == m.evidence_id).source == "NASA FIRMS"),
                confidence=[h.confidence for h in analysis.hypothesis_evidence_summaries],
                severity=[e.severity for e in analysis.episodes])


def reproduce(dataset, analysis):
    """Invoke the backend once with its recorded config/identity/time, compare complete results."""
    from ml.feature_engineering.analysis import AnalysisConfig, run_deterministic_analysis
    parameters = analysis.provenance.parameters
    names = [f.name for f in fields(AnalysisConfig)]
    if not all(name in parameters for name in names):
        raise ValueError("recorded analysis configuration incomplete; cannot assert reproducibility")
    rerun = run_deterministic_analysis(
        dataset, config=AnalysisConfig(**{name: parameters[name] for name in names}),
        analysis_id=analysis.analysis_id, generated_at=analysis.generated_at)
    if rerun != analysis:
        raise ValueError("backend reproducibility mismatch (using saved config, ID and timestamp)")
    return True


def validate_output(backend, result):
    """Executable acceptance checks, not a scientific accuracy score."""
    refs, bindings, _ = backend.verification_catalog({})
    for claim in result.report.claims:
        if claim.status != "verified" or claim.metric is None or claim.metric.evidence_id not in refs:
            raise ValueError("ineligible report claim")
        original = bindings.get((claim.metric.evidence_id, claim.metric.field))
        if original is None or (original.value, original.unit) != (claim.metric.value, claim.metric.unit):
            raise ValueError("report metric differs from native evidence")
    native = result.report.integrity["backend_analysis"]
    if (native["source_status"].get("firms") != "available"
            or "firms" not in native["sources_requested"]):
        if result.report.evidence_states.detection_count is not None or result.report.evidence_states.overlap is not None:
            raise ValueError("unavailable FIRMS was converted into a result")
    if any(h["confidence"] is not None for h in native["hypotheses"]):
        raise ValueError("backend confidence not null")
    if any(e["severity"] is not None for e in native["episodes"]):
        raise ValueError("backend severity not null")
    serialized = result.report.model_dump_json()
    for claim in result.verification.claims:
        if claim.status != "verified" and claim.statement in serialized:
            raise ValueError("unverified narrative leaked into report")


async def run_files(dataset_path=DATASET, analysis_path=ANALYSIS, *, check_only=False,
                    check_reproducibility=False, episode_id=None, investigation_id=None,
                    synthetic=False, markdown=False, config: LocalConfig | None = None):
    config = config or LocalConfig()
    dataset, analysis = await asyncio.to_thread(load_inputs, dataset_path, analysis_path)
    backend = await asyncio.to_thread(adapt_analysis_result, dataset, analysis,
                                     episode_id=episode_id, investigation_id=investigation_id)
    summary = summarize(dataset, analysis)
    if check_reproducibility:
        summary["backend_reproducible"] = await asyncio.to_thread(reproduce, dataset, analysis)
    if check_only:
        print(json.dumps(dict(mode="file_validation_only", synthetic=synthetic, **summary), indent=2))
        return
    # Append a start event BEFORE inference, so even interruption leaves an attempt record.
    attempt = str(uuid4())
    def record(**event):
        with ATTEMPTS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(dict(attempt_id=attempt, synthetic=synthetic,
                timestamp=datetime.now(timezone.utc).isoformat(), **event)) + "\n")
    record(event="started", inputs=summary, config=config.model_dump())
    try:
        result = await run_complete_investigation(backend, synthetic=synthetic, config=config)
        await asyncio.to_thread(validate_output, backend, result)
        publication = build_canonical_report(result.report)
        record(event="returned", execution_status=result.draft.execution_status,
               accepted=len(result.report.claims),
               rejected=len(result.verification.rejected_claim_ids),
               review_required=len(result.verification.review_required_claim_ids),
               result=result.model_dump(mode="json"), publication=publication.model_dump(mode="json"))
        print(render_markdown(result.report) if markdown else result.model_dump_json())
        return result
    except BaseException as exc:
        record(event="interrupted" if isinstance(exc, asyncio.CancelledError) else "exception",
               error_type=type(exc).__name__)
        raise
