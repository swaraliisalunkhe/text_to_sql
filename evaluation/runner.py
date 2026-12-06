from __future__ import annotations
import subprocess, time
from datetime import datetime, timezone
from pathlib import Path
from evaluation.contracts import EvaluationContext
from evaluation.registry import default_registry
from evaluation.reporting import write_run

def git_metadata(root: str) -> dict:
    def run(args):
        try:return subprocess.check_output(args,cwd=root,text=True,stderr=subprocess.DEVNULL).strip()
        except Exception:return "unavailable"
    return {"commit":run(["git","rev-parse","HEAD"]),"branch":run(["git","branch","--show-current"])}

def run(member: str, mode: str="offline", root: str=".", config: dict | None=None):
    root=str(Path(root).resolve()); run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+f"-{int(time.time()*1000)%100000:05d}"
    context=EvaluationContext(root,mode,config or {},run_id); registry=default_registry()
    adapters=registry.all() if member=="all" else [registry.get(member)]
    results=[a.evaluate(context) for a in adapters]; report=write_run(root,run_id,results,{**git_metadata(root),"mode":mode,"run_id":run_id,"config":config or {}})
    return results,report


