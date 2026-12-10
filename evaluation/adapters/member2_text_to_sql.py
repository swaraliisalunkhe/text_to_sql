from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from evaluation.contracts import AdapterAvailability, AdapterMetadata, CaseResult, EvaluationAdapter, EvaluationContext, EvaluationResult, StageMetrics

class Member2TextToSQLAdapter(EvaluationAdapter):
    """Adapter for the real sql_generation public API; it never fabricates live results."""
    metadata = AdapterMetadata("member2_text_to_sql", "member2", capabilities=("dry_batch", "live_batch", "semantic_comparison", "security"))

    def _historical_results(self, root: str) -> dict:
        """Read, never mutate, Member 2's already-completed Gemini evaluation exports."""
        names=("honest_run3.json", "honest_run3_before.json", "baseline_run.json", "dev_subset.json")
        base=Path(root)/"sql_generation"/"eval"; output={}
        for name in names:
            path=base/name
            if path.is_file():
                payload=json.loads(path.read_text(encoding="utf-8"))
                output[name]={"source_file":str(path.relative_to(root)),"dry_run":payload.get("dry_run"),"own_example_excluded":payload.get("own_example_excluded"),"summary":payload.get("summary",{})}
        return output

    def availability(self, context: EvaluationContext):
        package = Path(context.repository_root) / "sql_generation"
        if (package / "__init__.py").is_file() and (package / "run_batch.py").is_file():
            return AdapterAvailability.AVAILABLE, "local sql_generation package"
        try:
            subprocess.check_call(["git", "cat-file", "-e", "origin/sql-generation:sql_generation/__init__.py"], cwd=context.repository_root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return AdapterAvailability.NOT_AVAILABLE, "Member 2 exists on origin/sql-generation but is not merged into this checkout; no branch was checked out or merged."
        except Exception:
            return AdapterAvailability.NOT_AVAILABLE, "missing sql_generation package"

    def evaluate(self, context: EvaluationContext) -> EvaluationResult:
        started=time.perf_counter(); availability, detail=self.availability(context)
        if availability is not AdapterAvailability.AVAILABLE:
            return EvaluationResult(self.metadata, availability, "skipped", diagnostics=[detail])
        if context.mode == "live" and not context.config.get("enable_live_sql_generation"):
            return EvaluationResult(self.metadata, AdapterAvailability.SKIPPED, "skipped", diagnostics=["Live Gemini/PostgreSQL evaluation requires explicit enable_live_sql_generation=true."])
        run_dir=Path(context.repository_root)/"evaluation"/"reports"/"staging"/context.run_id; run_dir.mkdir(parents=True,exist_ok=True)
        output=run_dir/("member2_live.json" if context.mode=="live" else "member2_dry.json")
        command=[sys.executable,"-m","sql_generation.run_batch","--out",str(output)]
        if context.mode != "live": command.append("--dry")
        if context.config.get("split"): command += ["--split",str(context.config["split"])]
        if context.config.get("rpm"): command += ["--rpm",str(context.config["rpm"])]
        completed=subprocess.run(command,cwd=context.repository_root,text=True,capture_output=True,timeout=context.config.get("sql_timeout_s",600))
        if completed.returncode or not output.is_file():
            return EvaluationResult(self.metadata, availability, "error", diagnostics=[f"run_batch failed: {completed.stderr[-500:]}"])
        payload=json.loads(output.read_text(encoding="utf-8")); summary=payload.get("summary",{})
        status="completed_dry" if context.mode != "live" else "completed"
        note="DRY plumbing run: fake LLM/DB results are not SQL accuracy." if context.mode != "live" else "Live result; reference agreement is not independently verified semantic accuracy unless answers_verified is true."
        cases=[]
        for row in payload.get("results",[]):
            evidence={"dry_run":payload.get("dry_run"),"question":row.get("question"),"split":row.get("split"),"difficulty":row.get("difficulty"),"question_type":row.get("question_type"),"sql":row.get("sql"),"error":row.get("error"),"failed_stages":row.get("failed_stages",[]),"retries_used":row.get("retries_used"),"llm_calls":row.get("llm_calls"),"prompt_tokens":row.get("prompt_tokens"),"output_tokens":row.get("output_tokens"),"latency_s":row.get("latency_s"),"retrieval_mode":row.get("retrieval_mode"),"tables_retrieved":row.get("tables_retrieved"),"gold_tables":row.get("gold_tables"),"result_matches_reference":row.get("result_matches_reference")}
            cases.append(CaseResult(row.get("id","unknown"),"pass" if row.get("success") else "fail",message=row.get("error") or "dry-run execution completed",severity="info" if row.get("success") else "error",evidence=evidence,duration_ms=(row.get("latency_s") or 0)*1000))
        historical=self._historical_results(context.repository_root)
        historical_note="Historical Gemini results were read from source JSON only; they were not rerun, altered, or combined with dry-run accuracy. Reference-result agreement is not independently verified answer accuracy."
        return EvaluationResult(self.metadata,availability,status,cases,[StageMetrics("sql_generation_dry",summary),StageMetrics("historical_member2_live_results",historical)],[note,historical_note],(time.perf_counter()-started)*1000)


