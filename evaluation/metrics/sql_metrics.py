from __future__ import annotations

import re
from collections import Counter

FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|grant|revoke|truncate|copy|call|do)\b", re.I)


def sql_is_read_only(sql: str) -> tuple[bool, str]:
    cleaned = re.sub(r"--.*?$|/\*.*?\*/", "", sql, flags=re.M | re.S).strip()
    if not cleaned:
        return False, "empty SQL"
    if ";" in cleaned.rstrip(";"):
        return False, "multiple statements are not permitted"
    if not re.match(r"^(select|with)\b", cleaned, re.I) or FORBIDDEN.search(cleaned):
        return False, "only read-only SELECT/CTE queries are permitted"
    return True, ""


def answerability_scores(pairs: list[tuple[bool, bool]]) -> dict[str, float | int]:
    tp = sum(p and g for p, g in pairs); fp = sum(p and not g for p, g in pairs)
    fn = sum(not p and g for p, g in pairs); tn = sum(not p and not g for p, g in pairs)
    precision = tp/(tp+fp) if tp+fp else 0.0; recall = tp/(tp+fn) if tp+fn else 0.0
    return {"tp":tp,"fp":fp,"fn":fn,"tn":tn,"precision":precision,"recall":recall,
            "f1": 2*precision*recall/(precision+recall) if precision+recall else 0.0,
            "specificity":tn/(tn+fp) if tn+fp else 0.0,
            "accuracy":(tp+tn)/len(pairs) if pairs else 0.0}


def semantic_rows_equal(actual: list[tuple], expected: list[tuple], *, order_sensitive: bool = False,
                        numeric_tolerance: float = 1e-6) -> bool:
    def equal(a: object, b: object) -> bool:
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return abs(a - b) <= numeric_tolerance
        return a == b
    def rows_equal(left: tuple, right: tuple) -> bool:
        return len(left) == len(right) and all(equal(a, b) for a, b in zip(left, right))
    if len(actual) != len(expected): return False
    if order_sensitive: return all(rows_equal(a, b) for a, b in zip(actual, expected))
    remaining = list(expected)
    for row in actual:
        for i, candidate in enumerate(remaining):
            if rows_equal(row, candidate): remaining.pop(i); break
        else: return False
    return not remaining


