"""Synthetic only. Load the original unchanged; additions exist only in derived test cases."""

import json
from pathlib import Path

ORIGINAL = Path(__file__).with_name("synthetic_task02_original.json")


def atmospheric_fixture(case="complete"):
    data = json.loads(ORIGINAL.read_text())
    if case == "original":
        return data
    for key in ("stagnation", "temporal_overlap"):
        section = data[key + "_analysis"]
        data["evidence_registry"].append({
            "evidence_id": section["evidence_id"], "evidence_type": key + "_analysis",
            "description": "Locally added synthetic registry metadata for tests only",
            "provenance_refs": section["provenance_refs"],
        })
    met = data["meteorological_analysis"]
    pm = data["pm25_analysis"]
    stag = data["stagnation_analysis"]
    if case == "decreasing":
        pm["trend"]["direction"] = "decreasing"
        pm["trend"]["slope"]["value"] = -2.1
    elif case == "unsupported":
        stag.update(assessment="conditions_not_favouring_stagnation",
                    indicators=dict(low_wind_condition=False, low_boundary_layer_condition=False))
    elif case == "missing_met":
        data["meteorological_analysis"] = {"status": "unavailable"}
    elif case == "missing_pm":
        data.pop("pm25_analysis")
    elif case == "missing_layer":
        met.pop("boundary_layer_height")
    elif case == "missing_trend":
        pm.pop("trend")
    elif case == "partial":
        met["data_quality"].update(completeness_percent=65.0, quality_flags=["Partial wind coverage"])
    elif case == "blocked":
        met["status"] = "blocked"
    elif case == "explicit":
        data["contradictions"] = {"hyp_atmospheric_dynamics": [pm["evidence_id"]]}
    elif case == "time":
        met["time_window"] = dict(data["time_window"], start="2026-11-30T00:00:00Z")
    elif case == "region":
        met["region"] = dict(data["region"], name="Other synthetic region")
    elif case != "complete":
        raise ValueError("unknown synthetic scenario")
    return data
