"""Explicit opt-in for Phase 2B experiments and regression tests only."""

from ..common import Contract
from ..contracts import InvestigationResult
from ..workflow import Analysis
from .evidence import EvidenceStore, Lookup
from .external import InScope, fire_detections, transport_paths
from .observations import Compare, Select, compare_periods, meteorology_summary, pollution_summary
from .registry import _Dispatcher
from .sources import ToolContext


class LegacyRegistry(_Dispatcher[ToolContext]):
    register = _Dispatcher._register

    def __init__(self, context: ToolContext):
        super().__init__(ToolContext.model_validate(context.model_dump(warnings=False)))
        self._store = EvidenceStore(self._ctx)
        self.register("pollution_summary", "Summarize one PM2.5 period.", Select, pollution_summary)
        self.register("meteorology_summary", "Summarize one meteorological variable and period.",
                      Select, meteorology_summary)
        self.register("compare_periods", "Compare compatible baseline and current means.",
                      Compare, compare_periods)
        self.register("fire_detections", "Count in-scope FIRMS detections.", InScope, fire_detections)
        self.register("transport_paths", "Retrieve supplied HYSPLIT receptor paths.", InScope, transport_paths)
        self.register("retrieve_evidence", "Find this investigation's evidence and explicit links.",
                      Lookup, lambda _ctx, args: self._store.lookup(args))

    def link(self, result: InvestigationResult) -> None:
        self._store.link(result)

    def _run(self, name: str, args: Contract, allowed: set[str] | None = None) -> Analysis:
        result = super()._run(name, args)
        if name != "retrieve_evidence":
            self._store.remember(result)
        return result
