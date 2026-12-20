# Local integration check — 2026-12-20

**Historical initial inspection:** Gautam subsequently authorized completion.
The remaining controller/report wiring and one real browser/API run are now
documented in [Live frontend integration](LIVE_FRONTEND_INTEGRATION.md).
The missing-Windows-work findings below remain a record of the initial checkout,
not the final frontend integration status.

## Repository reality

Inspection began on clean `main` at `10e4fd8`; the index and working tree had no
changes or untracked files. `main...origin/main` was 0 ahead/0 behind, and
read-only `git ls-remote origin refs/heads/main` confirmed the remote server
pointed to `10e4fd860d6bbe52bed02672dee31ab52bbde337`. No reset, rebase, merge,
fetch, staging, commit or push was performed.

Shared history contains Vaishnav's `8f382a9` persisted-investigation API commit
and `587450c` merge, followed by Gautam's `2eefc88` frontend and `10e4fd8`
dark-mode/analysis integration commits. These reachable commits are already on
remote main. There are no additional two unpushed commits here; other work on
Vaishnav's Windows machine cannot be established from this checkout.

The reported `apps/web/src/lib/live-report.ts` and
`apps/web/src/lib/use-live-investigation.ts` are absent. The existing
`InvestigationWorkflowPlanner` takes no props, uses its own reducer and
`useAnalysis`, and explicitly disables investigation creation. There is no
controller-based planner, analysis discovery/loading hook, or live-report mapper
to repair here. The initial frontend production build passed; the four reported
TypeScript errors are not reproducible in these sources. Do not recreate the
missing Windows files over this design without coordinating the actual diff.

## Bounded changes

- Added missing `GET /api/v1/analysis/runs` discovery on the existing analysis
  router; no new framework/dependencies, storage layout or agent architecture.
- Compact native summaries include original identities/scope/timestamps,
  metric/episode/evidence counts, sources, limitations, coverage and freshness.
  Existing detail/evidence routes continue to provide original episode IDs and
  provenance. No observations, generated claims or long evidence arrays are
  added to list responses.
- Used existing pagination envelope/helpers: limit 1..500, default 100,
  ascending analysis ID, opaque next cursor. Filters are region (case-insensitive),
  exact dataset ID and overlapping half-open UTC window. Corrupt or
  identity-mismatched persisted records fail explicitly. Details:
  [API contract](API_CONTRACT.md#discover-persisted-deterministic-analysis-runs).
- Broadened the existing analysis loader's safe error mapping to include malformed
  JSON and I/O errors as `DATA_UNAVAILABLE`, rather than uncaught server errors.
- Corrected two frontend empty-state descriptions that incorrectly implied
  backend endpoints were absent; no layout, theme, controller or fake data added.
- Added seven discovery regression tests and updated the existing API listing.

## Verified API operations

Actual HTTP calls to a temporary local Uvicorn server using the existing data:

| Operation | Observation |
| --- | --- |
| `/health`, `/api/v1/version` | 200; browser Live mode connected |
| `/api/v1/environmental/coverage`, `/api/v1/stations?limit=100` | 200; local normalized source stores/catalogue unavailable/empty, not replaced with fixtures |
| `GET /api/v1/analysis/runs` | 200; discovers the actual saved Delhi-NCR analysis |
| `GET /api/v1/analysis/runs/{id}` | 200; original dataset ID, four episodes and 26 evidence records |
| `GET /api/v1/analysis/runs/{id}/evidence?limit=1` | 200; original evidence/source and embedded provenance |
| Discovery filters | 200; original coverage/freshness preserved |
| Discovery invalid cursor | 400 `INVALID_CURSOR` |
| Investigation status/results/report for unknown ID | 404 `NOT_FOUND` |
| `POST /api/v1/investigations` with nonexistent analysis | 404; no job, inference or dataset writes |

OpenAPI contains both GET/POST analysis runs and all four investigation routes:
creation, status, results, report. Existing synthetic API tests verify HTTP 202,
job transitions, persisted results/report retrieval, pending/failed responses,
episode/dataset validation and report-only exposure with the agent mocked.
The job runner already forwards `LocalConfig(max_tokens=1024)` and
`llama3.2:3b` through the validated native adapter. That configuration and
`internal-report-v1`/verification safeguards were not changed.

There are **zero persisted API-managed investigation jobs and reports** in this
checkout. The prior successful 129.118-second CLI attempt has a different identity
and no episode binding. It was not transplanted into a fabricated API job.
No successful real API results/report response or complete browser-to-agent
round trip is claimed. No expensive live inference ran.

## Frontend browser findings

Gautam's map/layout/dark mode and all existing components remain intact.
Browser Live mode successfully requested health, version, coverage and stations.
React development StrictMode initially aborts superseded requests; subsequent
requests returned 200.

| Flow | Current implementation |
| --- | --- |
| Analysis creation | Wired to deterministic POST analysis runs |
| Persisted analysis discovery | API now available; no frontend list/load integration in this checkout |
| Episode selection | Existing returned analysis episodes are selectable |
| Investigation scope | Existing confirmation UI |
| Investigation creation | Disabled, explicitly marked next integration step |
| Job polling / report retrieval | API client methods exist, but no active controller hooks call them |
| Findings / evidence/provenance views | Live empty states; demo-only populated pages |
| Loading and errors | Existing metadata/analysis loading and safe error states retained |
| Demo/Live separation | Separate application paths; live empty states do not substitute synthetic findings |
| Charts and sources | Live series unavailable rather than invented; ERA5 labelled reanalysis and FIRMS thermal anomalies are not PM2.5 causation. Synthetic demo layers remain explicitly labelled. |

## Verification

- `npm run build` in `apps/web`: passed before and after changes; no TypeScript
  errors. Existing warning: main minified bundle about 1.21 MB (>500 kB).
- `npm run lint`: passed.
- No frontend `test` script or test files exist; browser checks are not claimed
  as an automated frontend regression suite.
- `python -m unittest discover -s tests -t . -q`: 129 tests, successful with one
  optional real ERA5 NetCDF-file test skipped (file unavailable).
- `python -m unittest discover -s agents/tests -t . -q`: 272 passed.
- Focused discovery/investigation API suites: 14 passed.
- `pip check`: no broken requirements; `git diff --check`: clean.

## Remaining integration blockers

1. Obtain/reconcile Vaishnav's actual Windows live frontend diff, including
   `live-report.ts`, `use-live-investigation.ts`, controller wiring and report DTO
   mapping, before attempting its reported compiler fixes. Do not use unsafe
   assertions or substitute mock controllers.
2. Connect persisted analysis selection, create/poll, results/report mapping and
   evidence views while preserving this design. Only render serialized
   `result.report`; never expose raw agent audit prose.
3. Validate a real API-managed completed investigation once the frontend exists,
   with correct investigation/analysis/dataset/episode identity. Prefer an
   approved existing artifact; an authorized new inference may be needed if none
   exists, but is not justified merely to verify the currently disconnected UI.
4. Existing FastAPI background tasks are in-process, not durable across restart;
   no cancellation API or model-host concurrency guard is implemented here.
5. Keep missing FIRMS unknown, report attribution inconclusive, canonical
   publication blocked and rejected/review-required narrative withheld.

This check completes the safe bounded backend work and reports the missing
frontend implementation. It does **not** certify application-wide integration
as complete.
