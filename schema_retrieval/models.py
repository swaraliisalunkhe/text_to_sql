"""Pydantic schema models for retrieval data artifacts and output contract."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ColumnSpec(BaseModel):
    """Schema metadata for a single database column."""

    name: str
    type: str
    nullable: bool
    meaning: str
    unit: str | None = None
    gotchas: list[str] = Field(default_factory=list)
    is_key: bool = False


class TableContext(BaseModel):
    """Schema card for a database table."""

    name: str
    description: str
    columns: list[ColumnSpec]
    key_columns: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)


class JoinHint(BaseModel):
    """Directed or bidirectional join relationship between two tables."""

    from_table: str
    to_table: str
    on: str
    relationship: str
    notes: str = ""


class RuleSpec(BaseModel):
    """Business rule or metric formula snippet."""

    id: str
    category: str
    text: str
    trigger_keywords: list[str] = Field(min_length=1)
    related_tables: list[str] = Field(min_length=1)
    formula_template: str | None = None
    always_relevant_tables: list[str] = Field(default_factory=list)
    weight: float = Field(default=1.0, ge=0.0)


class ValueHint(BaseModel):
    """Resolved categorical value hint linking a question term to a column."""

    query_term: str
    matched_value: str
    table: str
    column: str
    canonical_value: str
    case_note: str = ""


class ExampleSpec(BaseModel):
    """Sample question with verified-executable reference SQL."""

    id: str
    difficulty: Literal["easy", "medium", "hard"]
    question: str
    sql: str
    tables_used: list[str] = Field(min_length=1)
    rules_applied: list[str] = Field(default_factory=list)
    row_count: int | None = None
    execution_verified: bool = False
    answers_verified: bool = False


class RetrievalDebug(BaseModel):
    """Diagnostics attached to every retrieve() response."""

    mode: str
    table_count: int
    rule_count: int
    example_count: int
    value_hint_count: int
    join_hint_count: int
    table_scores: dict[str, float] = Field(default_factory=dict)
    selected_tables_before_join: list[str] = Field(default_factory=list)
    bridge_tables_added: list[str] = Field(default_factory=list)
    intent_flags: list[str] = Field(default_factory=list)
    fallback_reason: str | None = None
    column_prune_enabled: bool = False
    normalized_question: str = ""
    low_weight_rules_dropped: int = 0


class RetrievalContext(BaseModel):
    """Public output contract returned by retrieve(question)."""

    question: str = Field(min_length=1)
    tables: list[TableContext]
    join_hints: list[JoinHint]
    rules: list[RuleSpec]
    value_hints: list[ValueHint]
    examples: list[ExampleSpec]
    confidence: float = Field(ge=0.0, le=1.0)
    debug: RetrievalDebug
    scores: dict[str, float] = Field(default_factory=dict)
