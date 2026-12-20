# Backend handoff — actual Task 02 models

For the consolidated source flow, Linux/Windows setup, exact configuration
bounds, diagnostic scripts and integration acceptance checklist, start with the
[maintainer guide](MAINTAINER_GUIDE.md). The machine-readable contract is the
[generated report schema](report-schema.json), identical to the retained
[internal-report-v1 compatibility path](schemas/internal-report-v1.schema.json);
[schema validation and saved-report extraction](schemas/README.md) require no inference.

Source integration was implemented against backend commit `c8f5eb7` and its
actual extra-forbid Pydantic models. **Real-file validation, reproducibility and
live three-agent execution have now passed** on the supplied Delhi-NCR files.
The older provisional handoff is retained below for historical context.

## Preferred integration (no provisional JSON construction)

```python
from ml.data_processing.environmental import InvestigationDataset
from ml.data_processing.evidence import AnalysisResult
from agents.analysis_adapter import adapt_analysis_result, investigate_analysis
from agents.pipeline import run_complete_investigation, CompleteInvestigation
from agents.provider import LocalConfig

dataset = InvestigationDataset.model_validate_json(dataset_path.read_text(encoding="utf-8"))
analysis = AnalysisResult.model_validate_json(analysis_path.read_text(encoding="utf-8"))

backend = adapt_analysis_result(dataset, analysis)
result = await run_complete_investigation(backend, config=LocalConfig(max_tokens=1024))
# Alternatively (instead of the preceding two lines), adapt off-loop and run once:
result = await investigate_analysis(
    dataset, analysis, config=LocalConfig(max_tokens=1024), synthetic=False)
```

Use **one** of these alternatives, not both: each invokes live inference.
`investigate_analysis` forwards this validated configuration to the same pipeline
used by the successful real-file run. The provider default remains 512; explicitly
choose 1024 for this investigation. No environment-variable override is required.

## Validated real-data handoff (2026-12-20)

Successful saved attempt: `82d68cf7-9767-4f7e-8b9c-0bd0868da33d`.
Dataset: `dataset_20261218T172523Z_aefddb1a`; analysis:
`analysis_20261218T172526Z_f6dc90db`. All three agents completed in 129.118
seconds, with no output-limit failures. Regression suite: 272 tests passed.
Native validation and deterministic backend reproducibility passed.

- `result.draft.execution_status == "completed"`; execution error is null.
- `result.report.mode == "qualified"` (not deterministic fallback).
- Verification is `passed_with_rejections`: 21 exact backend facts verified,
  four generated claims rejected, one interpretation requires scientific review.
- Only the 21 accepted facts appear in `report.claims`. Rejected/review-required
  narrative text is withheld; IDs, counts and safe issue codes remain for status.
- This is execution success, not verified source attribution. Generated audit
  text includes an unsupported transport assessment and incomplete sentences;
  do not display it or silently replace missing evidence with zero.
- Report remains `internal-report-v1`, `publication_status: internal_only`.
  Canonical publication is blocked by existing episode/canonical metadata,
  approved-rubric and scientific-review gates. No episode ID was invented.

The **existing saved report only**, not a fresh investigation or full audit, is
exported locally as:

- `agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.json`
- `agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.md`

These generated real-data artifacts and the attempt log are Git-ignored. Share
only through the approved artifact channel. Markdown uses the existing sanitized
`render_markdown` renderer. See [output-limit record](evaluation/REAL_DATA_OUTPUT_LIMIT.md).

Exact interfaces:

```python
def adapt_analysis_result(
    dataset: InvestigationDataset, analysis: AnalysisResult, *,
    investigation_id: str | None = None, episode_id: str | None = None,
) -> AnalysisEvidence: ...

async def investigate_analysis(
    dataset: InvestigationDataset, analysis: AnalysisResult, *,
    question: str | None = None, config: LocalConfig | None = None,
    factory: Callable = build_model, limits: InvestigationLimits | None = None,
    investigation_id: str | None = None, episode_id: str | None = None,
    synthetic: bool = False,
) -> CompleteInvestigation: ...

async def run_complete_investigation(
    backend: Backend, question: str | None = None, *,
    config: LocalConfig | None = None, factory: Callable = build_model,
    limits: InvestigationLimits | None = None, synthetic: bool = False,
) -> CompleteInvestigation: ...
```

`Backend` remains `Task02Evidence | BackendEvidence`; `AnalysisEvidence` is
a native implementation/subtype of the trusted `BackendEvidence` read interface.
It does not construct older `Evidence` or provisional `InvestigationAnalysis`
objects. Input models are deep-copied for snapshot isolation, never modified or
given extra fields. No numerical environmental calculations run in the adapter.

Identity: `dataset_id` and `analysis_id` stay distinct. The documented default
agent namespace is the reversible string `inv_` + the original `analysis_id`
(e.g. `inv_analysis_...`); this is **not** asserted to be a backend-issued
investigation ID. Supply `investigation_id="inv_..."` to bind an existing backend
investigation instead. No evidence IDs are generated or renamed.

The default episode is `None`, including when multiple episodes exist. Optional
`episode_id` must resolve in `analysis.episodes`. It is an identity binding,
**not** an episode-specific re-analysis: metrics retain the full original
investigation window and this is explicit in context. All episodes survive audit.

## Validation, source semantics and preservation

- Dataset ID, region, bbox and analysis window must match the dataset. Metric
  and record windows/bounds must be compatible with the analysis and each other.
- Metrics join on `metric.evidence_id`, never list order. Unknown references and
  conflicting evidence/metric IDs raise `ValueError` before model execution.
  Identical duplicate references deduplicate in reads and remain in native audit.
- Only requested sources with `source_status == "available"`, valid evidence
  quality and non-null, exactly joined values can be scientific facts.
  Unknown sources are audit-only, not interpreted.
- Not-requested/unavailable FIRMS remains unknown: five null native metrics and
  their missing-quality context records survive in audit and report metadata,
  but cannot be cited as positive fire evidence. An explicitly available zero
  remains zero; zero is never inferred from coverage counts or absent records.
- Numeric overlap counts are retained as counts. No overlap boolean is inferred;
  `overlap` remains `null` without an explicit boolean assessment. Similarly,
  numeric PM2.5 slopes are not converted into qualitative trend categories or
  screening fractions into low-wind flags. Existing specialists may conservatively
  list these missing categorical assessments; original numeric facts remain visible.
- Three original backend hypotheses (including context-only/missing-data
  references, empty support/opposition and null confidence) are preserved
  separately from generated agent hypotheses. No implicit role mapping or
  conversion of context links to backend support/opposition is performed.
- Per-metric native name, ID, value/unit, window/scope, inputs, method/version,
  details, series, provenance and limitations survive in full native analysis.
  Native evidence retains meteorological/observation/fire/model-run references,
  structured values, claim links and quality. Exact fact verification uses
  the original names and record joins, not vocabulary aliases or positional joins.
- Existing tool vocabulary aliases only rename four scalar read keys:
  `era5_mean_wind_speed` → `mean_wind_speed`, `era5_mean_wind_direction` →
  `wind_direction`, `boundary_layer_height_mean` → `boundary_layer_height`,
  `fire_detection_count` → `detection_count`. Metric metadata retains the original
  field/metric/evidence IDs; no values or units are converted.

`CompleteInvestigation` retains `draft`, `verification`, `report`, `timing`, plus
optional `backend_audit` (null for the older adapters). For native integration
this contains the **complete** `AnalysisResult` as JSON-compatible data, and dataset
metadata without raw observation/fire/alignment arrays. The adapter keeps the
complete copied dataset; original files stay untouched. `report.integrity.backend_analysis`
contains distinct IDs, source selection/status/notes, original hypotheses/episodes,
context-only IDs, per-source coverage, freshness and limitations. It is not a
canonical public result. Render only `result.report`; the full envelope includes
unverified model prose in `draft`/`verification`, while `backend_audit` contains
native analysis and full source references, not a publication view.

## Execution and dependencies

Native schemas use the existing Pydantic v2 runtime; no dependency was added.
Backend source/model modules must be importable from the repository root.
The pipeline uses existing Python 3.11, Strands and local Ollama `llama3.2:3b`.
No AWS, online environmental retrieval, model download or backend file changes.

From the repository root (Python 3.11 must already be installed):

```sh
python3.11 -m venv agents/.venv
agents/.venv/bin/python -m pip install -r agents/requirements.txt
agents/.venv/bin/python -m pip check
ollama list
ollama show llama3.2:3b
```

Reuse an existing environment rather than recreating it. On Windows use
`agents/.venv/Scripts/python.exe`. Install only the pinned agent requirements
for these agent checks; the backend API's own runtime setup remains Vaishnav's
responsibility. Ollama must already have `llama3.2:3b` locally and be serving at
`http://localhost:11434` (or the allowed `127.0.0.1` URL). No cloud fallback.
Offline tests do not require Ollama.

Native adapter input errors raise `TypeError` (wrong model types) or `ValueError`
(identity, scope or evidence mismatch); Pydantic file-load errors remain explicit.
These are not the older adapter's `BackendInvestigationResult` envelope. A native
call returns `CompleteInvestigation`; inspect `result.draft.execution_status`,
`result.draft.error` and each stage's errors before treating execution as complete.
Provider failures/deadlines preserve eligible facts in qualified/fallback reports.
Cancellation propagates as `asyncio.CancelledError` with `.investigation_draft`
when orchestration has produced partial work. Backend HTTP status/error mapping
and persistence remain outside this module.

`adapt_analysis_result` is synchronous validation/snapshot preparation.
`investigate_analysis` moves adaptation to `asyncio.to_thread`; verification
and audit serialization are also off-loop. Neither entry point reruns
`run_deterministic_analysis`. If analysis is not already supplied, Vaishnav can
explicitly run his synchronous function via:

```python
import asyncio
from ml.feature_engineering.analysis import run_deterministic_analysis
analysis = await asyncio.to_thread(run_deterministic_analysis, dataset)
result = await investigate_analysis(dataset, analysis, config=LocalConfig(max_tokens=1024))
```

Only compact scalar analytical reads go to the LLM, not thousands of observations
or full time series. Existing model/tool/repair/deadline budgets remain unchanged.
The verifier checks every generated interpretation; it does **not** certify
scientific entailment. Only exact eligible backend facts are verified.
Canonical publication remains blocked without reviewed public fields/rubric.

## Optional future execution (not needed to read the saved report)

```sh
# Offline file/model/join checks and one backend reproducibility run; no Ollama:
agents/.venv/bin/python -m agents.demo real-analysis --check-only --reproduce
# Explicit paths are supported:
agents/.venv/bin/python -m agents.demo real-analysis --dataset PATH --analysis PATH --check-only
# Opt-in real-file unittest (not part of normal discovery; missing files fail clearly):
agents/.venv/bin/python -m unittest agents.tests.real_analysis_check -v
# One actual local investigation, then JSON output (or add --markdown):
agents/.venv/bin/python -m agents.demo real-analysis --max-tokens 1024
```

Defaults are the two requested `dataset_20261218T172523Z_aefddb1a.json` and
`analysis_20261218T172526Z_f6dc90db.json` paths. The explicit test also accepts
`AEROTRACE_DATASET`/`AEROTRACE_ANALYSIS` environment paths. Reproducibility uses
the backend's saved configuration, analysis ID and timestamp and compares the
entire result; an incomplete configuration or mismatch fails, not silently passes.
Missing inputs exit before inference with no synthetic fallback.
Use `--synthetic` **only** for synthetic inputs; actual files default to real.
Every live attempt appends started/returned/exception events with a shared attempt ID
to `agents/evaluation/real-analysis-attempts.jsonl`, with provider configuration
in start events. The successful run above is already saved; exporting or reading
it requires no inference.

The actual live result above supersedes the earlier pending-real-files statements
in `agents/ACTUAL_BACKEND_INTEGRATION.md`.

---

## Historical provisional handoff (superseded for actual Task 02 input)

**Status:** provisional integration boundary only. `services/api/` does not
exist in this checkout; no FastAPI route, persistence, deployment or actual
Task 02 backend was added or tested. All live/offline checks in this phase use
the labelled synthetic Task 02 fixture. Contracts are read from
`docs/API_CONTRACT.md` and `docs/DATA_SCHEMA.md` v1.1.

## Integration entry point

Added in `agents/backend_integration.py` (inside `agents/` only):

```python
async def investigate_backend_payload(
    payload: InvestigationAnalysis | dict,
    *,
    question: str | None = None,
    config: LocalConfig | None = None,
    factory: Callable = build_model,
    limits: InvestigationLimits | None = None,
    synthetic: bool = False,
    investigation_id: str | None = None,
    episode_id: str | None = None,
) -> BackendInvestigationResult:
```

It validates one Task 02 payload with `adapt_task02(..., strict=True)`,
optionally binds trusted `investigation_id`/`episode_id` (rejecting a mismatch),
runs the existing `run_complete_investigation()` once (no duplicate
calculations or orchestration), and returns:

- `accepted`, `execution_status`, `investigation_id`, nullable `episode_id`,
  `synthetic`, `diagnostics`;
- `result: CompleteInvestigation | None` containing `draft`, `verification`,
  `report` (`internal-report-v1`) and `timing`;
- on rejection: `accepted=false`, `execution_status="rejected"`, structured
  `diagnostics`, no model calls; validation/adaptor messages are fixed and do
  not echo raw payload values;
- on cancellation: `CancelledError` re-raised with
  `.backend_investigation` holding the partial outcome; on deadline:
  `execution_status="incomplete"` with deterministic fallback report.

Call this from an async FastAPI background task (not inline blocking work).
Use `investigation_id`/`episode_id` only when identity was supplied by the
trusted backend; never let a caller rename backend evidence or claim IDs.
Every investigation gets isolated budgets/limits (`InvestigationLimits`:
240 s, 9 model calls, 18 dispatched tool calls, 3 repairs by default).
No external queue, persistence or paid AWS resource was introduced.

## Input contract currently accepted (provisional Task 02 v1.0)

- `schema_version: "1.0"`; `investigation_id` matching `INV-...`; optional
  nullable `episode_id`; `region`; UTC time window (`start_time`/`end_time`
  or `start`/`end` + `timezone: "UTC"`) with `[start, end)` semantics.
- Sections (`pm25_analysis`, `meteorological_analysis`,
  `stagnation_analysis`, `fire_analysis`, `temporal_overlap_analysis`,
  `trajectory_analysis`) with `status`, evidence IDs, metrics, coverage
  metadata/limitations and optional quality/nearest-detection data.
- `evidence_registry`, `provenance_registry`, `overall_data_quality`,
  `contradictions`. References must resolve before inference; invalid
  references are rejected as `task02_<code>` diagnostics.
- Metrics preserve original field/value/unit and supplied method/version and
  per-metric provenance refs; missing method/version remains missing (and
  qualifies the source), never invented.
- Missing-source semantics enforced by the adapter:
  FIRMS available with `detection_count: 0` is a confirmed zero;
  unavailable/missing FIRMS with `null` count is unknown; overlap
  `true`/`false`/`null` remain distinct; absent trajectory is unavailable,
  never counterevidence; missing provenance/quality stays explicit.

## Output and canonical publication gap

The full internal result is `internal-report-v1` (`publication_status:
internal_only`), rendered by `agents/reporting.py`. It keeps exact backend fact
bindings (`verified`), withholds model/narrative interpretations as
review-required or rejected, uses `confidence: null`, and does not invent
coverage, freshness, episode IDs or evidence strength.

`agents/publication.py` provides `build_canonical_report(internal, inputs=None)`
for an explicit, truthful mapping to `InvestigationReport` from
`agents/contracts.py`. It returns `CanonicalPublication(status="ready"|"blocked",
report, evidence, diagnostics)`; the internal report is always preserved. It
requires caller-supplied reviewed `CanonicalInputs`: canonical investigation
and non-null episode IDs, canonical evidence records with exact structured
values, reviewed hypotheses with reciprocal claim links, `data_coverage`,
`data_freshness`, `generated_at`, data sources/observed conditions, and
`rubric_approved=true` after team review. It never invents or renames IDs,
fills public fields, assigns confidence/evidence strength, or republishes
rejected claims. Review-required claims, failed verification, non-completed
workflows, ID/evidence/value/link mismatches and unapproved/placeholder
`heuristic_rubric_v1` all block publication with diagnostics.

Known blocked diagnostic codes include:
`episode_id_missing`, `investigation_id_not_canonical`,
`evidence_ids_not_canonical`, `canonical_evidence_missing`,
`canonical_hypotheses_missing`, `data_coverage_missing`,
`data_freshness_missing`, `evidence_strength_rubric_unapproved`,
`review_required_claims`, `verification_requires_review`,
`verification_failed`, `workflow_not_completed`,
`investigation_identity_mismatch`, `episode_identity_mismatch`,
`canonical_numeric_fact_missing`, `non_numeric_fact_not_canonical`,
`reciprocal_hypothesis_claim_links`, `unknown_hypothesis_evidence`,
`evidence_strength_rubric_placeholder` and duplicate/unknown link issues.

## Unresolved differences to settle before actual backend integration

1. **No actual backend implementation or payload is available.** `services/api/`
   is absent and the fixture (`agents/tests/synthetic_task02_original.json`)
   is a labelled synthetic reconstruction, not Vaishnav's final Task 02 JSON.
   Real field names, optionality, source schemas and quality policy are
   unverified.
2. **ID vocabulary:** provisional `INV-...` / `EVD-...` / `PROV-...` IDs differ
   from canonical `inv_...` / `episode_...` / `evidence_...` / `claim_...` /
   `hyp_...` prefixes. Decide where stable canonical aliases/mapping live;
   the agent layer must preserve original IDs, not relabel them silently.
3. **Episode identity:** Task 02 permits omitted/null `episode_id`; public
   `InvestigationResult`/`InvestigationReport` require non-null `episode_id`.
   Backend must bind an approved episode for public publication; unlinked runs
   remain internal-only with `episode_id: null`.
4. **Coverage and freshness:** provisional sections use `coverage` literals
   and `data_quality`/`completeness_percent`; canonical models require
   structured `Coverage`/`Freshness` objects at result/report level. Do not
   derive these automatically from completeness percentages; agree on
   canonical source fields and expected/observed counts, gaps, timestamps.
5. **Evidence strength and confidence:** canonical hypotheses require
   non-null `evidence_strength` plus an approved documented methodology and
   rationale; `heuristic_rubric_v1` is only a placeholder. No operational
   rubric has been approved. Confidence must remain `null` under v1.1.
6. **Claim representation:** exact metric facts currently include booleans
   (`low_wind_condition`, `low_boundary_layer_condition`) and categorical
   values (`trend`, `pathway_compatibility`) in addition to numbers.
   Canonical `StructuredValue`/`NumericFact` are numeric (`float`); our
   mapping blocks non-numeric facts rather than coercing them. Agree whether
   canonical evidence carries categorical/boolean diagnostics separately or
   extend the contract through review; do not coerce or drop facts silently.
7. **Schema version and required fields:** adapter accepts only
   `schema_version: "1.0"`. Confirm final Task 02 version/field names,
   `analysis_metadata` keys, provenance registry shape, section metric
   method/version presence and trajectory schema before live integration.
8. **Canonical narrative/hypothesis review:** internal hypotheses remain
   `inconclusive` with review-required narratives and no public evidence
   strength. Backend/team must supply reviewed canonical hypotheses, claim
   links and observed conditions; the agent module does not turn model prose
   into verified facts.
9. **Runtime boundary:** no FastAPI endpoints, persistence, SQS/worker or
   in-process job state were added. Backend owns HTTP 202/status/results/report
   routes, durable storage (e.g. approved S3), error envelope mapping and
   cancellation/timeout propagation. The interface is async and task-local;
   await it without blocking the event loop.
10. **Authentication/authorization and CORS:** not addressed here; backend
    route ownership stays with Vaishnav as documented in `docs/API_CONTRACT.md`.

## Verification and demo commands

```sh
agents/.venv/bin/python -m unittest discover -s agents/tests -v
agents/.venv/bin/python -m pip check
agents/.venv/bin/python -m agents.demo backend-report
agents/.venv/bin/python -m agents.demo backend-report-markdown
agents/.venv/bin/python -m agents.demo backend-report-missing
agents/.venv/bin/python -m agents.demo canonical-blocked --draft agents/evaluation/verified-investigation-live.jsonl
```

`backend-report*` runs real local Strands/Ollama (`llama3.2:3b`) on labelled
synthetic evidence; `canonical-blocked` does no inference. See
`agents/INTEGRATION_EVALUATION.md` for recorded final live attempts (including
the missing-FIRMS scenario), test counts, timing and limitations. Actual
backend integration is **not** claimed until Vaishnav supplies the endpoint
implementation and a real payload and these contract gaps are reviewed.
