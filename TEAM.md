# AeroTrace
## Team Charter and Responsibility Allocation

**Project:** Physics-Constrained, Uncertainty-Aware Agentic Atmospheric Forensics  
**Event:** AWS Winter Hacks 2026  
**Team size:** 3  
**Version:** 1.0  
**Status:** Finalised

---

# 1. Team Composition

| Member | Primary role | Technical strengths |
|---|---|---|
| Vaishnav Sunil Nair | Project Coordinator, ML Research & Frontend Lead | Python, ML, UI/UX |
| Gautam P M | Agentic AI & RAG Lead | Python, ML, RAG |
| Kawshik Anand | Backend, Data Engineering & ML Integration Lead | ML, Python, Backend |

# 2. Individual Responsibilities

## Member 1: Vaishnav Sunil Nair
### Project Coordinator, ML Research & Frontend Lead

**Primary responsibility:** Product direction, scientific model development, user experience and overall coordination.

### Technical responsibilities

**Frontend and UI/UX**
- Design the overall AeroTrace user experience.
- Develop the React + TypeScript application.
- Build the investigation dashboard.
- Implement geospatial visualisation and pollution maps.
- Develop pollution and meteorological charts.
- Build the investigation report interface.
- Ensure the product is understandable to non-technical users.

**Machine Learning and Research**
- Lead model research and algorithm selection.
- Develop and evaluate baseline models.
- Participate in the transport-aware graph model design.
- Define evaluation methodology and success metrics.
- Validate scientific claims and model outputs.
- Coordinate research documentation.

**Project Coordination**
- Maintain the overall development roadmap.
- Coordinate integration between all three members.
- Track deliverables and deadlines.
- Resolve overlapping responsibilities.
- Ensure the project meets hackathon submission requirements.
- Coordinate the final demonstration and presentation.

### Directory ownership

- `apps/web/`
- `ml/baselines/`
- `ml/graph_model/`
- `ml/evaluation/`
- `research/`

## Member 2: Gautam P M
### Agentic AI & RAG Lead

**Primary responsibility:** Design and implementation of the evidence-driven AI investigation system.

### Technical responsibilities

**Agentic AI**
- Design the multi-agent investigation architecture.
- Implement the Atmospheric Dynamics Agent.
- Implement the Regional Transport Agent.
- Implement the Chief Forensics / Evidence Verification Agent.
- Integrate Amazon Bedrock.
- Implement agent orchestration and tool calling.
- Define structured agent outputs.
- Implement evidence verification and uncertainty-aware reporting.

**RAG and Evidence Retrieval**
- Design the evidence retrieval architecture.
- Implement retrieval over environmental observations and research material where appropriate.
- Maintain source references and provenance.
- Ensure agents retrieve actual evidence instead of generating unsupported explanations.
- Implement evidence-grounded report generation.

**AI Integration**
- Coordinate with the ML and backend leads.
- Integrate numerical model outputs into agent workflows.
- Ensure LLMs do not fabricate measurements or replace scientific calculations.

### Directory ownership

- `agents/`

Gautam also owns the implementation of the Bedrock and RAG components within the agreed agent architecture.

## Member 3: Kawshik Anand
### Backend, Data Engineering & ML Integration Lead

**Primary responsibility:** Backend architecture, environmental data processing, API development and system integration.

### Technical responsibilities

**Backend Engineering**
- Design and implement the FastAPI backend.
- Develop API endpoints.
- Handle communication between the frontend, ML pipeline and agent system.
- Implement data validation and error handling.
- Define API contracts and response schemas.
- Ensure backend reliability.

**Environmental Data Engineering**
- Implement environmental dataset ingestion pipelines.
- Process CPCB monitoring observations.
- Integrate ERA5 meteorological data.
- Integrate NASA FIRMS and relevant satellite observations.
- Handle timestamps, units, missing observations and geographic metadata.
- Prepare clean datasets for ML and agent workflows.

**ML Integration**
- Implement preprocessing and feature engineering.
- Integrate trained model inference into the backend.
- Coordinate model input/output contracts with Vaishnav.
- Ensure reproducible data processing.

**AWS and Deployment**
- Implement backend-facing AWS integrations.
- Coordinate API deployment and infrastructure.
- Integrate S3 storage and relevant AWS services.
- Support deployment testing and operational monitoring.

### Directory ownership

- `services/api/`
- `ml/data_processing/`
- `ml/feature_engineering/`
- `data/`
- `infra/`
- `scripts/`

# 3. Directory Ownership Matrix

| Repository directory | Primary owner |
|---|---|
| `apps/web/` | Vaishnav |
| `services/api/` | Kawshik |
| `agents/` | Gautam |
| `ml/data_processing/` | Kawshik |
| `ml/feature_engineering/` | Kawshik |
| `ml/baselines/` | Vaishnav |
| `ml/graph_model/` | Vaishnav |
| `ml/evaluation/` | Vaishnav |
| `data/` | Kawshik |
| `research/` | Vaishnav |
| `infra/` | Kawshik |
| `scripts/` | Kawshik |
| `tests/` | Shared, according to module ownership |
| `docs/` | Shared, coordinated by Vaishnav |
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

No member should consider their work complete merely because their individual component runs locally.

It must integrate with the overall AeroTrace workflow.

# 5. Integration Contracts

To prevent conflicting implementations, the team agrees to the following interfaces.

### Data contract

Kawshik is responsible for preparing validated environmental datasets.

The datasets must preserve:
- Source information.
- Timestamps and timezone conventions.
- Geographic coordinates.
- Measurement units.
- Missing-data indicators.
- Data quality information.

### ML contract

Vaishnav defines the model evaluation methodology and works with Kawshik on the preprocessing and inference interface.

Models must accept documented inputs and return structured outputs.

### Agent contract

Gautam's agents consume structured observations and model outputs.

They must return:
- Hypothesis.
- Supporting evidence.
- Contradictory evidence.
- Evidence references.
- Confidence or uncertainty.
- Limitations.

### API contract

Kawshik owns the backend API and coordinates response schemas with Vaishnav and Gautam before implementation.

### Frontend contract

Vaishnav owns the frontend and consumes the agreed API contracts.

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

# 7. Decision-Making Structure

**Project Coordinator: Vaishnav Sunil Nair**

The coordinator is responsible for:
- Overall project direction.
- Deliverable tracking.
- Integration coordination.
- Hackathon compliance.
- Final submission readiness.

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

**Vaishnav:** Product direction, scientific ML research and frontend.  
**Gautam:** Agentic AI, RAG and evidence-driven reasoning.  
**Kawshik:** Backend, environmental data engineering and ML integration.

**All three:** Integration, testing, research quality and final delivery.