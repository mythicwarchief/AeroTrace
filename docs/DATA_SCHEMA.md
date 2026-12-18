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
- `aggregation`: optional explicit source aggregation label (`"hourly"` for OpenAQ `/hours` hourly aggregates, `"raw"` for individual OpenAQ `/measurements` records, or `null` when unknown/not applicable). It complements `timestamp_semantics="period_end"` and `averaging_duration_seconds`; it does not replace them.
- `quality`: required quality object using the status and flag taxonomy in Section 10; preserve original source flags in `source_quality_flags`.
- `provenance`: required provenance object including dataset name, `source_record_id` (source identifier or deterministic composite, or `null` only for a missing expected source record), `ingestion_run_id`, `retrieved_at`, `processing_version`, `source_url` when available, and licence/attribution reference.
- Optional `source_coverage` and `source_summary`: verbatim source aggregate coverage and summary objects when supplied (for example OpenAQ `/hours` expected/observed counts and summary statistics). They are audit metadata for an aggregate value, not individual raw measurements; canonical `quality` still uses the derived coverage percentage. Both are `null` when the source does not supply them. For OpenAQ hourly aggregates, canonical `value` is the API record's `value` field; `source_summary.avg` is retained verbatim only in `source_summary` and is not substituted for `value` even when the two differ slightly. `source_coverage` bounds (such as `datetimeTo.utc`) can end before the nominal hourly period end when upstream coverage describes only the sub-period actually averaged; preserve those bounds verbatim and do not rewrite the observation timestamp or coverage bounds.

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

## 14. Atmospheric integration and deterministic analysis (implemented in Task 02)

This section documents the schemas implemented for the atmospheric data-integration milestone. They extend the canonical model in Sections 2–6 without collapsing direct observations, reanalysis, derived metrics and interpretation into a single value type.

### 14.1 Meteorological reanalysis (ERA5)

`MeteorologicalObservation` represents one reanalysis value for one variable, one grid cell and one UTC hour:

```json
{
  "meteorological_observation_id": "met_001",
  "data_nature": "reanalysed",
  "dataset": "reanalysis-era5-single-levels",
  "provider": "Copernicus CDS / ERA5",
  "variable": "wind_u_10m",
  "source_variable_name": "10m_u_component_of_wind",
  "timestamp": "2026-12-15T00:00:00Z",
  "timestamp_semantics": "instantaneous",
  "source_timestamp_numeric": 1765756800.0,
  "source_time_units": "seconds since 1970-01-01 00:00:00",
  "grid_cell": {
    "grid_cell_id": "grid_28.500_77.000",
    "latitude": 28.5,
    "longitude": 77.0,
    "resolution_degrees": 0.25
  },
  "value": 2.1,
  "unit": "m/s",
  "original_value": 2.1,
  "original_unit": "m s**-1",
  "averaging_duration_seconds": null,
  "quality": {"status": "valid", "flags": [], "source_quality_flags": []},
  "provenance": {
    "dataset": "reanalysis-era5-single-levels",
    "source_record_id": null,
    "ingestion_run_id": "era5_run_001",
    "retrieved_at": "2026-12-17T09:00:00Z",
    "processing_version": "1.1",
    "source_url": null,
    "licence": "Copernicus licence recorded in run manifest"
  }
}
```

- `data_nature` is always `reanalysed`. ERA5 is a model/data-assimilation product, not a direct ground-station measurement, and must never be presented as an observation of a specific monitor.
- Canonical variables are `wind_u_10m` (m/s), `wind_v_10m` (m/s), `temperature_2m` (K), `boundary_layer_height` (m) and `surface_pressure` (Pa). Source variable names and original units are retained separately.
- NetCDF fill values and absent variables are preserved as `null`/missing with warnings. No value is invented, interpolated or zero-filled.
- `MeteorologicalObservationStoreFile` stores the standardised output of one ingestion run: `run_id`, `dataset`, `product_type`, `region`, `bbox`, `requested_start`, `requested_end`, `retrieved_at`, `data_nature`, `grid_resolution_degrees`, `latitudes`, `longitudes`, `variables`, `units`, `source_metadata`, `warnings`, `coverage` and `observations`.
- Raw ERA5 files are written under `data/raw/era5/<run_id>/`; standardised stores under `data/processed/era5/`; run manifests under `data/metadata/era5/runs/`.
- A previously downloaded ERA5 NetCDF file can be ingested offline with `ERA5Ingestion.ingest(..., local_file=path)` or the CLI `--era5-file PATH`. In that mode no CDS client is called, the file is copied into the normal raw run directory after NetCDF readability validation, and the manifest and store `source_metadata.acquisition` record `acquisition_mode: "local_file"`, original filename, size, SHA-256, file modification time and local processing time. The full local path is not stored; `retrieved_at` is explicitly labelled as local processing time rather than the original CDS download time.

### 14.2 Fire detections (NASA FIRMS)

`FireDetection` represents one satellite-detected thermal anomaly:

```json
{
  "fire_detection_id": "fire_001",
  "data_nature": "observed",
  "source": "NASA FIRMS",
  "provider": "NASA FIRMS",
  "product": "VIIRS_SNPP_NRT",
  "satellite": "N",
  "instrument": "VIIRS",
  "timestamp": "2026-12-15T06:42:00Z",
  "timestamp_semantics": "instantaneous",
  "source_acquisition_date": "2026-12-15",
  "source_acquisition_time": "0642",
  "source_timestamp_text": "2026-12-15 0642",
  "source_timestamp_timezone": "UTC",
  "location": {"latitude": 28.71, "longitude": 77.12},
  "confidence_raw": "nominal",
  "confidence_numeric": null,
  "confidence_category": "nominal",
  "fire_radiative_power_mw": 12.4,
  "brightness_temperature_k": 331.2,
  "daynight": "D",
  "scan": 0.39,
  "track": 0.36,
  "units": {"fire_radiative_power_mw": "MW", "brightness_temperature_k": "K"},
  "source_fields": {"acq_date": "2026-12-15", "acq_time": "0642"},
  "quality": {"status": "valid", "flags": [], "source_quality_flags": []},
  "provenance": {
    "dataset": "nasa-firms-viirs_snpp_nrt",
    "source_record_id": "VIIRS_SNPP_NRT:2026-12-15:0642:28.7100:77.1200:N:VIIRS",
    "ingestion_run_id": "firms_run_001",
    "retrieved_at": "2026-12-17T09:00:00Z",
    "processing_version": "1.1",
    "source_url": "https://firms.modaps.eosdis.nasa.gov/api/area/",
    "licence": "NASA FIRMS data use policy/attribution (recorded_in_manifest)",
    "source_parameter_name": "VIIRS_SNPP_NRT"
  }
}
```

- MODIS numeric confidence and VIIRS categorical confidence are preserved as supplied. No project-specific confidence cut-offs are invented.
- Source acquisition date/time text, latitude/longitude, FRP, brightness temperature and source fields are retained. The FIRMS map key is never written to stores, manifests, raw responses or error messages.
- A detection is evidence of a thermal anomaly only. It is not proof that the fire contributed to surface PM2.5 at any station, and overlap/proximity metrics do not establish causation.
- Raw FIRMS responses are written under `data/raw/firms/<run_id>/`; normalised detections are merged into `data/processed/firms/detections.json`; run manifests are under `data/metadata/firms/runs/`.
- Empty or no-data API responses produce zero detections with explicit warnings, not a claim that no fires occurred outside the queried product/time/area coverage.

### 14.3 Structured investigation dataset

`InvestigationDataset` is the reproducible input to deterministic analysis:

- Identity and scope: `dataset_id`, `region`, `bbox`, `start_time`, `end_time`, `generated_at`.
- Sources: `sources_requested`, `source_status` (`available`, `unavailable`, `not_requested`, `failed`), `source_notes`, `ingestion_run_ids`, `station_ids`.
- Records: `air_quality_observations` (canonical `Observation`), `meteorological_observations`, `fire_detections`.
- Coverage and freshness: `coverage` keyed by `openaq_pm25`, `era5`, `firms`; `data_freshness`.
- Alignment: one `TemporalAlignmentSlot` per UTC hour in the window with explicit valid/invalid counts, ERA5 expected/observed grid-cell counts and fire detection IDs. Empty lists and zero counts mean absent data, never zero concentrations.
- `provenance` and `limitations` describe how the dataset was assembled and what it cannot support.

All records are filtered to the requested UTC window and WGS84 bounding box. Duplicate IDs across stores are de-duplicated. Unsupported source names and empty source lists are rejected rather than silently ignored. Missing sources remain missing and are reported in `source_status` and coverage.

PM2.5 coverage is counted at station-hour level: a station-hour is observed only when a quality-`valid` record with a non-null value exists. A station-hour with a record present but unusable (for example suspect, invalid or null value) is `quality_rejected`; a station-hour with no record is `source_missing`. `DataCoverage.gaps` is a regional hourly summary: contiguous UTC hours with the same reason are grouped, `missing_records` counts the missing station-hours in that interval, and gap intervals with different reasons may overlap on the same hour when stations differ. Across gaps, `sum(missing_records)` reconciles with `DataCoverage.missing_records`, and `expected_records = observed_records + missing_records` and `completeness = observed_records / expected_records` whenever expected count is known.

### 14.4 Deterministic analysis result

`AnalysisResult` contains `analysis_id`, `dataset_id`, `region`, `bbox`, `start_time`, `end_time`, `generated_at`, `analysis_version`, `source_references`, `metrics`, `episodes`, `evidence`, `hypothesis_evidence_summaries`, `data_coverage`, `data_freshness`, `limitations` and `provenance`.

Every `AnalysisMetric` includes:

- `metric_id`, `metric_name`, `value` (scalar or `null`) and `unit`;
- `time_window` and `spatial_scope`;
- `input_references` (observation, meteorological, fire or metadata IDs actually used);
- `calculation_method` and `method_version`;
- `missing_data_limitations`;
- `provenance` (tool name/version, computation time, parameters, source datasets, ingestion run IDs);
- `evidence_id` linking to an `EvidenceRecord`, optional `series` and `details`.

A missing value is `null` with a missing-data limitation. Non-finite values are rejected or reported as missing; they are never replaced with zero.

Implemented metric names:

| Group | Metric names |
| --- | --- |
| PM2.5 completeness and episodes | `pm25_data_completeness`, `pm25_screening_episode`, `pm25_episode_count` |
| PM2.5 trends | `pm25_regional_linear_trend`, `pm25_regional_mean_hourly`, `station_pm25_linear_trend` |
| ERA5 completeness and wind | `era5_data_completeness`, `era5_mean_wind_speed`, `era5_mean_wind_direction` |
| Boundary layer and stagnation | `boundary_layer_height_mean`, `boundary_layer_height_min`, `boundary_layer_height_max`, `ventilation_coefficient_mean`, `stagnation_low_wind_fraction`, `stagnation_shallow_boundary_layer_fraction`, `stagnation_cooccurrence_fraction` |
| Fire evidence | `fire_detection_count`, `fire_detection_nearest_station_distance_km`, `fire_detections_within_proximity_radius`, `fire_detection_episode_overlap_count`, `fire_detection_proximate_episode_overlap_count` |

Wind direction is reported in meteorological convention as `degrees_from_north` (direction the wind blows **from**), computed from ERA5 u/v components. Episode screening uses the documented configurable threshold; `severity` remains `null` and no regulatory compliance or calibrated probability is claimed.

`DetectedEpisode` records `start_time`, `end_time`, `duration_hours`, `threshold_value`, `threshold_unit`, `minimum_affected_stations`, `affected_station_ids`, `observation_ids`, `peak_hourly_station_count` and `evidence_id`. `severity` is always `null`.

`provenance.source_datasets` lists only sources that were both requested and locally available for the dataset (`source_status="available"`); sources that were not requested, unavailable or failed are omitted as contributing sources. Per-metric provenance continues to name the source dataset family appropriate to each metric. Limitations and conditional hypothesis rationales explicitly distinguish `not_requested`, `unavailable` and failed sources without implying observations or detections exist.

`HypothesisEvidenceSummary` currently reports `outcome="inconclusive"` with `confidence=null`, lists context evidence IDs and explicit `missing_evidence`, and never promotes simple co-occurrence, proximity or overlap into a supported causal claim. Rationale text is conditional on source availability: when ERA5 or FIRMS was not requested, unavailable or failed, the summary states that the corresponding influence cannot be evaluated from that evidence and does not imply fire detections exist. The `heuristic_rubric_v1` placeholder remains pending an operational definition and team review.

### 14.5 Configurable screening thresholds

Defaults are operational screening values, configurable through `AnalysisConfig`, the API request body or environment variables. They are not universal scientific thresholds:

| Parameter | Default | Rationale / limitation |
| --- | --- | --- |
| `pm25_episode_threshold_ugm3` | 60.0 | The CPCB 24-hour PM2.5 standard is reused only as a configurable hourly screening threshold, not as a compliance determination or severity label. |
| `min_affected_stations` | 1 | Minimum stations per hour for episode screening; configurable. |
| `low_wind_threshold_ms` | 2.0 | Operational low-wind screening parameter; not a universal scientific threshold. |
| `shallow_boundary_layer_threshold_m` | 500.0 | Operational shallow-boundary-layer screening parameter; not a universal scientific threshold. |
| `fire_proximity_radius_km` | 100.0 | Screening radius only; it is not a smoke-transport or dispersion model and does not establish source contribution. |

### 14.6 Storage layout

- Raw source responses: `data/raw/era5/<run_id>/`, `data/raw/firms/<run_id>/`.
- Standardised source stores: `data/processed/era5/`, `data/processed/firms/`.
- Investigation datasets: `data/processed/investigation_datasets/<dataset_id>.json`.
- Analysis results: `data/processed/analysis/<analysis_id>.json`.
- Run metadata: `data/metadata/era5/runs/`, `data/metadata/firms/runs/`, `data/metadata/investigation_datasets/`, `data/metadata/analysis/runs/`.

### 14.7 OpenAQ v3 sensor discovery and hourly aggregates

- Location discovery prefers the `sensors` array embedded in `GET /v3/locations/{location_id}` detail responses. The separate `GET /v3/locations/{location_id}/sensors` collection endpoint is used only as a fallback when embedded sensors are absent, empty or yield no usable sensor records; the fallback is recorded as a warning and in run counts.
- Measurement ingestion defaults to hourly aggregate retrieval via `GET /v3/sensors/{sensor_id}/hours` (`aggregation="hourly"`, provenance dataset `openaq-v3-hours`). The raw `/measurements` resource remains available to internal callers as `aggregation="raw"` (provenance dataset `openaq-v3-measurements`).
- `Observation.timestamp` for hourly aggregates is the UTC `period.datetimeTo` bound, with `timestamp_semantics="period_end"` and `averaging_duration_seconds` derived from the period bounds/interval. The `value` is the source hourly aggregate mean, not an individual raw measurement. Canonical `value` always remains the OpenAQ record's `value` field; `summary.avg` is retained verbatim in `source_summary` and is not substituted for `value` when they differ.
- Source coverage and summary objects are preserved verbatim in `source_coverage` and `source_summary`; derived coverage status is still applied through the existing quality flags. Source coverage bounds such as `datetimeTo.utc` may end before the nominal hourly period end when only a sub-period of the hour was averaged; they are preserved as supplied rather than rewritten to the period end.
- Measurement run manifests include additive structured `sensor_results` diagnostics with `sensor_id`, `source_sensor_id`, `station_id`, `status` (`observations_created`, `empty`, `no_valid_records`, `failed` or `station_missing`), `pages_fetched`, `records_fetched`, `observations_created`, `records_rejected`, `duplicates_skipped` and `error`. A successful HTTP response with zero records is recorded as `status="empty"` with `error=null` and does not fail the run; request failures are recorded as `status="failed"` with structured error details. Run counts include `sensors_with_observations`, `sensors_empty` and `sensors_no_valid_records`.
- Raw OpenAQ pages are saved under `data/raw/openaq/` (including `locations/`, `hours/` and fallback `sensors/` pages); run manifests are written under `data/metadata/openaq/runs/`.

## Change log

- **1.1 (2026-12-18, OpenAQ discovery and hourly aggregate additions):** Documented optional `source_coverage`/`source_summary` observation fields and OpenAQ v3 embedded-sensor discovery with `/hours` aggregate timestamp, provenance and storage semantics. Existing schema sections were extended additively.
- **1.1 (2026-12-17, Task 02 atmospheric integration additions):** Additively documented implemented ERA5 reanalysis, NASA FIRMS fire-detection, structured investigation dataset and deterministic analysis result schemas; listed implemented metric names, configurable screening thresholds with rationale and storage layout. No existing schema sections were removed or rewritten.
- **1.1 (2026-12-17):** Added original value/unit, averaging duration, source record identifier, provider and source station identifiers, ingestion/run identifier, complete trajectory configuration/provenance, evidence-to-claim references and verification metadata, quality flag taxonomy, qualitative evidence strength methodology, and explicit confidence calibration rules; renamed hypothesis status to outcome; updated episode detection metadata and data policy constraints; removed malformed shell wrapper text.
- **1.0:** Initial canonical schema.
