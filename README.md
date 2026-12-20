# AeroTrace

### Physics-Informed, Uncertainty-Aware Agentic Atmospheric Forensics

AeroTrace is an AI-powered atmospheric investigation platform that analyses
winter air-pollution episodes using real-world environmental observations,
machine learning, atmospheric transport analysis and evidence-driven AI agents.

**Scientific positioning:** AeroTrace uses physics-informed diagnostics and
features grounded in meteorological variables and transport analysis. It does
not claim a physics-constrained model until explicit physical constraints are
actually implemented.

## Core Objectives

- Analyse historical air-pollution episodes.
- Integrate ground-level pollution and meteorological observations.
- Investigate potential atmospheric transport pathways.
- Evaluate competing pollution hypotheses.
- Generate evidence-backed investigation reports.
- Explicitly communicate uncertainty and data limitations.

## Technology Stack

- Core data sources: OpenAQ/CPCB, ERA5, NASA FIRMS
- Conditional/optional data sources: NOAA HYSPLIT (conditional on approved access), Sentinel-5P (optional context only)
- Frontend: React, TypeScript, Vite
- Backend: Python, FastAPI
- Machine Learning: Scikit-learn and XGBoost baselines; PyTorch reserved for optional graph-model research
- Agentic AI: Amazon Bedrock (three functional agents plus a deterministic Sensor Integrity Gate)
- Cloud: AWS (Amazon Bedrock and Amazon S3 as core components; additional services deferred)

## Approved Architecture Decisions

- Core sources are OpenAQ/CPCB ground observations, ERA5 meteorology, and NASA FIRMS fire detections.
- HYSPLIT is conditional on access; Sentinel-5P is optional context evidence.
- The investigation workflow uses three functional agents plus a deterministic Sensor Integrity Gate.
- Evaluation starts with persistence, linear regression, and XGBoost baselines.
- The transport-aware graph model is optional research only.
- Amazon Bedrock and Amazon S3 are the core AWS components; vector databases and unnecessary AWS services are deferred.

See [docs/ARCHITECTURE_DECISIONS.md](docs/ARCHITECTURE_DECISIONS.md) for the full decision record.

## Project Structure

- apps/web: Frontend
- services/api: Backend API
- agents: Agentic investigation system
- ml: Scientific models and evaluation
- data: Environmental datasets and data policy
- research: Literature and experiments
- docs: Project documentation
- infra: AWS infrastructure

Local browser/API demo and replay instructions:
[Live frontend integration](docs/LIVE_FRONTEND_INTEGRATION.md).

## Team Roles

- **Vaishnav Sunil Nair** — Project Coordinator & Backend, Data Engineering and AWS Integration Lead: `services/api/`, `ml/data_processing/`, `ml/feature_engineering/`, `data/`, `infra/`, `scripts/`.
- **Kawshik Anand** — Agentic AI & AWS Bedrock Lead: `agents/`.
- **Gautam P M** — Frontend, ML Research & Evaluation Lead: `apps/web/`, `ml/baselines/`, `ml/graph_model/`, `ml/evaluation/`, `research/`.

Ownership means primary responsibility, not exclusive permission to modify files. Vaishnav leads overall project coordination; technical decisions remain with the relevant domain owner. Integration, testing and documentation review are shared responsibilities. See [TEAM.md](TEAM.md).

## Data Policy

- Raw, intermediate, processed, large, and generated datasets remain outside Git.
- Model checkpoints and other large ML artefacts remain outside Git.
- `data/sample/` contains only small, reviewed fixtures as documented in [data/sample/README.md](data/sample/README.md).
- Synthetic fixtures must be clearly labelled and must never be presented as real observations.
- Credentials are never committed; use `.env.example` as a placeholder template only.

## Development Principles

1. Use real, traceable environmental data.
2. Never fabricate observations or model results.
3. Separate observed data, model outputs and hypotheses.
4. Do not treat correlation as proof of causation.
5. Make uncertainty and missing data explicit.
6. Evaluate models against credible baselines.
7. Keep numerical scientific calculations outside LLM reasoning.
8. Maintain a reproducible and testable codebase.
9. Use "physics-informed" until physical constraints are actually implemented.
10. Report confidence only when statistically calibrated; otherwise use the documented qualitative `evidence_strength` methodology.

## Local Backend Development

The backend is a FastAPI service in `services/api/` with OpenAQ v3 ingestion in
`ml/data_processing/openaq/`. Python 3.11 is required; use the existing `.venv`.

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env   # then set OPENAQ_API_KEY locally; never commit .env
.venv\Scripts\python.exe -m uvicorn services.api.app.main:app --reload --host 127.0.0.1 --port 8000
```

Check <http://127.0.0.1:8000/health> for the health endpoint and
<http://127.0.0.1:8000/docs> for interactive API documentation.

Run the backend tests (synthetic fixtures and mocked HTTP only; no live API calls):

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
```

Optional CLI ingestion runs (require a real `OPENAQ_API_KEY` in `.env` or the environment):

```powershell
.venv\Scripts\python.exe scripts/ingest_openaq.py discover
.venv\Scripts\python.exe scripts/ingest_openaq.py measurements --start 2026-12-01T00:00:00Z --end 2026-12-08T00:00:00Z
```

`discover` prefers the `sensors` embedded in OpenAQ location detail responses and
falls back to `/locations/{id}/sensors` only when needed (recorded as a warning).
`measurements` retrieves hourly aggregates from `/sensors/{id}/hours`; their
`period.datetimeFrom`/`period.datetimeTo` bounds give the UTC period-end timestamp
and averaging duration (`aggregation="hourly"`), and source coverage/summary
metadata is preserved on each observation record. Canonical `value` remains the
OpenAQ record `value`; `source_summary.avg` is preserved separately and never
replaces it. Source coverage bounds may end before the nominal period end when
only part of an hour was averaged. The raw `/measurements` path is labelled
`aggregation="raw"`. Measurement manifests include per-sensor `sensor_results`
diagnostics with sensor and station IDs that distinguish successful empty
responses (`status="empty"`, not a failure) from request failures
(`status="failed"`).

Raw responses, normalised datasets, run manifests and job records are written
under `data/` and remain outside Git. See [services/api/README.md](services/api/README.md)
and [data/metadata/README.md](data/metadata/README.md) for the data layout.
`interval=daily` observation aggregation and standalone episode endpoints are
not implemented in this milestone. Asynchronous investigation endpoints are
implemented as described below.

## Atmospheric Data Integration (Task 02)

ERA5 reanalysis, NASA FIRMS active-fire detections, a unified environmental data
model, deterministic forensic diagnostics, API endpoints and a reproducible CLI
pipeline are implemented in `ml/data_processing/`, `ml/feature_engineering/`,
`services/api/` and `scripts/`. Tests use synthetic fixtures and mocked HTTP
only; live retrieval requires real credentials in `.env` or the environment:

- `OPENAQ_API_KEY` for OpenAQ/CPCB station observations
- `FIRMS_MAP_KEY` for the NASA FIRMS area API
- `CDSAPI_KEY` + `CDSAPI_URL` (or `CDSAPI_RC` / `~/.cdsapirc`) for Copernicus CDS ERA5

Reproducible atmospheric pipeline (local data only with `--no-ingest`; omit it
to ingest selected sources first):

```powershell
.venv\Scripts\python.exe scripts/run_atmospheric_pipeline.py `
    --region Delhi-NCR --bbox 76.5,28.0,78.0,29.0 `
    --start 2026-12-15T00:00:00Z --end 2026-12-17T00:00:00Z `
    --sources openaq,era5,firms --no-ingest
```

A previously downloaded ERA5 NetCDF file can be ingested offline without CDS
access by passing `--era5-file PATH` with `era5` in `--sources` (and without
`--no-ingest`). The raw file is copied into `data/raw/era5/<run_id>/`, parsed
with the same standardisation path, and the manifest records
`acquisition_mode: local_file`, the original filename, size, SHA-256, file
modification time and local processing time. The local processing time is not
presented as the original CDS download time, and the full local path is not
stored in the manifest.

New API endpoints (see [docs/API_CONTRACT.md](docs/API_CONTRACT.md)):
- `GET /api/v1/environmental/coverage`
- `POST /api/v1/ingestion/jobs` with `job_type` `era5`, `firms` or `atmospheric`
- `POST /api/v1/analysis/runs`
- `GET /api/v1/analysis/runs` (persisted-run discovery, cursor pagination and scope filters)
- `GET /api/v1/analysis/runs/{analysis_id}`
- `GET /api/v1/analysis/runs/{analysis_id}/evidence`
- `POST /api/v1/investigations` (requires persisted `analysis_id` and `episode_id`; HTTP 202)
- `GET /api/v1/investigations/{investigation_id}`
- `GET /api/v1/investigations/{investigation_id}/results`
- `GET /api/v1/investigations/{investigation_id}/report`

Investigations load the existing persisted dataset and deterministic analysis,
run the async agent pipeline as an in-process FastAPI background task, and
persist job state plus the approved report on disk. Results/report endpoints
expose only the approved report (`result.report.model_dump(mode="json")`) once
completed. In-process execution is not durable across API restarts.

Deterministic diagnostics screen PM2.5 episodes and trends, ERA5 wind/BLH/
ventilation/stagnation indicators, and FIRMS fire proximity/overlap. Every
metric carries value/unit, window, spatial scope, input references, method,
missing-data limitations and provenance. Screening thresholds are configurable
operational defaults (documented in [docs/DATA_SCHEMA.md](docs/DATA_SCHEMA.md)
Section 14) and are not universal scientific thresholds. ERA5 is reanalysis,
not station observation; FIRMS detections are thermal anomalies and do not
prove PM2.5 contribution. Analysis provenance lists only sources that were
requested and available locally, and hypothesis rationales state explicitly
when ERA5 or FIRMS evidence was not requested, unavailable or failed without
implying detections exist. Hypothesis summaries stay `inconclusive` with
`confidence=null`.

## Documentation

- [Architecture decisions](docs/ARCHITECTURE_DECISIONS.md)
- [API contract](docs/API_CONTRACT.md)
- [Data schema](docs/DATA_SCHEMA.md)
- [Team charter and ownership](TEAM.md)
- [Development instructions](AGENTS.md)
- [Sample data policy](data/sample/README.md)
- [Backend service notes](services/api/README.md)
- [Generated metadata policy](data/metadata/README.md)
