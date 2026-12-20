# Frontend handoff — Phase 10/11 (Gautam)

Current consolidated reference: [maintainer guide](MAINTAINER_GUIDE.md),
especially the report contract/data boundary and independent saved-report reading.
Use the [exact generated JSON schema](report-schema.json)
(also at the retained [versioned path](schemas/internal-report-v1.schema.json))
and [offline validation instructions](schemas/README.md); the schema is not a
license to display audit narratives or publish canonical findings.

## Actual Task 02 integration update

Backend integration targets `c8f5eb7`; the “absent backend” statements in
the historical section below describe the earlier checkout. The actual Delhi-NCR
files have now passed validation, reproducibility and live three-agent execution.
The `internal-report-v1` top-level shape is unchanged. Browser/API integration
has not been tested by this local agent run.

For native-model runs, `report.integrity.backend_analysis` additionally contains
`dataset_id`, `analysis_id`, `source_references`, `sources_requested`, `source_status`,
`source_notes`, original backend `hypotheses`, all `episodes`, `context_evidence_ids`,
per-source `data_coverage`, `data_freshness` and `limitations`.
Display the original three backend summaries separately from the two agent
hypotheses; their context links (including missing data) are not support.
Confidence and episode severity remain null. A numeric slope is not a backend
categorical trend; a numeric fire/episode overlap count is not an overlap boolean.
Do not display not-requested FIRMS as zero fires or absent overlap.

The **current backend invocation** returns `CompleteInvestigation`, not the
historical `outcome.result` wrapper:

```python
# Backend-side only; never import Python agent code into the frontend.
from agents.analysis_adapter import investigate_analysis
from agents.provider import LocalConfig
result = await investigate_analysis(
    dataset, analysis, config=LocalConfig(max_tokens=1024), synthetic=False)
report_json = result.report.model_dump(mode="json")
```

This is an optional **live backend call**, not an export command. Do not rerun it
to view the successful saved report.

### Actual real-data display artifact (2026-12-20)

Attempt `82d68cf7-9767-4f7e-8b9c-0bd0868da33d` completed all three agents
in 129.118 seconds without output-limit failures; 272 regression tests passed.
Its saved `result.report` was exported without inference to:

- `agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.json`
- `agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.md`

These are local Git-ignored real-data artifacts (`synthetic: false`), **not**
the committed synthetic examples below. Share via the approved artifact channel.

Display execution as `completed`, report mode as `qualified`, and verification
as `passed_with_rejections`: **21 verified backend facts, four rejected generated
claims, one interpretation requiring review**. Rejected/review-required prose is
excluded from both exported views; its IDs and safe issue codes remain visible.
Consume only `result.report`, never `draft`, full `verification.claims`, or
`backend_audit`. The raw model audit contains unsupported attribution and some
incomplete sentences; those are not frontend findings.

Keep the internal-only/scientific-review notice. Agent hypotheses remain
inconclusive in the report; confidence/evidence strength are null. Unrequested
FIRMS, unassessed overlap and absent trajectories remain unknown/unavailable,
not zero or proof against transport. Canonical publication remains blocked by
existing metadata/rubric/review gates; successful execution is not scientific
attribution or approval to publish.

The browser consumes this report through Vaishnav's API; no agent HTTP route or
browser integration is claimed here. Backend setup, pinned dependencies,
pre-provisioned local Ollama model and native exception handling are documented
in [BACKEND_HANDOFF.md](BACKEND_HANDOFF.md). Frontend code needs no Strands or
Ollama dependency. Show workflow errors/stage failures separately from hypothesis
outcomes; missing inputs or invalid native models may fail before any report
exists. Do not expose raw exception text or audit envelopes to browser users.

`CompleteInvestigation.backend_audit` is an optional new audit field, null for
older adapters. Do **not** render it as findings: it contains the full native
analysis, long reference lists and withheld/model audit material elsewhere in
the envelope. Continue displaying only `result.report`.
[`examples/native-analysis-report-example.json`](examples/native-analysis-report-example.json)
and its `.md` companion are **synthetic native-model examples using scripted SDK
responses, not actual Ollama inference or real environmental observations**.

---

## Historical provisional handoff

**Status:** provisional agent-module display contract, not a backend endpoint or
approved public API publication. `apps/web/` is absent from this checkout, so
no frontend code was changed or browser-tested. `services/api/` is also absent;
Vaishnav must provide the HTTP boundary. See `docs/API_CONTRACT.md` v1.1 for the
eventual API and `agents/BACKEND_HANDOFF.md` for the remaining backend gaps.

## What to consume

Display **only** `outcome.result.report`, serialized as
`report.model_dump(mode="json")`. It is `InvestigationReportDraft`
(`schema_version: "internal-report-v1"`, `publication_status: "internal_only"`).
Do not use the raw `draft` or `verification.claims` narrative for display:
those are audit data and contain original model prose, including rejected or
review-required assertions. Never call models or tools from the frontend.

```python
from agents.backend_integration import investigate_backend_payload

outcome = await investigate_backend_payload(payload, synthetic=True)
if outcome.accepted and outcome.result:
    report = outcome.result.report.model_dump(mode="json")
else:
    diagnostics = [d.model_dump() for d in outcome.diagnostics]
```

The existing helper `agents.reporting.render_markdown(report)` renders the same
object as sanitized Markdown for a text view. Real backend calls should run
asynchronously outside the FastAPI event loop; do not block the loop.

## Actual internal report schema (`internal-report-v1`)

Top-level fields, all emitted by `InvestigationReportDraft`:

| Field | Meaning / display note |
|---|---|
| `schema_version` | Always `internal-report-v1`; not the public API contract. |
| `publication_status` | Always `internal_only`; do not label as published. |
| `investigation_id`, `episode_id` | Backend IDs. `episode_id` may be `null`; show “not linked”, never invent an episode. |
| `synthetic` | `false` for the saved real Delhi-NCR export; `true` for committed synthetic examples/demos. Show the appropriate provenance label. |
| `mode` | `verified_facts`, `qualified`, or `deterministic_fallback` (see display rules). |
| `execution_status`, `execution_error` | Workflow state; `execution_error` is a machine code or `null`. Distinct from scientific outcome. |
| `scope` | Region, UTC `[start, end)` time window and interval from the supplied snapshot. |
| `summary`, `conclusion` | Application status/interpretation text; not model-generated attribution. |
| `integrity` | Channel statuses and observation-gate availability. “Raw observations assessed” can be `false` for aggregate Task 02 evidence. |
| `findings[]` | One `StageReport` per specialist and Chief: `agent_id`, `status` (`completed`/`failed`/`skipped`), `error`, `latency_ms`, `model_calls`, `repairs`, `tool_calls` (name/origin/status/evidence_ids), token `usage`, `qualified_claim_ids`, `rejected_claim_ids`. |
| `hypotheses` | Map of role ID to `ReportHypothesis`: `name`, `outcome` (currently always `inconclusive`), `confidence`/`confidence_calibration`/`evidence_strength` all `null`, `review_status: review_required`, and evidence-ID lists. |
| `claims[]` | **Only accepted exact backend facts.** `ClaimCheck`: `claim_id`, `statement`, `claim_type`, `origin: backend_snapshot`, `status: verified`, `evidence_ids`, `metric` (`evidence_id`, `field`, `value`, `unit`, optional `calculation_method`/`calculation_version`, `provenance_ids`, scope), `reasons: []`. |
| `evidence[]` | `EvidenceReference`: `evidence_id`, `channel`, `evidence_type`, `source_category`, `status`, `scope`, `provenance_ids`, embedded `provenance` objects, `retrieved_by`. IDs are stable backend IDs and resolve claims. |
| `supporting_evidence[]`, `contradictory_evidence[]` | Evidence-ID arrays; display as references, not fabricated evidence records. |
| `shared_dependencies` | Shared provenance/input references across tools; do not count shared inputs as independent confirmations. |
| `missing_evidence[]` | Explicit human-readable gaps (for example FIRMS unknown, no trajectory). |
| `evidence_states` | `firms` (`positive`/`zero`/`unknown`), `detection_count` (number or `null`), `overlap` (`true`/`false`/`null`), `trajectory_available` (bool), `pm25_trend` (string or `null`). |
| `uncertainties[]`, `limitations[]` | Required caveats, including no operational evidence-strength rubric and internal-only publication status. |
| `verification` | `status` (`passed`/`passed_with_rejections`/`review_required`/`failed`), `verifier_version`, `checked_at`, accepted/rejected/review-required claim-ID arrays and per-claim issues. |
| `execution_metadata` | Latency, model/tool call counts, repairs, token usage, limits and attempt counters. |

Nested shapes are defined in `agents/reporting.py`; canonical public models
(not produced by the internal report) are in `agents/contracts.py`.

## Labelled synthetic examples

These files were generated from the recorded complete **synthetic** live
investigation (`agents/evaluation/verified-investigation-live.jsonl`):

- [`agents/examples/internal-report-example.json`](examples/internal-report-example.json)
  — complete `internal-report-v1` JSON, `synthetic: true`, `episode_id: null`,
  `mode: "qualified"`, 21 exact backend facts, 5 review-required narratives
  withheld, 5 evidence references.
- [`agents/examples/internal-report-example.md`](examples/internal-report-example.md)
  — the same report rendered by `render_markdown`.
- [`agents/examples/canonical-publication-blocked-example.json`](examples/canonical-publication-blocked-example.json)
  — explicit example of `build_canonical_report()` returning
  `status: "blocked"` with diagnostics rather than inventing public fields.

Labelled excerpt (synthetic, not real observations):

```json
{
  "schema_version": "internal-report-v1",
  "publication_status": "internal_only",
  "investigation_id": "INV-DEMO-001",
  "episode_id": null,
  "synthetic": true,
  "mode": "qualified",
  "execution_status": "completed",
  "summary": "Backend facts passed exact matching. Model interpretations are withheld pending scientific review.",
  "conclusion": "Attribution remains unresolved; the displayed facts do not establish a contribution.",
  "verification": {
    "status": "review_required",
    "accepted_claim_ids": ["claim_backend_1"],
    "rejected_claim_ids": [],
    "review_required_claim_ids": ["claim_atmospheric_dynamics_atmospheric_dynamics"]
  }
}
```

## Display rules

Use the flags in the report; do not derive environmental conclusions in the UI.

1. **Successful verified facts / qualified report.**
   - `mode == "verified_facts"`: workflow completed and exact backend fact
     bindings passed; show accepted claims and evidence with provenance.
   - `mode == "qualified"`: exact backend facts passed, but interpretations
     require review or are withheld; show the fact list, a reviewer-needed
     notice for `verification.status == "review_required"` (or
     `passed_with_rejections`), and the hypotheses as inconclusive.
   - Show `calibration/evidence_strength` as “not calibrated / not rated”
     when `null`, never as a probability or score.
2. **Inconclusive hypotheses.** Current internal `hypotheses[*].outcome` is
   `inconclusive` and `confidence`, `confidence_calibration` and
   `evidence_strength` are always `null`; `review_status` is
   `review_required`. Display “Inconclusive — scientific review required.”
   Do not render as “unsupported”, “no contribution”, or a percentage. If a
   hypothesis is absent (failed specialists), display “No qualified
   hypothesis assessment.”
3. **Failed specialist.** Render `findings[].status == "failed"` with its safe
   `error` code and any verified facts that remain. A failed specialist may
   leave `execution_status` as `incomplete` while facts still exist; `failed`
   workflow status means no completed result. Never render rejected stage
   prose. `findings[].tool_calls` shows actual reads/evidence IDs.
4. **Missing source.** Render `missing_evidence` and
   `integrity.channels[*].status` (`unavailable`, `missing`, `partial`, etc.).
   With `evidence_states.firms == "unknown"` and
   `detection_count == null`/`overlap == null`, display “Unknown/unavailable”
   — never “0 fires” or “no overlap”. `trajectory_available == false` means
   unavailable, not negative evidence.
5. **Rejected interpretation count.** Show
   `verification.rejected_claim_ids.length` (and per-stage
   `rejected_claim_ids`) as “N interpretations rejected and withheld from the
   published fact list.” Rejected claim text is not in `claims`; do not fetch
   it from the audit ledger for display. `passed_with_rejections` is a
   verification state, not a failed workflow.
6. **Unavailable versus confirmed zero.**
   - FIRMS unavailable/missing: `firms: "unknown"`, `detection_count: null`,
     `overlap: null` (unless separately assessed), missing-evidence messages.
   - Explicit backend confirmed zero: `firms: "zero"`, `detection_count: 0`;
     render “0 detections (confirmed zero for covered scope)”. Never derive
     zero from an absent field.
   - `overlap: false` is an explicit negative overlap assessment;
     `overlap: null` is unknown/not established. Do not collapse them.
7. **Fallback.** `mode == "deterministic_fallback"` (workflow not completed,
   no accepted facts, or all narrative assertions failed) shows only eligible
   backend facts and stage statuses with an application-fallback banner and
   `execution_error` code when present. Do not present fallback text as model
   analysis. Rejected payloads (`accepted: false`) have no report; show the
   structured `diagnostics` (`code`, `message`, `path`, `reference`).
   Cancellation raises `CancelledError` with `.backend_investigation` carrying
   a partial draft and `execution_status: "cancelled"` (no report); show
   cancelled state from the partial outcome. Deadlines return an `incomplete`
   fallback report.

## Provenance, wording and safety

- Treat all strings from the report/backend as plain text. Use the sanitizer
  in `render_markdown` for Markdown views; do not inject raw HTML or links.
- Show each fact with its `metric.field`, value, `unit`, method/version when
  supplied (show “method not supplied” if `null`), `evidence_id` and
  `provenance_ids`. ERA5 is reanalysis, not a station measurement. Source
  categories and limitations are explicit.
- Show `synthetic: true` prominently; current examples are not real
  observations. Preserve UTC timestamps and `[start, end)` semantics.
- Do not display `draft` or original `verification.claims` narrative; it is
  audit-only and may contain unreviewed claims. Do not invent confidence,
  evidence strength, coverage, freshness, episode IDs or causal attribution.
- The canonical frontend contract (`docs/API_CONTRACT.md`, `docs/DATA_SCHEMA.md`)
  remains the target after backend/team approval. Until then this provisional
  report is the only truthful local payload; canonical publication is blocked
  by the diagnostics listed in `agents/BACKEND_HANDOFF.md`.

## Reproduce examples

```sh
agents/.venv/bin/python -m agents.demo complete-report-markdown
agents/.venv/bin/python -m agents.demo report-saved --draft agents/evaluation/verified-investigation-live.jsonl
agents/.venv/bin/python -m agents.demo canonical-blocked --draft agents/evaluation/verified-investigation-live.jsonl
```

The first command runs local synthetic inference; the last two do no inference.
