# AeroTrace
## Team Charter and Responsibility Allocation

**Project:** Physics-Informed, Uncertainty-Aware Agentic Atmospheric Forensics  
**Event:** AWS Winter Hacks 2026  
**Team size:** 3  
**Version:** 1.1
**Status:** Finalised

---

# 1. Team Composition

| Member | Primary role | Technical strengths |
|---|---|---|
| Vaishnav Sunil Nair | Project Coordinator & Backend, Data Engineering and AWS Integration Lead | Python, backend, data engineering, AWS |
| Kawshik Anand | Agentic AI & AWS Bedrock Lead | Python, agentic AI, Bedrock, RAG |
| Gautam P M | Frontend, ML Research & Evaluation Lead | Python, ML, React/TypeScript, UI/UX |

# 2. Individual Responsibilities

## Member 1: Vaishnav Sunil Nair
### Project Coordinator & Backend, Data Engineering and AWS Integration Lead

**Primary responsibility:** Overall project coordination, backend architecture, environmental data engineering, reproducible data pipelines and AWS integration.

### Technical responsibilities

**Backend and API**
- Develop and maintain FastAPI services.
- Implement API endpoints, request validation, API orchestration and error handling.
- Coordinate data contracts and API integration with the other members.
- Ensure backend reliability and integration with ML and agent workflows.

**Environmental Data Engineering**
- Integrate OpenAQ/CPCB, ERA5 and NASA FIRMS data sources.
- Build reproducible ingestion pipelines.
- Preserve raw data, metadata, provenance and source identifiers.
- Implement preprocessing and data-quality validation.
- Organize canonical datasets, manifests and data provenance.

**Feature Engineering**
- Develop and maintain environmental feature engineering for analysis and ML.
- Ensure features are reproducible and avoid temporal and spatial data leakage.

**AWS Integration**
- Integrate backend services with AWS infrastructure.
- Coordinate deployment integration within the approved architecture.
- Support deployment testing and operational monitoring.

### Directory ownership

- `services/api/`
- `ml/data_processing/`
- `ml/feature_engineering/`
- `data/`
- `infra/`
- `scripts/`

## Member 2: Kawshik Anand
### Agentic AI & AWS Bedrock Lead

**Primary responsibility:** Design and implementation of the evidence-driven AI investigation system, agent workflows and Amazon Bedrock integration.

### Technical responsibilities

**Agentic AI**
- Integrate Amazon Bedrock.
- Implement agent orchestration and workflows for the agreed three-agent architecture.
- Implement the Atmospheric Dynamics Agent.
- Implement the Regional Transport and Source Evidence Agent.
- Implement the Chief Forensics Agent.
- Implement evidence verification and report generation.
- Define and maintain structured agent outputs.

**RAG and Evidence Retrieval**
- Implement RAG and retrieval components where required.
- Maintain source references and provenance.
- Ensure agents retrieve actual evidence instead of generating unsupported explanations.
- Ensure agents consume validated backend data and never fabricate observations.

**AI Integration**
- Coordinate with the backend, data and ML leads.
- Integrate numerical model outputs into agent workflows.
- Ensure LLMs do not fabricate measurements or replace scientific calculations.

### Directory ownership

- `agents/`

Kawshik owns the implementation of the Bedrock and RAG components within the agreed agent architecture.

## Member 3: Gautam P M
### Frontend, ML Research & Evaluation Lead

**Primary responsibility:** React frontend, ML research, baseline development, graph-model experimentation and model evaluation.

### Technical responsibilities

**Frontend and UI/UX**
- Build the React user interface.
- Create maps, charts, station views and investigation reports.
- Ensure the frontend consumes the agreed API contracts.
- Ensure the frontend distinguishes observed measurements from predictions and inferred conclusions.

**Machine Learning and Research**
- Develop and compare ML baselines.
- Evaluate model performance and document results.
- Lead graph-model experimentation where justified by baseline results.
- Maintain research methodology and experimental documentation.
- Coordinate model input requirements and evaluation with the backend and data lead.

### Directory ownership

- `apps/web/`
- `ml/baselines/`
- `ml/graph_model/`
- `ml/evaluation/`
- `research/`

# 3. Directory Ownership Matrix

| Repository directory | Primary owner |
|---|---|
| `apps/web/` | Gautam |
| `services/api/` | Vaishnav |
| `agents/` | Kawshik |
| `ml/data_processing/` | Vaishnav |
| `ml/feature_engineering/` | Vaishnav |
| `ml/baselines/` | Gautam |
| `ml/graph_model/` | Gautam |
| `ml/evaluation/` | Gautam |
| `data/` | Vaishnav |
| `research/` | Gautam |
| `infra/` | Vaishnav |
| `scripts/` | Vaishnav |
| `tests/` | Shared, according to module ownership |
| `docs/` | Shared, coordinated by all members |
| Root configuration files | Shared, coordinated changes |

Directory ownership means primary responsibility and approval for changes, not exclusive permission to contribute.

# 4. Shared Responsibilities

All three members are responsible for:

1. Integrating their components with the rest of the application.
2. Writing and running tests for their contributions.
3. Participating in technical reviews.
4. Maintaining documentation for their modules.
5. Debugging integration failures.
6. Supporting the final demonstration.
7. Ensuring scientific and technical accuracy.
8. Sharing integration planning, testing, documentation review and final delivery.

No member should consider their work complete merely because their individual component runs locally.

It must integrate with the overall AeroTrace workflow.

# 5. Integration Contracts

To prevent conflicting implementations, the team agrees to the following interfaces.

### Data contract

Vaishnav is responsible for preparing validated environmental datasets, canonical data organization, manifests and provenance.

The datasets must preserve:
- Source information.
- Timestamps and timezone conventions.
- Geographic coordinates.
- Measurement units.
- Missing-data indicators.
- Data quality information.

Gautam defines model input requirements and evaluation splits from these validated datasets; Kawshik consumes them through agent tools.

### ML contract

Gautam defines the model evaluation methodology and works with Vaishnav on the preprocessing and inference interface.

Models must accept documented inputs and return structured outputs.

### Agent contract

Kawshik's agents consume structured observations and model outputs.

They must return:
- Hypothesis.
- Supporting evidence.
- Contradictory evidence.
- Evidence references.
- Confidence or uncertainty.
- Limitations.

### API contract

Vaishnav owns the backend API and coordinates response schemas with Kawshik and Gautam before implementation.

### Frontend contract

Gautam owns the frontend and consumes the agreed API contracts.

The frontend must distinguish observed measurements from predictions and inferred conclusions.

# 6. Git and Collaboration Rules

The team will work exclusively on the `main` branch.

There will be:
- No feature branches.
- No development branches.
- No pull-request workflow.

All members must follow these rules:

1. Pull the latest `main` before starting work.
2. Check whether another member is modifying the same files.
3. Avoid simultaneous edits to the same module.
4. Commit small, logically grouped changes.
5. Push completed changes regularly.
6. Do not force-push.
7. Resolve conflicts carefully rather than overwriting another member's work.
8. Coordinate shared configuration and API changes before implementation.

Each member is primarily responsible for maintaining their owned directories.

# 7. Project Coordination and Decision-Making

## Project Coordinator: Vaishnav Sunil Nair

Vaishnav is the overall Project Coordinator in addition to his backend, data engineering and AWS integration responsibilities. The coordinator is responsible for:
- Overall project direction and roadmap.
- Deliverable tracking and deadline coordination.
- Cross-team integration coordination.
- Resolving overlapping responsibilities.
- Hackathon compliance.
- Final submission and demonstration readiness.
- Coordinating project-wide documentation and integration reviews.

Integration planning, testing and documentation review remain shared responsibilities across all members.

Each member coordinates work in their owned directories and is the primary decision-maker for their domain.

Technical decisions remain with the relevant domain owner.

For cross-domain architectural changes, all three members must agree before implementation.

# 8. Definition of Done

A component is considered complete only when:

- Its functionality is implemented.
- It uses the agreed interfaces.
- It has been tested.
- Its output is documented.
- It integrates with the rest of AeroTrace.
- It does not fabricate data or produce unsupported conclusions.

# 9. Final Team Commitment

AeroTrace is a shared research and engineering project.

The three members own distinct technical workstreams but share responsibility for delivering one functional product.

The objective is not to build three independent modules. It is to build one integrated atmospheric investigation platform.

**Vaishnav:** Project coordination, backend, data engineering and AWS integration.
**Kawshik:** Agentic AI, Bedrock and evidence-driven reasoning.
**Gautam:** Frontend, ML research and evaluation.

**All three:** Integration, testing, documentation review and final delivery.
