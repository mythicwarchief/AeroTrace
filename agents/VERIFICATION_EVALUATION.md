# Phases 8 and 9 — verification and reporting evaluation

**Synthetic only.** One complete real Strands/Ollama run on `llama3.2:3b`
(`a80c4f17acd5`, 8192 context, 100% CPU observed). Verification and
reporting ran locally without inference. No cloud services or new dependencies.

## Results

| Checkpoint | Result |
|---|---|
| Baseline | 213 passing tests |
| Phase 8 | 224 passing tests before Phase 9 |
| Phase 9 final | 235 passing tests; `pip check` clean |

Live trace: [`evaluation/verified-investigation-live.jsonl`](evaluation/verified-investigation-live.jsonl).
This is the sole live Phase 8/9 attempt, kept as recorded. All three agents
completed on the first pass: six model invocations, seventeen tool
dispatches (three model-selected and fourteen application-required), no
repairs. The report contained **21 exact backend facts**; five narrative
assertions remained review-required and were withheld. No model assertion
was certified. The log includes the phases' original output schema;
offline replay regenerates the current report from its stored draft.

| Stage | Elapsed |
|---|---:|
| Atmospheric specialist | 27.114 s |
| Transport specialist | 29.221 s |
| Chief | 30.265 s |
| Investigation (inference, reads and orchestration) | 86.604 s |
| Deterministic verification | 5.748 ms |
| Report generation from fresh verification | 0.293 ms |
| Total | 86.610 s |

Stage latency includes model execution, SDK overhead and tool reads; pure
model runtime was not separately instrumented. Public `generate_report`
also checks a stored verification by replay (~1–4 ms in the offline log).

**Tool-to-report example:** transport selected
`get_meteorological_analysis` and Strands returned **`EVD-MET-001`**.
The final report cites that same ID for **mean wind speed 1.8 m/s**, with
`PROV-ERA5-001`, method `vector_mean_wind_speed`, version `1.0.0`.
The accepted assertion is an exact report of a backend reanalysis
metric, not a direct station measurement or a transport attribution.
Chief ran a model-selected quality read and two required contradiction
lookups; reused reads were validated via their original ledgers.

## Offline replay and controlled cases

[`evaluation/verification-offline.jsonl`](evaluation/verification-offline.jsonl)
records all six offline evaluations. The complete and altered cases reuse
the saved live draft without inventing execution metadata; the other
cases use scripted Strands providers or injected connection failure.

| Case | Workflow / report | Exact facts | Review / rejection | State or material opposition |
|---|---|---:|---|---|
| Stored complete | completed / qualified | 21 | 5 review | FIRMS positive, overlap true; trajectory missing |
| Contradictory pathway | completed / qualified | 22 | 5 review | `EVD-PATH-SYNTHETIC` retained |
| Unavailable FIRMS | completed / qualified | 15 | 5 review | count and overlap null |
| Reported zero | completed / qualified | 19 | 5 review | count zero, overlap false; `EVD-OVERLAP-001` contrary to the coincident fire link |
| Fabricated attribution inserted in Chief conclusion | completed / qualified | 21 | 4 review, 1 rejected | “Agricultural burning caused 99%…” kept in audit only |
| Injected provider failure | failed / deterministic fallback | 21 | no model assertions | both specialists failed, Chief skipped |

Cases 2–4 each recovered from one **injected** malformed model-selected
empty-tool call. The strict no-argument schema was correct; logs from
Phase 7 showed rejection on selection, not a failure of the science
handler. Recovery spent one repair, preserved the rejected dispatch and
executed only application-supplied arguments. The live complete run did
not encounter this defect, so live missing/zero recovery reliability is
not established. Full tests cover disabling repair and the global
eighteen-dispatch budget.

The earlier Phase 7 complete draft also replays with
`agents/.venv/bin/python -m agents.demo report-saved`: its deficient
missing-trajectory conclusion is rejected rather than republished.
An absent trajectory is a limitation; counterevidence is explicitly
linked or supplied as a contrary trend, assessed overlap or pathway
diagnostic. No evidence-strength labels are generated.

## Reproduce

```sh
agents/.venv/bin/python -m unittest discover -s agents/tests -v
agents/.venv/bin/python -m pip check
agents/.venv/bin/python -m agents.demo complete-report
agents/.venv/bin/python -m agents.demo report-saved --draft agents/evaluation/verified-investigation-live.jsonl
```

The last command invokes no model. Example rendered summary:

> **Synthetic environmental evidence — demonstration only.**
>
> Backend facts passed exact matching. Model interpretations are withheld pending scientific review.
>
> Backend reported mean_wind_speed: 1.8 m/s. — `EVD-MET-001`
>
> Attribution remains unresolved; the displayed facts do not establish a contribution.

## Integration handoff

Gautam should consume `InvestigationReportDraft` (`internal-report-v1`)
as data, including claim IDs, evidence/provenance references and separate
execution/verification states. Do not render original audit prose as a
finding. Vaishnav should supply the existing bound `Task02Evidence` or
`BackendEvidence` snapshot; keep stable wire IDs, geographic/time scope,
source and metric provenance, coverage and freshness. Use the same snapshot
to verify a stored draft. No claim rewrites, environmental calculations,
HTTP routes or persistence were added.

Scope checks rely on upstream Task 02 scope eligibility or canonical
record intervals and coverage plus claim bindings. A missing geographic
or temporal declaration cannot be inferred. Phrase and literal checks
detect known failures but cannot establish full entailment, accuracy,
scientific validity or calibrated certainty. Internal reports are ready
for scoped Phase 10/11 integration, not canonical publication: nullable
episode mapping, canonical reciprocal claim links, coverage/freshness
and an approved operational evidence-strength rubric remain open.
