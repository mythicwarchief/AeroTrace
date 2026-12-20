# Delhi-NCR live output-limit correction

Current source flow, configuration limits and safe recovery:
[maintainer guide](../MAINTAINER_GUIDE.md). Exact report contract:
[generated JSON schema](../report-schema.json) (identical to the retained
[versioned path](../schemas/internal-report-v1.schema.json)) and
[offline schema validation](../schemas/README.md). The reproduction command below
runs live inference; reading/validating the saved report does not require it.

## Reproduce

```sh
agents/.venv/bin/python -m agents.demo real-analysis --max-tokens 1024 --reproduce
```

Uses the existing local Ollama provider (`llama3.2:3b`), saved real files, and
unchanged deterministic backend. No new dependencies or AWS resources.
Attempts append to the ignored `agents/evaluation/real-analysis-attempts.jsonl`.
Start events now record the provider configuration.

## Diagnosis

Original attempt: `4a198a19-8fcf-4ae4-8977-02a6e818a54c`.

| Agent | Recorded input/output tokens | Failure stage |
| --- | --- | --- |
| Atmospheric Dynamics | selection 254/14; synthesis 2009/328 | Repair, following unsupported-number validation feedback |
| Regional Transport | selection 329/14 | Initial synthesis |
| Chief Forensics | No calls | Skipped because both specialists failed |

Calls throwing `MaxTokensReachedException` do not return usage to the current
logger. Their exact input/output totals are unknown, not zero.

The native analysis serializes to 4,240,466 bytes with 54,164 observation
references. Existing native projections exclude raw observation-reference arrays:
policy contexts serialize to approximately 4,678 and 4,224 bytes respectively.
These are context sizes, not tokenizer counts or full request sizes.

There are 21 atmospheric and 17 transport eligible evidence IDs, each 25
characters long. The structured generation schema previously allowed citing
every ID and imposed no prose maximum. Prompts already requested brief sentences,
but the live model did not consistently follow them.

## Budget-only trial

Attempt `39725994-c235-4390-8c2e-9ebcb9aedd04`, with `max_tokens=1024`
and no generation changes: incomplete after approximately 199 seconds.
Atmospheric synthesis still exhausted output. Regional Transport completed after
one repair (synthesis 1675/560; repair 1694/496), and Chief completed
(selection 545/14; synthesis 1383/489).

## Targeted change

- Expose the existing token configuration through the real-file command, retaining
  the 512 default and 1024 maximum.
- Bound generated supporting citation arrays to three atmospheric, five
  transport, three per chief hypothesis; prompts request one per analytical
  category, but the schema caps total length, not per-category membership.
  The schema retains every eligible original ID as a choice.
- Bound generated prose fields to 200 characters; chief agreement/disagreement
  arrays to two short entries each.
- Keep all mandatory contradictory IDs, full retrieval ledgers, native provenance,
  original measurements, scientific validation, tool budgets, and audit records.
- Increment the affected prompt versions to v4.

These are generation constraints, not truncation of evidence or replacement of
model findings with deterministic findings. Missing qualitative trend flags remain
missing: the adapter does not infer them from numeric slopes.

Canonical publication eligibility is a separate existing gate; completing the
agents does not approve a rubric or create missing canonical metadata.

## Corrected live result

Attempt `82d68cf7-9767-4f7e-8b9c-0bd0868da33d` completed all three
agents in 129.118 seconds using the real files and `max_tokens=1024`.
Native validation and deterministic backend reproducibility passed.

| Agent | Recorded input/output tokens per call | Repairs | Error |
| --- | --- | --- | --- |
| Atmospheric Dynamics | 254/14, 2027/230, 2043/204 | 1 | None |
| Regional Transport | 329/14, 1693/292 | 0 | None |
| Chief Forensics | 563/14, 1521/353 | 0 | None |

Execution status: `completed`. Report mode: `qualified`, not
`deterministic_fallback`. Verification: `passed_with_rejections`.
There were 21 accepted backend facts, four rejected generated claims, and one
claim requiring scientific review. The atmospheric repair followed numeric-literal
feedback. There were no output-limit failures.

This is execution success, **not** validation of the model's attribution:
transport selected `unsupported` without applicable evidence; dependent chief
claims were rejected. Some bounded generated text ends mid-sentence.
The unchanged verifier/report boundary excludes unverified narratives rather
than presenting them as facts. These model-quality limitations remain visible in
the audit and are not silently repaired or claimed solved here.

Canonical publication remains blocked by existing metadata/rubric/review gates.
No episode ID, evidence-strength rubric, or source attribution was fabricated.

## Final handoff exports (no inference)

The saved successful event's `result.report` was exported to the Git-ignored
`agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.json` and
`delhi-ncr-82d68cf7-report.md` in the same directory. JSON was checked for exact
structural equality with the saved report; Markdown uses `render_markdown`.
Report model validation passed. All displayed claims are verified backend facts;
rejected/review-required claim IDs are disjoint from displayed claim IDs.
Withheld claim statements and generated specialist/chief reasoning, uncertainty,
conclusions and justifications were checked absent from both exported views.
Safe issue codes and withheld claim IDs remain as verification metadata.

See `agents/BACKEND_HANDOFF.md` and `agents/FRONTEND_HANDOFF.md` for the validated
1024-token invocation and display restrictions. Real datasets, report exports,
raw attempt logs and credentials must not be staged.
