# Chief Forensics and investigation drafts — Phases 6 and 7

2026-12-18. Synthetic compatibility checks only. No real observations
were downloaded or invented. Python 3.11.16, Pydantic 2.14.4, Strands
1.70.0 and Ollama `llama3.2:3b` (`a80c4f17acd5`). Loopback inference,
512 output tokens, 8192 context, 100% CPU observed with `ollama ps`.
All live model calls were sequential. No new dependencies or AWS calls.

## Implementation and checkpoints

- Phase 6 checkpoint: **193 tests passed** before orchestration began.
- Phase 7 checkpoint: **208 tests passed**, with `pip check` clean.
- Final regression suite: **213 tests passed**, including the original
  183, thirteen Chief tests and seventeen orchestration tests.
- Final commands: `agents/.venv/bin/python -m unittest discover -s agents/tests -v`
  and `agents/.venv/bin/python -m pip check`.

New modules: `agents/chief.py`, `agents/orchestrator.py`,
`agents/evidence_states.py`, `agents/execution.py`.
New tests: `agents/tests/test_chief.py`, `agents/tests/test_orchestrator.py`.
Modified: shared `integration.py`, `provider.py`, `strands_tools.py`,
specialist metadata/state handling in `atmospheric.py` and `transport.py`,
`demo.py`, and `agents/README.md`. Existing evaluation logs are preserved.
Canonical contracts, adapter schemas and scientific modules were not changed.

The Chief uses the shared execution engine's separate schema/grounding
extension, not another copy of the runner or a specialist identity.
Its narrative is model-generated; its identity, specialist execution
states, shared dependencies, gaps, limitations and unverified designation
are application-bound metadata. No successful fallback finding is fabricated.

## Targeted reliability corrections

`EvidenceStates` derives available/zero/unknown FIRMS, tri-state overlap,
trajectory presence and supplied pollution trend from the trusted snapshot.
These states are supplied to the Chief and attached to transport metadata.
Known contrary narratives are rejected within the existing one-repair
budget. The Chief also rechecks specialist state consistency.
Failed interpretations become missing-specialist limitations, not
supporting or contradictory measurements.

The text checks remain deliberately bounded, not full Phase 8 verification.
They guard known unavailable/zero confusion, positive count versus zero,
unknown versus negative overlap, missing-pathway disproof, reversed PM
trends, proximity/coincidence causal claims and shared-input independence.
They do not prove that every paraphrase is scientifically sound.

Snapshot equality and matching retrieval-ledger IDs are required before
reuse. Reused rows retain source agent and invocation ID separately from
new Chief calls. Foreign identity, changed values, missing retrieval
provenance and unusable references are rejected before synthesis.

## Every live attempt

Times below are milliseconds. A/T/C = atmosphere/transport/Chief.
“Accepted” means execution/structural checks at the time, not verified
science. No failed attempts were removed.

|Attempt|Case|A / T / C latency|Total|Outcome and repairs|
|---|---|---|---:|---|
|1|Complete, original long domain questions|39077 / 3660 / 25729|68469|Incomplete: T invalid arguments; A repaired once; C accepted first pass with unavailable T|
|2|Unavailable FIRMS|16772 / 4167 / 20554|41494|Incomplete: T invalid arguments; A and C first pass; null count and overlap preserved|
|3|Reported zero FIRMS|16960 / 2488 / 25754|45205|Incomplete: T invalid arguments; A and C first pass; zero count and false overlap preserved|
|4|Injected atmospheric connection failure|0 / 7602 / skipped|7603|Failed: injected A failure plus actual T invalid arguments; Chief correctly skipped|
|5|Complete, short established domain questions|21178 / 24494 / 2543|48218|A and T first pass; Chief invalid provenance argument; completed specialist results retained|
|6|Chief-only retry reusing attempt 5 specialists|– / – / 27850|27850|Chief first pass accepted, both mechanisms inconclusive; no specialist rerun|
|7|Fresh `agents.demo investigation`|24025 / 16522 / 28935|69484|Workflow completed; A repaired once; T and C first pass; all hypothesis labels inconclusive|
|8|Chief-only final language-guard check, reusing attempt 7 specialists|– / – / 26693|26693|First pass accepted; complementary mechanisms and unresolved attribution; no specialist rerun|

Records:

- `agents/evaluation/investigation-live.jsonl`: attempts 1–4.
- `agents/evaluation/investigation-targeted.jsonl`: attempt 5.
- `agents/evaluation/chief-targeted.jsonl`: attempt 6.
- `agents/evaluation/investigation-demo.jsonl`: attempt 7.
- `agents/evaluation/chief-final-check.jsonl`: targeted final Chief check,
  reusing the live specialists from attempt 7, without rerunning them.

Eight recorded workflow/synthesis attempts in total; two were Chief-only
manual checks, not automatic retries inside one investigation budget.
The final Chief-only check made two model invocations and three new tool
reads, preserved the exact original citations and shared dependencies,
and no longer classified missing trajectories as negative evidence.
Its conclusion: “The atmospheric and regional transport hypotheses may
be complementary mechanisms contributing to pollution accumulation, but
further investigation is needed to establish attribution with certainty.”

Attempt 4's atmospheric failure was **explicit fault injection**, not an
observed provider outage. Its other model call was real local inference.
The CPU observation was read-only; no GPU or system changes were made.

The original domain objectives caused repeated malformed transport
selection arguments. Short domain questions already established in the
Phase 5 demos restored valid calls. Argument validation was not relaxed.
Attempt 5 exposed a separate Chief issue: generic lookup was offered
without selection context. The final policy supplies exact eligible IDs
and offers generic lookups only when requested; normal complete runs
offer quality only, plus analytical channels missing from valid summaries.

Attempt 7 still contained one material semantic problem: its disagreement
said transport was “not supported” because trajectory data were absent,
despite the inconclusive transport outcome. The final guard rejects this
exact missing-data-to-opposition formulation and requests bounded repair.
The raw run is retained unchanged, **not** retroactively certified.
Other residual issues include verbose reasoning, qualitative wind
interpretation and invented missing-data descriptions despite available
metrics in early Chief/specialist drafts. No synthetic run establishes
scientific accuracy.

## Real tool-to-citation example

Attempt 7 used:

- Atmosphere: model `get_stagnation_analysis` → `EVD-STAG-001`;
  application PM2.5 and meteorology → `EVD-PM25-001`, `EVD-MET-001`;
  then context, quality and contradictions. Six reads, three model
  invocations, one repaired finding.
- Transport: model meteorology → `EVD-MET-001`; application PM2.5, fire
  and overlap → `EVD-PM25-001`, `EVD-FIRE-001`, `EVD-OVERLAP-001`;
  trajectory unavailable; context, quality and contradictions. Eight
  reads, two model invocations, first-pass finding.
- Chief: model quality (partial), two application contradiction-link
  reads (missing links). Three new reads, two model invocations,
  first-pass synthesis at the time. Its atmospheric assessment cited
  **the exact `EVD-STAG-001` retrieved by Strands** and its transport
  assessment cited the original fire and overlap IDs.

The Chief's reuse ledger retains eight specialist analytical invocations,
including overlapping PM and wind reads, without counting them as eight
new calls. Its shared dependencies name:

|Underlying input|Dependent analyses|
|---|---|
|`PROV-ERA5-001`|meteorology and stagnation|
|`PROV-PM25-001`|pollution and overlap|
|`PROV-FIRMS-001`|fire and overlap|

Attempt 7 accounting: seven model invocations, seventeen dispatched tool
calls, one repair, three model-selected and fourteen application-required
tool calls; 69.484 seconds total. Counters exclude metadata-only snapshot
validation and do not count reuse as a fresh retrieval.

## Representative draft structure

Abbreviated projection of the combined demonstration; full text, including
the reviewed semantic flaw, is in the immutable attempt log:

```json
{
  "investigation_id": "INV-DEMO-001",
  "episode_id": null,
  "draft": true,
  "verification_status": "not_verified",
  "execution_status": "completed",
  "specialists": {
    "atmospheric_dynamics": {"finding": {"outcome": "inconclusive"}},
    "regional_transport_source_evidence": {"finding": {"outcome": "inconclusive"}}
  },
  "chief": {
    "finding": {
      "agent_id": "chief_forensics",
      "atmospheric": {"outcome": "inconclusive"},
      "transport": {"outcome": "inconclusive"},
      "missing_evidence": ["trajectory"],
      "verification_status": "not_verified"
    }
  }
}
```

Execution completion and scientific outcome are distinct. An inconclusive
finding is not an execution failure. Conversely, syntactically valid prose
is not a scientifically verified finding.

## Budget and failure review

Default limits: 240 seconds, nine model invocations, eighteen dispatched
reads and three total repairs; local caps six/eight/four reads and at most
one repair per agent. Context-local counters prevent retry multiplication
and investigation state leakage. SDK retries are disabled.

One failed specialist does not stop the other; both failed skip synthesis.
Global blocked evidence prevents inference. Chief failure preserves
completed specialists. Deadline expiry returns an incomplete draft;
external cancellation propagates with a partial draft attached.
Progress events, counters, per-agent latency and reported token usage are
serialized. Caller context validation errors remain explicit exceptions.

Raw observation gates run only when canonical observations were supplied
to the backend adapter. The orchestrator reuses that assessment; aggregate
Task 02 evidence never receives a fabricated sensor-validation pass.

## Handoff

Use `from agents.chief import synthesize_findings, ChiefFinding` and
`from agents.orchestrator import run_investigation, InvestigationDraft`.
Exact signatures and failure behavior are documented in `agents/README.md`.
Phase 8 can consume these unverified drafts, original ledgers, dependencies
and state qualifications. Phase 9 can render reports after real verification.
No Phase 8 verifier, Phase 9 renderer, HTTP route or backend persistence
was implemented. Vaishnav's final models and actual source data still need
integration testing. No commits, pushes or work outside `agents/`.
