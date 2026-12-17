# AeroTrace API Contract

Version: 1.0
Status: Initial development contract
Backend owner: Kawshik Anand
Agent integration owner: Gautam P M
Frontend integration owner: Vaishnav Sunil Nair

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

Base URL during local development:
http://localhost:8000/api/v1

## 2. API conventions

- HTTP methods must follow REST conventions.
- JSON is the default request and response format.
- Timestamps must use ISO 8601 with UTC timezone.
- Coordinates use WGS84 latitude and longitude.
- All errors must return structured responses.
- Every investigation must have a unique ID.
- Long-running investigations must support asynchronous execution.
- API contracts must be versioned.

## 3. Initial endpoints

### Health

GET /health

Purpose:
Check backend availability.

Response:
{
  "status": "ok",
  "service": "aerotrace-api",
  "version": "1.0.0"
}

### List monitoring stations

GET /api/v1/stations

Optional query parameters:
- region
- station_id

Purpose:
Return available monitoring stations and metadata.

### Retrieve station observations

GET /api/v1/stations/{station_id}/observations

Query parameters:
- start_time
- end_time
- pollutant
- interval

Purpose:
Retrieve validated environmental observations for a station.

### List pollution episodes

GET /api/v1/episodes

Query parameters:
- region
- start_time
- end_time
- severity

Purpose:
Return detected pollution episodes.

### Retrieve an episode

GET /api/v1/episodes/{episode_id}

Purpose:
Return episode metadata, affected stations and associated observations.

### Create an investigation

POST /api/v1/investigations

Request:
{
  "episode_id": "episode_001",
  "investigation_scope": {
    "region": "Delhi-NCR",
    "include_meteorology": true,
    "include_transport": true,
    "include_fire_evidence": true,
    "include_satellite_evidence": true
  }
}

Response:
{
  "investigation_id": "inv_001",
  "status": "queued",
  "created_at": "2026-12-17T10:00:00Z"
}

The response must not imply that the investigation has completed.

### Retrieve investigation status

GET /api/v1/investigations/{investigation_id}

Possible statuses:
- queued
- running
- completed
- failed
- inconclusive

### Retrieve investigation results

GET /api/v1/investigations/{investigation_id}/results

Purpose:
Return structured findings, hypotheses, evidence and uncertainty.

### Retrieve investigation report

GET /api/v1/investigations/{investigation_id}/report

Purpose:
Return the generated investigation report.

## 4. Investigation result contract

The result must follow this conceptual structure:

{
  "investigation_id": "inv_001",
  "episode_id": "episode_001",
  "status": "completed",
  "summary": "Investigation summary",
  "hypotheses": [],
  "evidence": [],
  "uncertainties": [],
  "limitations": [],
  "generated_at": "2026-12-17T10:30:00Z"
}

### Hypothesis structure

{
  "hypothesis_id": "hyp_001",
  "name": "Atmospheric stagnation",
  "status": "supported",
  "confidence": 0.78,
  "supporting_evidence_ids": [],
  "contradictory_evidence_ids": [],
  "explanation": "Evidence-based explanation"
}

Allowed hypothesis statuses:
- supported
- partially_supported
- unsupported
- inconclusive

Confidence must be calibrated or clearly labelled as an estimate.
It must not be presented as a statistical probability unless validated.

## 5. Agent interface

Agents must communicate through structured inputs and outputs.

Every agent result should contain:

{
  "agent_id": "atmospheric_dynamics",
  "status": "completed",
  "findings": [],
  "evidence_ids": [],
  "uncertainties": [],
  "limitations": [],
  "execution_metadata": {}
}

Agents must:
- Invoke actual analytical tools.
- Reference evidence IDs.
- Distinguish observations from interpretations.
- Return contradictory evidence when present.
- Never invent measurements.
- Allow inconclusive outcomes.

## 6. Error response format

All API errors should follow:

{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "Description of the error",
    "details": {}
  }
}

Use appropriate HTTP status codes.

## 7. Ownership

Kawshik:
- FastAPI endpoints
- Request validation
- API orchestration
- Error handling

Gautam:
- Agent input/output interfaces
- Agent execution results
- Evidence verification integration

Vaishnav:
- Frontend consumption
- User-facing response presentation
- Investigation status and report interfaces

## 8. Contract change policy

Changes to endpoint paths, required fields, field types or response structures must be discussed before implementation.

The API contract is shared across all three members.

## 9. Implementation status

This is the initial contract.

Endpoints and payloads may be refined after validating the actual data sources and implementing the first end-to-end investigation.

Do not implement speculative functionality merely because it appears in this document.
'@ | Set-Content .\docs\API_CONTRACT.md -Encoding UTF8