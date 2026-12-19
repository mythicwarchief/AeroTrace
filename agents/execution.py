"""Task-local execution limits shared by sequential agent invocations."""

from contextvars import ContextVar
from dataclasses import dataclass, field

from pydantic import Field

from .common import Contract


class InvestigationLimits(Contract):
    deadline_seconds: float = Field(default=240, gt=0, le=900)
    max_model_calls: int = Field(default=9, ge=0, le=24)
    max_tool_calls: int = Field(default=18, ge=0, le=30)
    max_repairs: int = Field(default=3, ge=0, le=3)


@dataclass
class ExecutionBudget:
    limits: InvestigationLimits
    used: dict = field(default_factory=lambda: dict(model_calls=0, tool_calls=0, repairs=0))
    exhausted: bool = False
    active_result: dict | None = None

    def take(self, name: str) -> bool:
        bound = getattr(self.limits, "max_" + name)
        if self.exhausted or self.used[name] >= bound:
            self.exhausted = True
            return False
        self.used[name] += 1
        return True


current_budget: ContextVar[ExecutionBudget | None] = ContextVar("aerotrace_budget", default=None)
