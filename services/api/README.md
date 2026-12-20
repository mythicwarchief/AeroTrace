# AeroTrace API Service

Primary owner: Vaishnav Sunil Nair (backend, data engineering and AWS integration).

FastAPI backend for AeroTrace. This milestone implements the backend foundation:
health and version endpoints, station/sensor/observation reads backed by the
local data store, OpenAQ v3 discovery and historical measurement ingestion,
structured JSON errors, request IDs, CORS for the local React dev server and a
CLI runner.

## Endpoints

- `GET /health` — unversioned operational health check.
- `GET /api/v1/version` — API and contract version metadata.
- `GET /api/v1/stations` — list discovered monitoring stations (filters `region`, `station_id`; cursor pagination).
- `GET /api/v1/stations/{station_id}/sensors` — list sensors for a station.
- `GET /api/v1/stations/{station_id}/observations` — retrieve stored canonical observations for a required UTC `start_time`/`end_time` window, with coverage and freshness metadata.
- `POST /api/v1/ingestion/jobs` — queue an OpenAQ `discover` or `measurements` job (HTTP 202). Task 02 extends this with `era5`, `firms` and `atmospheric` job types.
- `GET /api/v1/ingestion/jobs/{job_id}` — retrieve persisted job status and result/error.
- `GET /api/v1/environmental/coverage` — inspect locally stored OpenAQ/PM2.5, ERA5 and FIRMS data availability, coverage, freshness and notes.
- `POST /api/v1/analysis/runs` — run deterministic forensic analysis for a selected UTC window/region and persist the dataset and result (HTTP 201).
- `GET /api/v1/analysis/runs/{analysis_id}` — retrieve a persisted deterministic analysis result.
- `GET /api/v1/analysis/runs/{analysis_id}/evidence` — paginate evidence records referenced by an analysis result.
- `POST /api/v1/investigations` — queue an asynchronous investigation for an existing persisted analysis result and episode (HTTP 202; requires `analysis_id` and `episode_id`).
- `GET /api/v1/investigations/{investigation_id}` — retrieve persisted investigation status and error details.
- `GET /api/v1/investigations/{investigation_id}/results` — retrieve the approved report once the investigation is completed.
- `GET /api/v1/investigations/{investigation_id}/report` — retrieve the approved report once the investigation is completed.

See `docs/API_CONTRACT.md` for payloads and `docs/DATA_SCHEMA.md` for the
canonical observation, station, sensor and provenance schemas.

## Not implemented yet

- `interval=daily` observation aggregation returns HTTP 400 `INVALID_REQUEST`; only `interval=hourly` (stored observations in the requested window) is available.
- Standalone episode endpoints defined in `docs/API_CONTRACT.md` are not implemented in this milestone. (Deterministic analysis run endpoints and asynchronous investigation endpoints are implemented as of Task 02; see below.)
- Ingestion job execution is in-process (FastAPI background task) and is not durable across restarts.
- Investigation execution is in-process (FastAPI background task) and is not durable across restarts: work that is `queued` or `running` when the API process stops is not resumed automatically, even though job status and completed reports are persisted on disk.

## Local run

From the repository root (PowerShell):

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env   # then fill in OPENAQ_API_KEY locally; never commit .env
.venv\Scripts\python.exe -m uvicorn services.api.app.main:app --reload --host 127.0.0.1 --port 8000
```

Interactive API docs: <http://127.0.0.1:8000/docs>. Health check:
<http://127.0.0.1:8000/health>.

## OpenAQ ingestion

Discovery and measurement runs can be started through the API or the CLI:

```powershell
# Discover Delhi-NCR stations and sensors (requires OPENAQ_API_KEY)
.venv\Scripts\python.exe scripts/ingest_openaq.py discover

# Retrieve historical measurements for PM2.5 sensors
.venv\Scripts\python.exe scripts/ingest_openaq.py measurements `
    --start 2026-12-01T00:00:00Z --end 2026-12-08T00:00:00Z --limit-sensors 1
```

Without `OPENAQ_API_KEY` the API returns HTTP 503 `DATA_UNAVAILABLE` for
ingestion job creation and the CLI exits with code 2; no job is queued and no
data is invented.

## Data layout

Generated data stays outside Git under `AEROTRACE_DATA_DIR` (default `data/`):

- `raw/openaq/.../<run_id>_page_<n>.json` — verbatim API payload plus retrieval metadata (endpoint, query parameters, retrieval time, HTTP status, SHA-256).
- `processed/catalogue/catalogue.json` — discovered stations and sensors.
- `processed/observations/<station_id>.json` — normalised canonical observations per station.
- `metadata/openaq/runs/<run_id>.json` — run manifest (parameters, counts, warnings, raw files, outputs, per-sensor `sensor_results` diagnostics, error). Successful empty sensor responses are recorded with `status="empty"` and `error=null`; request failures with `status="failed"` and structured error details.
- `metadata/ingestion_jobs/<job_id>.json` — persisted API job state.

## Atmospheric ingestion and deterministic analysis (Task 02)

`POST /api/v1/ingestion/jobs` additionally accepts:

- `job_type="era5"` with required `start_time`/`end_time`, optional `variables` (canonical names such as `wind_u_10m` or CDS names such as `10m_u_component_of_wind`) and `bbox`. Requires CDS credentials (`CDSAPI_KEY` + `CDSAPI_URL`, or `CDSAPI_RC` / `~/.cdsapirc`), otherwise HTTP 503 `DATA_UNAVAILABLE`.
- `job_type="firms"` with required `start_time`/`end_time`, optional `products` (for example `VIIRS_SNPP_NRT`, `MODIS_NRT`), `bbox` and `check_availability`. Requires `FIRMS_MAP_KEY`, otherwise HTTP 503 `DATA_UNAVAILABLE`.
- `job_type="atmospheric"` with required `start_time`/`end_time`, optional `sources` (default `["era5", "firms"]`; may include `openaq` when a station catalogue exists), `variables`/`products` for selected sources, `bbox` and `check_availability`. Partial source failures are reported in the job result with `source_status` and `partial_failures`; if all selected sources fail the job status is `failed`.

`POST /api/v1/analysis/runs` accepts `start_time`, `end_time`, optional `region`, `bbox`, `sources` and screening-parameter overrides in `config`. It persists the structured investigation dataset and deterministic analysis result, returns HTTP 201 with a `Location` header, and never fabricates missing data. Hypothesis summaries remain `inconclusive` with `confidence=null`.

The reproducible CLI pipeline (local-only with `--no-ingest`) is:

```powershell
.venv\Scripts\python.exe scripts/run_atmospheric_pipeline.py `
    --region Delhi-NCR --bbox 76.5,28.0,78.0,29.0 `
    --start 2026-12-15T00:00:00Z --end 2026-12-17T00:00:00Z `
    --sources openaq,era5,firms --no-ingest
```

Additional generated data paths:

- `raw/era5/<run_id>/era5_request_NNNN.nc` — raw ERA5 NetCDF responses.
- `raw/firms/<run_id>/...` — original FIRMS API responses with `MAP_KEY` redacted.
- `processed/era5/` — standardised reanalysis stores (`reanalysed`, not station observations).
- `processed/firms/detections.json` — normalised fire detections (thermal anomalies, not proof of PM2.5 contribution).
- `processed/investigation_datasets/<dataset_id>.json` — structured investigation datasets.
- `processed/analysis/<analysis_id>.json` — deterministic metrics, episodes, evidence and inconclusive hypothesis summaries.
- `metadata/era5/runs/`, `metadata/firms/runs/`, `metadata/investigation_datasets/`, `metadata/analysis/runs/` — run manifests.
- `metadata/investigation_jobs/<investigation_id>.json` — persisted asynchronous investigation job state (`queued`, `running`, `completed`, `failed`).
- `processed/investigation_reports/<investigation_id>.json` — persisted approved report (`result.report.model_dump(mode="json")`) exposed only after completion.

See `docs/DATA_SCHEMA.md` Section 14 for the unified schemas, metric list and
the documented rationale for configurable screening thresholds.

## Asynchronous investigations

`POST /api/v1/investigations` requires `analysis_id` and `episode_id`. It loads the existing persisted `AnalysisResult` and linked `InvestigationDataset` (it does not rerun ingestion or deterministic analysis), verifies that `episode_id` belongs to the analysis, persists a `queued` job, and returns HTTP 202 with a `Location` header. Clients poll `GET /api/v1/investigations/{investigation_id}` until `completed` or `failed`.

The job executes the async agent pipeline (`investigate_analysis`) in a FastAPI background task using the local agent configuration (`LocalConfig(max_tokens=1024)`, `synthetic=False`). Results and report endpoints return HTTP 409 `INVESTIGATION_NOT_COMPLETE` while queued/running and HTTP 409 `INVESTIGATION_FAILED` for failed jobs. On success both return the persisted approved report only; raw drafts, unverified/rejected claims outside that report, and backend audit data are never exposed. Execution is in-process and is not durable across restarts. Running an investigation requires the agent runtime dependencies in `agents/requirements.txt` and a reachable local Ollama provider.

## Tests

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
```

Tests use synthetic, clearly labelled fixtures and a mock HTTP transport; they
make no live OpenAQ, CDS/ERA5 or NASA FIRMS calls.
