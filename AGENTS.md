# AeroTrace - Development Instructions

## Project Identity

AeroTrace is a scientific atmospheric investigation platform.
Its objective is to investigate winter air-pollution episodes using
real environmental observations, scientific models and agentic AI.

## Architecture

- Frontend: React + TypeScript + Vite.
- Backend: Python + FastAPI.
- ML: PyTorch, Scikit-learn and XGBoost.
- Agentic AI: Amazon Bedrock.
- Cloud: AWS.

Keep frontend, backend, scientific modelling and agent workflows modular.

## Team Ownership

- **Vaishnav Sunil Nair** — Project Coordinator & Backend, Data Engineering and AWS Integration Lead: `services/api/`, `ml/data_processing/`, `ml/feature_engineering/`, `data/`, `infra/`, `scripts/`.
- **Kawshik Anand** — Agentic AI & AWS Bedrock Lead: `agents/`.
- **Gautam P M** — Frontend, ML Research & Evaluation Lead: `apps/web/`, `ml/baselines/`, `ml/graph_model/`, `ml/evaluation/`, `research/`.

Ownership means primary responsibility, not exclusive permission to modify files. Vaishnav leads overall project coordination, including roadmap, deliverables, cross-team integration and final submission readiness. Technical decisions remain with the relevant domain owner. Integration, testing and documentation review are shared responsibilities. See `TEAM.md`.

## Scientific Integrity

- Never fabricate environmental measurements.
- Never invent dataset coverage or API responses.
- Preserve source, timestamp, units and geographic metadata.
- Handle missing and inconsistent observations explicitly.
- Satellite column measurements are not direct surface PM2.5 measurements.
- Fire detections alone do not establish pollution causation.
- Distinguish correlation, evidence and causal attribution.
- Allow inconclusive findings when evidence is insufficient.
- Use reproducible numerical code for scientific calculations.

## Machine Learning

- Establish simple baselines before advanced architectures.
- Prevent temporal and spatial data leakage.
- Use event-held-out and station-held-out evaluation where appropriate.
- Report MAE, RMSE and relevant pollution-event metrics.
- Do not claim model superiority without experimental evidence.
- Keep training, inference and evaluation code separate.

## Agentic AI

- Agents must invoke real analytical tools.
- Do not implement agents as simple prompt-only chatbots.
- LLMs must not invent measurements or perform authoritative numerical calculations.
- Use structured outputs with evidence references.
- Include verification of supporting and contradictory evidence.
- Record the provenance of generated findings.

## Engineering Rules

- Work exclusively on the main branch.
- Do not create additional Git branches.
- Prefer small, testable changes.
- Write tests for important functionality.
- Never commit secrets, credentials or private keys.
- Do not add dependencies without explaining their purpose.
- Do not overwrite existing project documentation without permission.
- Do not deploy or create paid AWS resources without explicit approval.
- Keep large datasets and model checkpoints out of Git.
- Update README documentation when architecture changes.

## Development Workflow

Before implementing a major feature:
1. Inspect the existing repository.
2. Explain the proposed implementation.
3. Identify required dependencies.
4. Implement incrementally.
5. Run relevant tests.
6. Report files changed and test results.