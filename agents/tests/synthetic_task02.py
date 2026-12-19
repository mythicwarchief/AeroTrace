"""Synthetic reconstruction from the supplied outline, NOT Vaishnav's original JSON."""

from copy import deepcopy

METADATA = {"synthetic": True, "origin": "Phase 3 reconstruction; no environmental observations"}
PM = "EVD-PM25-001"
MET = "EVD-MET-001"
STAG = "EVD-STAG-001"
FIRE = "EVD-FIRE-001"
OVERLAP = "EVD-OVERLAP-001"


def metric(value, unit):
    return dict(value=value, unit=unit, method="synthetic supplied diagnostic", version="test")


def section(key, **metrics):
    return dict(status="available", evidence_ids=[key], coverage="complete", metrics=metrics)


def entry(key, source):
    return dict(evidence_id=key, provenance_ids=[source], status="available")


RECONSTRUCTED = {
    "schema_version": "1.0", "investigation_id": "INV-DEMO-001", "region": "Synthetic region",
    "time_window": {"start_time": "2026-01-01T00:00:00Z", "end_time": "2026-01-01T23:59:59Z"},
    "analysis_metadata": METADATA,
    "pm25_analysis": section(PM, mean_pm25=metric(87.5, "ug/m3"), trend=metric("increasing", None)),
    "meteorological_analysis": {
        **section(MET, mean_wind_speed=metric(1.7, "m/s"), wind_u=metric(-1.7, "m/s"),
                  wind_v=metric(0, "m/s"), wind_direction=metric(90, "degrees"),
                  boundary_layer_height=metric(260, "m")),
        "direction_convention": "wind from, clockwise from north",
    },
    "stagnation_analysis": section(STAG, stagnation_indicator=metric("consistent with accumulation", None)),
    "fire_analysis": {
        **section(FIRE, detection_count=metric(3, "detections"), nearest_distance=metric(41, "km")),
        "nearest_detection": {"distance_km": 41},
        "limitations": ["Proximity alone does not establish causation."],
    },
    "temporal_overlap_analysis": section(OVERLAP, overlap=metric(2, "hours")),
    "evidence_registry": [
        dict(entry(PM, "PROV-PM25-001"), observation_ids=["OBS-001"]),
        entry(MET, "PROV-ERA5-001"), entry(FIRE, "PROV-FIRMS-001"),
    ],
    "provenance_registry": [
        dict(provenance_id=key, source=source, provider="Synthetic provider",
             processing_version="test", method="precomputed synthetic fixture")
        for key, source in [("PROV-PM25-001", "Synthetic station"), ("PROV-ERA5-001", "ERA5"),
                            ("PROV-FIRMS-001", "NASA FIRMS")]
    ],
    "overall_data_quality": {"warnings": ["Synthetic demonstration only"]},
}


def fixture(case: str = "complete") -> dict:
    data = deepcopy(RECONSTRUCTED)
    if case == "unresolved":
        return data
    data["evidence_registry"].extend([entry(STAG, "PROV-ERA5-001"), entry(OVERLAP, "PROV-FIRMS-001")])
    if case == "missing_fire":
        for name in ("fire_analysis", "temporal_overlap_analysis"):
            data[name] = dict(status="unavailable", limitations=["FIRMS coverage unavailable; count unknown."])
    elif case == "zero_fire":
        data["fire_analysis"] = dict(section(FIRE, detection_count=metric(0, "detections")), nearest_detection=None)
        data["temporal_overlap_analysis"] = None
    elif case == "partial":
        data["meteorological_analysis"].update(coverage="partial", warnings=["Synthetic gap"])
    elif case == "provenance":
        data["provenance_registry"].pop(1)
    elif case == "foreign":
        data["evidence_registry"][0]["investigation_id"] = "INV-OTHER"
    elif case == "invalid":
        data["evidence_registry"][0]["evidence_id"] = "unknown"
    elif case == "conflict":
        data["evidence_registry"].append(entry(PM, "PROV-FIRMS-001"))
    elif case == "no_stagnation":
        data["stagnation_analysis"] = {"status": "unavailable"}
    elif case == "optional":
        data.pop("fire_analysis")
        data.pop("temporal_overlap_analysis")
    elif case != "complete":
        raise ValueError("unknown fixture")
    return data


if __name__ == "__main__":
    from agents.task02_adapter import adapt_task02, ReferenceError
    print(METADATA)
    try:
        adapt_task02(RECONSTRUCTED)
    except ReferenceError as error:
        print("Strict rejection:", [d.model_dump() for d in error.diagnostics])
    for label in ("unresolved", "complete"):
        backend = adapt_task02(fixture(label), strict=label == "complete")
        print(label, backend.context().model_dump_json())
        print(backend.channel("meteorology").model_dump_json())
