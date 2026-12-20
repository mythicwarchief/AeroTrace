# AeroTrace API Contract

- **Version:** 1.1
- **Status:** Approved development contract
- **Last updated:** 2026-12-17
- **Project coordinator:** Vaishnav Sunil Nair
- **Backend owner:** Vaishnav Sunil Nair
- **Agent integration owner:** Kawshik Anand
- **Frontend integration owner:** Gautam P M

> Payload examples in this document illustrate schema structure with placeholder values. They are not real observations, model results, or evidence.

## 1. Architecture

The React frontend communicates exclusively with the FastAPI backend.

The backend coordinates:
- Environmental data processing
- Machine learning inference
- Agentic investigation
- Investigation storage
- Report generation

Agents must not be directly exposed to the frontend.

All API responses must use documented JSON structures.

### 1.1 Base paths

Local origin:
`http://localhost:8000`

Versioned application API base:
`http://localhost:8000/api/v1`

Operational health endpoint:
`GET /health`

`/health` is deliberately unversioned and lives at the origin root so deployment health checks can use it without depending on the API version. Every other application endpoint lives under `/api/v1`. Deployed environments use the same path layout over HTTPS.

The frontend configuration variable `VITE_API_BASE_URL` stores the origin only. The frontend calls `/health` for operational checks and appends `/api/v1` for all application endpoints.

## 2. API conventions

- HTTP methods must follow REST conventions.
- JSON is the default request and response format, with UTF-8 encoding and `snake_case` field names.
- All timestamps must use ISO 8601 in UTC with a `Z` suffix, for example `2026-12-17T10:00:00Z`.
- Request query parameters `start_time` and `end_time` must use the same UTC format and represent an inclusive start and exclusive end.
- Source-local timestamps and timezone conversion details are stored in data provenance, not exposed as ambiguous API timestamps.
- Coordinates use WGS84 latitude and longitude in decimal degrees.
- Numeric values must state units explicitly. Missing values must be `null`, never silently replaced with zero.
- Every resource must have a unique ID. IDs are opaque strings with type prefixes such as `station_`, `obs_`, `episode_`, `inv_`, `hyp_`, `evidence_`, and `claim_`.
- All errors must return structured responses.
- Long-running investigations must support asynchronous execution as defined in Section 2.5.
- API contracts must be versioned.

### 2.1 Pagination

All list endpoints use cursor pagination. Query parameters:
- `limit`: integer from 1 to 500; default 100.
- `cursor`: opaque string returned as `next_cursor` by the previous page; clients must not construct or parse it.

List response envelope:

```json
{
  "items": [],
  "pagination": {
    "limit": 100,
    "next_cursor": null,
    "has_more": false
  }
}
```

`next_cursor` must be non-null when `has_more` is `true`, and `null` when there are no further pages. An empty result is a successful response with `items: []`, not an error. An invalid or expired cursor must return HTTP 400 with `INVALID_CURSOR`. Each endpoint must have a deterministic sort order.

### 2.2 Error response format

All API errors must follow:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Human-readable description of the error",
    "details": {},
    "request_id": "req_001"
  }
}
```

`details` must be an object and may contain field-level errors or context. Error responses must not expose stack traces, secrets, or internal credentials.

| HTTP status | Error code | Meaning |
|---|---|---|
| 400 | `INVALID_REQUEST` | Malformed request or unsupported parameter combination |
| 400 | `INVALID_CURSOR` | Malformed or expired pagination cursor |
| 404 | `NOT_FOUND` | Unknown route or resource ID |
| 409 | `INVESTIGATION_NOT_COMPLETE` | Results or report requested while investigation is `queued` or `running` |
| 409 | `INVESTIGATION_FAILED` | Results or report requested for a failed investigation |
| 422 | `VALIDATION_ERROR` | Request body fails schema or semantic validation |
| 429 | `RATE_LIMITED` | Caller exceeded an applicable rate limit |
| 502 | `UPSTREAM_SOURCE_UNAVAILABLE` | A required live upstream source could not be reached |
| 503 | `DATA_UNAVAILABLE` | Required curated dataset or evidence is not available |
| 500 | `INTERNAL_ERROR` | Unexpected server error |

### 2.3 Data freshness and coverage metadata

Data-bearing responses must include `data_coverage` and `data_freshness` objects so clients can distinguish complete data from sparse, stale, or unavailable data. They are required on station items, observation queries, episode detail and analysis responses, and investigation results and reports. Values that cannot be determined must be `null` or explicitly marked `unknown`, never estimated silently.

Coverage object:

```json
{
  "requested_start": "2026-12-15T00:00:00Z",
  "requested_end": "2026-12-17T00:00:00Z",
  "available_start": "2026-12-15T00:00:00Z",
  "available_end": "2026-12-16T23:00:00Z",
  "expected_records": 720,
  "observed_records": 612,
  "missing_records": 108,
  "completeness": 0.85,
  "gaps": [
    {
      "start_time": "2026-12-16T02:00:00Z",
      "end_time": "2026-12-16T04:00:00Z",
      "missing_records": 2,
      "reason": "source_missing"
    }
  ],
  "variables": {
    "PM2.5": {
      "expected_records": 720,
      "observed_records": 612,
      "missing_records": 108,
      "completeness": 0.85
    }
  }
}
```

- `completeness` is `observed_records / expected_records` in the range 0 to 1, or `null` when the expected count cannot be determined.
- `missing_records` counts expected records that are missing or unusable after quality filtering; missing data must never be filled with zeros.
- For PM2.5 station-hour coverage, a station-hour counts as observed only when a quality-`valid` record with a non-null value exists. A station-hour with a record present but unusable is `quality_rejected`; one with no record is `source_missing`. Regional `gaps` group contiguous UTC hours with the same reason; `missing_records` counts station-hours with that reason and reason-specific gaps may overlap on the same hour when stations differ. Across gaps, `sum(missing_records)` reconciles with `missing_records`, and `expected_records = observed_records + missing_records` when expected is known.
- Coverage treats a missing expected source record (`missing_source_record`) and a received record with a null measurement (`missing_value`) as distinct underlying conditions. Both count as missing records here; their observation-level representation is defined in `docs/DATA_SCHEMA.md`.
- Gap `reason` values: `source_missing`, `quality_rejected`, `not_ingested`, `unknown`.
- `variables` may be an empty object when coverage is not variable-specific.

Freshness object:

```json
{
  "source_latest_observation_at": "2026-12-17T08:00:00Z",
  "last_ingested_at": "2026-12-17T09:00:00Z",
  "last_verified_at": "2026-12-17T09:05:00Z",
  "freshness_status": "fresh",
  "staleness_seconds": 3600,
  "notes": []
}
```

`freshness_status` values:
- `fresh`: ingested data meets the declared source cadence or requested historical coverage.
- `stale`: expected newer data is missing beyond the declared tolerance.
- `unknown`: freshness cannot be determined.
- `not_applicable`: static or historical data for which live freshness is not meaningful; ingestion timestamps must still be reported when available.

### 2.4 Asynchronous investigations

Creating an investigation is asynchronous:

1. `POST /api/v1/investigations` validates the request and persists a new investigation with workflow status `queued`. It returns HTTP 202 and must not imply that analysis has completed.
2. The initial execution mechanism may be a FastAPI background task or in-process job runner that executes the investigation and updates the persisted investigation state through the workflow states. SQS and a separate worker are not mandatory infrastructure for this contract.
3. Clients poll `GET /api/v1/investigations/{investigation_id}` until the workflow reaches a terminal state.

Persisted investigation state, including workflow status and completed results/reports, must be stored independently of the process handling the request (for example in S3 under the approved architecture). In-process execution is not durable across application restarts: work that is `queued` or `running` when the application process stops is not guaranteed to resume or complete, and implementations must not assume it survives a restart. Durable queuing (for example SQS) or a separate worker is an optional future addition, not a requirement for the initial implementation.

Implementation note (investigation orchestration):

- `POST /api/v1/investigations` loads an existing persisted `AnalysisResult` and its linked `InvestigationDataset` from the configured data root and validates that the episode belongs to the analysis. Investigation creation does not rerun ingestion or deterministic analysis.
- Investigation job state is persisted with atomic writes under `data/metadata/investigation_jobs/<investigation_id>.json`. The approved report is persisted under `data/processed/investigation_reports/<investigation_id>.json`.
- Execution uses an in-process FastAPI background task that invokes the existing async agent adapter `investigate_analysis(...)` with `LocalConfig(max_tokens=1024)`, `synthetic=False`, and the generated `investigation_id`/request `episode_id`. The job resource transitions through `queued`, `running`, and `completed` or `failed`.
- In-process execution is **not durable across application restarts**: a job that is `queued` or `running` when the API process stops will not resume automatically and remains at its last persisted status. Durable queuing or a separate worker is not implemented in this milestone.
- The persisted and exposed approved report is exactly `result.report.model_dump(mode="json")` from the agent pipeline (`schema_version="internal-report-v1"`). Raw drafts, unverified or rejected claims outside the approved report, and backend audit data are never persisted as the report or exposed by the API.
- Both `GET /api/v1/investigations/{investigation_id}/results` and `GET /api/v1/investigations/{investigation_id}/report` return the persisted approved report once the investigation is `completed`. Repeated requests return the same immutable content.

Allowed workflow statuses for an investigation:
- `queued`
- `running`
- `completed`
- `failed`

`inconclusive` is **not** a workflow status. It is a hypothesis outcome. An investigation with workflow status `completed` may contain hypotheses whose outcome is `inconclusive`.

- Results and report endpoints return HTTP 409 `INVESTIGATION_NOT_COMPLETE` while status is `queued` or `running`.
- If the workflow fails, status becomes `failed`, the investigation resource records an error object, and results/report endpoints return HTTP 409 `INVESTIGATION_FAILED`.
- Once `completed`, results and report responses are immutable for that investigation and repeated GET requests return the same content.
- Optional evidence channels that are unavailable (for example, conditional HYSPLIT access or optional Sentinel-5P) must not fail the workflow; they are reported as missing evidence or limitations.
- Clients should poll with backoff and avoid unbounded rapid polling.

## 3. Endpoints

### Health

`GET /health`

Purpose: operational availability check (outside the versioned API prefix).

Response:

```json
{
  "status": "ok",
  "service": "aerotrace-api",
  "version": "1.1.0"
}
```

### List monitoring stations

`GET /api/v1/stations`

Optional query parameters:
- `region`
- `station_id`
- `limit`
- `cursor`

Purpose: return available monitoring stations and metadata.

Response items follow:

```json
{
  "station_id": "station_001",
  "name": "Example station",
  "region": "Delhi-NCR",
  "source": "CPCB",
  "provider": "OpenAQ",
  "source_station_id": "location_001",
  "location": {
    "latitude": 28.6139,
    "longitude": 77.2090
  },
  "variables": ["PM2.5", "PM10"],
  "data_coverage": {},
  "data_freshness": {},
  "metadata": {}
}
```

Uses the pagination envelope from Section 2.1. `data_coverage` and `data_freshness` follow Section 2.3.

### Retrieve station observations

`GET /api/v1/stations/{station_id}/observations`

Required query parameters:
- `start_time`
- `end_time`

Optional query parameters:
- `pollutant`
- `interval`: `hourly` or `daily`; default `hourly`
- `limit`
- `cursor`

Purpose: retrieve validated environmental observations for a station. Each item follows the canonical observation schema in `docs/DATA_SCHEMA.md`.

Response structure:

```json
{
  "station_id": "station_001",
  "items": [],
  "pagination": {
    "limit": 100,
    "next_cursor": null,
    "has_more": false
  },
  "data_coverage": {},
  "data_freshness": {}
}
```

Missing observations remain missing and are reported through coverage gaps and quality status; they are never zero-filled.

#### Implementation note (backend foundation milestone)

`interval=daily` is defined by this contract but is **not implemented** in the current backend foundation milestone. Requests with `interval=daily` currently return HTTP 400 with error code `INVALID_REQUEST` and `details.supported_values = ["hourly"]`. `interval=hourly` returns the stored observations in the requested window without resampling; no synthetic records are created for missing hours.

`start_time` and `end_time` values that are not timezone-aware UTC ISO 8601 timestamps with a `Z` suffix return HTTP 422 `VALIDATION_ERROR`.

### API and contract version (added in backend foundation)

`GET /api/v1/version`

Purpose: report the service name and contract/API versions. Additive endpoint; existing clients are unaffected.

Response:

```json
{
  "service": "aerotrace-api",
  "api_version": "v1",
  "contract_version": "1.1",
  "version": "1.1.0"
}
```

### List sensors for a station (added in backend foundation)

`GET /api/v1/stations/{station_id}/sensors`

Optional query parameters:
- `limit` (1–500, default 100)
- `cursor`

Purpose: list the sensors discovered for a station. Returns HTTP 404 `NOT_FOUND` for an unknown station. Items follow the canonical sensor schema in `docs/DATA_SCHEMA.md` (`sensor_id`, `station_id`, `source_sensor_id`, `provider`, `parameter`, `original_unit`, `unit`, `averaging_duration_seconds`, `metadata`).

Response:

```json
{
  "station_id": "station_001",
  "items": [],
  "pagination": {
    "limit": 100,
    "next_cursor": null,
    "has_more": false
  }
}
```

### Start an ingestion job (added in backend foundation)

`POST /api/v1/ingestion/jobs`

Request body:

```json
{
  "job_type": "discover",
  "start_time": null,
  "end_time": null,
  "sensor_ids": [],
  "location_ids": [],
  "max_pages_per_sensor": null
}
```

- `job_type` is `discover` or `measurements`.
- `discover` discovers OpenAQ locations and PM2.5/all sensors for the configured Delhi-NCR region and writes the local station/sensor catalogue. Sensor discovery prefers the `sensors` embedded in each location detail response and falls back to `GET /locations/{id}/sensors` only when embedded sensors are absent or unusable, recording a warning. `start_time`, `end_time`, `sensor_ids` and `location_ids` must be omitted/null for `discover`.
- `measurements` requires `start_time` and `end_time` (UTC with `Z`), requires a previously discovered catalogue, and retrieves hourly aggregate values via `GET /sensors/{id}/hours` for the selected sensors. Each aggregate uses `period.datetimeFrom`/`period.datetimeTo` to set a UTC period-end `timestamp`, `timestamp_semantics="period_end"`, averaging duration, `aggregation="hourly"` and provenance dataset `openaq-v3-hours`; canonical `value` remains the API record `value`, `summary.avg` is preserved separately in `source_summary`, source coverage bounds are retained verbatim (and may end before the nominal period end), and the aggregate value is not presented as an individual raw measurement. Run manifests include additive per-sensor `sensor_results` diagnostics with sensor/station IDs and a status distinguishing successful empty responses (`empty`, not a failure) from request failures (`failed`). If `sensor_ids` is omitted, all catalogue PM2.5 sensors are selected (optionally restricted by `location_ids`).
- `max_pages_per_sensor` optionally caps measurement pagination per sensor (1–100).
- **Additive Task 02 note:** `job_type` is also implemented for `era5`, `firms` and `atmospheric`, with optional `variables`, `products`, `sources`, `check_availability` and `bbox` fields. See "Start an atmospheric ingestion job" below.

Responses:
- HTTP 202 with the persisted job resource (workflow status `queued`) and a `Location` header pointing to `/api/v1/ingestion/jobs/{job_id}`.
- HTTP 503 `DATA_UNAVAILABLE` when `OPENAQ_API_KEY` is not configured; no job is queued in that case.
- HTTP 503 `DATA_UNAVAILABLE` for a `measurements` job when the station catalogue is not available.
- HTTP 400 `INVALID_REQUEST` when `end_time` is not after `start_time`.
- HTTP 422 `VALIDATION_ERROR` for schema or semantic validation failures (for example missing times, non-UTC timestamps, or unknown sensor IDs).

Job resource:

```json
{
  "job_id": "job_20261217T090000Z_1a2b3c4d",
  "job_type": "discover",
  "status": "queued",
  "created_at": "2026-12-17T09:00:00Z",
  "started_at": null,
  "completed_at": null,
  "parameters": {},
  "result": null,
  "error": null
}
```

`status` values are `queued`, `running`, `completed`, `failed`. On success `result` contains `run_id`, `job_type`, `counts`, `warnings`, `manifest` and `outputs`. On failure `error` contains `code`, `message`, `details` and `request_id`. Execution uses an in-process FastAPI background task; as with asynchronous investigations (Section 2.4), a job that is `queued` or `running` when the process stops is not guaranteed to resume. Job state is persisted on local disk so clients can still read the last recorded status. An API key is never returned, logged or written to manifests.

### Retrieve ingestion job status (added in backend foundation)

`GET /api/v1/ingestion/jobs/{job_id}`

Purpose: return the persisted ingestion job resource. Returns HTTP 404 `NOT_FOUND` for an unknown job identifier.

### List pollution episodes

`GET /api/v1/episodes`

Optional query parameters:
- `region`
- `start_time`
- `end_time`
- `severity`
- `limit`
- `cursor`

Purpose: return detected pollution episodes using the pagination envelope.

Episode items follow the episode schema in `docs/DATA_SCHEMA.md`. A `severity` value must come from the documented detection/severity methodology; if no such methodology is defined, `severity` is `null` and arbitrary labels must not be invented.

### Retrieve an episode

`GET /api/v1/episodes/{episode_id}`

Purpose: return episode metadata, detection rule, affected stations, severity metrics, associated observation references, coverage, and freshness.

Response includes the episode record and:

```json
{
  "episode_id": "episode_001",
  "related": {
    "analysis_url": "/api/v1/episodes/episode_001/analysis"
  }
}
```

### Retrieve deterministic episode analysis

`GET /api/v1/episodes/{episode_id}/analysis`

Purpose: return deterministic diagnostics and evidence for an episode without invoking LLM agents.

Response:

```json
{
  "episode_id": "episode_001",
  "analysis_version": "1.1",
  "generated_at": "2026-12-17T09:30:00Z",
  "diagnostics": [],
  "evidence": [],
  "claims": [],
  "data_coverage": {},
  "data_freshness": {},
  "limitations": [],
  "verification": {
    "status": "passed",
    "verifier_version": "1.1",
    "checked_at": "2026-12-17T09:30:00Z",
    "rejected_claim_ids": []
  }
}
```

Diagnostic entries are structured tool outputs with values, units, method/version, and evidence references; computed values follow the evidence `structured_values` representation in `docs/DATA_SCHEMA.md`. They must not contain unsupported causal claims.

### Create an investigation

`POST /api/v1/investigations`

Request:

```json
{
  "analysis_id": "analysis_20261218T172526Z_f6dc90db",
  "episode_id": "episode_a30123ea794fc16e",
  "investigation_scope": {
    "region": "Delhi-NCR",
    "include_meteorology": true,
    "include_transport": true,
    "include_fire_evidence": true,
    "include_satellite_evidence": false
  }
}
```

- `analysis_id` is required and must identify an existing persisted `AnalysisResult` under the configured data root.
- `episode_id` is required and must belong to the specified analysis's `episodes`.
- `investigation_scope` is optional and recorded on the persisted investigation job. It does not rerun ingestion or deterministic analysis.

Scope defaults and constraints:
- `include_meteorology`: default `true`.
- `include_transport`: default `true`; HYSPLIT evidence is conditional on approved access.
- `include_fire_evidence`: default `true`.
- `include_satellite_evidence`: default `false`; Sentinel-5P is optional context evidence only.

Response: HTTP 202 Accepted with `Location: /api/v1/investigations/{investigation_id}`.

```json
{
  "investigation_id": "inv_20261217T100000Z_1a2b3c4d",
  "analysis_id": "analysis_20261218T172526Z_f6dc90db",
  "dataset_id": "dataset_20261218T172523Z_aefddb1a",
  "episode_id": "episode_a30123ea794fc16e",
  "status": "queued",
  "created_at": "2026-12-17T10:00:00Z",
  "updated_at": "2026-12-17T10:00:00Z",
  "started_at": null,
  "completed_at": null,
  "investigation_scope": {
    "region": "Delhi-NCR",
    "include_meteorology": true,
    "include_transport": true,
    "include_fire_evidence": true,
    "include_satellite_evidence": false
  },
  "error": null
}
```

The response must not imply that the investigation has completed.

Implementation errors:
- HTTP 404 `NOT_FOUND` for an unknown analysis identifier or an invalid identifier.
- HTTP 422 `VALIDATION_ERROR` for schema validation failures, an episode that does not belong to the analysis, or an analysis/dataset mismatch.
- HTTP 503 `DATA_UNAVAILABLE` when the persisted analysis or its linked investigation dataset is missing or cannot be read.

### Retrieve investigation status

`GET /api/v1/investigations/{investigation_id}`

Response:

```json
{
  "investigation_id": "inv_001",
  "analysis_id": "analysis_20261218T172526Z_f6dc90db",
  "dataset_id": "dataset_20261218T172523Z_aefddb1a",
  "episode_id": "episode_001",
  "status": "queued",
  "created_at": "2026-12-17T10:00:00Z",
  "updated_at": "2026-12-17T10:00:00Z",
  "started_at": null,
  "completed_at": null,
  "investigation_scope": null,
  "error": null
}
```

Allowed workflow statuses:
- `queued`
- `running`
- `completed`
- `failed`

Returns HTTP 404 `NOT_FOUND` for an unknown investigation identifier. When `status` is `failed`, `error` follows the error object shape in Section 2.2 and results/report are unavailable.

### Retrieve investigation results

`GET /api/v1/investigations/{investigation_id}/results`

Purpose: return structured findings, hypotheses, evidence, claims, verification metadata, coverage, and uncertainty. Available only when workflow status is `completed`. The current implementation returns the persisted approved report described in Section 2.4 (the only approved investigation output exposed by the API). Returns HTTP 404 `NOT_FOUND` for an unknown investigation, HTTP 409 `INVESTIGATION_NOT_COMPLETE` while `queued` or `running`, HTTP 409 `INVESTIGATION_FAILED` when `failed`, and HTTP 503 `DATA_UNAVAILABLE` if the completed report file is missing or unreadable.

### Retrieve investigation report

`GET /api/v1/investigations/{investigation_id}/report`

Purpose: return the verified investigation report following the report schema in `docs/DATA_SCHEMA.md`. Available only when workflow status is `completed`. The approved report response is the persisted `result.report.model_dump(mode="json")` value from the agent pipeline (currently `schema_version="internal-report-v1"`); raw drafts, unverified/rejected claims, and backend audit data are not exposed. Returns HTTP 404 `NOT_FOUND` for an unknown investigation, HTTP 409 `INVESTIGATION_NOT_COMPLETE` while `queued` or `running`, HTTP 409 `INVESTIGATION_FAILED` when `failed`, and HTTP 503 `DATA_UNAVAILABLE` if the completed report file is missing or unreadable.

In the report, `supporting_evidence` and `contradictory_evidence` are arrays of canonical `evidence_id` references, not complete evidence objects. The complete evidence records remain in the investigation results `evidence` collection.

## 4. Investigation result contract

The result must follow this conceptual structure:

```json
{
  "investigation_id": "inv_001",
  "episode_id": "episode_001",
  "status": "completed",
  "summary": "Investigation summary",
  "hypotheses": [],
  "evidence": [],
  "claims": [],
  "uncertainties": [],
  "limitations": [],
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

The top-level `status` is the workflow status (`completed` here). Hypothesis outcomes are reported separately with the `outcome` field.

### Hypothesis structure

```json
{
  "hypothesis_id": "hyp_001",
  "name": "Atmospheric stagnation",
  "outcome": "inconclusive",
  "confidence": null,
  "confidence_calibration": null,
  "evidence_strength": "low",
  "evidence_strength_methodology": "heuristic_rubric_v1",
  "evidence_strength_rationale": "Critical transport evidence is unavailable.",
  "supporting_evidence_ids": [],
  "contradictory_evidence_ids": [],
  "claim_ids": [],
  "missing_evidence": [],
  "explanation": "Evidence-based explanation",
  "limitations": []
}
```

Allowed hypothesis outcomes:
- `supported`
- `partially_supported`
- `unsupported`
- `inconclusive`

Confidence rules:
- `confidence` must be `null` unless it is produced by a documented statistical calibration procedure.
- LLM-generated self-reported confidence scores must not be presented as probabilities and must not be placed in `confidence`.
- If a calibrated confidence is ever provided, `confidence_calibration` must be a non-null object documenting the calibration method, dataset, validation metric, and version.
- For version 1.1 implementations, `confidence` must be `null`.

Evidence strength rules:
- `evidence_strength` is a qualitative ordinal: `low`, `moderate`, or `high`.
- It is an explicitly heuristic assessment, not a probability.
- It must be assigned using a documented deterministic rubric identified by `evidence_strength_methodology` and explained by `evidence_strength_rationale`.
- The rubric considers relevance and quality of usable evidence, independence/diversity of evidence sources, presence of contradictory evidence, and completeness of critical evidence. The detailed rubric is defined in `docs/DATA_SCHEMA.md`.
- `heuristic_rubric_v1` is a placeholder identifier until the rubric is operationally defined and reviewed by the team before implementation. This contract does not define numerical scoring thresholds, and implementations must not invent them.

Verification metadata:
- `verification.status` is `passed` or `passed_with_rejections` (a failed verification must not yield a published result).
- `rejected_claim_ids` lists claims excluded from published findings.
- `evidence` and `claims` follow `docs/DATA_SCHEMA.md` and must include bidirectional references and verification metadata.

## 5. Agent interface

Agents must communicate through structured inputs and outputs.

Approved agent identifiers:
- `atmospheric_dynamics`
- `regional_transport_source_evidence`
- `chief_forensics`

The Sensor Integrity Gate (`sensor_integrity_gate`) is deterministic, not an LLM agent. It returns a structured quality report and gate decision (`pass`, `qualify`, or `block`) with completeness, flags, and reasons.

Every agent result should contain:

```json
{
  "agent_id": "atmospheric_dynamics",
  "execution_status": "completed",
  "claims": [],
  "evidence_ids": [],
  "uncertainties": [],
  "limitations": [],
  "execution_metadata": {
    "model_id": "configured-bedrock-model",
    "prompt_template_version": "1.1",
    "started_at": "2026-12-17T10:05:00Z",
    "completed_at": "2026-12-17T10:06:00Z",
    "latency_ms": 0,
    "input_tokens": 0,
    "output_tokens": 0,
    "tool_calls": []
  }
}
```

`execution_status` values are `completed` or `failed`; hypothesis outcomes are recorded on hypothesis objects, not as agent execution statuses.

Agents must:
- Invoke actual analytical tools.
- Reference evidence IDs and claim IDs.
- Distinguish observations, model outputs, and interpretations.
- Return contradictory evidence when present.
- Never invent measurements or perform authoritative numerical calculations.
- Allow inconclusive outcomes.
- Return schema-valid output; invalid output is rejected and may be retried once under a bounded repair policy.
- Record model ID, prompt/template version, tool calls, token usage, and timing in execution metadata where available.

## 6. Ownership

Vaishnav:
- FastAPI endpoints
- Request validation
- API orchestration
- Error handling

Kawshik:
- Agent input/output interfaces
- Agent execution results
- Evidence verification integration

Gautam:
- Frontend consumption
- User-facing response presentation
- Investigation status and report interfaces

### Inspect environmental data coverage (added in Task 02)

`GET /api/v1/environmental/coverage`

Optional query parameters:
- `start_time` and `end_time`: UTC ISO 8601 timestamps ending in `Z`; provide both or neither; end is exclusive and must be after start.
- `bbox`: `west,south,east,north` WGS84 coordinates; defaults to the configured region bounding box.

Purpose: inspect locally stored environmental data availability and coverage. No live upstream request is made and no data is fabricated. Response fields:
- `region`, `bbox`, `start_time`, `end_time`, `generated_at`;
- `sources`: map keyed by `openaq`, `era5` and `firms`; each summary contains `source`, `status` (`available` or `unavailable`), `store_count`, `record_count`, `station_count`, `available_start`, `available_end`, `variables`, `products`, `coverage` (`null` without a time window) and `notes`;
- `data_coverage`: map keyed by `openaq_pm25`, `era5` and `firms` when a time window is supplied (each a `DataCoverage` as defined in Section 2.3);
- `data_freshness` and `limitations`.

Scientific notes are included in the response: ERA5 values are reanalysis outputs, not station observations; NASA FIRMS detections are observed thermal anomalies and not proof of PM2.5 contribution; an unavailable or empty FIRMS store must not be interpreted as zero fires. Missing local data is reported as unavailable or empty coverage, never as zero values.

Errors:
- HTTP 422 `VALIDATION_ERROR` for partial time windows, non-UTC timestamps or invalid bounding boxes.
- HTTP 400 `INVALID_REQUEST` when `end_time` is not after `start_time`.

### Start an atmospheric ingestion job (added in Task 02)

`POST /api/v1/ingestion/jobs` with `job_type` in `era5`, `firms` or `atmospheric`.

Additional optional request fields (all other fields from the existing ingestion schema remain):
- `variables`: ERA5 canonical names or CDS variable names; valid only for `era5` or `atmospheric` with the `era5` source selected.
- `products`: NASA FIRMS product names; valid only for `firms` or `atmospheric` with the `firms` source selected.
- `sources`: for `atmospheric`, subset of `openaq`, `era5`, `firms` (default `["era5", "firms"]`).
- `check_availability`: for `firms`/`atmospheric`, query the FIRMS data-availability endpoint before requesting detections.
- `bbox`: `west,south,east,north` WGS84 coordinates; defaults to the configured region bounding box.

Semantics:
- `era5` requires `start_time`/`end_time`, downloads hourly ERA5 reanalysis for the requested region, saves raw NetCDF files under `data/raw/era5/<run_id>/`, standardises values under `data/processed/era5/` and writes a run manifest under `data/metadata/era5/runs/`. Response parameters include canonical `variables` and `dataset`.
- `firms` requires `start_time`/`end_time`, requests area active-fire detections from the official FIRMS API in consecutive chunks of at most five days, preserves raw responses under `data/raw/firms/<run_id>/`, merges normalised detections into `data/processed/firms/` and writes a manifest under `data/metadata/firms/runs/`. The `FIRMS_MAP_KEY` is never returned, logged or written to stores or manifests.
- `atmospheric` runs the selected sources for the same window and bounding box. If some sources fail while at least one succeeds, the job reaches `status="completed"` with per-source outcomes in `result.source_status` (`completed`/`failed`) and details in `result.partial_failures`. If every selected source fails, the job reaches `status="failed"` with `result.error` and top-level `error` details listing `failed_sources` and `source_errors`.

Responses:
- HTTP 202 with the persisted job resource and a `Location` header.
- HTTP 503 `DATA_UNAVAILABLE` when required credentials/configuration are missing: `CDSAPI_KEY` (or CDSAPI configuration via `CDSAPI_RC`/`~/.cdsapirc`) for `era5`; `FIRMS_MAP_KEY` for `firms`; `OPENAQ_API_KEY` (and a discovered station catalogue) when `openaq` is selected in `atmospheric`. Details identify the missing variables/sources; no job is queued.
- HTTP 400 `INVALID_REQUEST` when `end_time` is not after `start_time`.
- HTTP 422 `VALIDATION_ERROR` for missing times, non-UTC timestamps, unknown variables/products, invalid bounding boxes or fields not supported by the selected job type.

### Run deterministic forensic analysis (added in Task 02)

`POST /api/v1/analysis/runs`

Request body:

```json
{
  "start_time": "2026-12-15T00:00:00Z",
  "end_time": "2026-12-15T04:00:00Z",
  "region": null,
  "bbox": [76.5, 28.0, 78.0, 29.0],
  "sources": ["openaq", "era5", "firms"],
  "config": {
    "pm25_episode_threshold_ugm3": 60.0,
    "min_affected_stations": 1,
    "low_wind_threshold_ms": 2.0,
    "shallow_boundary_layer_threshold_m": 500.0,
    "fire_proximity_radius_km": 100.0
  }
}
```

- `start_time` and `end_time` are required UTC timestamps with `Z`; `end_time` must be after `start_time`.
- `region` and `bbox` are optional and default to the configured region.
- `sources` is an optional subset of `openaq`, `era5`, `firms` (default all three).
- `config` optionally overrides documented configurable screening parameters; values are validated and recorded in result provenance.

Behaviour: assembles and persists a structured investigation dataset from locally stored data for the window/bbox/sources, runs deterministic diagnostics, and persists the analysis result. No live upstream ingestion is performed; missing data remains missing and produces `null` metrics with explicit limitations.

Responses:
- HTTP 201 with an `AnalysisResult` (fields and metric requirements documented in `docs/DATA_SCHEMA.md` Section 14.4) and a `Location` header pointing to `/api/v1/analysis/runs/{analysis_id}`.
- HTTP 400 `INVALID_REQUEST` when `end_time` is not after `start_time`.
- HTTP 422 `VALIDATION_ERROR` for schema or semantic validation failures.
- Hypothesis evidence summaries remain `outcome="inconclusive"` with `confidence=null`; no threshold-free causal claim is made.

### Discover persisted deterministic analysis runs

`GET /api/v1/analysis/runs`

Read-only discovery; does not rerun ingestion, deterministic analysis or agents.
Returns the standard `items`/`pagination` list envelope (default limit 100,
maximum 500), sorted by `analysis_id` ascending. An empty catalogue is HTTP 200
with `items: []`. Keep filters unchanged while following a cursor.

Optional filters:
- `region`: case-insensitive exact match.
- `dataset_id`: exact persisted dataset ID.
- `start_time`, `end_time`: UTC timestamps ending in `Z`; select analysis windows
  overlapping the requested half-open interval. A run ending exactly at the
  filter start, or starting exactly at its end, does not match. Each bound can
  be supplied alone; when both are supplied, end must be later than start.

Each item contains `analysis_id`, `dataset_id`, `region`, `bbox`, `start_time`,
`end_time`, `generated_at`, `analysis_version`, `metric_count`, `episode_count`,
`evidence_count`, `source_references`, `limitations`, `data_coverage` and
`data_freshness`, preserved from the persisted native analysis. No full evidence,
metric time series or observation-reference arrays are returned. Load the
existing detail endpoint below to select original episode IDs.

Malformed cursors return HTTP 400 `INVALID_CURSOR`; invalid time filters return
HTTP 422 `VALIDATION_ERROR`, reversed/equal windows HTTP 400 `INVALID_REQUEST`.
Unreadable/corrupt persisted results or filename/record identity mismatches fail
explicitly with HTTP 503 `DATA_UNAVAILABLE`, rather than silently disappearing
from discovery. Metadata counts are catalogue counts, not scientific attribution
or confidence.

### Retrieve deterministic analysis result (added in Task 02)

`GET /api/v1/analysis/runs/{analysis_id}`

Purpose: return the persisted `AnalysisResult`, including metrics, detected screening episodes, evidence records, hypothesis evidence summaries, coverage, freshness, limitations and provenance. Returns HTTP 404 `NOT_FOUND` for an unknown or invalid identifier and HTTP 503 `DATA_UNAVAILABLE` if a persisted file cannot be read.

### Retrieve analysis evidence references (added in Task 02)

`GET /api/v1/analysis/runs/{analysis_id}/evidence`

Query parameters: `limit` (1–500, default 100) and optional `cursor` for pagination. Response items are `EvidenceRecord` objects sorted deterministically by `evidence_id`, each carrying input references, structured values, quality, limitations and provenance. Returns HTTP 404 `NOT_FOUND` for an unknown analysis identifier and HTTP 400 `INVALID_CURSOR` for an invalid cursor.

## 7. Contract change policy

Changes to endpoint paths, required fields, field types or response structures must be discussed before implementation.

The API contract is shared across all three members.

## 8. Implementation status

This is version 1.1 of the contract. Endpoints and payloads may be refined after validating the actual data sources and implementing the first end-to-end investigation.

Do not implement speculative functionality merely because it appears in this document.

## Change log

- **1.1 (2026-12-20, investigation orchestration implementation):** Documented `analysis_id` as a required request field for `POST /api/v1/investigations`, validation against persisted analysis/dataset files and analysis episodes, investigation job/report persistence, non-durable in-process background execution, and approved-report-only responses for results/report endpoints.
- **1.1 (2026-12-17, Task 02 atmospheric integration additions):** Additively documented `GET /api/v1/environmental/coverage`, extended ingestion job types `era5`, `firms` and `atmospheric`, and deterministic analysis endpoints `POST /api/v1/analysis/runs`, `GET /api/v1/analysis/runs/{analysis_id}` and `GET /api/v1/analysis/runs/{analysis_id}/evidence`. Existing endpoint paths, required fields and response structures were not changed.
- **1.1 (2026-12-17, backend foundation additions):** Additive documentation of endpoints implemented by the backend foundation milestone: `GET /api/v1/version`, `GET /api/v1/stations/{station_id}/sensors`, `POST /api/v1/ingestion/jobs` and `GET /api/v1/ingestion/jobs/{job_id}`; implementation note that `interval=daily` is not yet implemented. No existing endpoint paths, required fields or response structures were changed.
- **1.1 (2026-12-17):** Separated workflow status from hypothesis outcome; made uncalibrated confidence `null`; added qualitative `evidence_strength` with methodology; defined pagination, structured errors, UTC timestamps, data freshness and coverage metadata; resolved `/health` vs `/api/v1` base path; clarified asynchronous investigations; aligned agent identifiers and scientific positioning with approved architecture decisions; removed malformed shell wrapper text.
- **1.0:** Initial contract.
