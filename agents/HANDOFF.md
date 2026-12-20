# Coordinated agent handoff

## Current integration and knowledge transfer

Latest agent source baseline: **`8ece665`** on `main`. Consolidated
[maintainer guide](MAINTAINER_GUIDE.md), exact generated
[report schema](report-schema.json) (identical to the retained
[internal-report-v1 path](schemas/internal-report-v1.schema.json)), and
[schema validation instructions](schemas/README.md) supersede the historical
pending-file/test-count statements below.

Current confirmed baseline: 272 agent tests passed; the real Delhi-NCR
three-agent attempt completed in 129.118 seconds with `max_tokens=1024`,
21 verified backend facts, four rejected generated claims and one interpretation
requiring scientific review. Execution `completed`; report `qualified`;
verification `passed_with_rejections`; publication `internal_only`.
No causal-attribution or canonical-publication sign-off is implied.

Use `investigate_analysis(dataset, analysis, config=LocalConfig(max_tokens=1024),
synthetic=False)` with native models. Serve only serialized `result.report`;
keep full audit controlled. Real report artifacts were privately shared and are
Git-ignored. No live inference is needed for this documentation/schema handoff.
Backend/frontend integration and scientific-review limitations are detailed in
the consolidated guide; no agent-job API is claimed implemented.

For this documentation-only increment, use the exact path list in the final
handoff response rather than staging the historical subsystem-wide allowlist.
No staging, commit or push is authorized by these instructions.

---

## Historical coordinated source handoff (before real files arrived)

**Historical status: ready for source/test handoff, not real-data sign-off.** Backend base:
`c8f5eb7`. Branch: `main`; unchanged teammates' tracked files; no staging,
commit or push performed. The local `origin/main` matches `main` at audit time;
the remote server was not fetched, so coordinate before pushing.

## Commit inventory and safety

`agents/HANDOFF_FILES.txt` is the explicit reviewed path allowlist. It includes
agent source, pinned requirements, all regression tests/synthetic fixtures,
handoff/evaluation documents, five labelled example assets and thirteen focused
synthetic evaluation logs. Those historical logs support recorded failures and
denominators; keeping them avoids cherry-picking results or breaking reproduction.
The largest is about 150 KB. No individual candidate exceeds 1 MB.

Exclude `.venv/`, `__pycache__/`, compiled files, credentials/environment
secrets, model weights, private/real data and future real investigation logs.
Root ignores already cover the environment/caches. `agents/.gitignore` also
excludes `evaluation/real-analysis-attempts.jsonl`, whose future contents can
contain real audit/source material. No files were deleted.

A pattern/name scan of candidate source/docs/JSON found no credential/key
matches, real datasets or model weights; this is not a guarantee that arbitrary
future artifacts are safe. Review the staged diff before authorizing a commit.
All historical model evaluations are synthetic; native-model examples use
scripted SDK responses. Historical failed assertions are audit evidence, not
publishable conclusions.

Portability correction: native tests now use Python's standard temporary directory
(respects `TMPDIR`/`TEMP`), not a required host-specific path. No developer home
paths occur in the commit candidates. Historical POSIX `/tmp/...` demo output
examples may be adapted on Windows. No production code relies on those paths.

## Public interfaces

Imports:

```python
from agents.analysis_adapter import adapt_analysis_result, investigate_analysis
from agents.pipeline import run_complete_investigation
from agents.verifier import verify_investigation
from agents.reporting import generate_report, render_markdown
```

Exact signatures (types imported from the corresponding modules):

```python
def adapt_analysis_result(
    dataset: InvestigationDataset, analysis: AnalysisResult, *,
    investigation_id: str | None = None, episode_id: str | None = None,
) -> AnalysisEvidence: ...

async def investigate_analysis(
    dataset: InvestigationDataset, analysis: AnalysisResult, *,
    question: str | None = None, config: LocalConfig | None = None,
    factory: Callable = build_model, limits: InvestigationLimits | None = None,
    investigation_id: str | None = None, episode_id: str | None = None,
    synthetic: bool = False,
) -> CompleteInvestigation: ...

async def run_complete_investigation(
    backend: Backend, question: str | None = None, *,
    config: LocalConfig | None = None, factory: Callable = build_model,
    limits: InvestigationLimits | None = None, synthetic: bool = False,
) -> CompleteInvestigation: ...

def verify_investigation(
    draft: InvestigationDraft, backend: Backend, *,
    claims: Sequence[FactClaim] = (), checked_at: datetime | None = None,
) -> VerificationReport: ...

def generate_report(
    draft: InvestigationDraft, verification: VerificationReport, backend: Backend, *,
    synthetic: bool = False,
) -> InvestigationReportDraft: ...

def render_markdown(report: InvestigationReportDraft) -> str: ...
```

`Backend = Task02Evidence | BackendEvidence`; native `AnalysisEvidence` implements
the `BackendEvidence` interface. `CompleteInvestigation` contains `draft`,
`verification`, `report`, `timing` and optional `backend_audit`.

**Production path:** actual backend models → `adapt_analysis_result` →
`run_complete_investigation`, or simply `investigate_analysis(dataset, analysis)`.
Do not run both examples for the same request. The provisional adapter remains
for compatibility/regression only.

The native adapter does not rerun deterministic analysis. Only available,
requested, quality-eligible non-null metrics become verified facts. FIRMS missing
is unknown, never zero. Model interpretations remain withheld/review-required or
rejected; a citation does not verify scientific entailment. Confidence/severity
remain null. Canonical publication is separate and still subject to approval.

Backend setup, native errors and synchronous/asynchronous usage:
`agents/BACKEND_HANDOFF.md`. Frontend consumption: `result.report` only, with
`internal-report-v1`, uncertainty and source-status banners; never render the
raw draft/audit as findings. See `agents/FRONTEND_HANDOFF.md`.

## Validation and real-file commands

Python 3.11.16; pinned dependencies support Python 3.11. Use the existing ignored
environment. New-machine installation is documented in `agents/README.md`.
Offline tests need no Ollama; live execution needs an already-provisioned
`llama3.2:3b` served on the configured loopback URL. No model downloads or live
synthetic evaluation campaigns are part of handoff.

Final handoff validation: **269 agent tests passed in 3.592 s**; `pip check`
reported no broken requirements. The previously verified 19 backend analysis
tests were not unnecessarily repeated. Candidate whitespace and credential-pattern
checks were clean; all 90 allowlisted paths exist and nothing is staged.

```sh
agents/.venv/bin/python -m unittest discover -s agents/tests -v
agents/.venv/bin/python -m pip check
```

Once Vaishnav provides the two original local JSON artifacts:

```sh
# No inference; native loading, joins and one backend reproducibility check:
agents/.venv/bin/python -m agents.demo real-analysis --check-only --reproduce
# One opt-in offline artifact test (same defaults; do not run without files):
agents/.venv/bin/python -m unittest agents.tests.real_analysis_check -v
# Then one live local investigation, recording each attempt:
agents/.venv/bin/python -m agents.demo real-analysis
```

Default filenames are documented in `agents/BACKEND_HANDOFF.md`.
For other locations, add `--dataset PATH --analysis PATH` to the demo commands;
the explicit unittest uses `AEROTRACE_DATASET` and `AEROTRACE_ANALYSIS`.
Do not add `--synthetic` for real artifacts. No data are fetched or persisted
under `data/` by these commands. Missing files fail before inference.

## Git commands — approval required, not executed

Run from the repository root after checking no unrelated work is staged:

```sh
git branch --show-current
git status --short
git diff --cached --name-only
git add --dry-run --pathspec-from-file=agents/HANDOFF_FILES.txt
git add --pathspec-from-file=agents/HANDOFF_FILES.txt
git diff --cached --check
git diff --cached --stat
git diff --cached
```

Stop if anything outside the allowlist is staged. After reviewing that diff and
receiving explicit commit approval:

```sh
git commit -m "feat(agents): add verified investigations and native Task 02 integration"
```

Coordinate a main-branch push window with Vaishnav and Gautam. Only after push
approval:

```sh
git fetch origin
git log --oneline main..origin/main
```

If the second command lists commits, **stop** and agree on integration before
pushing; do not automatically reset, rebase, merge or overwrite team changes.
If it is empty and the intended commit is ready:

```sh
git push --dry-run origin main
git push origin main
```

Never use `--force`. A push rejection means stop and coordinate, not override.
