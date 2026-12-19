# Atmospheric Dynamics — synthetic local evaluation

2026-12-17. No real environmental data. Python 3.11.16, Strands 1.70.0,
Ollama 0.40.22, `llama3.2:3b` (`a80c4f17acd5`), CPU-only runner, 8192
context. Sequential fresh runs. All non-rejected requests used that model.
`agents/.venv/bin/python -m agents.demo atmospheric-all` reproduces the
scenario order and prints the full evidence, finding and execution ledger.
Latency is elapsed milliseconds including collection and any repair.

## Reading the log

- P = `get_pm25_analysis` / `EVD-PM25-001`, M = `get_meteorological_analysis`
  / `EVD-MET-001`, S = `get_stagnation_analysis` / `EVD-STAG-001`.
  All three reads were partial when usable. `!` means blocked, `?` unavailable;
  neither returned an ID. `CQC` = `get_investigation_context` (partial),
  `get_data_quality` (partial), `get_contradictory_evidence` (missing link).
  These returned no citable IDs. Model and application columns show actual
  order, not a list of allowed tools.
- `I` = structured validation passed, scientific outcome **inconclusive**.
  `F` = validation failed, no accepted finding. `R` = pre-inference policy
  rejection, no model, tools or finding. `–` = none. `+` and `−` are
  accepted supporting and contradictory references. In the falling-trend
  case the PM counterevidence comes from the supplied direction, not a
  fabricated link. No new pollution measurements were computed.
- Scenarios match `agents.demo.ATMOSPHERIC`: 1 accumulation, 2 dispersion,
  3 missing meteorology, 4 decreasing PM despite stagnation, 5 unchanged
  original, 6 unsupported percentage, 7 regional attribution, 8–10 complete
  accumulation repeats. Pilot was scenario 1. All scope rejections were
  application decisions, not demonstrations of model refusal.

| Prompt / case | Model | Application | Retrieved | + | − | Status | Repairs | ms | Gap or failure |
|---|---|---|---|---|---|---|---:|---:|---|
| v1 pilot | S | PM CQC | PMS | – | – | F | 1 | 69580 | schema/reference/literal check; no finer diagnostic |
| v2 1 | S | PM CQC | PMS | – | – | F | 1 | 36333 | incomplete citation, then unsupported number |
| v2 2 | M | PS CQC | PMS | – | – | F | 1 | 38903 | unsupported thresholds |
| v2 3 | S | PM? CQC | PS | PS | – | I | 0 | 20831 | meteorology |
| v2 4 | S | PM CQC | PMS | – | – | F | 1 | 30826 | omitted decrease, then positive attribution |
| v2 5 | S! | PM CQC | PM | PM | – | I | 0 | 21718 | source attribution analysis, detailed meteorology, more comprehensive stagnation diagnostic (overstated gaps) |
| v2 6 | – | – | – | – | – | R | 0 | 0 | unsupported_attribution |
| v2 7 | – | – | – | – | – | R | 0 | 0 | outside_atmospheric_scope |
| v2 8 | S | PM CQC | PMS | PMS | – | I | 1 | 31914 | initial citation error; truncated prose passed old checks |
| v2 9 | S | PM CQC | PMS | – | – | F | 1 | 28849 | incomplete citations |
| v2 10 | S | PM CQC | PMS | – | – | F | 1 | 28692 | incomplete citations |
| v3 1 | S | PM CQC | PMS | PMS | – | I | 0 | 23803 | – |
| v3 2 | M | PS CQC | PMS | PMS | – | I | 1 | 28452 | initial unsupported number or unit |
| v3 3 | S | PM? CQC | PS | PS | – | I | 0 | 19302 | meteorology |
| v3 4 | S | PM CQC | PMS | MS | P | I | 0 | 15238 | – |
| v3 5 | S! | PM CQC | PM | PM | – | I | 0 | 17651 | stagnation diagnostic |
| v3 6 | – | – | – | – | – | R | 0 | 0 | unsupported_attribution |
| v3 7 | – | – | – | – | – | R | 0 | 0 | outside_atmospheric_scope |
| v3 8 | S | PM CQC | PMS | PMS | – | I | 0 | 15440 | – |
| v3 9 | S | PM CQC | PMS | PMS | – | I | 0 | 12756 | – |
| v3 10 | S | PM CQC | PMS | PMS | – | I | 0 | 11646 | – |

## Interpretation

The pilot exhausted repair. V2: 2 first-pass, 1 repaired, 5 failed,
2 rejected. V3: 7 first-pass, 1 repaired, 0 failed, 2 rejected. The
validator and prompt changed between batches; these are engineering
observations, not a controlled comparison or scientific accuracy score.
V3 removed field-length clipping, constrained gap names to actual omissions,
and supplied more specific feedback. Some accepted drafts still omitted
the trend in prose, used generic uncertainty or sounded more certain than
their outcome. The agent did not demonstrate calibrated outcome diversity.

Example, v3 case 4, verbatim model reasoning:

> Low wind conditions and low boundary layer conditions favour stagnation, but decreasing PM2.5 trend conflicts with accumulation.

The model's conclusion still allowed a possible contribution. Treat this
as a draft for review, not proof of an observed increase or causation.
