from __future__ import annotations
import argparse, json
from pathlib import Path
from evaluation.contracts import EvaluationContext
from evaluation.registry import default_registry
from evaluation.reporting.regression import compare_runs
from evaluation.runner import run

def main() -> int:
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest="command",required=True)
    q=sub.add_parser("run");q.add_argument("--member",choices=["member1","member2","member3","integrated","all"],required=True);q.add_argument("--mode",choices=["offline","live"],default="offline");q.add_argument("--split",choices=["sample","dev","held_out"]);q.add_argument("--rpm",type=float);q.add_argument("--enable-live-sql-generation",action="store_true")
    sub.add_parser("adapters"); g=sub.add_parser("regression");g.add_argument("--baseline",required=True);g.add_argument("--candidate",required=True); sub.add_parser("report"); sub.add_parser("history")
    a=p.parse_args(); root=str(Path.cwd())
    if a.command=="adapters":
        c=EvaluationContext(root); print(json.dumps([{**x.metadata.__dict__,"availability":x.availability(c)[0].value,"detail":x.availability(c)[1]} for x in default_registry().all()],indent=2));return 0
    if a.command=="run":
        config={"split":a.split,"rpm":a.rpm,"enable_live_sql_generation":a.enable_live_sql_generation}
        results,path=run(a.member,a.mode,root,config);print(f"Report written to {path}");print(json.dumps({x.metadata.member:x.status for x in results}));return 0
    if a.command=="regression": print(json.dumps(compare_runs(a.baseline,a.candidate),indent=2));return 0
    if a.command=="history":
        path=Path(root)/"evaluation"/"reports"/"history"; print("\n".join(x.name for x in sorted(path.iterdir()) if x.is_dir()) if path.exists() else "No evaluation history.");return 0
    print("Use `run` to generate a report; reports are created per evaluation run.");return 0
if __name__=="__main__": raise SystemExit(main())


