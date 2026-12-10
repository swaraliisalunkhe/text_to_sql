from __future__ import annotations

from evaluation.contracts import AdapterAvailability, AdapterMetadata, EvaluationAdapter, EvaluationContext, EvaluationResult
from evaluation.contracts import CaseResult, StageMetrics
from pathlib import Path
import json
from .member2_text_to_sql import Member2TextToSQLAdapter

class IntegratedPipelineAdapter(EvaluationAdapter):
    metadata=AdapterMetadata("integrated_pipeline","integrated",capabilities=("retrieval_to_sql","stage_diagnostics","live_only"))
    def __init__(self): self._sql=Member2TextToSQLAdapter()
    def availability(self, context: EvaluationContext): return self._sql.availability(context)
    def evaluate(self, context: EvaluationContext):
        if context.mode != "live":
            examples_path=Path(context.repository_root)/"schema_retrieval"/"data"/"examples.json"
            payload=json.loads(examples_path.read_text(encoding="utf-8")) if examples_path.is_file() else []
            examples=payload.get("examples",payload) if isinstance(payload,dict) else payload
            has_db_env=(Path(context.repository_root)/"schema_retrieval"/".env").is_file()
            reason="PostgreSQL credentials unavailable: the ten reference-replay integration cases were not executed." if not has_db_env else "Offline mode deliberately does not execute replay queries."
            cases=[CaseResult(str(item.get("id",item.get("question","unknown"))),"skipped",reason,"info",{"question":item.get("question"),"method":"reference SQL replay with actual retrieval/validator/executor","answers_verified":item.get("answers_verified",False)}) for item in examples]
            return EvaluationResult(self.metadata,AdapterAvailability.SKIPPED,"skipped",cases,[StageMetrics("reference_replay_integration",{"attempted":0,"passed":0,"failed":0,"skipped":len(cases),"reference_replay_integration_success_rate":None,"method":"not executed; no database credentials"})],diagnostics=[reason,"Gemini was not instantiated or called."])
        result=self._sql.evaluate(context); result.metadata=self.metadata
        result.diagnostics.insert(0,"Integrated adapter delegates to the project’s answer_question -> TextToSQLEngine pipeline when locally available.")
        return result
