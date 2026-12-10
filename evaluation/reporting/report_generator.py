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
    # Standalone member exports make ownership and case-level outcomes easy to review.
    for member in ("member1", "member2", "member3", "integrated"):
        member_rows=[row for row in detailed if row["member"]==member]
        (target/f"{member}_detailed_cases.json").write_text(json.dumps(member_rows,indent=2,default=str),encoding="utf-8")
        with (target/f"{member}_detailed_cases.csv").open("w",newline="",encoding="utf-8") as f:
            fields=["member","module","case_id","status","severity","message","duration_ms","question","split","difficulty","question_type","selected_tables","table_metrics","rule_metrics","value_entity_metrics","evidence"]
            writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
            for row in member_rows: writer.writerow({key:(json.dumps(row[key],default=str) if isinstance(row[key],(dict,list)) else row[key]) for key in fields})
        passed=sum(row["status"]=="pass" for row in member_rows); failed=sum(row["status"] in {"fail","error"} for row in member_rows)
        item=next((x for x in results if x.metadata.member==member),None)
        limitations=[]
        if member=="member2": limitations.append("The current run is dry: fake LLM/database output verifies plumbing, not real SQL correctness, execution accuracy, or semantic accuracy.")
        if member=="integrated": limitations.append("A live integrated run requires explicit enablement plus Gemini and PostgreSQL credentials; it was not executed.")
        if member=="member3" and failed: limitations.append("Improve exact table-set precision for failed cases, particularly ambiguous wording, abbreviations, and unnecessary-table retrieval.")
        if member=="member1": limitations.append("Run the read-only live database suite to measure actual counts, joins, NULL distributions, and business-rule outcomes; offline artifacts cannot establish these.")
        text=f"# {member} improvement plan\n\n- Evaluated cases: {len(member_rows)}\n- Passed: {passed}\n- Failed/error: {failed}\n- Adapter status: {item.status if item else 'not included'}\n\n## Evidence-based next steps\n\n"+"\n".join(f"- {x}" for x in limitations or ["No major improvement item was identified in this run."])
        (target/f"{member}_improvements.md").write_text(text+"\n",encoding="utf-8")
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
    member2=next((x for x in results if x.metadata.member=="member2"),None)
    historical=next((metric.values for metric in (member2.metrics if member2 else []) if metric.name=="historical_member2_live_results"),{})
    if historical:
        (target/"member2_historical_live_results.json").write_text(json.dumps(historical,indent=2,default=str),encoding="utf-8")
    def metric(member, name):
        result=next((x for x in results if x.metadata.member==member),None)
        return next((x.values for x in (result.metrics if result else []) if x.name==name),{})
    m1=metric("member1","database_offline"); m2dry=metric("member2","sql_generation_dry"); m3=metric("member3","retrieval_tables"); replay=metric("integrated","reference_replay_integration")
    historical_lines=[]
    for filename, record in historical.items():
        s=record.get("summary",{}); historical_lines.append(f"| `{filename}` | {s.get('questions','N/A')} | {s.get('execution_success_rate','N/A')} | {s.get('reference_match_rate','N/A')} | {s.get('first_try_success_rate','N/A')} | {s.get('avg_retries','N/A')} | {s.get('avg_latency_s','N/A')} | {s.get('avg_tokens','N/A')} |")
    scorecard="""# Teacher Evaluation Scorecard

## Evidence rules

- Fresh dry-run results test plumbing only; they are not live SQL or financial-answer accuracy.
- Historical Member 2 results were read from source JSON files and were not rerun.
- Reference-result agreement is not independently verified financial-answer correctness because `answers_verified` is false.

## Member 1 — fresh offline artifact validation

| Metric | Result | Method |
| --- | --- | --- |
| Expected table coverage | {m1coverage} | Member1 schema artifact static validation |
| Documented columns | {m1columns} | Member1 schema artifact |

## Member 2 — historical real Gemini runs (separate from fresh offline work)

| Source file | Questions | Execution success | Reference-result agreement | First-attempt success | Avg retries | Avg latency seconds | Avg tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{historical_rows}

## Member 2 — fresh API-free dry plumbing

| Metric | Result | Method |
| --- | --- | --- |
| Questions | {m2questions} | ReplayLLM + NullExecutor |
| Execution success | {m2success} | Plumbing only; not database correctness |

## Member 3 — fresh retrieval benchmark

| Metric | Result | Denominator / method |
| --- | --- | --- |
| Table precision | {m3precision} | 46 retrieval cases |
| Table recall | {m3recall} | 46 retrieval cases |
| Table F1 | {m3f1} | 46 retrieval cases |
| Exact table set | {m3exact} | 46 retrieval cases |

## Integrated reference replay

| Metric | Result | Method |
| --- | --- | --- |
| Attempted / passed / skipped | {replayattempted} / {replaypassed} / {replayskipped} | Actual replay integration was not run without PostgreSQL credentials |
""".format(m1coverage=m1.get("expected_table_coverage","N/A"),m1columns=m1.get("documented_columns","N/A"),m2questions=m2dry.get("questions","N/A"),m2success=m2dry.get("execution_success_rate","N/A"),m3precision=m3.get("precision","N/A"),m3recall=m3.get("recall","N/A"),m3f1=m3.get("f1","N/A"),m3exact=m3.get("exact_match","N/A"),replayattempted=replay.get("attempted","N/A"),replaypassed=replay.get("passed","N/A"),replayskipped=replay.get("skipped","N/A"),historical_rows="\n".join(historical_lines) or "| No historical files found | N/A | N/A | N/A | N/A | N/A | N/A | N/A |")
    (target/"teacher_scorecard.md").write_text(scorecard,encoding="utf-8")
    (target/"evaluation_results.json").write_text(json.dumps(payload,indent=2,default=str),encoding="utf-8")
    (target/"run_manifest.json").write_text(json.dumps({"run_id":run_id,"components":[x.metadata.member for x in results],"metadata":metadata},indent=2,default=str),encoding="utf-8")
    return target


