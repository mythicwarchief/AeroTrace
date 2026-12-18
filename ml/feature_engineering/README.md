# Feature Engineering

Primary owner: Vaishnav Sunil Nair (backend, data engineering and AWS integration).

This package contains reproducible environmental feature engineering and
deterministic forensic diagnostics derived from validated observations and
meteorological inputs.

## Implemented: deterministic forensic analysis (`analysis.py`)

`run_deterministic_analysis(dataset, config=..., analysis_id=..., generated_at=...)`
operates on the structured `InvestigationDataset` produced by
`ml/data_processing/investigation.py` and returns an `AnalysisResult` with
metrics, screening episodes, evidence records and inconclusive hypothesis
summaries. Results can be persisted via `save_analysis_result` and loaded via
`load_analysis_result`.

Implemented metric groups:

- PM2.5 completeness, screened episode detection/count, regional and per-station
  ordinary-least-squares linear trends and regional hourly means.
- ERA5 completeness, mean wind speed and meteorological wind direction
  (`degrees_from_north`, direction wind blows from, from u/v pairs),
  boundary-layer height mean/min/max, ventilation coefficient (wind speed ×
  BLH), and configurable low-wind/shallow-BLH/co-occurrence fractions.
- FIRMS detection count, nearest-station distance, detections within a
  configurable proximity radius, and temporal overlap with PM2.5 screening
  episodes (unconditional and proximity-restricted).

Every metric includes value and unit, time window, spatial scope, input
references, calculation method and version, missing-data limitations and
provenance; each links to an evidence record carrying structured derived values.
Missing inputs produce `null` values with missing-data evidence, never zeros.
Hypothesis summaries remain `inconclusive` with `confidence=null` and never turn
co-occurrence, proximity or overlap into a causal claim.

Configurable screening defaults (`AnalysisConfig`, also overridable via API
config and environment variables) are operational screening values, not
universal scientific thresholds: PM2.5 `60 ug/m3` (the CPCB 24-hour PM2.5
standard reused only as a configurable hourly screening threshold),
`min_affected_stations=1`, low wind `2 m/s`, shallow BLH `500 m`, fire proximity
radius `100 km`. Rationale and limitations are recorded in result provenance and
documented in `docs/DATA_SCHEMA.md` Section 14.

Design constraints (see `docs/DATA_SCHEMA.md` and `docs/ARCHITECTURE_DECISIONS.md`):

- Features must be computed deterministically from validated data.
- Missing data must be represented explicitly, never zero-filled or silently imputed.
- Temporal and spatial data leakage must be prevented; preprocessing is fitted
  only on training folds.
- Features grounded in meteorology are described as physics-informed; do not
  claim physics-constrained behaviour until physical constraints are implemented.
