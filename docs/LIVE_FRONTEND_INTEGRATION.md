# Live frontend integration and hackathon demo

This completes the frontend work that was explicitly deferred in the
[initial repository check](INTEGRATION_CHECK_2026-12-20.md). It preserves the
uncommitted discovery endpoint and Gautam's design. No scientific agent code,
dependency pins, cloud resources or TypeScript strictness changed.

## Start locally (repository root, Arch Linux)

Use the existing Python environment with backend and agent requirements installed,
and pre-provisioned Ollama `llama3.2:3b`. The job runner uses the existing
`LocalConfig(max_tokens=1024)` and bounded agent budgets.

```sh
agents/.venv/bin/python -m uvicorn services.api.app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```sh
cd apps/web
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open `http://127.0.0.1:5173/?mode=live&section=investigation`.
`VITE_API_BASE_URL`, if used, is the API **origin**, not `/api/v1`.
The defaults use `http://127.0.0.1:8000`; configured CORS permits local port 5173.
Install the existing requirements/package lock on new machines; no new dependency
was needed for this integration.

## Demonstrate the existing result — no new inference

1. Select Live → Investigation.
2. Paste `inv_20261220T174958Z_8682eee0` into **Open existing API investigation**,
   then click **Open saved investigation**.
3. Wait for **Report loaded: qualified · passed_with_rejections**.
4. Open Findings: inspect the 21 verified facts, three stage statuses,
   four rejected claims withheld and one interpretation needing review.
5. Open Evidence Library: original evidence IDs, partial availability, exact
   metric values/methods and embedded provenance. Agent hypotheses remain
   inconclusive; relationship links are not causal proof.

The ID also remains in session storage for the same API origin/tab. A new tab or
browser session may need the ID pasted again. Loading a saved investigation uses
GET requests only; no new investigation is submitted. Backend job/report JSON
remains in ignored `data/metadata/investigation_jobs/` and
`data/processed/investigation_reports/`. Do not commit real reports/datasets.
The original CLI attempt was never relabelled or transplanted.

## Create a new investigation only when explicitly wanted

1. Refresh/select an existing analysis discovered by GET analysis runs, or use
   the existing Create analysis form for available normalized source stores.
2. Select an original episode returned by the analysis detail API.
3. Review/confirm scope. The request sends only original `analysis_id` and
   `episode_id`. Episode binding does **not** rescope investigation-wide metrics.
4. Click Create investigation once. Submission locks immediately; the controller
   polls queued/running state every two seconds and fetches `/results` only after
   the API job completes. `/report` is also linked from Findings.
5. On failure, show the safe error; never fetch a failed job's findings or
   substitute demo data. Polling errors allow status/report refresh without a
   second POST. Ambiguous submission errors block automatic/repeated submission
   until the workflow is deliberately reset; inspect server jobs before retrying.

Selections and resets invalidate stale requests. Poll timers and pending requests
are aborted on unmount/mode change or when a different investigation is selected.
Unsubscribing does **not** cancel server inference: no cancellation API exists.
Local polling stops after six minutes with a truthful warning and manual
status-refresh option. Do not create parallel investigations on the same model
host during a demo.

## Implementation map

- `src/lib/use-analysis.ts`: existing creation hook, extended with persisted
  analysis loading through the same abort/error handling.
- `src/lib/api-client.ts`, `src/types/api.ts`: reused investigation methods/DTOs;
  additive analysis discovery/detail methods, query-aware response-shape checks.
- `src/lib/use-live-investigation.ts`: one controller mounted in `LiveApp`,
  surviving section navigation; discovery pagination, real selection, single-flight
  creation, existing-job opening, bounded polling, identity checks and cleanup.
- `InvestigationWorkflowPlanner`: existing reducer/presentational components now
  use that actual controller rather than an independent disconnected state.
- `src/lib/live-report.ts`: allowlisted display projection of actual
  `internal-report-v1`. It rejects synthetic/public/audit payloads, unverified
  displayed claims, mismatched accepted/withheld IDs, unresolved evidence,
  unqualified hypotheses and inconsistent FIRMS state. Job, analysis, dataset and
  episode identities must match. It is not a replacement for backend verification.
- Existing Findings/Evidence components: render only this projection, retaining
  design and demo views. No raw draft, full verification narratives or backend
  audit are retained/displayed. Only IDs/counts of rejected/review-needed claims
  are read; their narrative text is never rendered.
- Evidence basis explicitly distinguishes derived diagnostics from direct
  observations/reanalysis. Partial availability is not labelled “suspect” or
  mistaken for calibrated scientific strength.

Native backend hypotheses remain separate in the structured internal report;
the frontend agent hypothesis view does not invent a mapping to those three
original summaries. Missing categorical trend/trajectory/FIRMS assessments are
not inferred from numeric slopes or source absence. Publication is `internal_only`;
execution completion is separate from verification and scientific attribution.

## Actual end-to-end verification

Exactly **one** real investigation was submitted through the browser/API:

- Job `inv_20261220T174958Z_8682eee0`
- Analysis `analysis_20261218T172526Z_f6dc90db`
- Dataset `dataset_20261218T172523Z_aefddb1a`
- Original selected episode `episode_9c9f453cbf9515a4`
- HTTP 202 queued; polled running → completed.
- Runtime between API job start/completion: **141.030308 seconds**.
- All three agent stages completed with no stage errors.
- Internal report: `qualified`, execution `completed`,
  verification `passed_with_rejections`, 21 verified facts,
  four rejected claims and one review-required interpretation.
- FIRMS unknown/count null; overlap null; trajectory unavailable.
- `/results` and `/report` returned identical report-only JSON, validated with
  `InvestigationReportDraft`; IDs matched the job and original persisted inputs.
- Browser displayed actual Findings/Evidence without alerts; reopening the job
  after reload performed **zero additional creation POSTs**.

No additional real run or fabricated completed job was used. Separately,
browser-only synthetic response interception verified terminal failed-job
handling (one submission, two status reads, zero report reads) and mode-unmount
cleanup/demo separation. These isolated mock responses were not saved as jobs.

## Tests

From `apps/web` (Node 22.18+ / tested with Node 24, for native TypeScript stripping):

```sh
npm test
npm run build
npm run lint
```

Tests use Node's built-in runner; no new library. Contract fixtures are labelled
synthetic and only altered in memory to exercise live-wire validation, never
served or saved as actual results. Cases cover exact facts, original refs,
provenance, withheld narrative exclusion, unknown/zero distinction, identity
mismatches, partial/fallback execution, and reducer selection/terminal behavior.
All **14 frontend tests passed**, along with the production build and lint.

Repository root:

```sh
agents/.venv/bin/python -m unittest discover -s tests -t . -q
agents/.venv/bin/python -m unittest discover -s agents/tests -t . -q
git diff --check
```

The relevant backend suite ran 129 tests successfully with one optional real
ERA5-file test skipped; all 272 agent tests passed. Browser checks supplement,
not replace, contract/reducer tests. No model call is made by these test commands.

## Remaining limitations

- Existing in-process background jobs are not durable across restart; no backend
  cancellation endpoint, idempotency key or concurrency semaphore was added.
- A lost POST response can hide a job ID despite a server-side submission.
  The UI warns/blocks blind retry, but server-side idempotency requires separate work.
- Live observation/meteorology charts and map overlays remain explicitly
  unavailable where source-store APIs are not loaded. Persisted analyses/reports
  are independent of current normalized-store metadata availability.
- Existing large-bundle warning remains; no frontend redesign/code splitting.
- Generated attribution remains unverified; canonical publication/rubric/review
  blockers remain. A successful software demo does not establish pollution causation.
