from __future__ import annotations

from evaluation.contracts import AdapterAvailability, AdapterMetadata, EvaluationAdapter, EvaluationContext, EvaluationResult
from .member2_text_to_sql import Member2TextToSQLAdapter

class IntegratedPipelineAdapter(EvaluationAdapter):
    metadata=AdapterMetadata("integrated_pipeline","integrated",capabilities=("retrieval_to_sql","stage_diagnostics","live_only"))
    def __init__(self): self._sql=Member2TextToSQLAdapter()
    def availability(self, context: EvaluationContext): return self._sql.availability(context)
    def evaluate(self, context: EvaluationContext):
        if context.mode != "live":
            return EvaluationResult(self.metadata,AdapterAvailability.SKIPPED,"skipped",diagnostics=["Integrated execution is live-only; offline mode does not represent end-to-end correctness."])
        result=self._sql.evaluate(context); result.metadata=self.metadata
        result.diagnostics.insert(0,"Integrated adapter delegates to the project’s answer_question -> TextToSQLEngine pipeline when locally available.")
        return result
