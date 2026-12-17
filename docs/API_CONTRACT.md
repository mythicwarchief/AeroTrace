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
  "episode_id": "episode_001",
  "investigation_scope": {
    "region": "Delhi-NCR",
    "include_meteorology": true,
    "include_transport": true,
    "include_fire_evidence": true,
    "include_satellite_evidence": false
  }
}
```

Scope defaults and constraints:
- `include_meteorology`: default `true`.
- `include_transport`: default `true`; HYSPLIT evidence is conditional on approved access.
- `include_fire_evidence`: default `true`.
- `include_satellite_evidence`: default `false`; Sentinel-5P is optional context evidence only.

Response: HTTP 202 Accepted with `Location: /api/v1/investigations/{investigation_id}`.

```json
{
  "investigation_id": "inv_001",
  "episode_id": "episode_001",
  "status": "queued",
  "created_at": "2026-12-17T10:00:00Z",
  "updated_at": "2026-12-17T10:00:00Z"
}
```

The response must not imply that the investigation has completed.

### Retrieve investigation status

`GET /api/v1/investigations/{investigation_id}`

Response:

```json
{
  "investigation_id": "inv_001",
  "episode_id": "episode_001",
  "status": "queued",
  "created_at": "2026-12-17T10:00:00Z",
  "updated_at": "2026-12-17T10:00:00Z",
  "started_at": null,
  "completed_at": null,
  "error": null
}
```

Allowed workflow statuses:
- `queued`
- `running`
- `completed`
- `failed`

When `status` is `failed`, `error` follows the error object shape in Section 2.2 and results/report are unavailable.

### Retrieve investigation results

`GET /api/v1/investigations/{investigation_id}/results`

Purpose: return structured findings, hypotheses, evidence, claims, verification metadata, coverage, and uncertainty. Available only when workflow status is `completed`.

### Retrieve investigation report

`GET /api/v1/investigations/{investigation_id}/report`

Purpose: return the verified investigation report following the report schema in `docs/DATA_SCHEMA.md`. Available only when workflow status is `completed`.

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

## 7. Contract change policy

Changes to endpoint paths, required fields, field types or response structures must be discussed before implementation.

The API contract is shared across all three members.

## 8. Implementation status

This is version 1.1 of the contract. Endpoints and payloads may be refined after validating the actual data sources and implementing the first end-to-end investigation.

Do not implement speculative functionality merely because it appears in this document.

## Change log

- **1.1 (2026-12-17):** Separated workflow status from hypothesis outcome; made uncalibrated confidence `null`; added qualitative `evidence_strength` with methodology; defined pagination, structured errors, UTC timestamps, data freshness and coverage metadata; resolved `/health` vs `/api/v1` base path; clarified asynchronous investigations; aligned agent identifiers and scientific positioning with approved architecture decisions; removed malformed shell wrapper text.
- **1.0:** Initial contract.
