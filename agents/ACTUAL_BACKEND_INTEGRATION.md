# Actual Task 02 source integration — validation record

Backend checkout: `c8f5eb7`. Implementation is limited to `agents/`, on `main`.
**Source/model integration is tested. Real-file integration is pending.**
No online environmental retrieval, new dependencies, cloud calls, model downloads,
backend edits, commits or pushes.

## Inspected contract and changes

Read the actual `InvestigationDataset` in
`ml/data_processing/environmental.py`, `AnalysisResult`, `AnalysisMetric`,
`EvidenceRecord`, `StructuredValue`, `HypothesisEvidenceSummary`,
`DetectedEpisode`, `EvidenceProvenance` and `EvidenceQuality` in
`ml/data_processing/evidence.py`, shared models, temporal/spatial definitions,
`run_deterministic_analysis` and `AnalysisConfig` in
`ml/feature_engineering/analysis.py`, backend synthetic fixtures/tests,
`services/api/app/routers/analysis.py`, `services/api/app/schemas/analysis.py`
and dependency requirements.

Actual models forbid extra fields and have separate dataset/analysis identity,
one metric-to-evidence reference per metric, per-source coverage, embedded native
provenance, meteorological-observation IDs and metadata references, nullable
metric values, multiple episodes and three hypothesis summaries. They are not
the old provisional `schema_version="1.0"`/registry JSON.

Created:

- `agents/analysis_adapter.py`: typed native model adapter and async convenience
  entry point, without re-running or reimplementing scientific calculations.
- `agents/real_analysis.py`: opt-in local artifact loading/checks, backend
  reproducibility and live investigation command with append-only attempt events.
- `agents/tests/native_analysis_fixture.py`, `test_analysis_adapter.py`,
  `real_analysis_check.py`: native-model synthetic integration and opt-in file tests.
- `agents/examples/native-analysis-report-example.json` and `.md`: explicitly
  synthetic, scripted SDK report example, not real observations or live inference.
- This record.

Updated:

- `agents/verifier.py`: dispatch native per-record catalog to preserve exact joins
  rather than ambiguously binding metrics to all records in a channel.
- `agents/pipeline.py`: optional native `backend_audit`; verification/audit
  preparation off-loop. Existing pipeline signature and return type preserved.
- `agents/reporting.py`: native metadata/hypotheses/episodes in
  `integrity.backend_analysis`, separate from agent interpretations; native
  limitations and a labelled original-backend-assessment Markdown section.
- `agents/demo.py`: `real-analysis` command and file/check/reproduction options.
- `agents/BACKEND_HANDOFF.md`, `README.md`, `FRONTEND_HANDOFF.md`: current
  native contract, usage, output additions and limitations. Older records retained.

No specialist policy, provisional adapter, public schema or backend model was
replaced. The native adapter is a `BackendEvidence` interface implementation;
it does not coerce native evidence into the older public `Evidence` model.

## Local files: expected versus observed

Neither requested file exists in this checkout:

| File | Loading status |
|---|---|
| `data/processed/investigation_datasets/dataset_20261218T172523Z_aefddb1a.json` | absent; native model load pending |
| `data/processed/analysis/analysis_20261218T172526Z_f6dc90db.json` | absent; native model load pending |

Consequently all reported **real investigation** values remain unverified:

| Vaishnav's expected real-data result | Observed real value |
|---|---|
| Delhi-NCR, December 8–11, 2026 | pending files |
| 194 OpenAQ observations | pending files |
| 12,600 ERA5 observations | pending files |
| 26 metrics / 26 evidence records | pending files |
| Four PM2.5 screening episodes | pending files |
| Three inconclusive hypotheses | pending files |
| FIRMS not requested; five null FIRMS metrics | pending files |
| Confidence and severity null | pending files |

The exact expected paths are defaults, not hardcoded scientific assertions in
production logic. There has been **no new live Ollama attempt**: no need to
repeat an inference campaign on synthetic data while waiting for real files.
Historical Ollama logs remain unchanged and do not validate this adapter.

## Native-model synthetic results

Software tests call Vaishnav's unchanged backend on his existing seeded
synthetic fixtures (temporary stores outside `data/`), then adapt its actual
model instances. The ordinary fixture has:

- Synthetic Test Region, December 15, 2026, four-hour window.
- 8 air-quality and 80 ERA5 observations; 22 metrics, 22 evidence records,
  one screening episode; three inconclusive backend hypotheses.
- FIRMS not requested: five null-valued metrics, missing-quality context
  records, empty support/opposition, null confidence and severity.
- Complete atmospheric → transport → Chief → verifier → report execution
  through the real SDK with **scripted**, offline model streams:
  **17 exact accepted facts, 0 rejected, 5 review-required interpretations**;
  six scripted model invocations, seventeen tool dispatches
  (three model-selected SDK tool calls, fourteen application-required reads).
- All accepted facts reference eligible original native evidence IDs. The five
  FIRMS context records never enter the fact catalog. A separately injected
  unsupported Chief attribution is rejected and absent from the report.
- Multiple-episode tests use a separate backend fixture; no first-episode
  assignment is made.

Example report: `agents/examples/native-analysis-report-example.json`.
It has `synthetic=true`, `publication_status="internal_only"`, nullable episode,
`mode="qualified"`, `verification.status="review_required"` and preserved
original backend summaries/coverage/freshness. Its example IDs and generated
timestamps are local synthetic backend outputs, not fabricated real-data IDs.

## Tests and limitations

- Baseline: **255** agent tests passing before changes.
- Current agent suite: **269** tests passing (all original tests retained).
- Relevant unchanged backend suite: **19** tests passing via
  `python -m unittest tests.test_investigation_analysis -q`.
- `pip check`: no broken requirements.
- Native tests cover extra-forbid models, shuffled ID joins, unresolved/
  conflicting/identical references, identity/scope/value/method checks,
  explicit/null/multiple episodes, five null FIRMS values, zero vs unavailable,
  missing context, backend hypotheses, null confidence/severity,
  provenance/limitations/coverage/freshness, no mutation, compact reads and
  no unnecessary deterministic-analysis rerun.
- Synthetic file roundtrip and full backend reproducibility comparison pass
  using saved parameters, ID and timestamp. Real-file reproducibility is pending.
- A numeric slope is not promoted to a categorical trend. Numeric overlap
  counts are not promoted to boolean coincidence. Existing specialist reports
  may conservatively name missing categorical assessments despite available
  numeric diagnostics. No agent-side scientific calculations were added.
- Only exact backend bindings are verified; narrative scientific entailment is
  review-required. Canonical publication is not asserted: public evidence shape,
  per-source coverage mapping, approved evidence-strength rubric and narrative
  review remain distinct requirements.

## Reproduction and readiness

```sh
agents/.venv/bin/python -m unittest discover -s agents/tests -v
agents/.venv/bin/python -m pip check
agents/.venv/bin/python -m agents.demo real-analysis --check-only --reproduce
agents/.venv/bin/python -m unittest agents.tests.real_analysis_check -v
agents/.venv/bin/python -m agents.demo real-analysis
```

The check-only command was executed against the default paths and exited **2**:
input missing, real-data testing pending, no inference run. It never silently
substitutes synthetic data. Live execution becomes opt-in and available as soon
as both files arrive; every attempt is recorded before inference. Explicit paths
and selected episode/trusted investigation bindings are supported. No original
files are overwritten and no new datasets are persisted under `data/`.

Git handoff: main only, all pre-existing agent work retained and still untracked.
Review/add files explicitly when the user authorizes a commit; nothing has been
staged, committed or pushed by this task. Only source/model and synthetic
software integration—not real-data validation—is ready.
