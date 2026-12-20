# AeroTrace agent subsystem — maintainer guide

Source baseline: **`8ece665`**, Python 3.11. This guide consolidates the current
native integration; old provisional/synthetic notes are historical, not the
preferred invocation. All paths and commands below start at the repository root.
No backend, frontend, or model changes are required to read this handoff.

## 1. Start here: what has actually been demonstrated

The saved real Delhi-NCR attempt
`82d68cf7-9767-4f7e-8b9c-0bd0868da33d` completed all three local agents in
**129.118 seconds** with `LocalConfig(max_tokens=1024)`:

| Dimension | Recorded result |
| --- | --- |
| Software regression | 272 agent tests passed |
| Native input validation and deterministic reproducibility | Passed |
| Agent execution | `completed`, no output-limit failures |
| Exact backend facts | 21 verified |
| Generated interpretations | Four rejected claims; one requires scientific review |
| Report | `qualified`, verification `passed_with_rejections` |
| Publication | `internal_only`; canonical publication blocked |

**Execution success is not scientific attribution.** A well-formed finding with
valid citations can still be wrong. The current report withholds model narrative,
retains eligible backend facts and presents agent hypotheses as inconclusive.
The raw model audit includes unsupported assessments and incomplete sentences;
it must never be used as frontend findings.

References:
[backend integration](BACKEND_HANDOFF.md),
[frontend display](FRONTEND_HANDOFF.md),
[output-limit investigation](evaluation/REAL_DATA_OUTPUT_LIMIT.md),
[exact JSON schema](report-schema.json) (also at the compatible
[versioned path](schemas/internal-report-v1.schema.json)).
The actual JSON/Markdown were shared privately; do not commit them.

## 2. Architecture and execution, in plain language

An **adapter** translates access to existing backend results, not the science.
A **snapshot** is a detached copy of the inputs for one investigation.
A **registry** is an allowlisted dispatcher: the model cannot invent executable
tools. An **audit** records what happened, including material unsafe to publish.

```mermaid
flowchart TD
    N["Native InvestigationDataset + AnalysisResult"]
    A["investigate_analysis → AnalysisEvidence snapshot"]
    P["run_complete_investigation"]
    O["run_investigation: sequential, shared budgets"]
    R["Registry → EvidenceTool / ToolRun: read-only snapshot access"]
    D["Atmospheric Dynamics finding + retrieval ledger"]
    T["Regional Transport / Source Evidence finding + ledger"]
    C["Chief Forensics: reuse authenticated evidence, compare interpretations"]
    V["verify_investigation: replay, references, exact facts, semantic guards"]
    F["_assemble_report: eligible facts, withheld narrative, fallback if needed"]
    J["result.report → JSON / sanitized Markdown"]
    U["Controlled audit: draft, full verification, backend_audit"]
    N --> A --> P --> O
    O --> D --> T --> C
    D <--> R
    T <--> R
    C <--> R
    C --> V --> F --> J
    O --> U
    V --> U
    A --> U
```

### Module responsibilities and concrete entry points

| File | Functions/classes to inspect | Responsibility |
| --- | --- | --- |
| `ml/data_processing/environmental.py` (read-only dependency) | `InvestigationDataset` | Original observations, scope, source status and provenance |
| `ml/data_processing/evidence.py` (read-only dependency) | `AnalysisResult`, `AnalysisMetric` | Existing deterministic diagnostics and evidence |
| `agents/analysis_adapter.py` | `investigate_analysis`, `adapt_analysis_result`, `AnalysisEvidence` | Native validation, snapshot, scalar reads, verification catalog, native metadata/audit |
| `agents/tools/registry.py` | `Registry`, `_Dispatcher.execute`, `CHANNEL_TOOLS` | Strict argument schemas and role-limited read dispatch |
| `agents/strands_tools.py` | `EvidenceTool`, `ToolRun`, `compact`, `collect_required`, `shared_inputs` | Strands tool bridge, trusted ledger, required reads, budgets and dependency tracking |
| `agents/provider.py` | `LocalConfig`, `build_model` | Explicit loopback Ollama model and structured-output configuration |
| `agents/integration.py` | `investigate`, `_ground`, `check_numeric_literals`, `_error` | Shared selection → collection → synthesis → bounded repair engine |
| `agents/atmospheric.py` | `AtmosphericPolicy`, `investigate_atmosphere` | Restricted dispersion interpretation |
| `agents/transport.py` | `TransportPolicy`, `investigate_transport`, `_facts`, `_project` | Transport/source/pathway interpretation and missing-source checks |
| `agents/chief.py` | `validate_specialist`, `ChiefPolicy`, `synthesize_findings`, `ChiefNarrative`, `ChiefFinding` | Authenticate specialist inputs, reuse evidence, compare two hypotheses |
| `agents/orchestrator.py` | `run_investigation`, `InvestigationDraft`, `ProgressEvent` | Sequential workflow, progress, partial failures, cancellation |
| `agents/execution.py` | `InvestigationLimits`, `ExecutionBudget`, `current_budget` | Task-local investigation-wide counters and limits |
| `agents/verifier.py` | `verify_investigation`, `MetricBinding`, `ClaimCheck`, `EvidenceReference` | Deterministic provenance replay, exact fact matching and narrative screening |
| `agents/evidence_states.py` | `EvidenceStates`, `evidence_states`, `check_state_language` | Unknown/zero/positive and other trusted state checks |
| `agents/pipeline.py` | `run_complete_investigation`, `CompleteInvestigation`, `PipelineTiming` | Execute once, verify, assemble report, attach controlled audit |
| `agents/reporting.py` | `InvestigationReportDraft`, `_assemble_report`, `generate_report`, `render_markdown` | Safe structured report, deterministic fallback, rendering |
| `agents/publication.py` | `build_canonical_report` | Separate canonical publication approval/metadata gate |
| `agents/real_analysis.py`, `agents/demo.py` | `load_inputs`, `reproduce`, `validate_output`, `run_files`, `main` | Opt-in local file validation, CLI, saved attempts |
| `agents/task02_adapter.py`, `agents/backend_integration.py` | `adapt_task02`, `investigate_backend_payload` | Older provisional interface; retain for compatibility/tests, not native input construction |

### Step-by-step native path

1. **Load already-computed science.** `InvestigationDataset` and `AnalysisResult`
   are backend Pydantic models, not arbitrary prompt JSON. `load_inputs` validates
   local JSON. The agent path does not ingest/download observations or rerun
   `run_deterministic_analysis`.
2. **Bind a snapshot.** `investigate_analysis` calls `adapt_analysis_result` via
   `asyncio.to_thread`. `AnalysisEvidence` checks dataset/analysis ID, region,
   bbox and time agreement; evidence/source-reference resolution; metric joins,
   values, units, method and spatial/temporal scope. It deep-copies both models:
   caller mutation cannot change the investigation's evidence. Original IDs stay
   unchanged. Identical duplicate records may collapse in reads but survive audit.
   Default investigation ID is reversible `inv_` + `analysis_id`, not a newly
   claimed backend-issued ID. Optional episode identity must exist in the native
   analysis; it **does not rescope investigation-wide metrics**.
3. **Expose safe reads.** Native `_read` returns eligible scalar metrics and
   original evidence/provenance links, not raw observation-reference arrays.
   Only requested, available, quality-valid non-null metrics enter eligible reads.
   `Registry` accepts exact argument models, forbids extra keys, and narrows
   channels by agent permissions. It cannot accept arbitrary file paths/URLs as
   evidence selectors. Reads do not create new scientific results.
4. **Run Atmospheric Dynamics first.** `investigate_atmosphere` uses
   `AtmosphericPolicy`: model selects a read; `collect_required` obtains pollution,
   meteorology, stagnation, context, quality and explicit contradictions as needed.
   The policy prepares compact context and constrains `SpecialistFinding`
   generation. `_ground` checks identity, retrieved citations and numeric
   literals; `policy.check` checks domain claims, gaps and contradictions.
   No emissions attribution, guessed thresholds or inferred inversion is allowed.
5. **Run Regional Transport second.** `TransportPolicy` collects pollution, FIRMS,
   overlap, trajectory and meteorology plus context/quality/contradictions.
   It separates source activity, modeled pathway and unverified receptor impact.
   Missing FIRMS is unknown, not zero; wind is not a trajectory; proximity and
   overlap do not prove smoke contribution. Native numeric slopes do not supply
   the categorical `trend` flag; missing categorical flags remain explicit gaps.
6. **Synthesize, do not redo science.** `synthesize_findings` authenticates each
   specialist envelope with `validate_specialist`: role/identity, validation
   flag, original snapshot reads, tool origin and retrieved citation provenance.
   `ChiefPolicy.initialize` reuses successful specialists' analytical rows and
   records `source_agent`, `invocation_id`, tool and original evidence IDs in
   `reused_evidence`. Equal rows are not treated as new measurements. The Chief
   checks quality and explicit contradictions and can perform allowed follow-up
   reads; it does not rerun specialists. Shared provenance is dependence, not
   independent confirmation. It compares restricted dispersion and regional
   transport as potentially complementary hypotheses, records disagreements and
   gaps, and generates `ChiefNarrative` wrapped in `ChiefFinding`.
   **It is not a causal-attribution engine.** One failed specialist is a gap,
   not opposing science. If neither specialist is usable, the Chief is skipped.
7. **Finish orchestration.** `run_investigation` supplies fixed domain objectives
   to specialists; the broad caller question scopes Chief synthesis. It runs
   stages sequentially with isolated per-agent ledgers and a shared task-local
   `ExecutionBudget`. Progress and counters are finalized even on interruption.
   These are logical agent roles; `integration.investigate` creates fresh Strands
   `Agent` objects per turn rather than one persistent chat conversation.
8. **Verify independently.** `run_complete_investigation` calls
   `verify_investigation` off-loop. It replays scoped retrievals against the
   snapshot, validates reused evidence and identity, rejects unsupported
   references/state/outcome claims and propagates dependency failures to Chief
   claims. Exact backend facts are cataloged separately, including facts not
   selected by model citation arrays. Each binding matches original evidence,
   field, value/unit, scope and available method/provenance. Valid-looking model
   interpretations are still `not_verified` pending scientific entailment review.
9. **Assemble a deterministic display view.** `_assemble_report` deduplicates
   exact accepted bindings, withholds generated narrative, emits safe stage
   status/issue codes, and uses application-authored summary/conclusion.
   `ReportHypothesis` is always inconclusive with null confidence/strength.
   Fallback occurs if execution is not completed, no facts were accepted, or
   every generated narrative check failed. Fallback does **not** invoke another
   model or fabricate replacement findings; eligible facts may still be shown.
   `generate_report` is the public stored-verification replay helper: it verifies
   that a supplied review still matches the draft/snapshot before assembly.
10. **Return and render.** `CompleteInvestigation` contains `draft`, full
    `verification`, `report`, `timing`, and optional `backend_audit`. Native audit
    retains complete analysis plus dataset metadata (not raw dataset observation
    arrays); the analysis itself contains long source-reference arrays.
    Use `result.report.model_dump(mode="json")` for JSON-compatible data or
    `.model_dump_json(indent=2)` for text. `render_markdown(result.report)` escapes
    data fields and renders only this controlled view. It is not an audit dump.

Generation safeguards at this baseline: prompts request short qualitative
sentences; generation schemas cap prose at 200 characters, atmospheric supporting
citations at the number of core categories (normally three), transport at five,
and Chief at three per hypothesis. These are total array limits plus prompt
guidance, **not enforced one-per-category selection**. Every eligible original
ID remains a choice; mandatory contradictory IDs and full ledgers remain intact.
Semantic policy/verifier checks still apply. Structured generation can finish a
sentence poorly at the cap; do not mistake this for scientific quality.

## 3. Exact report contract and data boundaries

The exact exports are [`report-schema.json`](report-schema.json) and the retained
compatibility path
[`schemas/internal-report-v1.schema.json`](schemas/internal-report-v1.schema.json),
generated **without edits** from
`InvestigationReportDraft.model_json_schema()` (Pydantic validation-mode schema,
Draft 2020-12 vocabulary). See [schema regeneration/validation](schemas/README.md).
No invented status examples or real environmental records are included in it.
Both exports must stay byte-identical. Regenerate both from the same Pydantic
model in one change, check fresh-generation equality and validate fixtures against
both; never hand-edit one. The schema README gives synchronized Linux/PowerShell
generation commands, expected output, prerequisites and error fixes.

### Required versus optional

All top-level fields below are required on validation **except** `schema_version`
and `publication_status`, which have literal defaults. Normal serialization emits
both. Required does not mean non-null: `episode_id` and `execution_error` must
exist but may be null. Do not use `exclude_none`/`exclude_defaults` when persisting
the complete wire report. Strict object models forbid extra keys.

| Top-level field | Type and meaning |
| --- | --- |
| `schema_version` | Literal `internal-report-v1`; internal display contract, not canonical API v1.1 |
| `publication_status` | Literal `internal_only`; never label as public/published |
| `investigation_id` | Non-whitespace identity string for this investigation |
| `episode_id` | Identity string or null; null means not linked, not “no episodes” |
| `synthetic` | Boolean; true must be displayed as synthetic, false does not itself verify science |
| `mode` | `verified_facts`, `qualified`, or `deterministic_fallback` |
| `execution_status` | String; producer states are described below (schema intentionally does not enumerate it) |
| `execution_error` | Safe machine code or null |
| `scope` | JSON object: producer emits region, UTC time window and `[start, end)` interval |
| `summary`, `conclusion` | Application-authored text, not raw generated attribution |
| `integrity` | JSON object: channel quality, observation gates, raw-assessment applicability, optional native `backend_analysis` |
| `findings` | Array of `StageReport`; execution metadata, **not** generated findings prose |
| `hypotheses` | Role-keyed map of `ReportHypothesis`; agent assessments qualified to inconclusive |
| `claims` | Array of `ClaimCheck`; report validator permits only verified evidence-linked metric facts |
| `evidence` | Array of `EvidenceReference` resolving displayed metric evidence |
| `supporting_evidence`, `contradictory_evidence` | Arrays of original reference IDs; no new records or causal proof |
| `shared_dependencies` | Map of input/provenance/source reference to tool names; dependent evidence warning |
| `missing_evidence` | Array of explicit gaps; absent evidence is not a negative measurement |
| `evidence_states` | `EvidenceStates`: authoritative availability/qualitative projection |
| `uncertainties`, `limitations` | Arrays of required caveats |
| `verification` | `ReportVerification`: safe status/IDs/reason codes, not full claim narratives |
| `execution_metadata` | JSON object: aggregate counters, limits, timing, usage and origin counts |

### Every nested schema definition

Here “required” means key presence. Unlisted defaults are not implied. The exact
types/patterns/enums and `$ref`s remain in the generated schema.

| Definition | Required fields | Defaulted/optional fields and meaning |
| --- | --- | --- |
| `StageReport` | `agent_id`, `status`, `error`, `latency_ms`, `model_calls`, `repairs`, `tool_calls`, `usage`, `qualified_claim_ids`, `rejected_claim_ids` | None. Error and the three numeric metrics may be null. Tools/usage are JSON-object arrays. `qualified_claim_ids` means **review needed**, not scientifically verified. |
| `ReportHypothesis` | `name`, `supporting_evidence_ids`, `contradictory_evidence_ids`, `context_evidence_ids` | `outcome="inconclusive"`; `confidence`, `confidence_calibration`, `evidence_strength` default to and only allow null; `review_status="review_required"` |
| `ClaimCheck` | `claim_id`, `statement`, `claim_type`, `origin`, `status`, `evidence_ids`, `reasons` | `metric=null` in general claim schema; report validator requires non-null metric and verified status |
| `MetricBinding` | `evidence_id`, `field`, `value`, `scope` | `unit`, `calculation_method`, `calculation_version` default null; `provenance_ids` defaults `[]`. Value is int/float/bool/string, not null. |
| `EvidenceReference` | `evidence_id`, `channel`, `evidence_type`, `source_category`, `status`, `scope`, `provenance_ids`, `provenance`, `retrieved_by` | None. Embedded provenance is an array of JSON objects. |
| `EvidenceStates` | `firms`, `detection_count`, `overlap`, `trajectory_available`, `pm25_trend` | None. Count, overlap and trend are nullable; trajectory availability is boolean. |
| `ReportVerification` | `status`, `verifier_version`, `checked_at`, `accepted_claim_ids`, `rejected_claim_ids`, `review_required_claim_ids`, `issues` | None. `issues` maps claim IDs (or `execution_provenance`) to reason-code arrays. `checked_at` is UTC. |
| `JsonValue` | Recursive union, not an object with required fields | JSON object/array/string/number/boolean/null used in flexible metadata |

The schema deliberately leaves `scope`, `integrity`, `execution_metadata`,
embedded provenance, and stage tool/usage objects as generic JSON rather than
typed scientific records. Current producer shapes are described here and in
[FRONTEND_HANDOFF.md](FRONTEND_HANDOFF.md); **the schema does not constrain every
nested metadata key**. Do not “improve” the exported schema by hand.

### Status vocabulary: do not combine different meanings

| Location | Values and interpretation |
| --- | --- |
| `mode` | `verified_facts`: execution completed and verification passed; `qualified`: accepted facts plus withheld/reviewed issues; `deterministic_fallback`: application-only fallback conditions in step 9 |
| Producer `execution_status` (`InvestigationDraft`) | `completed`: workflow completed without stage failure; `incomplete`: partial failure/deadline/budget; `failed`: no usable specialists; `blocked`: initial evidence context/quality unreadable; `cancelled`: partial draft attached to raised cancellation, normally no completed pipeline/report |
| `findings[].status` | `completed`, `failed`, `skipped`: logical stage execution, not truth of its claims |
| Progress (audit only) | `started`, `completed`, `failed`, `skipped` |
| `verification.status` | `failed`: no accepted claims; `passed_with_rejections`: accepted claims plus rejected claims (takes precedence over review); `review_required`: accepted claims plus review-needed interpretations or global provenance reasons, without rejection; `passed`: accepted and no rejected/review-needed claims or global reasons |
| General `ClaimCheck.status` | `verified`: exact fact binding; `failed`: rejected check; `not_verified`: needs scientific review. Only `verified` belongs in `report.claims`. |
| General `claim_type` | `observation`, `model_diagnostic`, `interpretation`, `hypothesis_assessment`; current report assembly displays eligible metric facts, never generated interpretation prose |
| `EvidenceReference.status` | `available`, `partial`: eligible evidence quality/availability, not calibrated strength |
| Tool/channel availability | `available`, `partial`, `blocked`, `missing`, `unavailable`, `incompatible` (`workflow.Analysis`); metadata is JSON, not a schema enum there |
| Agent hypothesis in report | Only `inconclusive`, `review_status=review_required` |
| Specialist/Chief draft outcomes (audit only) | `supported`, `partially_supported`, `unsupported`, `inconclusive`; these are not verified report outcomes |
| `evidence_states.firms` | `positive`: supplied count positive; `zero`: explicitly confirmed zero in covered data; `unknown`: no eligible count |
| `overlap` | true: explicit overlap assessment; false: explicit negative assessment; null: unknown/unassessed. Numeric overlap counts are not booleans. |
| `trajectory_available` | true: eligible supplied trajectory ID; false: no eligible trajectory, **not proof against transport** |
| `pm25_trend` | Schema allows string/null; current supplied categorical trends include increasing/decreasing/stable. Native numeric slopes do not imply this flag. |
| Canonical publication (separate object) | `ready` or `blocked`; not the internal report's `publication_status` |

Source availability inside native metadata follows the backend's source statuses,
including `not_requested`; do not reinterpret it as zero. JSON null means
unknown/not supplied/not applicable as documented, never a numeric zero.
An empty evidence array means no eligible/listed references, not proof of absence.
An empty `claims` array means no verified displayed facts. Empty issue/ID lists
mean none recorded in that category. Empty `missing_evidence` does not prove that
all scientifically necessary data exist. Nullable stage metrics mean no recorded
metric, not a zero-duration or zero-cost call.

### IDs, provenance and scientific separation

- `claim_id` follows `^claim_\S+$`; report identity/evidence/provenance references
  use the broader non-whitespace `Identifier` schema. Native evidence IDs retain
  their original `evidence_...` values; older synthetic adapters may use `EVD-...`.
  Do not rename them or assume array positions encode relationships.
- Each displayed `claims[i].evidence_ids` equals
  `[claims[i].metric.evidence_id]`, which resolves in `report.evidence`.
  The metric field/value/unit belongs to that original record and scope.
  Displayed claim IDs exactly match `verification.accepted_claim_ids`, without
  duplicates or intersection with rejected/review-required IDs.
- `MetricBinding.provenance_ids` links to the evidence provenance registry where
  available. Native records carry **embedded provenance** and can legitimately
  have empty provenance-ID arrays. Empty arrays do not erase embedded metadata.
  `retrieved_by` records observed tool retrieval, not who created the measurement.
- `integrity.backend_analysis.hypotheses` retains the **three original backend
  summaries**, including context-only IDs, missing data, null confidence and
  native rationale. Top-level `hypotheses` contains **two agent-role display
  assessments**. There is no heuristic mapping between native hypothesis IDs
  and specialist role IDs, and context references are not support.
- Reportable native metadata is a controlled projection; the full native analysis
  and long observation references stay in `backend_audit`, not model context.
  The frontend must never receive raw `draft`, full `verification.claims`,
  `specialist_findings`, or `backend_audit` as part of its report response.

JSON Schema covers shape, not all Python validators: cross-field reference
resolution, accepted/withheld disjointness, UTC rules and scientific checks need
Pydantic plus verifier acceptance tests. A JSON-schema-valid object alone is not
safe to publish. Even `passed` means exact software fact checks, not causation.

### Compatibility policy (recommendation, not implemented migration machinery)

Persist full JSON plus its schema version and retain the original immutable
report. Do not overwrite prior attempts with a new model result. Compare schema
exports during review and run old fixtures through both schema and Pydantic.
Treat renamed/removed fields, changed meanings, required additions and narrowed
enums as breaking changes needing a new version and explicit migration.
Even optional additions can break strict `extra="forbid"` older readers; negotiate
consumer rollout before evolving v1. Never silently switch an internal report
to the separate canonical API contract. No schema registry/migrator is implemented.

## 4. Independent setup (Linux and Windows)

Run from a checkout containing **both `agents/` and the backend `ml/` packages**.
Reuse a working environment; these commands are for a new machine. Python 3.11,
pip, disk/RAM for Ollama and the model, and permission for a local service are
prerequisites. CPU inference is possible but speed/memory are host-dependent;
129 seconds is one measured run, not a service-level guarantee.

### Linux

```sh
python3.11 -m venv agents/.venv
agents/.venv/bin/python -m pip install -r requirements.txt -r agents/requirements.txt
agents/.venv/bin/python -m pip check
agents/.venv/bin/python -c "import agents.analysis_adapter; print('Native integration imports OK')"
```

### Windows PowerShell

Install Python 3.11 with the launcher, then:

```powershell
py -3.11 -m venv agents/.venv
& agents/.venv/Scripts/python.exe -m pip install -r requirements.txt -r agents/requirements.txt
& agents/.venv/Scripts/python.exe -m pip check
& agents/.venv/Scripts/python.exe -c "import agents.analysis_adapter; print('Native integration imports OK')"
```

No activation is required, avoiding PowerShell activation-policy changes.
The paths/imports are portable; this handoff was exercised on Linux, **not a
Windows-host certification**.

`agents/requirements.txt` pins `pydantic==2.14.4`,
`strands-agents[ollama]==1.70.0`, `ollama==0.6.5`. Root `requirements.txt`
provides backend runtime/analysis dependencies (including NumPy, NetCDF and
timezone data); its Pydantic range `>=2.7,<3.0` admits the agent pin.
Install both requirement sets together so pip detects conflicts; `pip check`
checks the resolved environment. Root ranges are not a complete immutable lock,
so record installed versions for deployment. Do not silently upgrade the agent
pins to resolve a backend conflict; coordinate and run regression tests.

### Ollama prerequisites (future live execution only)

Install Ollama from the official [download instructions](https://ollama.com/download)
for your OS. Linux: use the official installer after reviewing it. Windows:
install/start the Ollama application. This documentation task does not install,
download, start or call a model. The following are explicit new-machine steps:

```sh
ollama --version
ollama pull llama3.2:3b
ollama list
ollama show llama3.2:3b
```

Start `ollama serve` in a separate terminal **only if the application/system
service is not already serving**. Do not run two servers on the same port.
On Linux service installations, use `systemctl status ollama` and, if appropriate
for the installation, `sudo systemctl start ollama`. Check availability without
inference:

```sh
curl --fail http://localhost:11434/api/tags
```

PowerShell equivalent:

```powershell
Invoke-RestMethod http://localhost:11434/api/tags
```

`ollama list/show` and `/api/tags` inspect availability; do not use a smoke/demo
command just to inspect a saved report. `LocalConfig` permits only loopback hosts
and `llama3.2:3b`, not arbitrary remote providers. No AWS credentials are needed.

Exact foreground service command (Linux or PowerShell, separate terminal):

```sh
ollama serve
```

### Native input files

Defaults in `agents/real_analysis.py`:

```text
data/processed/investigation_datasets/dataset_20261218T172523Z_aefddb1a.json
data/processed/analysis/analysis_20261218T172526Z_f6dc90db.json
```

Obtain the matching private files from Vaishnav through the approved channel.
Do not manufacture replacements, commit them, or use synthetic data unlabelled.
The original backend analysis config/ID/time must be present for reproducibility.

Linux, offline file validation and complete deterministic reproducibility:

```sh
agents/.venv/bin/python -m agents.demo real-analysis --check-only --reproduce
agents/.venv/bin/python -m agents.demo real-analysis --dataset "/approved/path/dataset.json" --analysis "/approved/path/analysis.json" --check-only --reproduce
```

Windows PowerShell:

```powershell
& agents/.venv/Scripts/python.exe -m agents.demo real-analysis --check-only --reproduce
& agents/.venv/Scripts/python.exe -m agents.demo real-analysis --dataset "C:/approved/dataset.json" --analysis "C:/approved/analysis.json" --check-only --reproduce
```

**Future authorized live execution** (not needed for this handoff or reading an
existing report):

```sh
agents/.venv/bin/python -m agents.demo real-analysis --max-tokens 1024 --reproduce
```

```powershell
& agents/.venv/Scripts/python.exe -m agents.demo real-analysis --max-tokens 1024 --reproduce
```

Alternative paths use the same `--dataset`/`--analysis` options. `--markdown`
changes CLI output but **still runs inference** unless `--check-only`; default
live stdout is the full audit-bearing result, not just the report. Do not send
that stdout to a browser or public log. `--synthetic` is only for synthetic
inputs. `--episode-id` and `--investigation-id` bind trusted backend identities.
There is no CLI option for provider host, deadline, temperature or tool budgets;
configure those with the Python models, not invented environment variables.

Deterministic reproducibility reuses the recorded backend config, analysis ID and
timestamp and compares the **entire** deterministic result. It does not guarantee
identical LLM findings between runs, even with the same temperature and inputs.

**Verified offline behavior:** `demo.main` forwards `--check-only` and
`--reproduce` to `real_analysis.run_files`. That function loads/adapts inputs,
optionally calls deterministic `reproduce`, prints `mode=file_validation_only`
and returns at the `if check_only` branch. UUID creation, `record("started")`
and `run_complete_investigation` are all **after** that return. There is no report
export write in this branch. Thus `--check-only --reproduce` invokes no LLM,
appends no live attempt and does not overwrite existing report exports.

### Command expectations, prerequisites and common fixes

Use this table with the exact Linux/PowerShell commands above and in §8.
Alternate input paths have the same behavior; replace placeholders with approved
locations. Setup/service/live commands are future instructions, not actions
performed during this documentation adjustment.

| Command/action | Prerequisites | Expected output/effect | Common error → appropriate fix |
| --- | --- | --- | --- |
| `python3.11 -m venv agents/.venv` / `py -3.11 -m venv agents/.venv` | Python 3.11 installed; root checkout; preserve a working environment | Usually silent; creates venv interpreter/pip | Missing runtime → install Python 3.11; Linux missing `venv` → install distribution Python 3.11 venv support |
| Venv Python `-m pip install -r requirements.txt -r agents/requirements.txt` | Network/package access, both files, platform-compatible wheels | Installed/already-satisfied packages; successful resolver completion | Missing files/imports → correct root/interpreter; resolver/wheel conflict → check Python/platform support and coordinate pins, do not silently upgrade |
| Venv Python `-m pip check` | Both requirement sets installed in same environment | `No broken requirements found.` | Conflicts → resolve combined requirements with owners, reinstall consistently and recheck |
| Venv Python `-c "import agents.analysis_adapter; print('Native integration imports OK')"` | Root with `ml/`, installed dependencies | `Native integration imports OK` | `ModuleNotFoundError` → correct directory/venv and install both requirement sets |
| Official Ollama OS installation | Official download, supported OS, disk/RAM, installation permission | Ollama executable/application installed; no investigation performed | Command unavailable → finish installation/restart terminal/check PATH; use official platform prerequisites |
| `ollama --version` | Ollama installed | Installed version; not a pinned version guarantee | Command not found → complete installation/PATH setup |
| `ollama pull llama3.2:3b` | Reachable service, network, disk space | Progress then success, or cached model | Connection refused → start service; download/disk error → fix connectivity/storage and retry provisioning |
| `ollama list` | Reachable service | Model table containing exact tag `llama3.2:3b` | Missing tag → pull exact tag; connection error → check service/port |
| `ollama show llama3.2:3b` | Exact model installed | Local model metadata | Model not found → pull exact tag; do not substitute silently |
| `ollama serve` | Executable, free local port, no existing server | Server listens and occupies terminal; no completion JSON expected | Address in use → check/use existing service, do not start another |
| `systemctl status ollama` | Linux systemd service installation | State, normally `active` when serving | Unit absent → use official installation/application or foreground serve; inactive → start installed service |
| `sudo systemctl start ollama` | Installed Linux unit, administrator permission | Usually silent; recheck status | Permission/unit error → use approved administrator/service setup |
| `curl --fail http://localhost:11434/api/tags` / `Invoke-RestMethod http://localhost:11434/api/tags` | Serving loopback Ollama | JSON/PowerShell object listing models; exact tag should exist | Connection refused → check service; wrong response → verify local host/port |
| Venv Python `-m unittest discover -s agents/tests -t . -v` | Backend + agent dependencies; no Ollama required | Baseline `Ran 272 tests`, `OK`; time varies | Imports → fix root/venv; assertions → investigate regression, do not remove evidence checks |
| Venv Python `-m unittest discover -s tests -p test_investigation_analysis.py -v` | Backend dependencies, seeded synthetic fixtures | Baseline 19 tests, `OK` | Imports → fix dependencies; assertions → consult backend owner |
| Venv Python `-m unittest agents.tests.real_analysis_check -v` | Matching private files/defaults or documented test-only overrides | One test, `OK`; no inference | Missing/invalid files → obtain approved originals/use correct paths; mismatch → investigate upstream |
| Venv Python `-m agents.demo real-analysis --check-only --reproduce` | Matching native inputs, complete recorded analysis config | Compact JSON: `mode: file_validation_only`, `synthetic: false`, `backend_reproducible: true`; no live attempt/report writes | Missing files → explicit `--dataset`/`--analysis`; identity/config/reproducibility mismatch → correct original artifacts with owner, never suppress validation |
| Venv Python `-m agents.demo real-analysis --max-tokens 1024 --reproduce` | Offline checks passed, provisioned local model, authorized live run, writable log directory | New started/terminal log events; **full result** JSON on stdout. Historical completed/qualified/passed_with_rejections result is not guaranteed for a new run. | Provider/output/context/time/validation errors → §6; inspect statuses, not exit code alone |
| Same live command with `--markdown` | Same live prerequisites | Sanitized report Markdown stdout; same full audit-bearing attempt log | This still invokes inference; use saved-report extraction to replay instead |
| `cat ...report.md` / `Get-Content ...report.md` | Privately shared Markdown exists | Existing Markdown, no inference/writes | File absent → obtain shared export or extract saved attempt below |
| Saved-report read/validate/render snippet below | Existing approved JSON, native imports | Status triplet and sanitized Markdown; no model calls | Missing file → obtain/extract approved report; invalid schema/version → inspect, do not bypass validators |
| Saved-attempt retrieval/export below | Approved JSONL with desired returned ID | Compact status line and two report-only files, or `Existing export matches`; no inference/log append | Missing/incomplete/duplicate attempt → inspect lifecycle/select correct ID; differing file → stop, review and choose distinct filename, never overwrite blindly |

Test-only `AEROTRACE_DATASET`/`AEROTRACE_ANALYSIS` assignments in §8 select
private test inputs (no stdout expected); PowerShell `Remove-Item Env:...` clears
them. A missing entry at cleanup is harmless. The CLI uses path flags, not those
test-only variables.

### Read existing report without inference (Vaishnav or Gautam)

The two actual exports were already shared privately:

```text
agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.json
agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.md
```

Linux: `cat agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.md`.
PowerShell: `Get-Content agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.md`.
For validation/rendering without inference, save this snippet as a local script
or paste into the Python interpreter started with the platform-specific venv:

```python
from pathlib import Path
from agents.reporting import InvestigationReportDraft, render_markdown

path = Path("agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.json")
report = InvestigationReportDraft.model_validate_json(path.read_text(encoding="utf-8"))
print(report.execution_status, report.mode, report.verification.status)
print(render_markdown(report))
```

If private exports are absent, use the committed
`agents/examples/native-analysis-report-example.json` **as synthetic only**.
Do not use `demo report-saved` to load a native real result: that historical
helper binds a synthetic provisional snapshot. Use the following procedure for
the actual saved attempt instead.

### Retrieve and export one existing attempt (no inference)

Live default stdout is `result.model_dump_json()`: the **whole**
`CompleteInvestigation`, including draft, full verification, report, timing and
backend audit. `--markdown` prints only rendered report text to stdout but still
runs inference. Neither live mode automatically creates standalone report
JSON/Markdown files. CLI attempt events are automatically appended to:

```text
agents/evaluation/real-analysis-attempts.jsonl
```

This is a predictable repository-relative path, independent of input-file paths.
The log and explicitly exported reports are different artifacts. Select by
`attempt_id`, not “last line”: `returned` does not imply successful execution.
Check nested draft/report execution statuses. A `started` event without a
`returned` event can be interrupted; never label it completed.

Exact Linux retrieval/export command, from repository root. It prints only safe
status/path information, extracts **only `result.report`**, and invokes no
pipeline/model. Matching existing exports are retained; differing files stop
the command rather than being overwritten:

```sh
agents/.venv/bin/python - <<'PY'
import json
from pathlib import Path
from agents.reporting import InvestigationReportDraft, render_markdown

target = "82d68cf7-9767-4f7e-8b9c-0bd0868da33d"
saved = None
with Path("agents/evaluation/real-analysis-attempts.jsonl").open(encoding="utf-8") as f:
    for number, line in enumerate(f, 1):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            raise ValueError(f"Malformed JSONL line {number}; inspect controlled log") from None
        if event.get("attempt_id") == target and event.get("event") == "returned":
            if saved is not None:
                raise ValueError("Duplicate returned event for selected attempt")
            if event["result"]["draft"]["execution_status"] != "completed":
                raise ValueError("Selected attempt did not complete")
            saved = event["result"]["report"]
if saved is None:
    raise ValueError("No returned event for selected attempt; do not rerun inference")
report = InvestigationReportDraft.model_validate_json(json.dumps(saved))
assert report.execution_status == "completed" and not report.synthetic
assert report.mode == "qualified"
assert report.verification.status == "passed_with_rejections"
assert report.model_dump(mode="json") == saved
out = Path("agents/evaluation/real-data-reports")
exports = {
    out / "delhi-ncr-82d68cf7-report.json": json.dumps(saved, indent=2, ensure_ascii=False) + "\n",
    out / "delhi-ncr-82d68cf7-report.md": render_markdown(report),
}
for path, text in exports.items():
    if path.exists() and path.read_text(encoding="utf-8") != text:
        raise ValueError(f"Existing export differs; refusing overwrite: {path}")
out.mkdir(exist_ok=True)
print(target, report.execution_status, report.mode, report.verification.status)
for path, text in exports.items():
    if path.exists():
        print("Existing export matches:", path)
    else:
        with path.open("x", encoding="utf-8") as f:
            f.write(text)
        print("Exported:", path)
PY
```

PowerShell: run the **same Python body** between a literal here-string opening
`@'` on its own line and closing `'@ | & agents/.venv/Scripts/python.exe`:

```powershell
@'
# Paste the Python body above (from import json through the final print).
'@ | & agents/.venv/Scripts/python.exe
```

Expected status line:
`82d68cf7-9767-4f7e-8b9c-0bd0868da33d completed qualified passed_with_rejections`,
then `Exported:` or `Existing export matches:` for each path. For a different
attempt, review/change the ID, status expectations and filenames together; never
fabricate statuses to satisfy assertions. Missing log/attempt means obtain the
approved private artifact, not run a new investigation. Malformed/duplicate
events require controlled log review; permission/disk errors require fixing the
approved export directory.

Both report files are private/Git-ignored. The frontend receives only report
JSON, **never the complete log event, default live stdout, draft or backend audit**.

## 5. Configuration and resource bounds (source of truth: Python models)

`LocalConfig` is frozen, strictly validated and rejects extra fields.

| Field | Default | Allowed | Meaning |
| --- | --- | --- | --- |
| `provider` | `ollama` | literal only | No cloud fallback |
| `model_id` | `llama3.2:3b` | literal only | Pre-provision this exact tag |
| `host` | `http://localhost:11434` | This or `http://127.0.0.1:11434` | Loopback only |
| `temperature` | 0.1 | 0..1 | Sampling control; not scientific confidence |
| `max_tokens` | 512 | integer 1..1024 | Generated output limit **per model call**, including schema text/citations; use 1024 for validated real-data path |
| `timeout_seconds` | 90 | >0..300 | Per `agent.invoke_async` wall timeout and Ollama HTTP timeout |
| `max_turns` | 8 | integer 1..8 | Per-agent model-call hook cap; each fresh SDK invocation also has `limits={"turns": 1}` |
| `max_tools` | 6 | integer 1..6 | Atmospheric/default per-agent tool dispatch bound |
| `transport_max_tools` | 8 | integer 1..8 | Transport dispatch bound |
| `chief_max_tools` | 4 | integer 1..4 | Chief new-dispatch bound; reused evidence is recorded separately |
| `max_repairs` | 1 | integer 0..1 | Per-agent structured validation repair allowance; special transport selection recovery shares it |

`InvestigationLimits` is independent of provider configuration:

| Field | Default | Allowed | Meaning |
| --- | --- | --- | --- |
| `deadline_seconds` | 240 | >0..900 | Whole orchestrated stage block; not a bound on loading, adaptation, verification and serialization |
| `max_model_calls` | 9 | integer 0..24 | Total model calls across all three roles |
| `max_tool_calls` | 18 | integer 0..30 | Total dispatched reads, including application-required reads |
| `max_repairs` | 3 | integer 0..3 | Total bounded repair/recovery budget |

`ExecutionBudget.take` refuses a call beyond a bound and marks the shared budget
exhausted; zero allows no operations in that category. Default normal collection
is 6 atmospheric + 8 transport + 3 Chief reads = 17; extra follow-ups can exhaust
the remaining allowance. Model selection and synthesis typically use two calls
per role plus optional repair. Counters are not tokens or costs.

`build_model` sets `options={"num_ctx": 8192}`: context capacity is different
from output limit and includes tokenized inputs/output overhead. Application
guards are also present: `ToolRun.execute` rejects a projected tool result whose
JSON string length exceeds 5000; `invoke` rejects
`len(prompt.encode()) + len(json.dumps(tool_specs)) > 5500`. These are
application size heuristics, **not a precise full-prompt tokenizer count**:
system/schema overhead also matters. Never bypass them by feeding raw arrays.
Provider retry strategy is disabled; one bounded validation repair is not an
unlimited provider retry loop. HTTP environment proxy settings are ignored
(`trust_env=False`), redirects disabled. The local authorization header is a fixed
placeholder, not a credential.

## 6. Compact debugging runbook (no observation-array dumps)

### Attempt lifecycle and summary

`run_files` appends to ignored
`agents/evaluation/real-analysis-attempts.jsonl`. It loads/adapts/reproduces
**before** creating the attempt event; preflight failures may leave no attempt.
`started` has UUID `attempt_id`, UTC timestamp, synthetic label, compact inputs,
and provider config (older attempts may lack config).
`returned` has the same attempt ID, result and canonical publication diagnostics.
`exception` has error type; asyncio cancellation records `interrupted`.
A hard kill can leave only `started`; absence of a return is not completion.
Direct `investigate_analysis` does not write this CLI log automatically.

Paste this Python snippet using the venv (Linux supports `python - <<'PY'`;
on Windows paste into `& agents/.venv/Scripts/python.exe`, or save as a local
script). It reads one event at a time and prints only compact diagnostics:

```python
import json
from pathlib import Path

target = "82d68cf7-9767-4f7e-8b9c-0bd0868da33d"  # select an actual attempt
returned = None
with Path("agents/evaluation/real-analysis-attempts.jsonl").open(encoding="utf-8") as f:
    for number, line in enumerate(f, 1):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            print("Malformed/truncated JSONL line", number)
            continue
        if event.get("attempt_id") != target:
            continue
        print({k: event.get(k) for k in
               ("attempt_id", "event", "timestamp", "execution_status", "error_type")})
        if event.get("event") == "started":
            print("config", event.get("config"), "inputs", event.get("inputs"))
        if event.get("event") == "returned":
            returned = event
if returned is None:
    raise SystemExit("No returned event for this attempt; inspect preflight/interruption")
r = returned["result"]
d = r["draft"]
print("execution", d["execution_status"], d["error"])
print("progress", d["progress"])
print("budget", {k: d["metadata"].get(k) for k in
                 ("limits", "model_calls", "tool_calls", "repairs", "latency_ms")})
print("pipeline timing", r["timing"])
for role, stage in {**d["specialists"], "chief_forensics": d["chief"]}.items():
    if stage is None:
        print(role, "skipped")
        continue
    m = stage["metadata"]
    print(role, "error", stage["error"], {k: m.get(k) for k in
          ("provider", "model_id", "prompt_version", "model_calls", "tool_budget",
           "repairs", "selection_recoveries", "usage", "validation_errors",
           "exception_type", "latency_ms")})
    for call in m.get("tool_calls", []):
        print("read", {k: call.get(k) for k in
                      ("name", "origin", "status", "argument_keys", "elapsed_ns")},
              "evidence_count", len(call.get("evidence_ids", [])))
    print("reused_rows", len(m.get("reused_evidence", [])))
v = r["verification"]
print("verification", v["status"], "reasons", v["reasons"])
for key in ("accepted_claim_ids", "rejected_claim_ids", "review_required_claim_ids"):
    print(key, v[key])
for claim in v["claims"]:
    if claim["status"] != "verified":
        print("withheld", claim["claim_id"], claim["status"], claim["reasons"])
print("publication", returned["publication"]["status"],
      [issue["code"] for issue in returned["publication"]["diagnostics"]])
```

Tool origins `model` versus `application` distinguish genuine model-selected
reads from mandatory policy reads. `arguments` stay in controlled audit, not the
safe report ledger. Token usage is per returned SDK call with
`inputTokens`/`outputTokens`/`totalTokens`; exceptions may not return usage.
Do not infer zero tokens or an exact failed-call count from missing usage rows.
At this baseline there are no explicit per-usage phase labels: infer selection,
first synthesis and repair using call order, validation errors, repair and model
counts, allowing for transport selection recovery. `_error` maps provider/SDK
exceptions to codes; `exception_type` helps distinguish ambiguous failures.

### Failure recovery table

| Symptom/code | Inspect | Safe next step |
| --- | --- | --- |
| Ollama unavailable: `connection_failed`, sometimes `provider_failure` | `/api/tags`, serving process, host, `exception_type` | Start/check one loopback service; retry only as an explicit new investigation |
| `model_unavailable` (404) | `ollama list`, `ollama show llama3.2:3b` | Provision the documented model; do not switch providers silently |
| `output_limit` | Budget, call count/repair stage, prompt version, returned usage (failed call usage may be absent) | Use validated `max_tokens=1024` and v4 concise schemas; preserve citations/contradictions; do not exceed allowed limits or disable verification |
| `context_overflow` | Projected tool-result and prompt sizes, SDK exception | Use native compact projection; do not send raw observations/full audit. Investigate unexpected growth rather than raising guards blindly. |
| Per-call `timeout` | Stage latency, `timeout_seconds`, host load | Check model readiness/resource contention; keep a finite approved timeout. A larger allowed timeout cannot override the investigation deadline. |
| `investigation_deadline_exhausted`, `investigation_budget_exhausted`, `turn_limit`, `tool_limit` | `limits`, counters, repeated calls, progress | Retain partial facts/status; diagnose loops/load before an explicitly bounded retry |
| `invalid_arguments`, `unknown_tool`, `forbidden`, `repeated_tool` | Ledger name/origin, argument keys, registry schemas | Use `{}` for no-argument tools; use original opaque lookup IDs. Do not expand permissions to accept fabricated selectors. Transport has one narrowly bounded selection recovery. |
| `validation_failed` / invalid structured output | `validation_errors`, repairs, original audit in controlled storage | Fix caller scope or investigate prompt/schema compatibility; do not accept invalid JSON, placeholders, invented numbers or IDs |
| Invalid evidence reference | Preflight `ValueError`, stage feedback or verifier reason codes | Resolve missing/ineligible IDs against the original backend records; correct upstream artifacts with provenance, never rename/insert evidence to satisfy a claim |
| Missing files | `FileNotFoundError`; CLI exits before inference | Obtain approved matching artifacts or use explicit paths. No automatic synthetic fallback/download. |
| Dataset/analysis identity mismatch | Native `ValueError` before model execution | Match original dataset ID, analysis linkage, region, bbox and windows; do not coerce identities |
| `partial_specialist_failure`, `insufficient_specialist_findings` | Each specialist error, Chief input errors, progress | Preserve failure as execution gap. Chief may use one successful specialist; no usable specialists means skip. Never turn a failed specialist into scientific opposition. |
| External cancellation | Raised `asyncio.CancelledError`, optional `.investigation_draft` / `.agent_result` | Record controlled partial audit, mark cancelled and re-raise; do not publish partial draft as a completed report |
| FIRMS unavailable vs zero | Native requested sources/status; `evidence_states` | Unknown count/overlap stay null. Zero requires an explicitly available eligible count within coverage. Missing trajectories cannot rule out transport. |

Never “recover” by weakening value/reference checks, deleting rejected claims
from audit, dropping opposing evidence, fabricating measurements, or marking
model interpretations verified. Keep each attempt independently attributable.

## 7. Backend integration runbook (Vaishnav)

Exact asynchronous entry point with validated config:

```python
from agents.analysis_adapter import investigate_analysis
from agents.provider import LocalConfig

result = await investigate_analysis(
    dataset,
    analysis,
    config=LocalConfig(max_tokens=1024),
    synthetic=False,
)

report_json = result.report.model_dump(mode="json")
```

`dataset` and `analysis` must already be native model instances. To load files
without blocking an async server loop:

```python
import asyncio
from pathlib import Path
from agents.real_analysis import load_inputs

dataset, analysis = await asyncio.to_thread(
    load_inputs, Path("/approved/dataset.json"), Path("/approved/analysis.json"))
```

Windows callers use their actual `Path("C:/approved/...")` paths. If deterministic
analysis does not yet exist, the backend owner can separately run it off-loop;
the agent entry point intentionally does not duplicate it.

### Implemented versus proposed

Implemented: native Python asynchronous pipeline, deterministic backend routes
in `services/api/app/routers/analysis.py` (`POST /api/v1/analysis/runs`,
`GET /api/v1/analysis/runs/{analysis_id}`, evidence listing). These routes return
deterministic analysis, **not** this three-agent report; no call to
`investigate_analysis` is present in the router.

Recommended future integration, **not implemented here**: a background job
submission/status/report/cancellation boundary. A 129-second job should not hold
an ordinary browser HTTP request open or block the event loop. `await` keeps
provider waits asynchronous but does not make durable job state, reconnect
handling or cancellation endpoints appear automatically. Choose that API/worker
mechanism with the backend owner; in-process FastAPI background tasks alone
are not durable through process restarts.

Suggested job record: server job ID, queued/running/terminal state, submitted/
started/completed/cancelled UTC timestamps, dataset ID, analysis ID, investigation
ID, nullable episode ID, selected config/limits, report schema/version, safe
error codes and a controlled audit location. Keep workflow execution and
verification statuses separate. These job fields/states are recommendations,
not new fields in `InvestigationReportDraft` or a promised endpoint contract.
Persist report JSON atomically before marking the report available; round-trip
validate stored reports. Retain original per-attempt results, do not overwrite
the only audit with a retry. Apply access control and storage retention policy.

Native `TypeError` (wrong model classes), `ValueError` (scope/reference/identity),
and Pydantic `ValidationError` need safe backend error mapping; file I/O errors
also occur before a report exists. Do not return raw exception/input text.

```python
import asyncio

try:
    result = await investigate_analysis(
        dataset, analysis, config=LocalConfig(max_tokens=1024), synthetic=False)
except asyncio.CancelledError as exc:
    partial = getattr(exc, "investigation_draft", None)
    # Integration responsibility: persist partial in controlled storage, if present.
    # Mark the server job cancelled; do not expose partial as result.report.
    raise
```

Cancellation before draft creation may have no attached partial. Deadline expiry
inside orchestration returns an incomplete draft; external cancellation is
re-raised, so `CompleteInvestigation`/report normally does not return.

| Execution result | Integration treatment |
| --- | --- |
| `completed` | Persist report and verification state; do not assume attribution or public eligibility |
| `incomplete` | Persist qualified/fallback fact view and safe partial-failure status; offer an explicit authorized retry |
| `failed` | No usable specialist interpretation; safe fallback may retain backend facts; show failure separately |
| `blocked` | Initial evidence context/quality cannot support execution; correct input availability, not prompts |
| Exception/cancelled | No completed report assumed; safe job error/cancellation state and controlled partial audit |

Local model memory and compute are shared. Snapshot deep copies and large audits
also consume application RAM. **Start with one investigation per model host**,
then measure peak RAM, latency, timeout/deadline behavior and cancellation under
load before increasing concurrency. This is operational guidance, not a
semaphore already implemented by `current_budget` (which isolates counters only).
Do not silently queue beyond deadlines or switch to a paid service.

Expose **only serialized `result.report`** through the frontend report response.
Never send the full `CompleteInvestigation`; it contains unsupported original
model text and large/private source references in audit fields. Store audit
separately with restricted access for reproducibility/review. JSON text should
remain data; the browser must escape it, not inject arbitrary HTML/links.

## 8. Test and scientific-validation handoff

### Exact commands (offline unless explicitly marked LIVE)

Linux:

```sh
agents/.venv/bin/python -m unittest discover -s agents/tests -t . -v
agents/.venv/bin/python -m pip check
agents/.venv/bin/python -m unittest discover -s tests -p test_investigation_analysis.py -v
agents/.venv/bin/python -m unittest agents.tests.real_analysis_check -v
agents/.venv/bin/python -m agents.demo real-analysis --check-only --reproduce
```

PowerShell:

```powershell
& agents/.venv/Scripts/python.exe -m unittest discover -s agents/tests -t . -v
& agents/.venv/Scripts/python.exe -m pip check
& agents/.venv/Scripts/python.exe -m unittest discover -s tests -p test_investigation_analysis.py -v
& agents/.venv/Scripts/python.exe -m unittest agents.tests.real_analysis_check -v
& agents/.venv/Scripts/python.exe -m agents.demo real-analysis --check-only --reproduce
```

The opt-in `real_analysis_check` is deliberately outside `test_*.py` discovery.
It requires actual files; missing files are a failure, not a skipped assertion.
Only this test supports the input environment variables:

```sh
AEROTRACE_DATASET="/approved/dataset.json" AEROTRACE_ANALYSIS="/approved/analysis.json" agents/.venv/bin/python -m unittest agents.tests.real_analysis_check -v
```

```powershell
$env:AEROTRACE_DATASET = "C:/approved/dataset.json"
$env:AEROTRACE_ANALYSIS = "C:/approved/analysis.json"
& agents/.venv/Scripts/python.exe -m unittest agents.tests.real_analysis_check -v
Remove-Item Env:AEROTRACE_DATASET, Env:AEROTRACE_ANALYSIS
```

The CLI uses `--dataset`/`--analysis`, **not** those variables.
One future authorized complete LIVE execution:

```sh
agents/.venv/bin/python -m agents.demo real-analysis --max-tokens 1024 --reproduce
```

PowerShell: use `& agents/.venv/Scripts/python.exe` with the same arguments.
Do not run this command simply to check documentation, schema or a saved report.

The 272 tests cover contracts, adapters and snapshot isolation, permissions and
tool arguments, synthetic observations/integrity gates, scripted SDK execution,
specialist policies, Chief evidence reuse, failure/budget/cancellation behavior,
verification/fallback, sanitized reporting/publication gates and concise
generation constraints/config forwarding. They use synthetic fixtures/scripted
model streams, not 272 actual live investigations. Backend tests use seeded
synthetic observations. These tests do **not** establish model reliability on
other events, real-data coverage, causal attribution, scientific entailment,
calibrated confidence, frontend/API integration, Windows performance or
multi-job resource safety. The one real run adds functional evidence, not a
general scientific accuracy score.

### Integration acceptance checklist (future backend/frontend work)

- [ ] Persist exactly `report.model_dump(mode="json")`, reload with
      `InvestigationReportDraft`, and validate against the exported schema.
- [ ] Job submission/polling survives reconnects; terminal/error timestamps are
      correct; cancellation reaches the task and never produces false completion.
- [ ] Missing/unrequested FIRMS and overlap remain unknown; confirmed zero and
      explicit false are displayed distinctly; absent trajectories are not opposition.
- [ ] Each displayed metric evidence ID resolves; values/units/method/scope match
      native evidence; original IDs survive persistence.
- [ ] Accepted IDs equal displayed claim IDs; withheld IDs are disjoint; raw
      model narratives are absent from JSON, Markdown and browser responses.
- [ ] Failed specialist, partial execution, initial block, budget/deadline and
      provider outage produce truthful job/status/fact views without forged findings.
- [ ] Synthetic fixtures carry a clear synthetic label; real exports are not
      relabelled as synthetic, or vice versa.
- [ ] `internal_only`, qualified verification, inconclusive hypotheses, null
      confidence/strength and source/provenance caveats remain visible.
- [ ] Full audit is access-controlled and never included in frontend report routes.

### Unresolved review and canonical publication

Four generated claims were rejected; one interpretation needs scientific review.
Expert review must examine supporting **and opposing** evidence, methodology,
source/time/spatial coverage, alternative mechanisms and causal limits.
PM2.5 plus meteorological co-occurrence cannot apportion sources. ERA5 is
reanalysis; satellite columns are not surface PM2.5; FIRMS thermal anomalies
alone do not prove contribution. No operational strength rubric or calibrated
probability has been approved. Local emissions inventories, chemical tracers,
source apportionment, upwind observations and trajectory/transport analysis are
examples of missing evidence identified by native summaries, not measurements
that this handoff supplies.

The saved canonical publication is blocked for:
`episode_id_missing`, `canonical_evidence_missing`,
`canonical_hypotheses_missing`, `data_coverage_missing`,
`data_freshness_missing`, `evidence_strength_rubric_unapproved`,
`review_required_claims`. Native coverage/freshness **are retained in internal
metadata**; these gate codes mean approved canonical inputs were not supplied,
not that all backend coverage metadata disappeared. `build_canonical_report`
must not be bypassed by renaming the internal schema.

## 9. Five-minute teammate walkthrough

1. **Minute 1 — Inputs:** Vaishnav supplies matching native dataset/analysis
   models. The adapter validates joins and scope, makes isolated copies, and
   exposes only read-only eligible facts. It does not invent observations.
2. **Minute 2 — Agents:** Atmospheric Dynamics examines dispersion, Regional
   Transport examines activity/pathway plausibility. Chief reuses authenticated
   rows, tracks shared sources and compares interpretations; none proves causation.
3. **Minute 3 — Trust boundary:** Deterministic verification checks exact facts
   and rejects/withholds model interpretations. Frontend receives `result.report`
   only, never the audit; hypotheses remain inconclusive.
4. **Minute 4 — Operations:** Use Python 3.11, pinned agents plus compatible
   backend dependencies, local Ollama `llama3.2:3b`, explicit 1024 output tokens,
   one background investigation per host initially. Start with offline checks;
   read saved reports without inference.
5. **Minute 5 — Evidence of readiness and remaining work:** 272 tests and one
   129.118-second real run; 21 facts, four rejected claims, one review-needed
   interpretation. Internal-only qualified report, no canonical publication,
   no implemented agent-job API and no validated scientific attribution.

## 10. Documentation/schema handoff validation

This documentation-only increment was checked offline on the Linux checkout at
`8ece665`; no production source or dependency pins changed and no inference ran.

- Full agent suite: **272 passed**.
- Backend `test_investigation_analysis.py`: **19 passed**.
- Opt-in real-file unittest: **one passed**; CLI `--check-only --reproduce`
  also confirmed native loading/joins and deterministic reproducibility.
- `pip check`: no broken requirements.
- CLI flags verified against `agents.demo --help` and Python source; Python
  documentation snippets parsed; the schema README's validation snippet executed.
- Exact schema generation matched byte-for-byte; Draft 2020-12 meta-schema and
  instance validation passed with the already-installed `jsonschema` package.
  Both `agents/report-schema.json` and the retained versioned schema were
  validated against both synthetic examples, the private real export and the
  saved successful attempt's report; the two schema exports are byte-identical.
- Both synthetic internal report assets validated: 21 and 17 facts respectively.
  The private real export and saved successful attempt report validated with
  21 facts each and matched structurally. The separate canonical-gate example
  was correctly not accepted as an internal report.
- Withheld generated claim statements were absent from the serialized real
  report and sanitized Markdown; rendering matched the existing private Markdown.
- Final adjustment: executed the documented saved-attempt extraction command;
  both existing exports matched and were retained. Executed offline
  `run_files(check_only=True, check_reproducibility=True)` with the pipeline
  patched to fail if invoked: it was never called, reproducibility passed, and
  the attempt log/report bytes and modification timestamps remained unchanged.

Installation/service/live commands are instructions for future authorized use,
not actions performed during these checks. Windows commands were source-reviewed,
not executed on Windows. Nothing was staged, committed or pushed.
