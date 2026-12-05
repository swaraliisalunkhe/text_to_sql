"""Turn schema_retrieval.retrieve() output into prompt text."""


def format_schema(ctx: dict) -> str:
    lines = []
    for t in ctx["tables"]:
        lines.append(f"Table `{t['name']}` - {t['description']}")
        for c in t["columns"]:
            extras = []
            if c.get("unit"):
                extras.append(f"unit={c['unit']}")
            if c.get("gotchas"):
                extras.append("GOTCHA: " + "; ".join(c["gotchas"]))
            suffix = f" [{' | '.join(extras)}]" if extras else ""
            lines.append(f"  - {c['name']} ({c['type']}): {c['meaning']}{suffix}")
    if ctx["join_hints"]:
        lines.append("\nJoins:")
        lines += [
            f"  - {j['on']} ({j['relationship']}). {j.get('notes', '')}".rstrip()
            for j in ctx["join_hints"]
        ]
    return "\n".join(lines)


def format_extras(ctx: dict, max_examples: int = 3) -> str:
    out = []
    if ctx["rules"]:
        out.append("## Business rules")
        for r in ctx["rules"]:
            out.append(f"- [{r['id']}] {r['text']}")
            if r.get("formula_template"):
                out.append(f"  formula: {r['formula_template']}")
    if ctx["value_hints"]:
        out.append("\n## Value hints (use these exact values)")
        for v in ctx["value_hints"]:
            out.append(
                f"- '{v['query_term']}' -> {v['table']}.{v['column']} = "
                f"'{v['canonical_value']}'. {v.get('case_note', '')}".rstrip()
            )
    if ctx["examples"]:
        out.append("\n## Reference examples (verified to execute)")
        for e in ctx["examples"][:max_examples]:
            out.append(f"Q: {e['question']}\n```sql\n{e['sql']}\n```")
    return "\n".join(out)
