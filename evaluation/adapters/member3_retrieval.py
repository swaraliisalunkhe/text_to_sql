from __future__ import annotations

import json, sys, time
from pathlib import Path
from evaluation.contracts import AdapterAvailability, AdapterMetadata, CaseResult, EvaluationAdapter, EvaluationContext, EvaluationResult, StageMetrics
from evaluation.metrics.retrieval_metrics import latency_summary, set_scores


class Member3RetrievalAdapter(EvaluationAdapter):
    metadata = AdapterMetadata("member3_retrieval", "member3", capabilities=("retrieval_benchmark", "latency", "categorical_metrics"))
    def _root(self, c: EvaluationContext) -> Path: return Path(c.repository_root) / "schema_retrieval"
    def availability(self, c: EvaluationContext) -> tuple[AdapterAvailability, str]:
        root = self._root(c); missing = [x for x in ("retriever.py", "data/eval_questions.json") if not (root/x).is_file()]
        return (AdapterAvailability.AVAILABLE, "") if not missing else (AdapterAvailability.NOT_AVAILABLE, "missing Member3 artifacts: " + ", ".join(missing))
    def evaluate(self, c: EvaluationContext) -> EvaluationResult:
        started=time.perf_counter(); a, reason=self.availability(c)
        if a != AdapterAvailability.AVAILABLE: return EvaluationResult(self.metadata,a,"skipped",diagnostics=[reason])
        root=self._root(c); data=json.loads((root/"data"/"eval_questions.json").read_text(encoding="utf-8")); questions=data.get("questions", data) if isinstance(data,dict) else data
        sys.path.insert(0,str(root.parent)); from schema_retrieval.retriever import retrieve
        cases=[]; table_scores=[]; rule_scores=[]; value_scores=[]; lats=[]; table_counts=[0,0,0]
        for i,q in enumerate(questions):
            question=q.get("question",q.get("text","")); t=time.perf_counter()
            try: got=retrieve(question); elapsed=(time.perf_counter()-t)*1000; lats.append(elapsed)
            except Exception as exc: cases.append(CaseResult(str(q.get("id",i)),"error",str(exc),"error")); continue
            predicted={x["name"] if isinstance(x,dict) else x for x in got.get("tables",got.get("selected_tables",[]))}
            gold=set(q.get("gold_tables",[])); table=set_scores(predicted,gold); table_scores.append(table)
            table_counts[0] += len(predicted & gold); table_counts[1] += len(predicted); table_counts[2] += len(gold)
            pred_rules={x["id"] if isinstance(x,dict) else x for x in got.get("rules",[])}; rules=set_scores(pred_rules,set(q.get("gold_rules",[]))); rule_scores.append(rules)
            expected={(x["table"],x["column"],x["canonical_value"]) for x in q.get("expected_value_entities",[])}
            actual={(x["table"],x["column"],x.get("canonical_value")) for x in got.get("value_hints",[])}
            value=set_scores(actual,expected) if expected else None
            if value: value_scores.append(value)
            evidence={"question":question,"table":table,"rule":rules,"difficulty":q.get("difficulty"),"question_type":q.get("question_type"),"split":q.get("split"),"selected_tables":len(predicted),"context_tokens_approx":len(json.dumps(got))/4}
            if value: evidence["value_entity"]=value
            cases.append(CaseResult(str(q.get("id",i)),"pass" if table["exact_match"] else "fail",evidence=evidence,duration_ms=elapsed))
        def aggregate(scores): return {k:sum(x[k] for x in scores)/len(scores) if scores else 0.0 for k in ("precision","recall","f1","exact_match","missing","unnecessary")}
        table_metrics=aggregate(table_scores)
        micro_precision=table_counts[0]/table_counts[1] if table_counts[1] else None; micro_recall=table_counts[0]/table_counts[2] if table_counts[2] else None
        table_metrics.update({"micro_precision":micro_precision,"micro_recall":micro_recall,"micro_f1":(2*micro_precision*micro_recall/(micro_precision+micro_recall)) if micro_precision is not None and micro_recall is not None and micro_precision+micro_recall else None})
        table_metrics.update(latency_summary(lats)); table_metrics["context_tokens_approximation_note"]="len(serialized_context)/4 is only an approximation; tokenizer output was not measured"
        rule_metrics=aggregate(rule_scores); value_metrics=aggregate(value_scores)
        categories={}
        for field in ("split","difficulty","question_type"):
            for value in sorted({str(x.evidence.get(field,"unknown")) for x in cases}):
                selected=[x.evidence["table"] for x in cases if str(x.evidence.get(field,"unknown"))==value]
                categories[f"{field}:{value}"]=aggregate(selected)
        return EvaluationResult(self.metadata,a,"completed",cases,[StageMetrics("retrieval_tables",table_metrics),StageMetrics("retrieval_rules",rule_metrics),StageMetrics("retrieval_value_entities",value_metrics),StageMetrics("retrieval_categories",categories)],diagnostics=["Benchmark labels are domain-authored and are not external independent validation."],duration_ms=(time.perf_counter()-started)*1000)


