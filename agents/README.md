# AeroTrace agents — local evidence access

For the audited commit inventory, exact public interfaces and coordinated Git
handoff commands, see [team handoff](HANDOFF.md).

## Actual Task 02 backend integration

The backend at `c8f5eb7` is now supported directly, using its actual
`InvestigationDataset` and `AnalysisResult` models. No provisional JSON is
required:

```python
from agents.analysis_adapter import adapt_analysis_result, investigate_analysis
from agents.pipeline import run_complete_investigation

backend = adapt_analysis_result(dataset, analysis)
result = await run_complete_investigation(backend)
# Or use the off-loop adapter convenience entry point:
result = await investigate_analysis(dataset, analysis)
```

`AnalysisEvidence` implements the existing trusted backend read interface.
It preserves original evidence IDs, joins by `metric.evidence_id`, checks scope
and source availability, retains all three native hypothesis summaries separately,
and keeps unrequested FIRMS/null values as unknown—not zero. No scientific
calculations or extra model calls were added. The provisional adapter remains.

**Real files remain absent:** no real-data validation or new live Ollama run is
claimed. The native-model synthetic fixture completes all three agents through
scripted SDK responses; software tests include reproducibility using Vaishnav's
unchanged function. Current results and real-file blockers are in
[actual integration record](ACTUAL_BACKEND_INTEGRATION.md). Exact signatures,
return types, dependencies and usage are in [backend handoff](BACKEND_HANDOFF.md).

```sh
agents/.venv/bin/python -m agents.demo real-analysis --check-only --reproduce
agents/.venv/bin/python -m unittest agents.tests.real_analysis_check -v
agents/.venv/bin/python -m agents.demo real-analysis
```

The first two are opt-in file checks with no Ollama; they fail clearly until
the two requested local JSON files arrive. The third runs the actual local
investigation and records every attempt; explicit `--dataset`/`--analysis`
paths are supported. No environmental data retrieval or synthetic fallback.

The internal display schema remains `internal-report-v1`, with native backend
metadata added under `report.integrity.backend_analysis`; full native analysis
is in `CompleteInvestigation.backend_audit`, not an LLM prompt. See the
[frontend handoff](FRONTEND_HANDOFF.md) for the safe display boundary.

The sections below retain the historical provisional integration record.

## Phase 10/11 backend integration and handoff (provisional, synthetic-tested)

`services/api/` and `apps/web/` are not present in this checkout. No HTTP route,
persistence or real backend payload was implemented or claimed. The one
backend-facing agent entry point is:

```python
from agents.backend_integration import investigate_backend_payload

outcome = await investigate_backend_payload(payload, synthetic=True)
```

It validates one provisional Task 02 payload, binds identity optionally,
executes `run_complete_investigation()` once and returns
`BackendInvestigationResult` (`backend-integration-v1`) with the internal
`InvestigationReportDraft` (`internal-report-v1`) and structured diagnostics.
Invalid payloads/references are rejected before inference; cancellation,
deadlines, failures, budgets and concurrent requests follow the existing
lifecycle behavior.

Canonical public publication is deliberately separate from the internal report:
`agents.publication.build_canonical_report(internal, inputs=...)` returns
`canonical-publication-v1` with `status="ready"` only when reviewed canonical
metadata/evidence/hypotheses/rubric are supplied; otherwise it returns
structured `status="blocked"` diagnostics and preserves the internal report.
See:

- [backend handoff (Vaishnav)](BACKEND_HANDOFF.md) — entry point, provisional
  payload semantics and unresolved contract gaps.
- [frontend handoff (Gautam)](FRONTEND_HANDOFF.md) — actual report schema,
  labelled synthetic JSON and display rules for success, inconclusive,
  qualified, failed-specialist, missing-source, rejected and unavailable-vs-zero
  cases.
- [Phase 10/11 evaluation](INTEGRATION_EVALUATION.md) — all non-aggregated
  denominators, recorded final live complete/missing attempts, timing, actual
  tool-to-evidence-to-report citation, and the <3-minute demo sequence.
- Labelled examples: `agents/examples/internal-report-example.json`,
  `internal-report-example.md`, `canonical-publication-blocked-example.json`.

Final local checks: **255 tests passing** and `pip check` clean. No cloud,
Bedrock, new dependencies or system changes were used.

## Deterministic verification and internal reports

```python
from agents.verifier import FactClaim, VerificationReport, verify_investigation
from agents.reporting import InvestigationReportDraft, generate_report, render_markdown
from agents.pipeline import CompleteInvestigation, run_complete_investigation
```

```python
def verify_investigation(
    draft: InvestigationDraft, backend: Backend, *,
    claims: Sequence[FactClaim] = (), checked_at: datetime | None = None,
) -> VerificationReport: ...

def generate_report(
    draft: InvestigationDraft, verification: VerificationReport, backend: Backend, *,
    synthetic: bool = False,
) -> InvestigationReportDraft: ...

def render_markdown(report: InvestigationReportDraft) -> str: ...

async def run_complete_investigation(
    backend: Backend, question: str | None = None, *,
    config: LocalConfig | None = None, factory: Callable = build_model,
    limits: InvestigationLimits | None = None, synthetic: bool = False,
) -> CompleteInvestigation: ...
```

`Backend` is a bound `Task02Evidence | BackendEvidence`. Use the same
trusted snapshot for investigation, verification and reporting.
`run_investigation()` still returns the unchanged unverified draft.
`CompleteInvestigation` returns `draft`, `verification`, `report` and
`timing` (investigation, verification, report generation and total
milliseconds). It does not rerun inference or reset the execution budget.

The verifier replays scoped reads against snapshot data to check ID,
record, selector and reuse integrity. An older generic lookup without a
recorded selector cannot establish retrieval provenance. Exact factual
bindings include the original field, value, unit, calculation metadata,
scope and lineage. No rounding tolerance is used. Missing methodology
qualifies the source; an exact copy confirms only what the backend
reported. Unscoped canonical calculations and ambiguous Task 02
multi-record metric bindings are withheld. Whole-draft identity/scope
mismatch raises `ValueError`; claim failures and missing retrieval
provenance are reported as structured verification issues.

Claim statuses follow the public vocabulary: `verified`, `failed`,
`not_verified`. Model interpretations are audited and classified as
rejected or review-required; they are never promoted by citation alone.
The internal aggregate may say `review_required` or `failed` in addition
to `passed` / `passed_with_rejections`. These internal statuses are not
public `VerificationResult` values. If verification timestamp stability
matters, pass a trusted UTC `checked_at`. The report built from that
verification is deterministic. `generate_report()` checks a stored
verification against the current draft and backend without inference.

**Frontend:** serialize only `result.report.model_dump(mode="json")`
for display. It includes `schema_version="internal-report-v1"`, nullable
episode identity, synthetic designation, scope, `integrity`, `findings`
(per-agent status/qualification), hypotheses, exact `claims`, an
`evidence` index with `provenance_ids` / embedded provenance, opposite
evidence references, shared dependencies, missing sources, uncertainty,
verification and execution metadata. Treat source fields as text.
`render_markdown()` uses that same object. The full `draft` and
`verification.claims` retain original model prose for audit and are not a
public display payload. Rejected or review-required prose is withheld
from every summary, hypothesis and conclusion. Report hypotheses are
inconclusive where only review-required interpretation exists; unavailable
mechanisms are not assigned fabricated findings.

Failure or no publishable facts yields `deterministic_fallback`; eligible
backend facts and completed stage status remain available. Report
`publication_status="internal_only"` is intentional: the public contract
requires a non-null episode, canonical reciprocal claim links, coverage
and freshness and an operational evidence-strength rating. Confidence,
calibration and evidence strength remain null internally. Phase 10 needs
the approved mapping/rubric and final backend models before publication.

Transport can recover once from invalid arguments to a selected
no-argument analytical tool. The rejected model attempt stays in the
ledger; only application-created `{}` reads execute. Recovery consumes
the sole agent repair and a global repair; the failed dispatch consumes
the global tool budget. There are still at most eight valid transport
reads. No additional selection model call or second repair is made.

```sh
agents/.venv/bin/python -m agents.demo complete-report
agents/.venv/bin/python -m agents.demo complete-report-markdown
agents/.venv/bin/python -m agents.demo report-saved --draft agents/evaluation/verified-investigation-live.jsonl
```

The first two commands use local Ollama on labelled synthetic evidence.
`report-saved` verifies a saved standard synthetic draft without Ollama.
See [verification and reporting evaluation](VERIFICATION_EVALUATION.md).

## Chief Forensics and sequential investigation drafts

```python
from agents.chief import synthesize_findings, ChiefFinding
from agents.orchestrator import run_investigation, InvestigationDraft
from agents.execution import InvestigationLimits
```

Public asynchronous interfaces:

```python
async def synthesize_findings(
    backend, atmospheric_result: dict, transport_result: dict, *,
    config=None, factory=build_model, question: str | None = None,
) -> dict: ...

async def run_investigation(
    backend, question: str | None = None, *, config=None, factory=build_model,
    limits: InvestigationLimits | None = None,
) -> InvestigationDraft: ...
```

`backend` is a bound `Task02Evidence | BackendEvidence`, not an arbitrary
payload. Pass the existing adapter's validated snapshot once. The Chief
does **not** run either specialist. Its return uses the existing
`{metadata, error, evidence, finding}` execution envelope; `finding` is a
serialized `ChiefFinding` or null. Identity mismatches and changed input
evidence raise `ValueError` before inference. Semantic input conflicts
are recorded as failed interpretations, not negative measurements.

`ChiefFinding` contains `investigation_id`, nullable `episode_id`,
`agent_id="chief_forensics"`, two named hypothesis drafts (`atmospheric`,
`transport`), `agreements`, `disagreements`, `uncertainty`, `conclusion`,
specialist execution outcomes and original findings, shared dependencies,
missing evidence, limitations, and authoritative evidence states.
Each hypothesis has `hypothesis`, one approved `outcome`, supporting and
contradictory original evidence IDs, and `justification`. There is no
confidence number, ranking or evidence-strength rubric.

The Chief uses the same Strands runner with a separate narrative schema
and grounding hook, not a forged specialist identity. It reuses detached
analytical rows only after checking snapshot equality, identity and
retrieval-ledger provenance. `metadata.reused_evidence` identifies the
source agent, invocation and original tool; these are **not new calls**.
The small selection surface normally offers quality and any missing
analytical channels. Questions explicitly requesting an evidence ID or
provenance enable those scoped lookups with known IDs supplied to the
selection turn. It also reads explicit contradiction links for both
domain hypotheses. Chief reads are bounded at four; specialist limits
remain six and eight. A quality check spans both specialist domains.

`run_investigation` validates context/availability, retains existing gate
results, then runs atmosphere → transport → Chief sequentially. Each
agent gets fresh model conversations and a separate ledger. Fixed concise
domain questions keep specialists in scope; the supplied investigation
question goes to synthesis and is preserved in the returned draft.
Only canonical observations actually passed to `BackendEvidence` invoke
the existing integrity gate at snapshot construction. Aggregated Task 02
evidence is **not** described as raw sensor validation.

`InvestigationDraft` serializes with `.model_dump(mode="json")` or
`.model_dump_json()`. Its fields are identity, `draft`, `verification_status`,
`execution_status`, `error`, `question`, `context`, `integrity`,
`specialists`, `chief`, `progress`, `metadata`, and `summary_origin`.
Stage events have stage/state/timestamp/detail. Nested execution envelopes
retain findings, errors, actual tool calls, evidence IDs, usage, repairs
and per-agent latency. Total counters and latency are in draft metadata.

Default `InvestigationLimits`: 240 seconds, nine model invocations,
18 dispatched tool calls and three repairs across the entire investigation.
Each agent still permits at most one repair; there is no outer retry loop.
These task-local counters include failed dispatches, but denied attempts
remain labelled in the agent ledger without consuming a dispatched-call
slot. Model counts reflect SDK invocation attempts, not successful answers.
Per-call local timeouts remain enforced. Oversized prompts fail closed;
essential evidence is not silently truncated.

Failure behavior:

| Situation | Draft behavior |
|---|---|
| No readable investigation evidence | blocked; no model calls |
| One specialist fails | other still executes; Chief may produce qualified synthesis; incomplete |
| Both specialists fail | failed; Chief skipped |
| Chief invalid/unavailable | incomplete; useful specialist findings retained |
| Investigation budget exhausted | remaining stages skipped; counters and prior work retained |
| Deadline exhausted | incomplete draft with interrupted stage metadata |
| Caller cancels | `CancelledError` re-raised; `.investigation_draft` holds partial work |

All results are drafts with `verification_status="not_verified"`.
`execution_status="completed"` means workflow execution succeeded, **not**
that environmental conclusions are verified. `summary_origin` describes
application status assembly, not successful deterministic AI reasoning.
Phase 8 can consume these drafts and evidence ledgers; Phase 9 can render
verified results later. These internal drafts deliberately do not weaken
the canonical public `InvestigationResult` publication contract.

```sh
agents/.venv/bin/python -m agents.demo investigation
agents/.venv/bin/python -m agents.demo investigation-missing
agents/.venv/bin/python -m agents.demo investigation-zero
agents/.venv/bin/python -m unittest discover -s agents/tests -v
agents/.venv/bin/python -m pip check
```

The demos are labelled **synthetic**, execute real local Strands/Ollama
calls and print the full combined JSON draft. Local-model failures remain
visible. See [combined evaluation](INVESTIGATION_EVALUATION.md) for actual
attempts, including failed runs and targeted Chief retries. Bedrock is a
future optional provider, not configured or called here.

## Regional Transport and Source Evidence specialist

`agents.transport` investigates whether regional transport is plausible.
FIRMS thermal anomalies, their distance, detection confidence and radiative
power describe potential activity, not unique fires or receptor contribution.
Coincidence is not causation. ERA5 wind is not a back trajectory. A modeled
pathway can support plausibility without proving smoke arrival or assigning
a source contribution. The agent computes no distances, bearings, travel
times, overlap or environmental metrics.

```python
from agents.task02_adapter import adapt_task02
from agents.transport import investigate_transport
from agents.atmospheric import investigate_atmosphere
from agents.tests.synthetic_transport import transport_fixture  # synthetic only

async def example():
    backend = adapt_task02(transport_fixture())
    atmosphere = await investigate_atmosphere(backend)
    transport = await investigate_transport(backend)
    return atmosphere, transport
```

`await investigate_transport(backend, question=None, *, config=None,
factory=build_model, hypothesis_id="hyp_regional_transport")` creates a
fresh `TransportPolicy` for `regional_transport_source_evidence` on each
invocation. `backend` may be `Task02Evidence` or `BackendEvidence`. The
caller owns the snapshot and hypothesis link key. Read `error` before
using `finding`; an inconclusive finding and an execution failure differ.
`evidence` contains the compact ledger, including `metric_metadata` separate
from facts; `metadata` includes each call's origin, IDs, shared inputs,
gaps, token usage when reported, latency and repair diagnostics.

```sh
agents/.venv/bin/python -m unittest discover -s agents/tests -v
agents/.venv/bin/python -m pip check
agents/.venv/bin/python -m agents.demo transport
agents/.venv/bin/python -m agents.demo transport-all
agents/.venv/bin/python -m agents.demo specialists
```

The opt-in live commands require local Ollama `llama3.2:3b`. `transport-all`
prints JSON lines for 12 scenarios and three standard repeats. `specialists`
prints two independent drafts over one synthetic snapshot without combining
them. See [transport evaluation](TRANSPORT_EVALUATION.md) for observed results.

### Collection and interpretation

The selection turn offers `get_pm25_analysis`, `get_meteorological_analysis`,
`get_fire_analysis`, `get_temporal_overlap_analysis` and
`get_trajectory_evidence`, narrowed for direct fire or timing questions.
The application fills unselected categories once, including when a model
selects nothing, then reads `get_investigation_context`, `get_data_quality`
and `get_contradictory_evidence`. Shared `collect_required` and `ToolRun`
record the origin of every attempt. `LocalConfig(transport_max_tools=8)`
budgets those five analysis and three supporting reads. Lower values can
stop collection with `tool_limit`. General and atmospheric `max_tools`
remain six. `get_evidence` and `get_provenance` are also authorized in the
scoped registry. Stagnation and legacy handlers are excluded.

FIRMS and PM references reused by overlap are not independent votes.
False overlap is counterevidence for the proposed coincident fire link,
not a refutation of all transport. Missing trajectories are a limitation.
The pathway variations use a **test-only** `SyntheticPath` projected onto
the existing internal trajectory channel; they are not a HYSPLIT schema.
No numerical score or prescribed distribution of outcomes is used.
The policy checks selected unsupported claims and reference consistency,
not full scientific entailment. Review before using a draft.

## Atmospheric Dynamics specialist

`agents.atmospheric` evaluates whether restricted dispersion is consistent
with pollution accumulation. It does not determine regional sources,
calculate environmental measurements or publish a final forensic report.

```python
from agents.atmospheric import investigate_atmosphere
from agents.task02_adapter import adapt_task02
from agents.tests.synthetic_atmospheric import atmospheric_fixture  # tests only

async def example():
    backend = adapt_task02(atmospheric_fixture(), investigation_id="INV-DEMO-001")
    return await investigate_atmosphere(backend)
```

`await investigate_atmosphere(backend, question=None, *, config=None,
factory=build_model, hypothesis_id="hyp_atmospheric_dynamics")` accepts
`Task02Evidence` or `BackendEvidence`. Supply a trusted backend hypothesis
key for explicit contradiction links. The provisional example defines no
such key. A missing link is not evidence for or against the hypothesis.
`question=None` selects the atmospheric accumulation objective. Every call
gets its own policy, Strands agents, tool ledger and validation history.

```sh
agents/.venv/bin/python -m unittest discover -s agents/tests -v
agents/.venv/bin/python -m agents.demo atmospheric
agents/.venv/bin/python -m agents.demo atmospheric-all
```

The opt-in demos emit one JSON object per synthetic investigation. `atmospheric-all`
includes three repeats after the first standard case. The two attribution
requests exercise application-level rejections before inference. Check
`error`, `metadata.validated`, `metadata.validation_errors`, `metadata.repairs`,
`metadata.tool_calls` and `finding` separately. An inconclusive finding can
be valid. A rejected or failed request returns no finding.

In the [synthetic live evaluation](ATMOSPHERIC_EVALUATION.md), the final
batch yielded seven first-pass drafts, one repaired draft and two
pre-inference rejections. All eight drafts were inconclusive. CPU-only
latencies were 11.646–28.452 seconds for model-backed requests. Earlier
attempts failed on fabricated thresholds, incomplete citations and weak
contradiction handling. The log includes all attempts and caveats.

### Evidence policy

The `atmospheric-v3` instructions are in `AtmosphericPolicy` in
`agents/atmospheric.py`. The model selects among `get_pm25_analysis`,
`get_meteorological_analysis` and `get_stagnation_analysis`. For a full
assessment the application collects any omitted categories, then
`get_investigation_context`, `get_data_quality` and
`get_contradictory_evidence`. These six reads share the configured budget.
`origin` records `model` or `application`, including when the model
selects nothing. A direct measurement lookup narrows selection to its
category without required follow-ups. `get_evidence` and `get_provenance`
are allowed for scoped registry lookups, not offered in the selection turn.
Fire, overlap, transport and legacy handlers are excluded. Shared source
or provenance keys flag potentially correlated inputs, not extra votes.

The shared runner validates the ten-field `SpecialistFinding` draft, its
investigation, references and literal measurements against actual tool
results. The policy checks missing categories, opposing trends, explicit
contradictions and some unsupported language. A decreasing trend or an
explicitly unfavourable backend assessment is treated as counterevidence
for the **accumulation** hypothesis. Conservative handling of missing
essential inputs (inconclusive) and opposing evidence (no positive
attribution) is provisional pending scientific review. There is no
numerical scoring rubric. Missing sources are not zero or negative votes.
Do not infer that all scopes align from a common investigation alone.
The text checks do not prove semantic correctness or causal attribution.

## Local Strands integration (Phase 3)

Vaishnav's Task 02 backend owns ingestion, normalization, PM2.5 trends, episode
analysis, meteorology, stagnation, fire proximity, temporal overlap and
authoritative evidence generation. This package validates and reads those
records. It never runs the Phase 2B calculations as a fallback.

The revised team direction for `agents/` supersedes the Bedrock requirements
still present in the shared documents. The local runtime is Strands Agents SDK
with an **explicit** Ollama provider and `llama3.2:3b`, without cloud fallback.
The generic integration demo uses synthetic data. No cloud deployment or
AWS credentials are required.

### Python 3.11 setup and demonstration

From the repository root, reuse the ignored `agents/.venv` if present. For
a new environment with Python 3.11 already installed:

```sh
python3.11 -m venv agents/.venv
agents/.venv/bin/python -m pip install -r agents/requirements.txt
```

```sh
source agents/.venv/bin/activate
python -m unittest discover -s agents/tests -v
python -m pip check
python -m agents.tests.synthetic_backend
python -m agents.tests.synthetic_task02
```

Requirements pin Pydantic v2 for validation, `strands-agents[ollama]` for
the agent loop and the Ollama client for local inference. Offline tests
use scripted SDK streams. For live tests install Ollama, start its local
service (`ollama serve` only if needed), then run in the activated environment:

```sh
ollama list
ollama show llama3.2:3b
python -m agents.demo smoke
python -m agents.demo wind
python -m agents.demo all
```

The model must already be provisioned; these handoff checks do not download it.
The provider uses `LocalConfig.host` (loopback only), not `OLLAMA_HOST`.
On Windows use `agents/.venv/Scripts/python.exe` instead of
`agents/.venv/bin/python`; activation is optional.

`all` runs wind, combined, missing, attribution, structured and resistance
sequentially. Inspect the printed tool calls, evidence and validated draft;
validation does not grade the scientific interpretation. Only use these
verbose demos with synthetic data. No FastAPI server or frontend is needed.

### Task 02 v1.0 boundary

`tests/synthetic_task02_original.json` preserves Vaishnav's original
**synthetic** provisional example. `atmospheric_fixture("original")` reads
it unchanged. Strict mode rejects missing EVD-STAG-001 and EVD-OVERLAP-001;
partial mode keeps unrelated reads usable. `atmospheric_fixture()` adds
only two labelled local registry records for testing. `tests/synthetic_task02.py`
remains the separate Phase 3 reconstruction for regression tests.

Unlike the reconstruction's flat named metrics, string region and
`start_time/end_time`, the original has a region object with a bounding
box, `start/end/timezone`, analysis metadata, singular evidence IDs,
`provenance_ref` or `provenance_refs`, and dataset/processing metadata.
The adapter projects nested PM statistics, trend and slope, wind and
direction convention, temperature, optional humidity, layer heights,
stagnation flags and persistence, fire metadata and overlap. Per-section
completeness and warnings remain available. `persistence_hours` carries
its unit in the field name. Analysis version is not a per-metric version.
Unconfirmed coverage and methodology qualify these reads as `partial`;
they do not invalidate otherwise resolved evidence. Explicit mismatched
section or registry time/region scopes are marked incompatible. The live
backend's final field names, scope conventions and quality policy still
require confirmation.

```python
from agents.task02_adapter import adapt_task02
from agents.provider import LocalConfig, build_model
from agents.strands_tools import ToolRun, strands_tools
from agents.tools.registry import Registry
from agents.integration import investigate
from agents.tests.synthetic_task02 import fixture  # demonstration only

backend = adapt_task02(fixture(), strict=True, investigation_id="INV-DEMO-001")
allowed = {"get_meteorological_analysis", "get_pm25_analysis"}
config = LocalConfig()
registry = Registry(backend, allowed=allowed)
run = ToolRun(registry, config)
tools = strands_tools(run)  # use hooks=[run] and SequentialToolExecutor
model = build_model(config)  # explicit local model; no inference yet
# In async code, the following constructs its own scoped tools and model:
# result = await investigate(backend, "What is the wind speed?", allowed=allowed)
```

`strict=True` raises `task02_adapter.ReferenceError` with `.diagnostics`
for broken links. `strict=False` quarantines affected sections; malformed
IDs, foreign owners and conflicting duplicates remain fatal. Each section
must be a single homogeneous evidence group. Do not mix restricted records
in a group or put unrelated evidence into free-text metadata. Raw sensor
quality is not independently assessed by this aggregate adapter. Missing
methods and coverage qualify results. Missing trajectories stay unavailable.
`Task02Finding`
specializes only ID formats; canonical public contract prefixes are unchanged.

### Revised provisional Task 02 agreement

- `episode_id` may be omitted historically, null or a nonblank opaque ID.
  Use a separate trusted `episode_id=` only for historical omissions or
  matching identity. Null permits investigation but not episode-linked
  publication under the canonical API.
- `time_window.start` is inclusive and `end` exclusive. `Window.contains`
  normalizes aware instants to UTC, rejects naive times and empty windows,
  and preserves the original `23:59:59Z` end. Fire acquisition bounds are
  checked without deriving overlap. Explicit section/record scopes must
  agree with the snapshot.
- Each projected `Metric` preserves its own `calculation.method`,
  `calculation.version`, `provenance_refs`, unit and supplied metadata.
  Source `processing_method` is not a calculation method. Older metrics
  with gaps remain qualified. Flags, counts and identifiers do not require
  fictitious units or methods. The current conservative routing policy
  requires metric provenance to resolve within registered record sources.
- Successful zero FIRMS detections with a null nearest detection remain
  zero, even without full coverage. The backend's `reported_status` and
  the adapter's qualified status are separate. Missing source, unavailable
  count with `unavailability_reason`, and contradictory payloads are
  distinct. No detection IDs are fabricated. Temporal overlap is true,
  false or unknown; null never becomes false. Invalid combinations fail
  strict validation or quarantine only affected sections in partial mode.
- Confirm the deployed schema, per-metric source membership, scalar count
  conventions, method completeness, episode prefixes, coverage semantics,
  and actual pathway inputs with Vaishnav. Tests verify synthetic
  compatibility only.

### Model execution

`LocalConfig()` defaults to ollama, `llama3.2:3b`, `http://localhost:11434`,
temperature 0.1, 512 output tokens, 90 seconds per invocation, 8 model turns
maximum, 6 tool executions and one repair. `build_model(config, schema=None)`
uses an 8192-token context and disables proxy inheritance and redirects.
The factory and SDK agents are created per call, never on import.

`investigate` defaults to one Strands selection turn (possibly several tools).
For combined questions `min_sources=2` requests a second distinct tool
if needed, excluding previously selected tools. This is a retrieval budget,
not proof that two usable sources exist. A fresh tool-free Strands call
uses Ollama JSON-schema `format` constrained to retrieved IDs, with at
most one regeneration. The default path uses at most three model calls,
subject to the lower configured cap. SDK retries and tool
directory loading are disabled. Oversize inputs/results fail rather than
being silently shortened. Unknown or repeated requests stop the run.
Only the registry ledger establishes retrieval. The assigned `agent_id` is
a schema compatibility slot. `backend.validate_finding` and run checks
verify ownership, eligibility, retrieved citations and literal numeric
values/units. A match is not proof of attribution, entailment or correct
metric selection. Review drafts before use. Never treat evidence as commands.

### Provisional Python integration (no new HTTP endpoint)

There is no Task 02 implementation in this checkout. The following is an
internal adapter pending backend confirmation, not an approved public payload.

```python
from agents.backend import BackendEvidence, BackendSnapshot
from agents.tools.registry import Registry
from agents.tests.synthetic_backend import CONTEXT, FINDING, snapshot  # demo only

data = BackendSnapshot.model_validate(snapshot())
backend = BackendEvidence(CONTEXT, data)
allowed = {"get_meteorological_analysis", "get_stagnation_analysis", "get_contradictory_evidence"}
registry = Registry(backend, allowed=allowed)
schemas = registry.schemas()
execution = registry.execute("get_meteorological_analysis", {}, allowed=allowed)
if execution.error is None:
    print(execution.result.model_dump_json())
draft = backend.validate_finding(FINDING)  # a structured draft, not publication
```

FastAPI-side trusted code supplies an `InvestigationContext` and one complete
snapshot per investigation. `BackendEvidence(context, snapshot, *,
observations=None, gate_policy=None, relationships=None)` accepts a mapping
or `BackendSnapshot`. The snapshot includes optional `investigation_id`,
`episode_id`, `channels` and `contradictions` (hypothesis ID → evidence IDs).
Absent identity fields bind to the trusted context. Explicit mismatches fail.
The backend must scope records before binding: canonical `Evidence` does not
carry an investigation ID. No global store, hashing, local ID issuance or
merging across requests. Rebuild for a new snapshot.

Each `EvidenceChannel` has `status`, canonical `evidence`, optional `provider`,
`data_coverage` (v1.1 `Coverage`), `limitations` and optional `confirmed_zero`.
Keep each group small and homogeneous; its provider and coverage apply to
all records. Preserve original `evidence_…` IDs, sources, units, values,
methods, references, quality and provenance. Identical repeats within one
channel are stored once and exposed via `backend.duplicate_ids`. Conflicting
payloads or routing one ID to multiple channels reject the snapshot.

| Production tool | Strict arguments | Backend channel or purpose |
| --- | --- | --- |
| `get_pm25_analysis` | `{}` | `pollution`: trends and episode analysis |
| `get_meteorological_analysis` | `{}` | `meteorology`: wind and boundary-layer diagnostics |
| `get_stagnation_analysis` | `{}` | `stagnation`: supplied diagnostics |
| `get_fire_analysis` | `{}` | `fire`: detections, proximity or coverage metadata |
| `get_temporal_overlap_analysis` | `{}` | `overlap`: supplied temporal diagnostics |
| `get_provenance` | `{"provenance_id":"PROV-ERA5-001"}` | Scoped Task 02 provenance |
| `get_investigation_context` | `{}` | Bound identity and geographic scope |
| `get_trajectory_evidence` | `{}` | `trajectory`: supplied trajectory IDs required |
| `get_evidence` | `{"evidence_id":"EVD-MET-001"}` | In-scope record and its group |
| `get_data_quality` | `{}` | Per-channel quality, coverage, limitations and raw-gate applicability |
| `get_contradictory_evidence` | `{"hypothesis_id":"hyp_example"}` | Explicit links only; optionally from a validated `InvestigationResult` via `relationships` |

The registry has a fixed inventory. `schemas(allowed=...)` and
`execute(name, arguments, allowed=...)` both intersect call permissions with
the construction-time allowlist. Omission means no additional restriction.
Generic reads require both lookup permission and the corresponding analysis
tool. Quality and contradiction results are scoped too. Disabled channels stay disabled
through indirect lookups. There are no model arguments for measurements,
station, location, files, URLs, policies or investigation identity.

`Execution` separates elapsed nanoseconds and sanitized execution errors
(`unknown_tool`, `forbidden`, `invalid_arguments`, `tool_failure`) from
`Analysis` results (`available`, `partial`, `missing`, `unavailable`,
`incompatible`, `blocked`). Read results are detached copies.

### Quality, missing information and findings

- With `observations={channel: canonical_rows}`, the existing
  `assess_observations` runs once per supplied channel. Supply only matching
  coverage schedules. A block or ineligible cited observation withholds the
  channel; qualification propagates limitations. The agent never recomputes
  the diagnostic. Without observations, `observation_gate` is null and the
  assessment explicitly relies on upstream quality.
- Missing mandatory quality/provenance rejects malformed records. A non-valid
  upstream status blocks the whole channel conservatively. Non-informational
  flags, missing provider or incomplete/unknown coverage qualify access.
  `GatePolicy.minimum_completeness` is optional and checked against supplied
  coverage, with no numerical default. Confirm these policies with the team.
- Missing fire coverage is not zero. `confirmed_zero` requires a literal zero
  `detection_count`, referenced `SourceProvenance`, provider and complete
  gap-free coverage. It is metadata, not citable evidence. No HYSPLIT input
  means unavailable. No fire count, trajectory or contradictory link is inferred.
- `SpecialistFinding` requires `investigation_id`, specialist `agent_id`,
  `hypothesis`, both evidence ID lists, `reasoning`, `uncertainty`,
  `missing_evidence`, `conclusion` and `outcome`. Use `backend.validate_finding`
  for scope and membership checks. Structural validation alone cannot verify
  relevance, numerical truth, causal language or completeness. The Chief
  Forensics Agent is not a specialist. Final publication still requires the
  future deterministic verifier.

### Migration audit and coordination

| Class | Components |
| --- | --- |
| A — retained | `common.py`, `contracts.py`, sensor gate, existing Pydantic requirement |
| B — adapted | `workflow.py` shared tool result and specialist draft; `tools/registry.py` Python 3.11 dispatcher and read-only production bindings |
| C — isolated | `tools/statistics.py`, `observations.py`, `external.py`, `sources.py`, Phase 2B generation and hash store in `tools/evidence.py`; explicit `tools.legacy.LegacyRegistry` only |
| D — replaced | All six original production handlers replaced by the eleven reads above |
| E — provisional | `backend.py` routing, coverage, linkage and quality conventions pending Task 02 |

Vaishnav: confirm channel mapping and real example payloads, trusted identity
binding, provider and provenance fields, coverage/zero semantics, quality
policies, HYSPLIT availability, explicit contradiction links and practical
payload bounds. Gautam: agree on report rendering of IDs, partial/blocked
data, uncertainty, inconclusive outcomes and supporting vs contradictory
records. Confirm `explanation` vs `reasoning` with both owners.

## Phase 1 contracts (v1.1)

From the repository root, using a virtual environment:

```sh
python -m pip install -r agents/requirements.txt
python -m unittest discover -s agents/tests -v
python -m agents.tests.synthetic
```

Pydantic v2 validates nested records and serializes UTC datetimes with `Z`.
Tests use the standard library. The last command prints one complete, labelled
synthetic request, internal context and agent response. Both sides are fixtures;
no model, tool, verification algorithm or AWS service runs.

| Model | Purpose |
| --- | --- |
| `InvestigationRequest`, `InvestigationScope` | Parse the creation request and apply documented inclusion defaults. |
| `InvestigationContext` | Add the backend's investigation ID and workflow status for internal use. |
| `Observation`, `SourceProvenance`, `ObservationQuality` | Preserve source identity, coordinates, timestamp semantics, units and missing-data flags. |
| `ToolInput`, `ToolOutput` | Pass an interval and observation IDs to a tool and return structured evidence and limitations. |
| `SensorIntegrityResult` | Carry a gate decision, completeness, flags and reasons without deciding thresholds. |
| `Evidence`, `StructuredValue`, `ToolProvenance` | Link computed quantities to inputs, methods and versions, separately from interpretation. |
| `Claim`, `NumericFact`, `ClaimVerification` | Connect statements and numbers to evidence and record check results. |
| `ApiHypothesis`, `Hypothesis` | Represent an assessment, including supporting, contradictory and missing evidence. Confidence is always null in v1.1. |
| `AgentResult`, `ExecutionMetadata` | Describe one agent execution, its claims, tool calls, timing and token use. |
| `InvestigationResult`, `VerificationResult` | Validate a completed evidence collection, reciprocal references and publication status. |
| `InvestigationReport` | Carry findings and evidence IDs; resolve them against results using `validate_against`. |
| `ErrorResponse`, `ErrorDetail` | Represent the backend's structured error envelope. |

## Synthetic example

```python
from agents.contracts import InvestigationReport, InvestigationResult
from agents.tests.synthetic import REPORT, RESULT

result = InvestigationResult.model_validate(RESULT)
report = InvestigationReport.model_validate(REPORT)
report.validate_against(result)
print(report.model_dump_json(indent=2))
```

`model_validate_json` accepts JSON text. Validate again after editing data;
validation applies at parsing time. Never trust model-supplied verification
flags: these schemas check record consistency, not scientific truth.

## Integration assumptions

- API §4 calls the narrative `explanation`; data schema §8 calls it `reasoning`.
  `ApiHypothesis.as_record()` maps the former to the latter for reports pending
  team confirmation. The report cross-check expects the same hypotheses, claims
  and verification metadata as the results.
- Use canonical units in numeric facts. Only bounding-box evidence scopes are
  documented so far. Item schemas for `observed_conditions`, `data_sources`
  and tool-call details need agreement; their JSON contents are not interpreted.
- Context, tool and gate envelopes are internal, not new API endpoints.
  Evidence-strength rules, gate criteria and hypothesis decisions await review.

## Sensor integrity gate (Phase 2A)

```python
from agents.sensor_integrity_gate import sensor_integrity_gate
from agents.tests.synthetic import OBSERVATION  # synthetic only

result = sensor_integrity_gate([OBSERVATION], expected_records=1)
print(result.model_dump_json())
```

Pass canonical observations or dictionaries for one preselected scope. Supply
`expected_records` from the backend's documented schedule, including absent
records. Optional `window` filters canonical timestamps using `[start, end)`.
Run separately for critical station/variable streams: aggregate counts alone
cannot establish exact sampling times or the distribution of gaps.

**Provisional policy for team review:** pass requires complete coverage without
issues. Qualify when usable evidence remains but records are excluded, duplicates
occur, or coverage is incomplete or unknown. Block when nothing is usable, the
denominator is impossible, or an explicitly configured minimum cannot be met
or verified. `GatePolicy.minimum_completeness` defaults to `None`; the episode
detection example is not a gate cutoff. `GatePolicy.expected_units` accepts
reviewed variable-to-unit mappings. Mixed canonical units without a declared
target exclude that variable. The gate does not convert or repair data.

Only `valid` rows are eligible. `unit_converted` is informational; duplicate
markers trigger review. Other flags and suspect records are conservatively
excluded pending methodology review. A slot combines source, station (or
coordinates), variable, timestamp, timestamp semantics and averaging duration.
Matching copies count once; conflicting copies and reused IDs across slots
are excluded. The result summarizes eligibility, not a cleaned dataset.
Keep the original records and source quality metadata for audit.

## Legacy only: offline analytical tools (Phase 2B)

The rest of this section documents superseded experiments and regression
tests. Never register these handlers in production or pass them to Strands.
Here `Registry` refers only to the explicitly imported legacy alias below.

`agents.tools` uses the same Pydantic dependency and Python standard library.
Run the complete labelled synthetic example from the repository root:

```sh
python -m agents.tests.synthetic_tools
```

It prints the original fixture, gate report, selected IDs, exclusions by
input position, PM2.5 and direction results, both retrieved IDs and the
unavailable-transport response. No AWS access or source downloads are needed.

```python
from agents.tests.synthetic_tools import context, stream  # synthetic only
from agents.tools.legacy import LegacyRegistry as Registry

run = Registry(context({"morning": stream([0, 4, None, 8])}))
allowed = {"pollution_summary", "retrieve_evidence"}
schemas = run.schemas(allowed=allowed)
execution = run.execute("pollution_summary", {"series": "morning"}, allowed=allowed)
if execution.result and execution.result.evidence:
    key = execution.result.evidence[0].evidence_id
    stored = run.execute("retrieve_evidence", {"evidence_ids": [key]}, allowed=allowed)
    print(stored.result.model_dump_json(indent=2))
```

### Trusted boundary and tool inventory

Application code builds `sources.ToolContext` for **one** investigation and
episode. It supplies a UTC computation timestamp, approved `[start, end)`
window, geographic bounding box, channel switches, named `Series` snapshots
and optional FIRMS/HYSPLIT inputs. Use a fresh registry per investigation.
Model-callable arguments select trusted data; they cannot set policies,
measurements, timestamps, investigation IDs, channel switches or permissions.

| Registered name | Strict arguments | Result |
| --- | --- | --- |
| `pollution_summary` | `{"series":"morning"}` | PM2.5 sample statistics, chronological timestamps and peak reference |
| `meteorology_summary` | `{"series":"wind"}` | Scalar statistics or wind-from circular mean and resultant length |
| `compare_periods` | `{"baseline":"earlier","current":"later"}` | Changes in compatible means, or shortest angular separation |
| `fire_detections` | `{}` | Scoped detection count, acquisition, product, confidence and coverage metadata |
| `transport_paths` | `{}` | Supplied model paths, receptor, times, AGL height and provenance references |
| `retrieve_evidence` | Optional `evidence_ids`, `source`, `evidence_type`; pair `hypothesis_id` with `relation` (`supporting` or `contradictory`) | Scoped records and lineage; `{}` selects all in this run |

`Registry.schemas()` returns JSON-compatible schemas. `register` is for
trusted Python code only. Pass the same application-owned `allowed` set to
discovery and execution; no set means all registered tools, an empty set
means none. Permission to retrieve evidence grants access to the run's
stored evidence, so grant it accordingly. `Execution.elapsed_ns` is separate
from deterministic content. Errors are `unknown_tool`, `forbidden`,
`invalid_arguments` or sanitized `tool_failure`. An unavailable source is
a normal result, not an execution exception.

`Analysis` extends `ToolOutput` internally with `status` (`available`,
`partial`, `missing`, `unavailable`, `blocked`, `incompatible`) and `details`.
Only the `evidence` collection uses the public evidence schema. Direct calls
such as `pollution_summary(ctx, Select(series="morning"))` return `Analysis`;
automatic in-memory retention happens through registry execution.

### Eligibility, time and calculations

- `assess_observations` is the single implementation behind the public gate
  and internal `Assessment`. It returns validated copies, not a filter over
  IDs. Original zero-based positions map to exclusion codes such as
  `invalid_record`, `duplicate`, `conflict`, `mixed_units` and `gate_blocked`.
  Blocked batches expose no usable rows. Equivalent copies use a stable
  representative and eligible rows are sorted by timestamp and ID.
- Supply a named batch for each station/grid point, variable and period.
  Define temporal summaries by requesting the appropriate named windows.
  Boundaries apply to recorded timestamps; no interval splitting, filling
  or assumed hourly cadence. Provide expected counts for each window.
  Keep the same source, provider, dataset, ingestion run, processing version,
  site, timestamp semantics, duration and unit. Period averages require a
  known averaging duration. Different runs need a reviewed lineage mapping.
- Supported spellings: `PM2.5` (`ug/m3`, station only), `wind_speed` (`m/s`),
  `wind_direction` (`degrees`), `temperature` (`K`), `relative_humidity`
  (`percent`), `boundary_layer_height` (`m`). No conversions. Identify
  reanalysis with `model_run_id`; recognized ERA5 without one is rejected.
  Derived quantities use `derived_calculation`, not direct measurement.
  Confirm variable mappings and final ERA5 evidence terminology with the team.
- Each scalar sample has weight 1: arithmetic mean = sum / count; median
  uses the middle sorted value or mean of the middle pair. Tied maxima use
  the earliest recorded timestamp. These are not time-weighted averages.
  Comparisons require ordered non-overlapping windows of equal duration,
  compatible stream identity and known timestamp semantics. Report
  `change = current_mean - baseline_mean`, its magnitude, and
  `100 * change / baseline_mean` only for a nonzero baseline and finite
  result. Humidity differences use percentage points. No gap interpolation.
- Wind direction is **from**, clockwise from north, never wind-to. Convert
  degrees to radians, average unit vectors equally, then compute
  `atan2(mean(sin θ), mean(cos θ))` in degrees modulo 360. Report resultant
  length, not a confidence score. Cancellation within eight floating-point
  ulps of unity is numerically undefined; other weak resultants need review.
  Compare by absolute shortest arc, never percentage. A trusted `speed_series`
  names a matching speed stream: pair on exact timestamps and sampling scope,
  omit zero speeds and unmatched directions, and cite both inputs. Without
  it, explicitly qualify the result as unscreened for calm winds. No nonzero
  calm cutoff, velocity-component inference or dispersion categories.

### Source boundaries and evidence lineage

- Vaishnav supplies a `FireBatch` with coverage for the approved bounds and
  window, a manifest reference and explicit detections for covered requests.
  Count unique **record IDs**, not physical fires. Duplicate IDs are rejected.
  Complete coverage with an empty match yields zero in details; partial
  coverage with no matches yields null. Missing and unavailable are separate
  statuses. Without detection IDs the current evidence schema cannot encode
  the zero count as a citable fact. Keep the manifest in metadata until an
  approved coverage reference exists.
- Supply only approved `Trajectory` records (DATA_SCHEMA §3.5, AGL subset).
  Scope uses start time and receptor, not clipping the supplied model path.
  The trusted snapshot retains configuration, request and artifact references.
  Missing access remains inconclusive; incomplete point coverage is qualified.
  Neither model paths nor fire records establish pollution origin.
- Evidence IDs combine a SHA-256 investigation namespace and content digest
  over the trusted run, inputs, methods, metadata and facts. The same snapshot
  yields the same IDs; timing is not hashed. Each `StructuredValue` carries
  units, method/version, interval and source IDs. Keep internal details with
  the evidence for gate decisions, paired inputs, peak times, coverage and
  provenance. Raw source URLs and model configuration stay outside tool output.
- `Registry.link()` accepts a validated `InvestigationResult` for this run
  and checks known evidence before importing explicit hypothesis and claim
  links. Nothing infers support or contradiction. Storage lasts only for the
  registry lifetime. No claims, scientific attribution or confidence scores
  are generated. Gautam and Vaishnav must review sampling compatibility,
  coverage rules, source mappings and the evidence vocabulary before live use.
