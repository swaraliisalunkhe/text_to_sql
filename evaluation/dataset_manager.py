"""Dataset provenance and conservative ground-truth verification workflow."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

VERIFICATION_STAGES = (
    "draft", "reference_sql_prepared", "reference_sql_validated", "reference_result_generated",
    "business_logic_checked", "independently_reviewed", "verified", "approved_for_benchmark",
)

def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def load_retrieval_cases(path: str | Path) -> list[dict[str, Any]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return payload["questions"] if isinstance(payload, dict) else payload

def verified_semantic_cases(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Only independently answer-verified cases may enter definitive semantic metrics."""
    return [case for case in cases if case.get("answers_verified") is True]

def reference_agreement_cases(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [case for case in cases if case.get("reference_execution_verified") is True and not case.get("answers_verified")]
