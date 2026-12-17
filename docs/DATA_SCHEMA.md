# AeroTrace Data Schema

- **Version:** 1.1
- **Status:** Approved development contract
- **Last updated:** 2026-12-17
- **Project coordinator:** Vaishnav Sunil Nair
- **Primary owners:** Vaishnav Sunil Nair (data engineering) and Gautam P M (ML/evaluation)
- **Agent integration:** Kawshik Anand

> Schema examples use placeholder values for illustration only. They are not real observations, measurements, or model outputs.

## 1. Core principles

Every environmental observation must preserve:
- Source and provider identity
- Source station identifier and canonical station identifier
- Measurement timestamp and timestamp semantics
- Geographic location, where applicable
- Variable name
- Original value and original unit
- Canonical value and canonical unit
- Averaging duration
- Quality information and flags
- Processing, ingestion, and provenance metadata

Never silently replace missing values with zero.

Never treat satellite column measurements as direct surface measurements.

Never treat fire detections or atmospheric trajectories alone as proof of pollution causation.

All timestamps must be stored in UTC; source-local timestamps and timezone metadata must be preserved separately.

Use WGS84 coordinates.

Separate direct observations, numerical model outputs, interpretations, hypotheses, and unresolved questions.

## 2. Canonical environmental observation

Conceptual structure:

```json
{
  "observation_id": "obs_001",
  "source": "CPCB",
  "provider": "OpenAQ",
  "source_station_id": "location_001",
  "station_id": "station_001",
  "timestamp": "2026-12-17T08:00:00Z",
  "timestamp_semantics": "period_end",
  "location": {
    "latitude": 28.6139,
    "longitude": 77.2090
  },
  "variable": "PM2.5",
  "value": 185.4,
  "unit": "ug/m3",
  "original_value": 185.4,
  "original_unit": "ug/m3",
  "averaging_duration_seconds": 3600,
  "quality": {
    "status": "valid",
    "flags": [],
    "source_quality_flags": []
  },
  "provenance": {
    "dataset": "source_dataset_name",
    "source_record_id": "source_record_001",
    "ingestion_run_id": "ingest_001",
    "retrieved_at": "2026-12-17T09:00:00Z",
    "processing_version": "1.1",
    "source_url": "https://example.invalid/source",
    "licence": "recorded_in_manifest"
  }
}
```

Field requirements:
- `observation_id`: unique canonical observation identifier.
- `source`: originating network or agency (for example CPCB).
- `provider`: access or intermediate provider (for example OpenAQ); may equal `source` for direct retrieval.
- `source_station_id`: station identifier as issued by the source or provider.
- `station_id`: canonical AeroTrace station identifier; station ID and location are required when applicable to the source.
- `timestamp`: observation timestamp in UTC ISO 8601 with `Z`.
- `timestamp_semantics`: one of `instantaneous`, `period_start`, `period_end`, `period_mean`, or `unknown`; must not be assumed when source documentation is ambiguous.
- `original_value` and `original_unit`: value and unit exactly as retrieved before any conversion; retain full available precision. If the source omits a unit, set `original_unit` to `null`, apply `unit_missing`, and mark the record appropriately.
- `value` and `unit`: canonical value and unit after documented conversion. If no conversion is applied, they equal the original values.
- `averaging_duration_seconds`: duration of the averaging interval in seconds, or `null` for instantaneous/unknown averaging. Do not assume all sources or records are hourly.
- `quality`: required quality object using the status and flag taxonomy in Section 10; preserve original source flags in `source_quality_flags`.
- `provenance`: required provenance object including dataset name, `source_record_id` (source identifier or deterministic composite, or `null` only for a missing expected source record), `ingestion_run_id`, `retrieved_at`, `processing_version`, `source_url` when available, and licence/attribution reference.

Required fields:
- `observation_id`
- `source`
- `provider`
- `source_station_id` where the source provides one, otherwise `null` with metadata
- `timestamp`
- `timestamp_semantics`
- `variable`
- `value`
- `unit`
- `original_value`
- `original_unit`
- `averaging_duration_seconds`
- `quality`
- `provenance` (including `source_record_id` and `ingestion_run_id`)

Values may be `null` only when the schema explicitly represents a missing observation. Missing data must never be interpreted as zero. Missing expected source records and received records with null measurements are distinct conditions and must be represented without zero-filling; see Section 10.1.

## 3. Supported initial observation categories

### 3.1 Ground-level air quality

Examples:
- PM2.5
- PM10
- NO2
- SO2
- CO
- O3

Units must be retained from the source and normalised only through documented conversion.

Do not assume all sources use identical units or averaging intervals.

### 3.2 Meteorological observations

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

Source metadata and original units must be retained. Reanalysis fields such as ERA5 are model/reanalysis outputs, not direct station observations, and must be labelled as such.

### 3.3 Satellite observations

Satellite data must preserve:
- Instrument or product identity
- Pollutant or measured quantity
- Observation timestamp
- Geographic footprint or grid information
- Units
- Quality flags and applied quality filters
- Retrieval or product metadata
- Original value/unit and source record identifier where applicable
- Provenance and licence/attribution

Satellite atmospheric column measurements must remain distinct from surface concentration observations. Sentinel-5P is optional context evidence only and must not be used as surface PM2.5 or as direct confirmation of surface pollution exposure.

### 3.4 Fire detections

Fire observations should preserve:
- Detection ID and source record identifier
- Satellite instrument and product
- Detection timestamp
- Latitude and longitude
- Confidence or quality indicator
- Fire radiative power, when available
- Source product and provenance
- Ingestion/run identifier and retrieval timestamp

A fire detection is potential supporting evidence, not proof of a pollution source. Fire detections alone must not be used to claim causation.

### 3.5 Atmospheric trajectories

Trajectory records should preserve complete model configuration and provenance. HYSPLIT is conditional on approved access; if access is unavailable, no trajectory record should be invented. Absence of trajectory evidence must be reported explicitly as missing or inconclusive.

```json
{
  "trajectory_id": "traj_001",
  "model": {
    "name": "NOAA HYSPLIT",
    "version": "documented_or_unknown"
  },
  "direction": "backward",
  "start": {
    "station_id": "station_001",
    "latitude": 28.6139,
    "longitude": 77.2090,
    "start_time": "2026-12-16T06:00:00Z",
    "height_agl_m": 500,
    "height_reference": "AGL"
  },
  "duration_hours": 72,
  "output_interval_minutes": 60,
  "vertical_motion_method": "documented_model_option",
  "meteorology": {
    "dataset": "GDAS1",
    "source": "NOAA ARL",
    "spatial_resolution": "1 degree",
    "temporal_resolution": "3 hourly",
    "archive_or_forecast": "archive",
    "model_run_time": null
  },
  "configuration": {
    "control_file": "immutable reference or inline CONTROL contents",
    "setup_cfg": "immutable reference or inline SETUP.CFG contents",
    "options": {}
  },
  "request": {
    "method": "READY Web API",
    "endpoint": "https://apps.arl.noaa.gov/ready2/api/v1/traj",
    "api_version": "documented_version",
    "request_id": "request_001",
    "submitted_at": "2026-12-16T07:00:00Z",
    "completed_at": "2026-12-16T07:05:00Z"
  },
  "provenance": {
    "ingestion_run_id": "traj_run_001",
    "retrieved_at": "2026-12-16T07:10:00Z",
    "processing_version": "1.1",
    "use_agreement": "NOAA HYSPLIT Use Agreement",
    "raw_artifacts": [
      {
        "name": "tdump",
        "storage_ref": "storage_reference",
        "checksum_sha256": "checksum_placeholder"
      }
    ]
  },
  "points": [
    {
      "timestamp": "2026-12-16T06:00:00Z",
      "latitude": 28.6139,
      "longitude": 77.2090,
      "height_agl_m": 500,
      "pressure_hpa": null
    }
  ],
  "limitations": [
    "Modelled trajectory, not direct observation of pollutant transport."
  ]
}
```

Trajectory field requirements:
- `model.name` and `model.version` where reported by the model/API.
- `direction`: `forward` or `backward`.
- `start`: station ID when applicable, start coordinates, start timestamp, start height, and height reference (`AGL`, `MSL`, or `unknown`).
- `duration_hours`, `output_interval_minutes`, and `vertical_motion_method`.
- `meteorology`: dataset name, source, spatial and temporal resolution, archive vs forecast designation, and model run time when available.
- `configuration`: actual CONTROL and SETUP.CFG contents or immutable references, plus relevant model options.
- `request` and `provenance`: request metadata, retrieval timestamp, ingestion/run ID, processing version, applicable use agreement, and raw output artefact references/checksums.
- `points`: time-indexed trajectory coordinates with timestamps and height/pressure information when available.
- `limitations`: explicit statement that the trajectory is modelled and depends on configuration and meteorological input.

A trajectory represents modelled atmospheric movement, not direct observation of pollutant origin.

## 4. Pollution episode schema

```json
{
  "episode_id": "episode_001",
  "region": "Delhi-NCR",
  "start_time": "2026-12-15T00:00:00Z",
  "end_time": "2026-12-17T00:00:00Z",
  "pollutant": "PM2.5",
  "affected_station_ids": [],
  "detection_method": {
    "name": "documented_method",
    "version": "1.0",
    "threshold_value": 60,
    "threshold_unit": "ug/m3",
    "averaging_duration_seconds": 86400,
    "minimum_affected_stations": 2,
    "minimum_completeness": 0.75,
    "description": "Documented pre-registered detection rule"
  },
  "severity": null,
  "severity_metrics": {
    "duration_hours": null,
    "peak_value": null,
    "mean_exceedance": null,
    "spatial_extent_stations": null
  },
  "observation_ids": [],
  "data_coverage": {},
  "data_freshness": {},
  "metadata": {}
}
```

Episode detection method, thresholds, averaging duration, minimum station count, and completeness criteria must be documented before evaluation. Do not assign arbitrary severity labels without a defined methodology; if no severity methodology exists, `severity` must be `null`. Report reproducible severity metrics instead of relying on opaque labels.

## 5. Model prediction schema

```json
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
```

Predictions must preserve model version and input references.

Do not fabricate uncertainty intervals.

## 6. Evidence schema

```json
{
  "evidence_id": "evidence_001",
  "evidence_type": "meteorological_observation",
  "source": "ERA5",
  "description": "Observed or modelled atmospheric condition",
  "timestamp_start": "2026-12-15T00:00:00Z",
  "timestamp_end": "2026-12-16T00:00:00Z",
  "geographic_scope": {
    "type": "bounding_box",
    "west": 76.5,
    "south": 28.0,
    "east": 78.0,
    "north": 29.0
  },
  "observation_ids": [],
  "trajectory_ids": [],
  "fire_detection_ids": [],
  "satellite_product_ids": [],
  "model_run_ids": ["model_run_001"],
  "structured_values": [
    {
      "field": "mean_wind_speed",
      "value": 1.2,
      "unit": "m/s",
      "computation_method": "episode_mean",
      "computation_version": "1.1",
      "time_interval": {
        "start_time": "2026-12-15T00:00:00Z",
        "end_time": "2026-12-16T00:00:00Z"
      },
      "source_observation_ids": [],
      "source_model_run_ids": ["model_run_001"],
      "source_trajectory_ids": [],
      "source_fire_detection_ids": [],
      "source_satellite_product_ids": []
    }
  ],
  "interpretation": "Evidence interpretation",
  "quality": {
    "status": "valid",
    "flags": []
  },
  "limitations": [],
  "claim_ids": ["claim_001"],
  "provenance": {
    "tool_name": "get_meteorology",
    "tool_version": "1.1",
    "computed_at": "2026-12-17T09:30:00Z",
    "ingestion_run_id": "ingest_001",
    "processing_version": "1.1"
  }
}
```

Evidence must reference the underlying observations, trajectories, fire detections, satellite products, or model runs. `structured_values` contains tool-computed values and must remain separate from `interpretation`.

`structured_values` is an array of computed-value objects. Each object represents one computed numeric value and must include:
- `field`: field name used to reference the value.
- `value`: numeric computed value.
- `unit`: unit for the value; use `null` only if the value is unitless or the unit is unavailable and explicitly flagged as missing.
- `computation_method` and `computation_version`: deterministic method/tool name and version used to compute the value.
- `time_interval`: `{ "start_time": "...", "end_time": "..." }` in UTC ISO 8601 with `Z`; use `null` bounds only when the computation is not time-bounded and document that limitation.
- Source references: `source_observation_ids`, `source_model_run_ids`, `source_trajectory_ids`, `source_fire_detection_ids`, and `source_satellite_product_ids` (arrays; empty when not applicable). At least one source reference is required for every computed value.

`claim_ids` provides the evidence-to-claim link. The relationship must be bidirectional: every claim referencing an evidence ID must appear in that evidence record's `claim_ids`, and vice versa.

Interpretation must remain separate from raw measurements.

## 7. Claim and verification schema

Every narrative finding or report statement must be represented as a verifiable claim with evidence references and verification metadata.

```json
{
  "claim_id": "claim_001",
  "text": "Supported narrative claim.",
  "claim_type": "model_diagnostic",
  "hypothesis_id": "hyp_001",
  "relation_to_hypothesis": "supporting",
  "evidence_ids": ["evidence_001"],
  "numeric_facts": [
    {
      "value": 1.2,
      "unit": "m/s",
      "evidence_id": "evidence_001",
      "field": "mean_wind_speed"
    }
  ],
  "verification": {
    "status": "verified",
    "verifier_version": "1.1",
    "checked_at": "2026-12-17T10:05:00Z",
    "checks": {
      "references_exist": true,
      "numeric_fidelity": true,
      "time_scope_aligned": true,
      "evidence_type_valid": true,
      "outcome_rule_consistent": true,
      "contradictory_evidence_complete": true,
      "language_guardrails": true,
      "provenance_complete": true
    },
    "violations": [],
    "repair_attempts": 0
  }
}
```

Allowed `claim_type` values:
- `observation`
- `model_diagnostic`
- `interpretation`
- `hypothesis_assessment`

Allowed `relation_to_hypothesis` values:
- `supporting`
- `contradictory`
- `context`
- `none`

Allowed verification status values:
- `verified`
- `failed`
- `not_verified`

Verification rules:
- Every `claim.evidence_ids` entry must exist; every cited evidence record must reference the claim in its `claim_ids`.
- Every numeric fact in `numeric_facts` must match a `structured_values` entry in the referenced evidence by `field` and `value`, with compatible units and aligned `time_interval`.
- Verification metadata is required before a claim may be published in findings or reports.
- Failed or unverified claims must be rejected or withheld, not presented as verified findings.
- Language guardrails must block unsupported causal claims or phrases such as "proves", "caused by", "source is", or "confirmed" when evidence does not support them.
- Verification checks include reference existence, numeric fidelity, time/scope alignment, evidence-type validity, outcome-rule consistency, contradictory evidence completeness, language guardrails, and provenance completeness.

## 8. Hypothesis schema

```json
{
  "hypothesis_id": "hyp_001",
  "name": "Regional pollutant transport",
  "outcome": "inconclusive",
  "confidence": null,
  "confidence_calibration": null,
  "evidence_strength": "low",
  "evidence_strength_methodology": "heuristic_rubric_v1",
  "evidence_strength_rationale": "Critical trajectory evidence is unavailable.",
  "supporting_evidence_ids": [],
  "contradictory_evidence_ids": [],
  "claim_ids": [],
  "missing_evidence": [],
  "reasoning": "",
  "limitations": []
}
```

Allowed outcome values:
- `supported`
- `partially_supported`
- `unsupported`
- `inconclusive`

Outcomes are separate from workflow status. A completed investigation may contain inconclusive hypotheses.

### 8.1 Confidence

- `confidence` may be `null` when no calibrated estimate exists.
- `confidence` must be `null` unless generated by a documented statistical calibration procedure.
- Do not confuse an LLM-generated confidence score with a statistically calibrated probability.
- For version 1.1 implementations, `confidence` must be `null`.
- If a calibrated confidence is ever reported, `confidence_calibration` must document the calibration method, dataset, validation metric, and version.

### 8.2 Evidence strength methodology

`evidence_strength` is a qualitative ordinal assessment, not a probability:
- `high`
- `moderate`
- `low`

It must be assigned using a deterministic heuristic rubric recorded in `evidence_strength_methodology` (for example `heuristic_rubric_v1`) and explained in `evidence_strength_rationale`. The rubric considers:
1. Relevance and quality of usable evidence (valid observations versus suspect, missing, or indirect evidence).
2. Independence and diversity of evidence sources (for example ground observations, meteorology, fire detections, trajectories).
3. Presence and weight of contradictory evidence.
4. Completeness of critical evidence required to evaluate the hypothesis.

Initial qualitative rules (not numerical scoring thresholds):
- `high`: multiple independent, quality-valid lines of evidence directly address the hypothesis; critical evidence is complete; no material contradictory evidence is present.
- `moderate`: at least one direct, quality-valid line of evidence plus supporting context; minor gaps or some contradictory evidence that does not overturn the assessment.
- `low`: sparse, indirect, or suspect evidence; material evidence gaps or material contradictory evidence.

`heuristic_rubric_v1` is a placeholder identifier and must be operationally defined and reviewed by the team before implementation. Operational definition must specify deterministic decision rules and edge-case handling. No numerical scoring thresholds are defined in this document, and implementations must not invent numerical cutoffs or treat the qualitative rules above as an approved scoring formula before team review.

The rubric must not be presented as a statistical probability and must not be replaced by an LLM-invented decimal score.

## 9. Investigation report schema

```json
{
  "investigation_id": "inv_001",
  "episode_id": "episode_001",
  "status": "completed",
  "summary": "",
  "observed_conditions": [],
  "hypotheses": [],
  "supporting_evidence": [],
  "contradictory_evidence": [],
  "claims": [],
  "uncertainties": [],
  "limitations": [],
  "data_sources": [],
  "data_coverage": {},
  "data_freshness": {},
  "verification": {
    "status": "passed",
    "verifier_version": "1.1",
    "checked_at": "2026-12-17T10:30:00Z",
    "rejected_claim_ids": []
  },
  "generated_at": "2026-12-17T10:30:00Z"
}
```

Report `status` is the workflow status; hypothesis `outcome` values are reported within hypotheses.

Within reports, `supporting_evidence` and `contradictory_evidence` are arrays of canonical `evidence_id` strings (references), not complete evidence objects. The complete canonical evidence records remain in the investigation results `evidence` collection and are not duplicated inside these report fields. Every such reference must resolve to a canonical evidence record in the investigation results; hypothesis-level links remain in `supporting_evidence_ids` and `contradictory_evidence_ids`.

Reports must distinguish:
1. Direct observations
2. Numerical model outputs
3. Hypotheses
4. Interpretations
5. Unresolved questions

Reports must preserve evidence and claim references, verification metadata, coverage/freshness metadata, uncertainties, limitations, and source attribution.

## 10. Data quality statuses and flag taxonomy

### 10.1 Quality status

`quality.status` is the overall classification of an observation:
- `valid`: passed validation and is usable; non-blocking informational flags (such as `unit_converted`) may still be recorded.
- `missing`: no usable measurement was obtained; either the expected source record is absent or a received record has a null measurement. Missing data must never be zero-filled.
- `suspect`: value present but flagged for caution; usable only when the analysis methodology explicitly permits it and carries the flags.
- `invalid`: failed validation; must be excluded from scientific calculations. Original value may be retained for audit.
- `unverified`: ingested but not yet validated; must not be treated as validated evidence.

`quality.status` is authoritative for usability; `quality.flags` provides standardized reason codes.

#### Missing-data semantics

A missing expected source record is not the same condition as a received record with a null measurement, and both must be represented distinctly without zero-filling:
- **Missing expected source record** (`missing_source_record`): no source record was received for an expected station/time/variable. Represent it as an explicit missing observation placeholder with `value: null`, `original_value: null`, `quality.status: "missing"`, `"missing_source_record"` in `quality.flags`, and `provenance.source_record_id: null` (no source record exists). `timestamp` is the expected observation timestamp, and unit metadata may be populated from the documented expected unit or set to `null` with `unit_missing` when unavailable.
- **Received record with a null measurement** (`missing_value`): the source record exists but its measurement is null. Preserve its record metadata, including `provenance.source_record_id`, `timestamp`, and source flags, and set `value: null`, `original_value: null`, `quality.status: "missing"`, and `"missing_value"` in `quality.flags`.

Both conditions remain `null` in observation values and are counted as missing records in coverage metadata; neither may be replaced with numeric zero or silently dropped from completeness reporting.

### 10.2 Standard quality flags

| Flag | Meaning |
|---|---|
| `missing_source_record` | Expected source record is absent; no measurement value was received. See Section 10.1. |
| `missing_value` | Source record was received but its measurement value is null. Preserve record identifiers; see Section 10.1. |
| `negative_value` | Negative value for a variable where negative values are not physically meaningful. |
| `impossible_value` | Value is physically impossible for the variable or unit. |
| `out_of_range` | Value falls outside the configured plausible range. |
| `repeated_value` | Identical consecutive readings suggest a flatline or stuck sensor. |
| `duplicate_record` | Same source record/station/time/variable appears more than once. |
| `incomplete_averaging_window` | Fewer samples than required for the stated averaging duration. |
| `timestamp_ambiguous` | Timestamp cannot be unambiguously converted to UTC. |
| `timestamp_out_of_order` | Timestamp is duplicated, out of sequence, or inconsistent with source order. |
| `unit_missing` | Original unit is absent or unknown. |
| `unit_inconsistent` | Unit conflicts with variable or source metadata. |
| `unit_converted` | Canonical unit conversion was applied and documented; informational. |
| `below_detection_limit` | Reported value is below the detection limit; flag as left-censored. |
| `above_measurement_range` | Reported value is above the instrument's measurement range or saturation. |
| `station_metadata_mismatch` | Coordinates or station metadata conflict across sources. |
| `source_flagged` | Original source/provider flagged the record as suspect or abnormal. Preserve original details in `source_quality_flags`. |

The preprocessing pipeline must preserve original quality information. Any imputation must be documented and identifiable. Missing values must not be silently imputed or zero-filled.

## 11. Data ownership

Vaishnav:
- Data ingestion
- Source adapters
- Data validation
- Preprocessing
- Feature engineering
- Dataset provenance
- Canonical datasets and manifests

Kawshik:
- Evidence references
- Agent input/output structures
- Evidence verification
- Hypothesis and report integration

Gautam:
- Model input requirements
- Feature selection
- Experimental dataset preparation
- Model evaluation
- Scientific validation

## 12. Important implementation constraints

- Do not invent unavailable dataset fields.
- Validate actual source formats before implementing adapters.
- Preserve original observations separately from transformed data.
- Use documented unit conversions.
- Avoid temporal and spatial data leakage.
- Keep large raw datasets out of Git.
- Record processing and model versions.
- Use consistent UTC timestamps.
- Validate all schema changes with the other owners.
- Do not claim causation from correlation, fire detections, trajectories, or satellite columns.
- Keep confidence `null` unless statistically calibrated; use the qualitative `evidence_strength` methodology otherwise.
- Preserve complete trajectory configuration and provenance, or mark trajectory evidence unavailable; never fabricate trajectories.
- Never treat satellite columns as surface PM2.5 measurements.
- Follow the sample data policy in `data/sample/README.md`; synthetic fixtures must be labelled and never presented as real observations.

## 13. Implementation status

This is version 1.1 of the canonical schema.

Field availability, source-specific metadata and final data types must be validated against actual CPCB/OpenAQ, ERA5, FIRMS, optional Sentinel-5P and conditional HYSPLIT datasets before production implementation.

## Change log

- **1.1 (2026-12-17):** Added original value/unit, averaging duration, source record identifier, provider and source station identifiers, ingestion/run identifier, complete trajectory configuration/provenance, evidence-to-claim references and verification metadata, quality flag taxonomy, qualitative evidence strength methodology, and explicit confidence calibration rules; renamed hypothesis status to outcome; updated episode detection metadata and data policy constraints; removed malformed shell wrapper text.
- **1.0:** Initial canonical schema.
