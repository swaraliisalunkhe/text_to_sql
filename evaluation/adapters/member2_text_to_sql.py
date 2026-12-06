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
        return EvaluationResult(self.metadata,availability,status,[CaseResult(row.get("id","unknown"),"pass" if row.get("success") else "fail",evidence={"dry_run":payload.get("dry_run"),"failed_stages":row.get("failed_stages",[])}) for row in payload.get("results",[])],[StageMetrics("sql_generation",summary)],[note],(time.perf_counter()-started)*1000)


