"""Explicit, application-owned dispatch. No provider SDK or dynamic imports."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from time import perf_counter_ns
from typing import Generic, Literal, TypeVar

from pydantic import ValidationError, field_validator

from ..backend import BackendEvidence
from ..common import Contract, Count, EvidenceId, HypothesisId, Text
from ..task02_adapter import ExternalEvidenceId, ProvenanceId, Task02Evidence
from ..workflow import Analysis

A = TypeVar("A", bound=Contract)
C = TypeVar("C")


class ExecutionError(Contract):
    code: Literal["unknown_tool", "forbidden", "invalid_arguments", "tool_failure"]
    message: Text


class Execution(Contract):
    elapsed_ns: Count
    result: Analysis | None = None
    error: ExecutionError | None = None


@dataclass(frozen=True)
class _Tool:
    description: str
    arguments: type[Contract]
    run: Callable


class _Dispatcher(Generic[C]):
    def __init__(self, context: C, allowed: set[str] | None = None):
        self._ctx = context
        self._allowed = None if allowed is None else frozenset(allowed)
        self._tools: dict[str, _Tool] = {}

    def _register(
        self, name: str, description: str, arguments: type[A],
        handler: Callable[[C, A], Analysis],
    ) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or name in self._tools:
            raise ValueError("invalid or duplicate tool name")
        if not description.strip() or not issubclass(arguments, Contract) or not callable(handler):
            raise ValueError("invalid tool definition")
        self._tools[name] = _Tool(description, arguments, handler)

    def _permitted(self, name: str, allowed: set[str] | None) -> bool:
        return ((self._allowed is None or name in self._allowed)
                and (allowed is None or name in allowed))

    def schemas(self, *, allowed: set[str] | None = None) -> list[dict]:
        return [
            {"name": name, "description": tool.description,
             "input_schema": tool.arguments.model_json_schema()}
            for name, tool in self._tools.items() if self._permitted(name, allowed)
        ]

    def _run(self, name: str, args: Contract, allowed: set[str] | None = None) -> Analysis:
        result = self._tools[name].run(self._ctx, args)
        return Analysis.model_validate(result.model_dump())

    def execute(self, name: str, arguments: dict, *, allowed: set[str] | None = None) -> Execution:
        start = perf_counter_ns()

        def failure(code: str, message: str) -> Execution:
            return Execution(elapsed_ns=perf_counter_ns() - start,
                             error=ExecutionError(code=code, message=message))

        if not isinstance(name, str) or name not in self._tools:
            return failure("unknown_tool", "Unknown tool.")
        if not self._permitted(name, allowed):
            return failure("forbidden", "Tool is outside the permitted set.")
        tool = self._tools[name]
        if not isinstance(arguments, dict):
            return failure("invalid_arguments", "Expected a JSON object.")
        try:
            args = tool.arguments.model_validate(arguments)
        except ValidationError:
            return failure("invalid_arguments", "Arguments do not match the tool schema.")
        try:
            validated = self._run(name, args, allowed)
            return Execution(result=validated, elapsed_ns=perf_counter_ns() - start)
        except Exception:
            # Never relay exception text or input data to the caller.
            return failure("tool_failure", "Analytical execution failed.")


class NoArguments(Contract):
    """Read the trusted snapshot without additional selectors."""


class _Selector(Contract):
    @field_validator("*")
    @classmethod
    def opaque_only(cls, value: str) -> str:
        if any(char in value for char in ("/", "\\", "://")):
            raise ValueError("expected an opaque identifier")
        return value


class ById(_Selector):
    evidence_id: EvidenceId | ExternalEvidenceId


class ByProvenance(_Selector):
    provenance_id: ProvenanceId


class ByHypothesis(_Selector):
    hypothesis_id: HypothesisId


CHANNEL_TOOLS = {
    "get_pm25_analysis": ("pollution", "Read PM2.5 pollution trends and episode statistics."),
    "get_meteorological_analysis": ("meteorology", "Read wind speed, direction and boundary layer."),
    "get_stagnation_analysis": ("stagnation", "Read stagnation and pollution accumulation indicators."),
    "get_fire_analysis": ("fire", "Read FIRMS fire detections, counts and proximity."),
    "get_temporal_overlap_analysis": ("overlap", "Read supplied temporal overlap of fires and pollution."),
    "get_trajectory_evidence": ("trajectory", "Read supplied HYSPLIT trajectory evidence."),
}


class Registry(_Dispatcher[BackendEvidence | Task02Evidence]):
    """Fixed production inventory. Per-call permissions may only narrow access."""

    def __init__(self, backend: BackendEvidence | Task02Evidence, *, allowed: set[str] | None = None):
        if not isinstance(backend, (BackendEvidence, Task02Evidence)):
            raise TypeError("production tools require a bound backend evidence snapshot")
        super().__init__(backend, allowed)
        for name, (channel, description) in CHANNEL_TOOLS.items():
            self._register(name, description, NoArguments,
                           lambda source, _, channels, key=channel: source.channel(key))
        self._register("get_data_quality", "Read quality, coverage and gate applicability.",
                       NoArguments, lambda source, _, channels: source.quality(channels))
        self._register("get_evidence", "Read one permitted evidence ID.",
                       ById, lambda source, args, channels: source.by_id(args.evidence_id, channels))
        self._register("get_provenance", "Resolve a permitted provenance ID.",
                       ByProvenance, lambda source, args, channels: source.provenance(args.provenance_id, channels))
        self._register("get_investigation_context", "Read region, identity and time scope.",
                       NoArguments, lambda source, _, channels: source.context())
        self._register("get_contradictory_evidence", "Read explicit backend contradictions only.",
                       ByHypothesis, lambda source, args, channels: source.contradictions(args.hypothesis_id, channels))

    def _run(self, name: str, args: Contract, allowed: set[str] | None = None) -> Analysis:
        channels = {channel for tool, (channel, _) in CHANNEL_TOOLS.items() if self._permitted(tool, allowed)}
        result = self._tools[name].run(self._ctx, args, channels)
        return Analysis.model_validate(result.model_dump())
