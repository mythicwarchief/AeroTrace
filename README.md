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

## Documentation

- [Architecture decisions](docs/ARCHITECTURE_DECISIONS.md)
- [API contract](docs/API_CONTRACT.md)
- [Data schema](docs/DATA_SCHEMA.md)
- [Team charter and ownership](TEAM.md)
- [Development instructions](AGENTS.md)
- [Sample data policy](data/sample/README.md)
