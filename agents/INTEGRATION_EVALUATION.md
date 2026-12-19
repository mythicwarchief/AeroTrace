# Phases 10/11 — backend integration and evaluation record

**Synthetic evidence only.** No real environmental measurements, cloud
services, Bedrock calls, new model downloads or system changes were made.
`services/api/` and `apps/web/` are absent from this checkout; all integration
checks below target the provisional Task 02 schema and are labelled synthetic.
No scientific/attribution accuracy or calibrated confidence is claimed.

## Recorded versions and explicit denominators

Do not combine rows across incompatible versions or treat attempt counts as
accuracy rates. The existing records below are referenced without re-running
or aggregating them:

| Record | Version / policy | Recorded denominator | Keep separate because |
|---|---|---:|---|
| `agents/evaluation/transport-v1.jsonl` | transport-v1 | 15 attempts | different transport policy from v2/v3 |
| `agents/evaluation/transport-v2.jsonl` | transport-v2 | 15 attempts | policy changed after v1 findings |
| `agents/evaluation/transport-v3.jsonl` | transport-v3 targeted | 6 attempts | targeted checks, not full batch |
| `agents/evaluation/specialists.jsonl` | specialists | 2 specialist calls | same-investigation demonstration |
| `agents/evaluation/investigation-live.jsonl` + `investigation-targeted.jsonl` + `chief-targeted.jsonl` + `investigation-demo.jsonl` + `chief-final-check.jsonl` | Phase 6/7 drafts | 8 recorded workflow/synthesis rows (two Chief-only replay checks) | older drafts and targeted Chief retries; not current integration attempts |
| `agents/evaluation/verification-offline.jsonl` | `snapshot-verifier-v1` | 6 controlled offline cases | offline scripted/replay cases, not live model runs |
| `agents/evaluation/verified-investigation-live.jsonl` | `snapshot-verifier-v1`, `internal-report-v1` | 1 saved live complete investigation | earlier saved complete run; replayable without inference |
| `agents/evaluation/phase11-live-complete.jsonl` | `backend-integration-v1`, `internal-report-v1`, `snapshot-verifier-v1` | 1 live complete attempt | final integration-interface attempt #1 |
| `agents/evaluation/phase11-live-missing.jsonl` | same as above | 1 live missing-source attempt | final integration-interface attempt #2 |

The transport documents report 36 transport attempts plus two specialist
calls, but v1/v2/v3 remain separate policy batches. No cross-batch or
cross-version success rate, attribution accuracy, calibrated confidence or
scientific validity metric is inferred from these logs.

**Offline test denominator:** baseline 235 tests passing; Phase 10/11 final
suite is **255 tests passing** (`agents/.venv/bin/python -m unittest discover
-s agents/tests -v`), and `agents/.venv/bin/python -m pip check` reports
`No broken requirements found.` These are software tests against synthetic
fixtures, not environmental validation.

## Final live integration attempts (all recorded)

Both were run on `llama3.2:3b` (`a80c4f17acd5`, 8192 context) via local Ollama
on CPU through `agents.backend_integration.investigate_backend_payload()`
using labelled synthetic Task 02 payloads (`synthetic=True`). Every live attempt
is retained as one JSONL row; none were discarded or retried outside the
agent repair limits. Both returned `accepted=true`, `execution_status="completed"`,
budgets respected, and no cloud calls.

| Attempt | Case | Verified facts / review / rejected | Evidence IDs | Model calls / tool dispatches / repairs | Stage latencies (A/T/C) | Total timing |
|---|---|---|---:|---|---|---:|
| 1 `phase11-live-complete.jsonl` | reference-complete synthetic | **21 / 5 / 0** out of 26 claim checks; report `mode=qualified`, `verification.status=review_required` | 5: PM, MET, STAG, FIRE, OVERLAP | 6 / 17 (3 model-selected, 14 application-required) / 0 | 24,697 / 30,457 / 31,153 ms | investigation 86,309 ms; verification 5.88 ms; report 0.32 ms; total 86,315 ms |
| 2 `phase11-live-missing.jsonl` | missing FIRMS + missing trajectory synthetic | **15 / 1 / 4** out of 20 claim checks; report `mode=qualified`, `verification.status=passed_with_rejections` | 3: PM, MET, STAG; FIRMS count `null`, overlap `null` | 8 / 17 (3 model-selected, 14 application-required) / 2 | 26,130 / 16,241 / 43,300 ms | investigation 85,675 ms; verification 4.54 ms; report 0.28 ms; total 85,679 ms |

Notes:

- Attempt 1 timing above includes stage latency serialization; the separately
  recorded pipeline fields are authoritative. Reported total token usage was
  4,988 tokens (attempt 1) and 7,097 tokens (attempt 2).
- Attempt 2 had one extra model call in atmospheric dynamics and one in Chief
  because of bounded schema repairs; both specialists and Chief still completed
  and all rejected/not-verified narrative claims were withheld from the report.
  Its `missing_evidence` explicitly lists unknown FIRMS detection count, no
  temporal overlap assessment, no trajectory and unavailable source channels.
- No live provider-failure/deadline attempt was recorded in Phase 10/11:
  failure, connection failure, timeout/deadline, cancellation, budget exhaustion
  and concurrency/isolation behavior are covered by the offline test suite
  (`agents/tests/test_backend_integration.py`, `test_orchestrator.py`,
  `test_chief.py`, `test_phase3.py`, `test_verifier.py`).
- The saved `verified-investigation-live.jsonl` record is the earlier Phase 8/9
  live complete run (1 row): 21 verified / 5 review-required / 0 rejected out of
  26, 5 evidence IDs, 6 model calls, 17 tool dispatches, 0 repairs, 86,610 ms
  total. It is kept separate from the two final integration-interface rows.

## Actual Strands tool → evidence ID → report citation

In the final complete run (`phase11-live-complete.jsonl`):

1. The transport specialist model selected `get_meteorological_analysis`; the
   Strands execution ledger records `origin: "model"` and returned
   **`EVD-MET-001`**.
2. The report cites that same evidence ID in `claim_backend_6`:
   `Backend reported mean_wind_speed: 1.8 m/s.` with
   `PROV-ERA5-001`, `calculation_method: vector_mean_wind_speed`,
   `calculation_version: 1.0.0`, value `1.8`, unit `m/s`.
3. The atmospheric specialist model selected `get_stagnation_analysis` and
   returned **`EVD-STAG-001`**; the report contains verified claims citing it
   and `EVD-PM25-001` / `EVD-MET-001`.
4. All five report evidence IDs (`EVD-PM25-001`, `EVD-MET-001`,
   `EVD-STAG-001`, `EVD-FIRE-001`, `EVD-OVERLAP-001`) resolve to accepted
   claims; rejected/not-verified narrative prose is absent from the report
   (confirmed by checking each failed/not-verified statement against the
   serialized report).

Application-required reads are labelled `origin: "application"` in the ledger;
they are not described as autonomous model selections. `EVD-MET-001` is ERA5
reanalysis, not a direct station measurement. No attribution is inferred from
fire detections, wind, or overlap alone.

## Canonical publication check

`build_canonical_report()` on the saved synthetic complete report returns
`status: "blocked"` (example: `agents/examples/canonical-publication-blocked-example.json`).
The internal report remains available. Diagnostics include missing non-null
episode, non-canonical internal IDs, missing reviewed canonical evidence and
hypotheses, missing coverage/freshness and unapproved evidence-strength rubric.
The mapping unit tests cover truthful ready publication when all reviewed
canonical inputs are supplied (including preserved IDs/facts, bidirectional
links, excluded rejected claims and `confidence: null`) and blocking on every
incompatibility tested in `agents/tests/test_publication.py`.

## Performance and reliability review

- Single-run integration latency is ~85–87 s on this CPU/host, dominated by
  local model inference and SDK/tool overhead; deterministic verification and
  report assembly each take <6 ms. Timing is host/model-load dependent and is
  not presented as a stable benchmark.
- Default budgets (240 s, 9 model calls, 18 tool dispatches, 3 repairs) and
  per-agent caps are enforced; no unbounded retry or speculative optimization
  was added. No event-loop blocking, shared mutable state leakage, extra
  dependencies or system changes were introduced.
- Tests cover cancellation propagation with a partial draft, deadline
  `incomplete` fallback, provider failure fallback, structured payload/reference
  rejection without model invocation, concurrency isolation, confirmed-zero vs
  unavailable semantics, and rejected-claim withholding.
- Residual risk: actual Task 02 payload compatibility, canonical publication
  fields and real backend route behavior remain unverified until backend/frontend
  code and final payloads exist (`agents/BACKEND_HANDOFF.md`,
  `agents/FRONTEND_HANDOFF.md`).

## Reproducible demo (under 3 minutes; synthetic only)

Prerequisites: this checkout's `agents/.venv`; local Ollama with
`llama3.2:3b` running for the live command. Commands are run from the repo
root. All outputs are labelled synthetic; no AWS is used. A live command can
take ~85–95 s and may vary or fail if local Ollama is unavailable; use the
offline fallback sequence below it if timing/network is constrained.

```sh
# 1. Software verification (~3 s)
agents/.venv/bin/python -m unittest discover -s agents/tests -q
agents/.venv/bin/python -m pip check

# 2. Offline saved report and canonical-blocked diagnostics (~1 s total)
agents/.venv/bin/python -m agents.demo report-saved \
  --draft agents/evaluation/verified-investigation-live.jsonl > /tmp/phase11-report.md
agents/.venv/bin/python -m agents.demo canonical-blocked \
  --draft agents/evaluation/verified-investigation-live.jsonl | head -60

# 3. One live complete integration run through the backend interface (~86 s)
agents/.venv/bin/python -m agents.demo backend-report > /tmp/phase11-live-complete.json
```

That sequence is about 90 s total on the recorded host (budget <3 min). Show
the synthetic banner, 21 accepted facts, 5 withheld review-required
narratives, five evidence IDs and the `backend-report` envelope. To show the
missing-source live scenario without adding another inference wait, replay the
recorded row (no model call):

```sh
agents/.venv/bin/python - <<'PY'
import json
row = json.loads(open('agents/evaluation/phase11-live-missing.jsonl').read().splitlines()[-1])
r = row['outcome']['result']['report']
print(row['case'], row['synthetic'], r['mode'], r['verification']['status'])
print(r['evidence_states'])
print(r['missing_evidence'])
PY
```

Optional (only if a second live run fits the demo budget):

```sh
agents/.venv/bin/python -m agents.demo backend-report-missing
```

The recorded live complete/missing rows are under `agents/evaluation/`; the
labelled internal report and blocked publication examples are under
`agents/examples/`. Do not commit synthetic logs as real observations.
