# AeroTrace Architecture Decisions

- **Version:** 1.0
- **Status:** Approved
- **Date:** 2026-12-17

This record captures the architectural decisions approved after the technical assessment. It complements [API_CONTRACT.md](API_CONTRACT.md) and [DATA_SCHEMA.md](DATA_SCHEMA.md) and does not replace team ownership in [TEAM.md](../TEAM.md).

## ADR-001: Core, conditional and optional environmental data sources

**Decision**

- Core sources: OpenAQ/CPCB ground observations, ERA5 meteorology, and NASA FIRMS fire detections.
- NOAA HYSPLIT trajectories are conditional on approved access. If access is unavailable, transport evidence must be reported as unavailable or inconclusive; no substitute data may be fabricated.
- Sentinel-5P is optional context evidence only. It is not a surface PM2.5 measurement and must not block the core workflow.

**Consequences**

- Ingestion, manifests, validation, and evidence tools prioritise the three core sources.
- Every source retains provider, licence, timestamp, unit, coverage, and provenance metadata.
- Missing or unavailable optional evidence is represented explicitly as missing evidence or a limitation.

## ADR-002: Three functional agents plus a deterministic Sensor Integrity Gate

**Decision**

- Functional LLM agents:
  1. Atmospheric Dynamics Agent
  2. Regional Transport and Source-Evidence Agent
  3. Chief Forensics Agent
- Sensor Integrity Gate: a deterministic validation component, not an LLM agent.
- Satellite and fire evidence are handled through analytical tools within the functional agent workflow rather than as separate LLM agents.
- Agents must call actual analytical tools, return schema-validated structured outputs, reference evidence and claim IDs, and record execution provenance.
- A deterministic verifier checks citations, numeric fidelity, time/scope alignment, evidence-type validity, contradictory evidence, language guardrails, and provenance.
- LLMs must not invent measurements or perform authoritative numerical calculations.
- Vector databases and retrieval-augmented generation over measurements are deferred until the core evidence workflow is complete.

**Consequences**

- The agent implementation is smaller, cheaper, and easier to verify than a five-agent architecture.
- Sensor validation and evidence verification remain deterministic and testable.
- If Bedrock is unavailable, a deterministic report fallback can still render verified tool outputs.

## ADR-003: Baselines before advanced models

**Decision**

- Evaluation starts with, and reports against:
  1. Persistence baseline
  2. Regularised linear regression baseline
  3. XGBoost baseline
- Temporal and station-held-out evaluation splits are required; preprocessing must be fitted only on training folds and future information must not leak into predictors.
- Transport-aware features may be added after the baselines are established and compared under the same evaluation protocol.
- The transport-aware graph model is optional research only. It is not an MVP requirement, and no superiority claim may be made without experimental evidence.
- The project uses the term **physics-informed** for diagnostics and features based on meteorological variables. It must not claim to be **physics-constrained** until actual physical constraints are implemented in a model.

**Consequences**

- Reported metrics are compared against credible baselines rather than a graph model alone.
- Model evaluation must report MAE, RMSE, and relevant pollution-event metrics honestly, including when transport features do not improve performance.
- The graph model can be explored without jeopardising the core investigation workflow.

## ADR-004: Minimal AWS architecture

**Decision**

- Amazon Bedrock and Amazon S3 are the core AWS components.
  - Amazon Bedrock provides server-side agent reasoning through the Converse API.
  - Amazon S3 stores curated datasets, manifests, cached evidence, investigation artefacts, and reports.
- Defer vector databases, Bedrock Knowledge Bases/Agents, and unnecessary AWS services. Additional services such as SQS, DynamoDB, API Gateway, EventBridge, Lambda, or dedicated vector stores should be added only when a concrete need is demonstrated.
- No AWS resources or paid resources will be provisioned without explicit approval.
- Deployment compute and frontend hosting are selected at the deployment milestone with a minimal-footprint design.

**Consequences**

- The MVP has few moving parts and a lower cost/complexity risk.
- Local development remains first-class; AWS deployment follows a working local vertical slice.
- Vector search is not part of the critical path; structured evidence retrieval and deterministic tools are preferred.

## ADR-005: Scientific positioning and epistemic contract

**Decision**

- Use **Physics-Informed, Uncertainty-Aware Agentic Atmospheric Forensics** as the project description. Do not use "Physics-Constrained" until physical constraints are actually implemented.
- Separate workflow status (`queued`, `running`, `completed`, `failed`) from hypothesis outcome (`supported`, `partially_supported`, `unsupported`, `inconclusive`).
- Hypothesis `confidence` must be `null` unless produced by a documented, statistically calibrated procedure with validation metadata.
- Use qualitative `evidence_strength` (`low`, `moderate`, `high`) with a documented heuristic methodology and rationale; it is not a probability.
- Do not claim causation from correlation, fire detections, trajectories, or satellite columns. Inconclusive outcomes are valid.
- Keep direct observations, numerical model outputs, interpretations, hypotheses, and unresolved questions distinct.

**Consequences**

- API payloads and reports cannot present uncalibrated LLM confidence scores as probabilities.
- Scientific claims in the UI and reports are traceable to evidence and verification metadata.
- The investigation workflow can complete successfully while one or more hypotheses remain inconclusive.

## ADR-006: Data and repository hygiene

**Decision**

- Raw, intermediate, processed, large, or generated datasets and model checkpoints remain outside Git.
- `data/sample/` is limited to small, reviewed fixtures governed by [data/sample/README.md](../data/sample/README.md); synthetic fixtures must be labelled and never presented as real observations.
- Credentials are never committed; `.env.example` contains placeholders only, and local credentials are kept outside version control.
- Malformed shell wrappers or accidental command text must not remain in versioned documentation or configuration.

**Consequences**

- Repository clones remain lightweight and safe.
- Large data and secrets are handled through local storage, data manifests, or approved cloud storage.
