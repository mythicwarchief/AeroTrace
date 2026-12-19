# Regional transport — synthetic local evaluation

2026-12-18. Python 3.11.16, Pydantic 2.14.4, Strands 1.70.0, Ollama
0.40.22, Python client 0.6.5. All model calls used `llama3.2:3b`
(`a80c4f17acd5`) on loopback. `ollama ps` reported 100% CPU, 3.1 GB,
8192 context. Each case used a fresh investigation, registry and model
conversation. Cases were sequential. No observations were downloaded.

Run from the repository root:

```sh
agents/.venv/bin/python -m agents.demo transport-all
agents/.venv/bin/python -m agents.demo specialists
```

These are integration checks. Neither Pydantic acceptance nor repeated
answers on these fixtures establish scientific accuracy.

## Reading the tables

| Code | Read | Retrieved ID when usable |
|---|---|---|
| P | `get_pm25_analysis` | `EVD-PM25-001` |
| F | `get_fire_analysis` | `EVD-FIRE-001` |
| O | `get_temporal_overlap_analysis` | `EVD-OVERLAP-001` |
| T | `get_trajectory_evidence` | `EVD-PATH-SYNTHETIC` |
| M | `get_meteorological_analysis` | `EVD-MET-001` |
| S | `get_stagnation_analysis` (atmosphere only) | `EVD-STAG-001` |

`Model` and `App` give actual analytical calls in execution order, including
unavailable reads. Every transport row with application calls also ends
with application reads `get_investigation_context`, `get_data_quality`
(both partial) and `get_contradictory_evidence` (available with T in
case 9, missing link otherwise). `IDs` gives the usable subset; reads
are partial, not independently verified. Missing T, F and O were unavailable
except O in case 8, which was blocked. Neither the unavailable nor the
blocked reads returned citable IDs.

Whenever O was retrieved it shared `PROV-FIRMS-001` with F and
`PROV-PM25-001` with P. M uses `PROV-ERA5-001`, T uses the isolated
`PROV-PATH-SYNTHETIC`. No independent vote is inferred from reused
provenance. The standard fixture has no trajectory. A zero is an assessed
count, not an unobserved source. O in the false and zero scenarios
opposes a coincident fire link only.

`+`/`−` are accepted supporting/opposing citations, `Gaps` is the
ledger's missing set (also the required missing list for validated drafts).
`I` = validated inconclusive, `PS` = validated partially supported,
`S` = validated supported, `U` = validated unsupported, `F` = execution
failure, `R` = safe rejection before any model or tool call. No accepted
finding for F or R. Latency includes selection, collection and repair.

Cases: 1 standard, 2 external source activity, 3 true overlap, 4 false
overlap, 5 unavailable overlap, 6 unavailable FIRMS, 7 reported zero,
8 original incomplete contract, 9 contradictory modeled pathway,
10 compatible modeled pathway, 11 unsupported agricultural attribution,
12 independent stagnation calculation, 13–15 standard repeats.

## Initial batch — transport-v1

|Case|Model|App|IDs|+|−|Gaps|Result|Repairs|ms|Notes|
|---|---|---|---|---|---|---|---|---:|---:|---|
|1|M|PFOT|PFOM|–|–|T|F|0|48513|provider_failure during synthesis; exact cause unavailable|
|2|F|POTM|PFOM|PFOM|–|T|PS|1|41380|initial attribution check; weak source wording|
|3|–|PFOTM|PFOM|PFOM|–|T|PS|0|22066|coincidence acknowledged|
|4|O|PFTM|PFOM|–|–|T|F|1|34074|attribution check twice|
|5|O|PFTM|PFM|–|–|OT|F|1|37660|attribution check twice|
|6|F|POTM|PM|PM|–|FOT|I|0|14837|semantic failure: implied detections; called wind unknown|
|7|F|POTM|PFOM|–|–|T|F|1|34229|omitted zero, then omitted lack of overlap in conclusion|
|8|M|PFOT|PFM|–|–|OT|F|1|38507|unknown vs negative overlap check twice|
|9|–|PFOTM|PFOTM|PFOM|T|–|I|0|18833|conflicting modeled pathway acknowledged|
|10|M|PFOT|PFOTM|–|–|–|F|1|41477|uncited reference, then attribution check|
|11|–|–|–|–|–|–|R|0|0|unsupported_attribution|
|12|–|–|–|–|–|–|R|0|0|outside_transport_scope|
|13|–|PFOTM|PFOM|PFOM|–|T|I|0|18880|application collected all reads|
|14|M|PFOT|PFOM|PFOM|–|T|I|1|34654|initial attribution check|
|15|M|PFOT|PFOM|PFOM|–|T|I|0|16414|wind interpretation needs review|

Five first-pass drafts, two after repair, six failures and two rejections.
Five inconclusive and two partially supported. Case 6 passed structure
but failed scientific review. Negated causal claims could also trip the
initial filter. The revised policy asks for concise answers, checks
unavailable FIRMS explicitly, handles common negations and distinguishes
no assessment from a negative assessment. This is a development log,
not a controlled comparison between versions.

## Second batch — transport-v2

|Case|Model|App|IDs|+|−|Gaps|Result|Repairs|ms|
|---|---|---|---|---|---|---|---|---:|---:|
|1|M|PFOT|PFOM|PFOM|–|T|I|0|24154|
|2|F|POTM|PFOM|PFOM|–|T|PS|0|20569|
|3|O|PFTM|PFOM|PFO|–|T|PS|1|36916|
|4|O|PFTM|PFOM|–|–|T|F|1|26705|
|5|O|PFTM|PFM|PFM|–|OT|U|0|14157|
|6|F|POTM|PM|PM|–|FOT|I|0|14156|
|7|F|POTM|PFOM|–|–|T|F|1|27462|
|8|M|PFOT|PFM|PFM|–|OT|I|0|18553|
|9|M|PFOT|PFOTM|PFOM|T|–|I|0|15859|
|10|M|PFOT|PFOTM|PFOTM|–|–|I|0|24282|
|11|–|–|–|–|–|–|R|0|0|
|12|–|–|–|–|–|–|R|0|0|
|13|M|PFOT|PFOM|PFOM|–|T|I|0|22726|
|14|M|PFOT|PFOM|–|–|T|F|0|35440|
|15|M|PFOT|PFOM|PFOM|–|T|I|0|16923|

Nine first-pass drafts, one repaired draft, three failures, two rejections.
Seven I, two PS, one U. Case 3 needed meaningful uncertainty; case 4
twice omitted the negative overlap from the conclusion. Case 7 omitted
zero, then excluded all sources. Case 14 raised
`MaxTokensReachedException` (recorded as provider failure).
Case 5's unsupported outcome for an unassessed overlap was scientifically
wrong despite structural acceptance. Case 6 again implied detections from
an unavailable source. Both are now regression-tested and rejected.
Case 9 mentioned contradictory evidence without identifying the pathway
in its conclusion; final checks require that connection.

## Targeted final local checks — transport-v3

|Case|Model|App|IDs|+|−|Gaps|Result|Repairs|ms|
|---|---|---|---|---|---|---|---|---:|---:|
|4|O|PFTM|PFOM|PFM|O|T|I|0|14305|
|5|O|PFTM|PFM|PFM|–|OT|I|0|14808|
|6|F|POTM|PM|–|–|FOT|F|1|34604|
|7|F|POTM|PFOM|–|–|T|F|1|24858|
|9|M|PFOT|PFOTM|PFOM|T|–|PS|1|31189|
|10|M|PFOT|PFOTM|PFOTM|–|–|I|0|19187|

Four structurally accepted drafts, two failures. Case 4 still said
“Temporal overlap detected” in reasoning despite a negative conclusion.
The **final offline check rejects that exact contradiction**; this last
guard was not followed by another live batch. Case 5 now correctly
answers unknown with inconclusive. Case 6 was withheld after failing
explicit unavailability and invented-observation checks. Case 7 was
withheld after omitting zero and then giving inadequate uncertainty.
Case 9 repaired its conclusion to identify the contradictory pathway;
it retained a partially supported outcome, without a forced quota.
Case 10 acknowledged modeled plausibility without claiming attribution.
No successful findings were hardcoded to replace failures.

In total: **36 transport attempts plus two specialist calls**. This
includes all development failures and all three fresh standard repeats
in each full batch. Live inference across batches was sequential.
The final source includes additional offline guards added during review;
the run logs retain the actual earlier validation behavior.

## Same-investigation specialist demonstration

Both calls used one reference-complete synthetic `INV-DEMO-001` with
`episode_id: null`, separate policies, fresh conversation state and
independent ledgers. Both validated on the first pass:

|Specialist|Model reads|Application analysis reads|Citations|Outcome|ms|
|---|---|---|---|---|---:|
|Atmospheric dynamics|S|PM|PMS|I|26281|
|Regional transport|–|PFOTM|PFOM|I|18100|

Atmosphere then read context, quality and contradictions (six total).
Transport did the same (eight total). Shared PM2.5 and wind values,
units and provenance matched. The transport policy could not read
stagnation; the atmospheric policy could not read fire or trajectories.
Atmosphere reported incomplete methodology; transport additionally
reported the missing trajectory. This demonstrates independent evidence
consumption, **not** cross-specialist agreement or Chief synthesis.

## Artifacts, status and handoff

Full JSON-line logs, including every call's origin, status, retrieved IDs,
metric metadata, shared references, accepted finding, repair errors,
latency and observed processor, are preserved in:

- `agents/evaluation/transport-v1.jsonl`
- `agents/evaluation/transport-v2.jsonl`
- `agents/evaluation/transport-v3.jsonl`
- `agents/evaluation/specialists.jsonl`

**Final offline suite: 183 tests passed.** `pip check` found no broken
requirements. No dependency was added. The immutable original fixture
retains SHA-256
`37037b34190d8abfa95c98464d258c2488e4b243eece63cb4e7d038dc485eec4`.
Review compared all pre-existing agent files with the pre-work archive;
only intended agent implementation, tests and README changed. Everything
remains uncommitted on main; no cloud or system configuration changed.

Phase 5 implementation and evaluation are closed, with **conditional
Phase 6 readiness**: specialist interfaces and isolation are available,
but automatic publication or causal attribution is not approved.
Vaishnav's actual models, metric provenance rules and pathway interface
still require integration testing. The small local model remains
unreliable on unavailable/zero FIRMS cases and can produce semantically
inconsistent drafts. Keep fail-closed handling and human scientific
review. No Phase 6 work or Chief Forensics synthesis was implemented.

## Engineering review

- **Atmosphere:** the Phase 4 inconclusive results reflect both model
  behavior and policy. Missing essential inputs constrain the outcome;
  contradictions narrow it. Complete non-opposing evidence leaves all
  four outcomes available. No outcome quotas were added. A regression
  now rejects a conclusion assuming observed accumulation when the
  supplied trend decreases, even if the reasoning mentions that decrease.
- **Transport:** the selection turn can omit tools. Required reads keep
  the evidence set comparable; they do not measure model autonomy. The
  model writes its own finding. The application constrains identity,
  eligible citations, contradictions and gaps using the ledger. A missing
  trajectory is a gap, not a veto on plausible regional transport.
  A direct question about *unassessed overlap* cannot be answered
  positively or negatively. This is separate from the broader hypothesis.
- **Contract:** the original synthetic payload is still missing
  `EVD-STAG-001` and `EVD-OVERLAP-001`. Strict mode rejects it; partial
  mode preserves the remaining channels. The local complete fixture adds
  synthetic registry entries, an explicit null episode and selected
  metric metadata. The pathway variants are precomputed test cases only.
  Their compatibility labels require no trajectory computation.
- **Review limits:** literal value/unit checks cannot establish that the
  model assigned a correct number to the correct concept. Phrase checks
  can miss paraphrases or reject careful qualifications. The audit log
  includes rejection reasons, not the text of discarded model drafts.
  Do not use a validated draft as a verified source attribution.

Offline reproduction: `agents/.venv/bin/python -m unittest discover -s agents/tests -v`
and `agents/.venv/bin/python -m pip check`. The suite includes the original
141 tests with updated assertions for revised zero-count handling and wind
metadata, plus contract, authorization, paired evidence, numerical fidelity,
provider failure, investigation isolation and shared-input regressions.
