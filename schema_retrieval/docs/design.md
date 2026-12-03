# Schema Retrieval Design & Integration Guide

## 1. Architecture Overview

`schema_retrieval` converts a natural-language question into a self-contained, recall-first PostgreSQL schema slice without touching the database or calling an LLM during core retrieval:

1. **Question Normalization** ([`selector.py`](../selector.py)): Lowercases text, converts `%` to `pct`, cleans punctuation, expands hyphenated compounds (e.g., `top-up` → `top`, `up`, `topup`), applies conservative plural/past-tense stemming while protecting short domain codes (`WIP`, `GRT`, `NTB`, `RPT`, `GRD`, `JLG`, `IND`, `DPD`, `MTD`), and detects month/year/period signals.
2. **Weighted Glossary Scoring** ([`glossary.json`](../data/glossary.json)): Scores all 7 tables from curated domain terms and phrases, deduplicating by stemmed canonical concept so singular/plural variants cannot double-count. Includes a deterministic Damerau-Levenshtein edit-distance-1 fallback on unmatched tokens of length >= 5 (excluding English stopwords) to tolerate 1-letter typos.
3. **Case-Aware Value Linking** ([`value_lookup.py`](../value_lookup.py), [`value_index.json`](../data/value_index.json)): Matches categorical values (zones, clusters, states, tiers, schemes, products, segments, staff positions, stage/status/attendance codes) including 1-edit typo fallback, boosts matching tables, and attaches exact per-table casing (`DECCAN` vs `Deccan`) in `value_hints`.
4. **Intent Detection**: Identifies `cross_loan_type`, `group_only`, `individual_only`, `geo_aggregation`, `target_achievement`, `overdue_intent`, `attendance_intent`, `money_unit`, and `period_filter`. Ensures both `group_loans` and `individual_loans` are included for cross-loan queries, prevents generic loan words from pulling in the opposite loan table when loan type is explicit, and pulls in `outlets` for geographic breakdowns.
5. **Join-Path Expansion** ([`join_graph.py`](../join_graph.py), [`join_graph.json`](../data/join_graph.json)): Runs deterministic BFS across declared logical edges to add bridge tables (e.g., adding `staff` when joining `staff_attendance` to `outlets`). Parallel loan tables (`group_loans` + `individual_loans` alone) are not bridged via `outlets` because they combine via `UNION ALL`. Returned `join_hints` are filtered strictly to edges inside the final table set.
6. **Rule & Example Selection**: Includes rules matching trigger keywords, selected tables, or mandatory domain safety rules (currency unit conversion whenever money/payout/target/portfolio appears; event-timestamp rule whenever a period/month is mentioned with loan tables). Selects top `3` few-shot examples by table Jaccard + keyword overlap + rule overlap.
7. **Confidence Scoring & Safety Fallback**: Computes `confidence = 0.65 * min(1, top_score / 6.0) + 0.35 * min(1, margin_over_unselected / 4.0)`. Note that margin is measured between the **lowest selected table** and the **best unselected table**, so legitimate multi-table ties (e.g. `group_loans` + `individual_loans`) do not trigger false fallbacks. If no table matched or `top_score < 2.0` or `confidence < 0.45`, returns all 7 tables and all rules (`debug.mode = "fallback_full_schema"`).
8. **Column Handling**: Returns all columns by default (`column_prune=False`, keeping `individual_loans.summary_status` clearly flagged `IGNORE`). Optional `SelectorConfig(column_prune=True)` retains keys, join columns, dates/timestamps, statuses, amounts, and question-mentioned columns.
9. **Optional LLM Fallback** ([`llm_fallback.py`](../llm_fallback.py)): Disabled by default (`enabled=False`), separate from `retrieve()`. Only when explicitly enabled and `GEMINI_API_KEY` is present in env/`.env`, sends schema card descriptions and column names (never DB data) to Gemini for table suggestions.

## 2. How to Extend `data/glossary.json`

Add entries to `terms` in [`glossary.json`](../data/glossary.json) keeping alphabetical or section grouping and deterministic formatting:

```json
{
  "phrase": "sanction",
  "tables": {
    "individual_loans": 3.4
  }
}
```

Guidelines:
- Prefer singular/base phrases (`"disbursal"`, `"zonal head"`); multi-word and single-word stemming handles plurals automatically.
- Set `"case_sensitive": true` for short acronyms that collide with common English words (e.g. `"GO"`, `"OH"`, `"DONE"`, `"PR"`, `"HD"`).
- Re-run `python eval/run_eval.py` and `pytest` after every glossary change to confirm no regression in recall or precision.

## 3. Limitations

- **Self-written evaluation benchmark**: The 46 questions in `data/eval_questions.json` were authored from the domain specification, so measured recall (`100.0%` sample, `100.0%` dev, `98.2%` held-out) is optimistic relative to the 19 unseen grading questions.
- **Unseen phrasing gaps**: Novel vocabulary not yet in `glossary.json` (e.g. `"absenteeism"` in held-out `q_45`) can still miss a table if no other signal matches.
- **Heuristic rule pruning**: Rule filtering relies on trigger keywords and table anchors, which can omit a secondary rule (e.g., `rule_stage_workflows` on held-out `q_40`) when only column names like `ready_at` appear.

---

## 4. Integration Guide for Member 2 (SQL Generator / Gemini)

Call `retrieve(question)` once per user query and format its returned dictionary directly into the LLM prompt:

```python
from schema_retrieval import retrieve


def build_sql_prompt(question: str) -> str:
    ctx = retrieve(question)
    sections: list[str] = [f"Question: {ctx['question']}", "", "### Tables & Columns"]

    for table in ctx["tables"]:
        cols_desc = []
        for col in table["columns"]:
            extras = []
            if col.get("unit"):
                extras.append(f"unit={col['unit']}")
            if col.get("gotchas"):
                extras.append("GOTCHA: " + "; ".join(col["gotchas"]))
            suffix = f" [{' | '.join(extras)}]" if extras else ""
            cols_desc.append(f"  - {col['name']} ({col['type']}): {col['meaning']}{suffix}")
        sections.append(f"Table `{table['name']}` — {table['description']}")
        sections.extend(cols_desc)

    if ctx["join_hints"]:
        sections.append("\n### Allowed Joins")
        for jh in ctx["join_hints"]:
            sections.append(f"- {jh['on']} ({jh['relationship']}) -- {jh['notes']}")

    if ctx["value_hints"]:
        sections.append("\n### Exact Value Casing Hints")
        for vh in ctx["value_hints"]:
            sections.append(
                f"- '{vh['query_term']}' -> {vh['table']}.{vh['column']} = '{vh['canonical_value']}' ({vh['case_note']})"
            )

    if ctx["rules"]:
        sections.append("\n### Mandatory Business Rules & Formulas")
        for rule in ctx["rules"]:
            formula = (
                f" | Template: `{rule['formula_template']}`" if rule.get("formula_template") else ""
            )
            sections.append(f"- [{rule['id']}] {rule['text']}{formula}")

    if ctx["examples"]:
        sections.append("\n### Similar Verified SQL Examples")
        for ex in ctx["examples"]:
            sections.append(f"Q: {ex['question']}\n```sql\n{ex['sql']}\n```")

    return "\n".join(sections)
```

Tips for Member 2:
- Always pass `ctx["value_hints"]` verbatim so Gemini uses `'DECCAN'` on `individual_loans.zone` and `'Deccan'` on `outlets.zone_name` / `group_loans.zone_name`.
- Inspect `ctx["debug"]["mode"]`: if `"fallback_full_schema"`, all 7 tables were returned because confidence was low.
- Never parse `summary_status` as valid status — schema cards mark it `IGNORE`.

## 5. Integration Note for Member 4 (Evaluation & Verification)

Use [`data/eval_questions.json`](../data/eval_questions.json) as a shared regression suite for end-to-end text-to-SQL testing:
- **10 `sample` questions** (`is_sample: true`) already have execution-verified PostgreSQL SQL queries in [`data/examples.json`](../data/examples.json) (mapped 1:1 by question text), though `answers_verified` is `false`.
- **36 `dev` + `held_out` questions** (`is_sample: false`) include `gold_tables`, `gold_rules`, `question_type`, `difficulty`, and `expected_value_entities`. You can run end-to-end SQL generation on `held_out` to test unseen phrasings, typos, and cross-table joins while comparing execution rates and `eval/results.json` retrieval diagnostics.
