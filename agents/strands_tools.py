"""Explicit Strands SDK tools, one audit and budget per invocation."""

import json

from strands.hooks import BeforeModelCallEvent, BeforeToolCallEvent, HookRegistry
from strands.types.events import ToolResultEvent
from strands.types.tools import AgentTool, ToolGenerator, ToolSpec, ToolUse

from .provider import LocalConfig
from .tools.registry import Registry
from .workflow import Analysis
from .execution import current_budget


def compact(result: Analysis) -> dict:
    """Project facts without shedding evidence IDs, units or limitations."""
    data = {"status": result.status, "limitations": result.limitations}
    if result.evidence:
        data["records"] = [
            {"evidence_id": e.evidence_id, "source": e.source, "type": e.evidence_type,
             "observation_ids": e.observation_ids, "fire_detection_ids": e.fire_detection_ids,
             "trajectory_ids": e.trajectory_ids, "model_run_ids": e.model_run_ids,
             "values": [v.model_dump(mode="json") for v in e.structured_values],
             "limitations": e.limitations}
            for e in result.evidence
        ]
    if "metrics" in result.details:
        data.update({k: v for k, v in result.details.items() if k != "metrics"})
        data["metrics"] = {k: {f: v[f] for f in ("value", "unit") if f in v}
                           for k, v in result.details["metrics"].items()}
        metadata = {k: {field: item for field, item in v.items() if field not in ("value", "unit")}
                    for k, v in result.details["metrics"].items() if v.keys() - {"value", "unit"}}
        if metadata:
            data["metric_metadata"] = metadata
    elif not result.evidence:
        data["details"] = result.details
    return data


def shared_inputs(results: list[dict]) -> dict[str, list[str]]:
    """Report reused inputs, not a count of independent confirmations."""
    groups = {}
    for row in results:
        if row["tool"] == "get_contradictory_evidence":
            continue
        for item in [row, *row.get("records", [])]:
            for key in ("provenance_ids", "observation_ids", "fire_detection_ids", "model_run_ids"):
                for ref in item.get(key, []):
                    groups.setdefault(ref, set()).add(row["tool"])
            if item.get("source"):
                groups.setdefault(item["source"], set()).add(row["tool"])
    return {ref: sorted(names) for ref, names in groups.items() if len(names) > 1}


def collect_required(run: "ToolRun", core: tuple[str, ...], hypothesis_id: str) -> None:
    used = {item["tool"] for item in run.results}
    for name in (*core, "get_investigation_context", "get_data_quality", "get_contradictory_evidence"):
        if name not in used and not run.failure:
            args = {"hypothesis_id": hypothesis_id} if name == "get_contradictory_evidence" else {}
            run.execute(name, args, required=True)


class ToolRun:
    """Trusted ledger. Model text and tool-use claims never populate this store."""

    def __init__(self, registry: Registry, config: LocalConfig, *, transport: bool = False):
        self.registry = registry
        self.config = config
        self.limit = config.transport_max_tools if transport else config.max_tools
        self.calls: list[dict] = []
        self.results: list[dict] = []
        self.reused: list[dict] = []
        self.seen: set[str] = set()
        self.turns = 0
        self.failure: str | None = None
        self.selection_recoveries = 0

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(BeforeModelCallEvent, self.before_model)
        registry.add_callback(BeforeToolCallEvent, self.before_tool)

    def before_model(self, event: BeforeModelCallEvent) -> None:
        if self.turns >= self.config.max_turns:
            self.failure = "turn_limit"
        budget = current_budget.get()
        if not self.failure and budget and not budget.take("model_calls"):
            self.failure = "investigation_budget_exhausted"
        if self.failure:
            event.cancel = True
        else:
            self.turns += 1

    def before_tool(self, event: BeforeToolCallEvent) -> None:
        if event.selected_tool is None or not isinstance(event.selected_tool, EvidenceTool):
            self.failure = "unknown_tool"
            self.calls.append({"name": "unregistered", "origin": "model", "status": self.failure})
        if self.failure:
            event.cancel_tool = True

    def execute(self, name: str, args: dict, *, required: bool = False) -> dict:
        call = {"name": name, "origin": "application" if required else "model",
                "argument_keys": sorted(args) if isinstance(args, dict) else None}
        signature = json.dumps([name, args], sort_keys=True)
        if len(self.calls) - self.selection_recoveries >= self.limit:
            self.failure = "tool_limit"
        elif signature in self.seen:
            self.failure = "repeated_tool"
        budget = current_budget.get()
        if not self.failure and budget and not budget.take("tool_calls"):
            self.failure = "investigation_budget_exhausted"
        if self.failure:
            self.calls.append({**call, "status": self.failure})
            return {"error": self.failure}
        self.seen.add(signature)
        execution = self.registry.execute(name, args)
        call["elapsed_ns"] = execution.elapsed_ns
        self.calls.append(call)
        if execution.error:
            self.failure = execution.error.code
            call["status"] = self.failure
            return {"error": self.failure}
        result = execution.result
        data = compact(result)
        if len(json.dumps(data)) > 5000:
            self.failure = "context_overflow"
            call["status"] = self.failure
            return {"error": self.failure}
        ids = [e.evidence_id for e in result.evidence]
        ids.extend(result.details.get("evidence_ids", []))
        ids.extend(result.details.get("contradictory_evidence_ids", []))
        call.update(status=result.status, evidence_ids=ids)
        call["arguments"] = args.copy()
        self.results.append({"tool": name, **data})
        return data


class EvidenceTool(AgentTool):
    """Forward original SDK inputs to the strict registry, including unexpected keys."""

    def __init__(self, run: ToolRun, spec: dict):
        super().__init__()
        self.run = run
        self.spec = spec

    @property
    def tool_name(self) -> str:
        return self.spec["name"]

    @property
    def tool_type(self) -> str:
        return "python"

    @property
    def tool_spec(self) -> ToolSpec:
        return {"name": self.tool_name, "description": self.spec["description"],
                "inputSchema": {"json": self.spec["input_schema"]}}

    async def stream(self, tool_use: ToolUse, invocation_state: dict, **kwargs) -> ToolGenerator:
        response = self.run.execute(self.tool_name, tool_use.get("input", {}))
        yield ToolResultEvent({
            "toolUseId": tool_use["toolUseId"],
            "status": "error" if "error" in response else "success",
            "content": [{"text": json.dumps(response, allow_nan=False)}],
        })


def strands_tools(run: ToolRun) -> list[EvidenceTool]:
    return [EvidenceTool(run, spec) for spec in run.registry.schemas()]
