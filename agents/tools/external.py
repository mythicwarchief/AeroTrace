"""Filter supplied FIRMS and HYSPLIT snapshots without network access."""

from ..common import Contract
from .evidence import Analysis, References, absent, record
from .sources import ToolContext


class InScope(Contract):
    """No model-controlled parameters: use the approved time and geographic scope."""


def fire_detections(ctx: ToolContext, args: InScope) -> Analysis:
    if not ctx.investigation_scope.include_fire_evidence:
        return absent("unavailable", "Fire channel disabled.")
    batch = ctx.fires
    if batch is None or batch.coverage in ("missing", "unavailable"):
        return absent(batch.coverage if batch else "missing", "No FIRMS coverage supplied.")
    detections = sorted(
        (d for d in batch.detections if ctx.contains(d)
         and ctx.window.start_time <= d.timestamp < ctx.window.end_time),
        key=lambda d: (d.timestamp, d.detection_id),
    )
    partial = batch.coverage == "partial"
    notes = ["Detection records are not unique fires and do not establish pollution causation."]
    if partial:
        notes.append("Incomplete FIRMS coverage; no inference about uncovered times or areas.")
    details = {
        "coverage": batch.coverage, "source": "NASA FIRMS",
        "window": ctx.window.model_dump(mode="json"), "bounds": ctx.bounds.model_dump(mode="json"),
        "provenance": batch.provenance.model_dump(mode="json", exclude={"source_url"}),
        "detections": [d.model_dump(mode="json") for d in detections],
        "detection_count": len(detections) if detections or not partial else None,
    }
    evidence = []
    if detections:
        evidence.append(record(
            ctx, tool="fire_detections", kind="derived_calculation", source="NASA FIRMS",
            description="FIRMS detection count within supplied coverage",
            window=ctx.window, bounds=ctx.bounds,
            refs=References(fire_detection_ids=[d.detection_id for d in detections]),
            ingestion_run_id=batch.provenance.ingestion_run_id,
            processing_version=batch.provenance.processing_version,
            facts={"detection_count": (len(detections), "detections", "count_detection_records")},
            limitations=notes, lineage=details,
        ))
    else:
        notes.append("No detection IDs to cite; coverage information retained as metadata only.")
    return Analysis(status="partial" if partial else "available", evidence=evidence,
                    limitations=notes, details=details)


def transport_paths(ctx: ToolContext, args: InScope) -> Analysis:
    if not ctx.investigation_scope.include_transport or ctx.trajectories is None:
        return absent("unavailable", "Approved HYSPLIT trajectories unavailable; transport inconclusive.")
    evidence = []
    details = {}
    partial = False
    notes = ["Modelled air movement depends on configuration and meteorology; origin is unresolved."]
    for path in sorted(ctx.trajectories, key=lambda p: p.trajectory_id):
        if not (ctx.contains(path.start)
                and ctx.window.start_time <= path.start.start_time < ctx.window.end_time):
            continue
        # Retain complete configuration in the trusted snapshot, not in model-facing output.
        summary = path.model_dump(mode="json", include={
            "trajectory_id", "model", "direction", "start", "duration_hours",
            "output_interval_minutes", "vertical_motion_method", "meteorology", "points", "limitations",
        })
        summary["ingestion_run_id"] = path.provenance.ingestion_run_id
        summary["retrieved_at"] = path.provenance.model_dump(mode="json")["retrieved_at"]
        summary["checksums"] = [a.checksum_sha256 for a in path.provenance.raw_artifacts]
        summary["request_id"] = path.request.request_id
        details[path.trajectory_id] = summary
        limitations = notes + path.limitations
        spacing = path.output_interval_minutes * 60
        offsets = [abs((p.timestamp - path.start.start_time).total_seconds()) for p in path.points]
        if (offsets[0] != 0 or offsets[-1] < path.duration_hours * 3600
                or any(b - a > spacing for a, b in zip(offsets, offsets[1:]))):
            partial = True
            limitations.append("Supplied points do not cover the full configured path at its output cadence.")
        evidence.append(record(
            ctx, tool="transport_paths", kind="model_output", source=path.model.name,
            description="HYSPLIT model trajectory selected by start time and receptor",
            window=ctx.window, bounds=ctx.bounds, refs=References(trajectory_ids=[path.trajectory_id]),
            ingestion_run_id=path.provenance.ingestion_run_id,
            processing_version=path.provenance.processing_version,
            facts={"height_agl_m": (path.start.height_agl_m, "m", "model_start_height_agl")},
            limitations=limitations, lineage=path.model_dump(mode="json"),
        ))
    if not evidence:
        return absent("missing", "No supplied trajectory starts in scope; transport inconclusive.")
    return Analysis(status="partial" if partial else "available", evidence=evidence, details=details,
                    limitations=sorted({note for e in evidence for note in e.limitations}))
