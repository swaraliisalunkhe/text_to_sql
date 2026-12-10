from __future__ import annotations
from evaluation.adapters import Member1DatabaseAdapter, Member2TextToSQLAdapter, Member3RetrievalAdapter, IntegratedPipelineAdapter
from evaluation.contracts import EvaluationAdapter

class AdapterRegistry:
    def __init__(self) -> None: self._adapters: dict[str, EvaluationAdapter] = {}
    def register(self, adapter: EvaluationAdapter) -> None: self._adapters[adapter.metadata.member] = adapter
    def get(self, member: str) -> EvaluationAdapter: return self._adapters[member]
    def all(self) -> list[EvaluationAdapter]: return list(self._adapters.values())

def default_registry() -> AdapterRegistry:
    r=AdapterRegistry()
    for a in (Member1DatabaseAdapter(),Member2TextToSQLAdapter(),Member3RetrievalAdapter(),IntegratedPipelineAdapter()): r.register(a)
    return r


