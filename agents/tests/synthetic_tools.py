"""Executable synthetic-only examples. No environmental data or network calls."""

from copy import deepcopy
import json

from agents.sensor_integrity_gate import assess_observations
from agents.tools.legacy import LegacyRegistry as Registry
from agents.tools.sources import ToolContext
from agents.tests import synthetic as s

METADATA = {"synthetic": True, "purpose": "Phase 2B offline tests/demo"}
BOX = dict(type="bounding_box", west=-1, east=1, south=-1, north=1)


def hour(n: int) -> str:
    return f"2026-01-01T{n:02}:00:00Z"


def stream(values, variable="PM2.5", unit="ug/m3", start=0, *, hours=None):
    rows = []
    for i, value in enumerate(values, start):
        row = deepcopy(s.OBSERVATION)
        row.update(observation_id=f"obs_{variable}_{i}", timestamp=hour(i), variable=variable,
                   value=value, original_value=value, unit=unit, original_unit=unit)
        row["provenance"].update(source_record_id=f"record_{variable}_{i}", retrieved_at=hour(22))
        if value is None:
            row["quality"].update(status="missing", flags=["missing_value"])
        rows.append(row)
    return dict(window=dict(start_time=hour(start), end_time=hour(start + (hours or len(rows) or 1))),
                observations=rows, expected_records=hours or len(rows))


def context(series=None, **changes) -> ToolContext:
    data = dict(**s.CONTEXT, computed_at=hour(23), bounds=BOX,
                window=dict(start_time=s.START, end_time=hour(20)), series=series or {})
    return ToolContext.model_validate({**data, **changes})


def demo() -> None:
    pm = stream([0, 4, None, 8])
    pm["observations"].append(deepcopy(pm["observations"][1]))
    ctx = context({"pm": pm, "wind": stream([350, 10], "wind_direction", "degrees")})
    gate = assess_observations(pm["observations"], expected_records=4)
    registry = Registry(ctx)
    pollution = registry.execute("pollution_summary", {"series": "pm"}).result
    met = registry.execute("meteorology_summary", {"series": "wind"}).result
    ids = [pollution.evidence[0].evidence_id, met.evidence[0].evidence_id]
    retrieval = registry.execute("retrieve_evidence", {"evidence_ids": ids}).result
    print(json.dumps({
        "metadata": METADATA, "original": {k: v.model_dump(mode="json") for k, v in ctx.series.items()},
        "pm_gate": gate.report.model_dump(), "eligible_pm": [r.observation_id for r in gate.eligible],
        "excluded_positions": gate.excluded,
        "pollution": pollution.model_dump(mode="json"), "meteorology": met.model_dump(mode="json"),
        "retrieved_ids": [e.evidence_id for e in retrieval.evidence],
        "missing_source": registry.execute("transport_paths", {}).result.model_dump(mode="json"),
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    demo()
