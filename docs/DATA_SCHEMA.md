# AeroTrace Data Schema

Version: 1.0
Status: Initial development contract
Primary owners: Vaishnav Sunil Nair and Kawshik Anand
Agent integration: Gautam P M

## 1. Core principles

Every environmental observation must preserve:
- Source identity
- Measurement timestamp
- Geographic location, where applicable
- Variable name
- Value
- Unit
- Quality information
- Processing provenance

Never silently replace missing values with zero.

Never treat satellite column measurements as direct surface measurements.

Never treat fire detections or atmospheric trajectories alone as proof of pollution causation.

All timestamps must be stored in UTC.

Use WGS84 coordinates.

## 2. Canonical environmental observation

Conceptual structure:

{
  "observation_id": "obs_001",
  "source": "CPCB",
  "station_id": "station_001",
  "timestamp": "2026-12-17T08:00:00Z",
  "location": {
    "latitude": 28.6139,
    "longitude": 77.2090
  },
  "variable": "PM2.5",
  "value": 185.4,
  "unit": "ug/m3",
  "quality": {
    "status": "valid",
    "flags": []
  },
  "provenance": {
    "dataset": "source_dataset_name",
    "retrieved_at": "2026-12-17T09:00:00Z",
    "processing_version": "1.0"
  }
}

Required:
- observation_id
- source
- timestamp
- variable
- value
- unit
- quality
- provenance

Station ID and location are required when applicable to the source.

Values may be null only when the schema explicitly represents a missing observation. Missing data must never be interpreted as zero.

## 3. Supported initial observation categories

### Ground-level air quality

Examples:
- PM2.5
- PM10
- NO2
- SO2
- CO
- O3

Units must be retained from the source and normalised only through documented conversion.

Do not assume all sources use identical units or averaging intervals.

### Meteorological observations

Examples:
- Wind speed
- Wind direction
- Temperature
- Relative humidity
- Surface pressure
- Boundary-layer height

Suggested canonical units:
- Wind speed: m/s
- Wind direction: degrees
- Temperature: K internally, with documented display conversion
- Relative humidity: percent
- Pressure: Pa
- Boundary-layer height: m

Source metadata and original units must be retained.

### Satellite observations

Satellite data must preserve:
- Instrument or product identity
- Pollutant or measured quantity
- Observation timestamp
- Geographic footprint or grid information
- Units
- Quality flags
- Retrieval or product metadata

Satellite atmospheric column measurements must remain distinct from surface concentration observations.

### Fire detections

Fire observations should preserve:
- Detection ID
- Satellite instrument
- Detection timestamp
- Latitude and longitude
- Confidence or quality indicator
- Fire radiative power, when available
- Source product and provenance

A fire detection is potential supporting evidence, not proof of a pollution source.

### Atmospheric trajectories

Trajectory records should preserve:
- Trajectory ID
- Model and configuration
- Start location
- Start timestamp
- Trajectory direction (forward or backward)
- Altitude and altitude reference
- Time-indexed trajectory coordinates
- Meteorological input provenance

A trajectory represents modelled atmospheric movement, not direct observation of pollutant origin.

## 4. Pollution episode schema

{
  "episode_id": "episode_001",
  "region": "Delhi-NCR",
  "start_time": "2026-12-15T00:00:00Z",
  "end_time": "2026-12-17T00:00:00Z",
  "pollutant": "PM2.5",
  "affected_station_ids": [],
  "detection_method": "documented_method",
  "severity": "high",
  "observation_ids": [],
  "metadata": {}
}

Episode detection method and thresholds must be documented.

Do not assign arbitrary severity labels without a defined methodology.

## 5. Model prediction schema

{
  "prediction_id": "pred_001",
  "model_name": "xgboost_baseline",
  "model_version": "1.0",
  "station_id": "station_001",
  "target_variable": "PM2.5",
  "target_timestamp": "2026-12-18T08:00:00Z",
  "predicted_value": 190.2,
  "unit": "ug/m3",
  "uncertainty": {
    "method": "not_available",
    "lower_bound": null,
    "upper_bound": null
  },
  "input_data_references": [],
  "generated_at": "2026-12-17T08:00:00Z"
}

Predictions must preserve model version and input references.

Do not fabricate uncertainty intervals.

## 6. Evidence schema

{
  "evidence_id": "evidence_001",
  "evidence_type": "meteorological_observation",
  "source": "ERA5",
  "description": "Observed or modelled atmospheric condition",
  "timestamp_start": "2026-12-15T00:00:00Z",
  "timestamp_end": "2026-12-16T00:00:00Z",
  "geographic_scope": {},
  "observation_ids": [],
  "trajectory_ids": [],
  "interpretation": "Evidence interpretation",
  "quality": "valid",
  "limitations": []
}

Evidence must reference the underlying observations or model outputs.

Interpretation must remain separate from raw measurements.

## 7. Hypothesis schema

{
  "hypothesis_id": "hyp_001",
  "name": "Regional pollutant transport",
  "status": "inconclusive",
  "confidence": null,
  "supporting_evidence_ids": [],
  "contradictory_evidence_ids": [],
  "missing_evidence": [],
  "reasoning": "",
  "limitations": []
}

Allowed statuses:
- supported
- partially_supported
- unsupported
- inconclusive

Confidence may be null if the system has no calibrated confidence estimate.

Do not confuse an LLM-generated confidence score with a statistically calibrated probability.

## 8. Investigation report schema

{
  "investigation_id": "inv_001",
  "episode_id": "episode_001",
  "summary": "",
  "observed_conditions": [],
  "hypotheses": [],
  "supporting_evidence": [],
  "contradictory_evidence": [],
  "uncertainties": [],
  "limitations": [],
  "data_sources": [],
  "generated_at": "2026-12-17T10:00:00Z"
}

Reports must distinguish:
1. Direct observations
2. Numerical model outputs
3. Hypotheses
4. Interpretations
5. Unresolved questions

## 9. Data quality statuses

Initial standard statuses:

- valid
- missing
- suspect
- invalid
- unverified

The preprocessing pipeline must preserve original quality information.

Any imputation must be documented and identifiable.

## 10. Data ownership

Kawshik:
- Data ingestion
- Source adapters
- Data validation
- Preprocessing
- Feature engineering
- Dataset provenance

Vaishnav:
- Model input requirements
- Feature selection
- Experimental dataset preparation
- Model evaluation
- Scientific validation

Gautam:
- Evidence references
- Agent input/output structures
- Hypothesis and report integration

## 11. Important implementation constraints

- Do not invent unavailable dataset fields.
- Validate actual source formats before implementing adapters.
- Preserve original observations separately from transformed data.
- Use documented unit conversions.
- Avoid temporal and spatial data leakage.
- Keep large raw datasets out of Git.
- Record processing and model versions.
- Use consistent UTC timestamps.
- Validate all schema changes with the other owners.

## 12. Implementation status

This is the initial canonical schema.

Field availability, source-specific metadata and final data types must be validated against actual CPCB, ERA5, FIRMS, Sentinel-5P and trajectory datasets before production implementation.
'@ | Set-Content .\docs\DATA_SCHEMA.md -Encoding UTF8
