@'
# AeroTrace

### Physics-Constrained, Uncertainty-Aware Agentic Atmospheric Forensics

AeroTrace is an AI-powered atmospheric investigation platform that analyses
winter air-pollution episodes using real-world environmental observations,
machine learning, atmospheric transport analysis and evidence-driven AI agents.

## Core Objectives

- Analyse historical air-pollution episodes.
- Integrate ground-level pollution and meteorological observations.
- Investigate potential atmospheric transport pathways.
- Evaluate competing pollution hypotheses.
- Generate evidence-backed investigation reports.
- Explicitly communicate uncertainty and data limitations.

## Technology Stack

- Frontend: React, TypeScript, Vite
- Backend: Python, FastAPI
- Machine Learning: PyTorch, Scikit-learn, XGBoost
- Agentic AI: Amazon Bedrock
- Cloud: AWS

## Project Structure

- apps/web: Frontend
- services/api: Backend API
- agents: Agentic investigation system
- ml: Scientific models and evaluation
- data: Environmental datasets
- research: Literature and experiments
- docs: Project documentation
- infra: AWS infrastructure

## Development Principles

1. Use real, traceable environmental data.
2. Never fabricate observations or model results.
3. Separate observed data, model outputs and hypotheses.
4. Do not treat correlation as proof of causation.
5. Make uncertainty and missing data explicit.
6. Evaluate models against credible baselines.
7. Keep numerical scientific calculations outside LLM reasoning.
8. Maintain a reproducible and testable codebase.

## Current Status

Initial repository setup.
'@ | Set-Content README.md