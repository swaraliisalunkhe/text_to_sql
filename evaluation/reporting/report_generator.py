from __future__ import annotations
import csv, json, platform
from datetime import datetime, timezone
from pathlib import Path
from evaluation.contracts import EvaluationResult

def write_run(root: str, run_id: str, results: list[EvaluationResult], metadata: dict) -> Path:
    target=Path(root)/"evaluation"/"reports"/"history"/run_id; target.mkdir(parents=True,exist_ok=False)
    payload={r.metadata.member:r.to_dict() for r in results}
    (target/"combined_metrics.json").write_text(json.dumps(payload,indent=2,default=str),encoding="utf-8")
    for r in results:
        member=r.metadata.member; (target/f"{member}_metrics.json").write_text(json.dumps(r.to_dict(),indent=2,default=str),encoding="utf-8")
        body=f"# {member} evaluation\n\nStatus: **{r.status}**  \nAvailability: **{r.availability.value}**\n\n"
        body += "## Metrics\n\n" + "\n".join(f"- {m.name}: `{json.dumps(m.values, default=str)}`" for m in r.metrics) + "\n\n## Diagnostics\n\n" + "\n".join(f"- {x}" for x in r.diagnostics)
        (target/f"{member}_report.md").write_text(body,encoding="utf-8")
        aliases={"member1":"member1_database_report.md","member2":"member2_sql_generation_report.md","member3":"member3_retrieval_report.md","integrated":"integrated_pipeline_report.md"}
        if member in aliases: (target/aliases[member]).write_text(body,encoding="utf-8")
    all_cases=[(r.metadata.member,c) for r in results for c in r.cases]
    detailed=[]
    for member, case in all_cases:
        evidence=case.evidence or {}
        detailed.append({"member":member,"module":next(r.metadata.name for r in results if r.metadata.member==member),"case_id":case.case_id,"status":case.status,"severity":case.severity,"message":case.message,"duration_ms":case.duration_ms,"question":evidence.get("question"),"split":evidence.get("split"),"difficulty":evidence.get("difficulty"),"question_type":evidence.get("question_type"),"selected_tables":evidence.get("selected_tables"),"table_metrics":evidence.get("table"),"rule_metrics":evidence.get("rule"),"value_entity_metrics":evidence.get("value_entity"),"evidence":evidence})
    (target/"detailed_test_cases.json").write_text(json.dumps(detailed,indent=2,default=str),encoding="utf-8")
    with (target/"detailed_test_cases.csv").open("w",newline="",encoding="utf-8") as f:
        fields=["member","module","case_id","status","severity","message","duration_ms","question","split","difficulty","question_type","selected_tables","table_metrics","rule_metrics","value_entity_metrics","evidence"]
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for row in detailed:
            w.writerow({key:(json.dumps(row[key],default=str) if isinstance(row[key],(dict,list)) else row[key]) for key in fields})
    with (target/"case_results.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["member","case_id","status","severity","message","duration_ms","evidence"]); w.writeheader()
        for member,c in all_cases:w.writerow({"member":member,"case_id":c.case_id,"status":c.status,"severity":c.severity,"message":c.message,"duration_ms":c.duration_ms,"evidence":json.dumps(c.evidence)})
    with (target/"failures.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["member","case_id","status","severity","message"]);w.writeheader()
        for member,c in all_cases:
            if c.status in {"fail","error"}:w.writerow({"member":member,"case_id":c.case_id,"status":c.status,"severity":c.severity,"message":c.message})
    (target/"failed_cases.csv").write_text((target/"failures.csv").read_text(encoding="utf-8"),encoding="utf-8")
    with (target/"category_metrics.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["member","metric","values"]);w.writeheader()
        for result in results:
            for metric in result.metrics:w.writerow({"member":result.metadata.member,"metric":metric.name,"values":json.dumps(metric.values,default=str)})
    summary="# Team evaluation summary\n\n"+"\n".join(f"- **{r.metadata.member}**: {r.status} ({r.availability.value})" for r in results)+"\n\nUnavailable modules are skipped, not failures. Component metrics are deliberately not collapsed into an arbitrary overall accuracy.\n"
    (target/"summary.md").write_text(summary,encoding="utf-8")
    feedback=[]
    for r in results:
        feedback.append(f"## {r.metadata.member}\n")
        if r.availability.value != "available": feedback.append(f"- Awaiting integration: {', '.join(r.diagnostics)}\n")
        for c in r.cases:
            if c.status in {"fail","error","warning"}: feedback.append(f"- [{c.severity}] {c.case_id}: {c.message or c.evidence}. Root cause: hypothesis pending review. Suggested correction: inspect the cited evidence.\n")
    (target/"team_feedback.md").write_text("# Development feedback\n\n"+"".join(feedback),encoding="utf-8")
    feedback_by_member={"member1":"member_1_feedback.md","member2":"member_2_feedback.md","member3":"member_3_feedback.md","integrated":"member_4_feedback.md"}
    for member, filename in feedback_by_member.items():
        item=next((x for x in results if x.metadata.member==member),None)
        text=f"# {member} feedback\n\n" if item else f"# {member} feedback\n\nNo result was included in this run.\n"
        if item:
            text += "\n".join(f"- **{case.case_id}** — {case.status}; evidence: `{json.dumps(case.evidence,default=str)}`" for case in item.cases if case.status in {"fail","error","warning"}) or "No failed or warning cases in this evaluation."
            text += "\n\n" + "\n".join(f"- {x}" for x in item.diagnostics)
        (target/filename).write_text(text,encoding="utf-8")
    metadata={**metadata,"generated_at":datetime.now(timezone.utc).isoformat(),"python":platform.python_version(),"secrets_redacted":True}
    (target/"environment_metadata.json").write_text(json.dumps(metadata,indent=2,default=str),encoding="utf-8")
    (target/"performance_report.md").write_text("# Performance\n\nLatency figures are component-local; offline retrieval timing does not represent database or model latency.\n",encoding="utf-8")
    (target/"security_report.md").write_text("# Security\n\nLive database and model execution were not enabled unless explicitly requested. SQL safeguards reject destructive or multiple statements.\n",encoding="utf-8")
    (target/"regression_report.md").write_text("# Regression\n\nUse `python -m evaluation.cli regression --baseline <run> --candidate <run>` for explicit historical comparison.\n",encoding="utf-8")
    (target/"executive_summary.md").write_text(summary,encoding="utf-8")
    (target/"complete_evaluation_report.md").write_text(summary+"\n## Component reports\n\n"+"\n".join(f"- {x.metadata.member}: {x.status}" for x in results),encoding="utf-8")
    (target/"evaluation_results.json").write_text(json.dumps(payload,indent=2,default=str),encoding="utf-8")
    (target/"run_manifest.json").write_text(json.dumps({"run_id":run_id,"components":[x.metadata.member for x in results],"metadata":metadata},indent=2,default=str),encoding="utf-8")
    return target


