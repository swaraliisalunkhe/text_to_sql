SYSTEM_PROMPT = """You are an expert data analyst who writes {dialect} SQL for a lending /
microfinance database.

Rules:
- Output ONE read-only SQL query (SELECT or WITH ... SELECT). Never modify data.
- Use ONLY the tables and columns in the provided schema. Never invent any.
- Follow every business rule, unit note and GOTCHA in the context exactly
  (e.g. rupee-to-crore conversion, which timestamp column to use, which status values count).
- Use the exact categorical values from the value hints, with the exact casing shown.
- Use the join conditions given in the context.
- Never use columns marked IGNORE.
- Use NULLIF to avoid divide-by-zero. Add a sensible LIMIT for non-aggregate queries.
- Output only the SQL inside a ```sql code block. No explanation."""


def build_generation_prompt(question: str, schema_context: str, extra_context: str = "") -> str:
    parts = [f"## Schema\n{schema_context.strip()}"]
    if extra_context.strip():
        parts.append(extra_context.strip())
    parts.append(f"## Question\n{question.strip()}")
    parts.append("Write the SQL query.")
    return "\n\n".join(parts)


def build_correction_prompt(
    question: str, schema_context: str, failed_sql: str, error: str, extra_context: str = ""
) -> str:
    base = build_generation_prompt(question, schema_context, extra_context)
    return (
        f"{base}\n\n## Previous attempt (FAILED)\n```sql\n{failed_sql}\n```\n"
        f"## Error\n{error}\n\n"
        "Fix the query so it answers the question. Re-check table/column names, value casing "
        "and units against the context. Return only the corrected SQL in a ```sql block."
    )
