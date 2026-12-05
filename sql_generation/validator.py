import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

FORBIDDEN = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.Merge,
    exp.Command,
)


@dataclass
class ValidationResult:
    ok: bool
    error: str | None = None


def extract_sql(text: str) -> str:
    """Pull SQL out of an LLM reply (handles ```sql fences)."""
    m = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    sql = m.group(1) if m else text
    return sql.strip().rstrip(";").strip()


def validate_sql(sql: str, dialect: str = "postgres") -> ValidationResult:
    """Static checks: parses, single statement, read-only."""
    if not sql:
        return ValidationResult(False, "Empty SQL was generated.")
    try:
        stmts = [s for s in sqlglot.parse(sql, read=dialect) if s is not None]
    except sqlglot.errors.ParseError as e:
        return ValidationResult(False, f"SQL syntax error: {e}")
    if len(stmts) != 1:
        return ValidationResult(False, "Exactly one SQL statement is allowed.")
    root = stmts[0]
    if not isinstance(root, (exp.Select, exp.Union, exp.Subquery)):
        return ValidationResult(False, "Only SELECT queries are allowed.")
    if any(root.find(t) for t in FORBIDDEN):
        return ValidationResult(False, "Query contains a data-modifying statement.")
    return ValidationResult(True)
