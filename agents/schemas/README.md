# Internal report schema — exact source export

[`../report-schema.json`](../report-schema.json) and the compatibility path
[`internal-report-v1.schema.json`](internal-report-v1.schema.json) are identical,
complete, unmodified exports of:

```python
from agents.reporting import InvestigationReportDraft
InvestigationReportDraft.model_json_schema()
```

Source baseline: `8ece665`; pinned Pydantic `2.14.4`. No manual `$schema`, `$id`,
description, enum, field or constraint has been added. Pydantic uses Draft 2020-12
vocabulary even though this export does not contain a `$schema` declaration.
Schema-only validation cannot express every Python cross-field/scientific
validator. Validate persisted reports with both the schema and the Pydantic
model, and retain the verifier's report-boundary checks.

For human-readable field definitions, required/default/null semantics, allowed
statuses, relationships, metadata boundaries and versioning recommendations, see
[MAINTAINER_GUIDE.md §3](../MAINTAINER_GUIDE.md#3-exact-report-contract-and-data-boundaries).
The internal contract is **not** the canonical public report contract.

## Regenerate exactly (no inference)

From the repository root, Linux:

```sh
agents/.venv/bin/python -c "import json; from pathlib import Path; from agents.reporting import InvestigationReportDraft; text=json.dumps(InvestigationReportDraft.model_json_schema(), indent=2, ensure_ascii=False) + '\n'; paths=[Path('agents/report-schema.json'), Path('agents/schemas/internal-report-v1.schema.json')]; [p.write_text(text, encoding='utf-8') for p in paths]; assert paths[0].read_bytes()==paths[1].read_bytes(); print('Both schema exports synchronized')"
```

PowerShell:

```powershell
& agents/.venv/Scripts/python.exe -c "import json; from pathlib import Path; from agents.reporting import InvestigationReportDraft; text=json.dumps(InvestigationReportDraft.model_json_schema(), indent=2, ensure_ascii=False) + '\n'; paths=[Path('agents/report-schema.json'), Path('agents/schemas/internal-report-v1.schema.json')]; [p.write_text(text, encoding='utf-8') for p in paths]; assert paths[0].read_bytes()==paths[1].read_bytes(); print('Both schema exports synchronized')"
```

Expected output: `Both schema exports synchronized`. Prerequisites: repository
root, installed agent/backend dependencies, both destination directories present.
Import errors mean check the venv, checkout and dependency installation.

**Synchronization rule:** whenever the model or Pydantic version changes,
regenerate both paths in the same change; verify byte equality and equality with
fresh Pydantic output; validate the same fixtures against each; review schema
version compatibility before committing. Retain the old path for consumers.
Review `git diff -- agents/report-schema.json agents/schemas/internal-report-v1.schema.json`.
Never simplify, hand-edit or independently evolve either export. An equality
failure requires regeneration from the same source/environment, not manual edits.

## Offline validation

The existing handoff environment includes `jsonschema`; no dependency was added
for this task. It is not a separately pinned agent direct dependency. If absent
on another machine, Pydantic validation and regeneration equality still work;
use an already-approved Draft 2020-12 validator for independent schema checks,
and do not silently claim those checks ran or install packages without approval.

Run the following snippet from the root using the agent venv. On Linux wrap with
`agents/.venv/bin/python - <<'PY'` and a closing `PY`; in PowerShell paste into
`& agents/.venv/Scripts/python.exe` or save it to an approved local script.

```python
import json
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
from agents.reporting import InvestigationReportDraft

path = Path("agents/schemas/internal-report-v1.schema.json")
schema = json.loads(path.read_text(encoding="utf-8"))
generated = InvestigationReportDraft.model_json_schema()
assert schema == generated
alias = Path("agents/report-schema.json")
assert alias.read_bytes() == path.read_bytes()
assert json.loads(alias.read_text(encoding="utf-8")) == generated
assert path.read_text(encoding="utf-8") == (
    json.dumps(generated, indent=2, ensure_ascii=False) + "\n")
Draft202012Validator.check_schema(schema)
validator = Draft202012Validator(schema, format_checker=FormatChecker())
alias_validator = Draft202012Validator(
    json.loads(alias.read_text(encoding="utf-8")), format_checker=FormatChecker())

def validate(label, payload):
    validator.validate(payload)
    alias_validator.validate(payload)
    report = InvestigationReportDraft.model_validate_json(json.dumps(payload))
    accepted = {c.claim_id for c in report.claims}
    withheld = set(report.verification.rejected_claim_ids
                   + report.verification.review_required_claim_ids)
    assert not accepted & withheld
    assert list(c.claim_id for c in report.claims) == report.verification.accepted_claim_ids
    assert all(c.status == "verified" and c.metric is not None for c in report.claims)
    print(label, report.execution_status, report.mode, report.verification.status,
          "facts", len(report.claims))

for name in ("internal-report-example.json", "native-analysis-report-example.json"):
    example = Path("agents/examples") / name
    validate(str(example), json.loads(example.read_text(encoding="utf-8")))

real = Path("agents/evaluation/real-data-reports/delhi-ncr-82d68cf7-report.json")
if real.exists():
    validate("private saved real report", json.loads(real.read_text(encoding="utf-8")))
else:
    print("Private real export unavailable here; do not fabricate or download a substitute.")

log = Path("agents/evaluation/real-analysis-attempts.jsonl")
if log.exists():
    found = False
    with log.open(encoding="utf-8") as handle:
        for line in handle:
            event = json.loads(line)
            if (event.get("attempt_id") == "82d68cf7-9767-4f7e-8b9c-0bd0868da33d"
                    and event.get("event") == "returned"):
                payload = event["result"]["report"]
                validate("successful attempt result.report", payload)
                if real.exists():
                    assert payload == json.loads(real.read_text(encoding="utf-8"))
                found = True
    if not found:
        print("Successful real attempt not present in this local log.")
```

`canonical-publication-blocked-example.json` is intentionally **not** a
`InvestigationReportDraft`; it must not validate against this report schema.
It describes a separate publication-gate result.

Expected validation output lists the two synthetic reports with 21 and 17 facts
and `review_required`; where available, the real export and successful saved
report each show 21 facts and `passed_with_rejections`. Schema equality/shape
assertions complete silently. A schema assertion failure means regenerate both
exports from the same source/version. An instance-validation failure means check
the artifact/schema version and field/reference constraints, not weaken them.
`ModuleNotFoundError: jsonschema` means use an approved existing validator or
report independent JSON Schema validation unavailable; do not add a dependency
without approval. Missing private reports/logs are reported explicitly.

## Extract a saved real report (no inference)

Only use this if the shared report exports are unavailable but the approved
local attempt log exists. Do not reconstruct a report from model prose or bind
it to synthetic fixtures. This extracts **only the existing `result.report`**:

```python
import json
from pathlib import Path
from agents.reporting import InvestigationReportDraft, render_markdown

target = "82d68cf7-9767-4f7e-8b9c-0bd0868da33d"
saved = None
with Path("agents/evaluation/real-analysis-attempts.jsonl").open(encoding="utf-8") as f:
    for line in f:
        event = json.loads(line)
        if event.get("attempt_id") == target and event.get("event") == "returned":
            if saved is not None:
                raise ValueError("Duplicate returned event: inspect controlled log")
            saved = event["result"]["report"]
if saved is None:
    raise ValueError("Successful saved event not found")
report = InvestigationReportDraft.model_validate_json(json.dumps(saved))
assert report.execution_status == "completed" and not report.synthetic
assert report.model_dump(mode="json") == saved
out = Path("agents/evaluation/real-data-reports")
out.mkdir(exist_ok=True)
json_path = out / "delhi-ncr-82d68cf7-report.json"
md_path = out / "delhi-ncr-82d68cf7-report.md"
# Exclusive creation protects existing private exports from accidental overwrite.
with json_path.open("x", encoding="utf-8") as f:
    f.write(json.dumps(saved, indent=2, ensure_ascii=False) + "\n")
with md_path.open("x", encoding="utf-8") as f:
    f.write(render_markdown(report))
```

The exports and log are Git-ignored private artifacts. Do not force-add them.
The frontend gets serialized report only, never the rest of the JSONL event.
This exclusive-create snippet raises `FileExistsError` rather than overwrite an
existing export. For existing exports, use the idempotent compare-before-write
procedure in [the maintainer guide](../MAINTAINER_GUIDE.md#retrieve-and-export-one-existing-attempt-no-inference).
A missing log/attempt means obtain the approved private artifact, not rerun
inference to manufacture a replacement.
