from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class AdapterAvailability(str, Enum):
    AVAILABLE = "available"
    NOT_AVAILABLE = "not_available"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class AdapterMetadata:
    name: str
    member: str
    version: str = "unknown"
    capabilities: tuple[str, ...] = ()


@dataclass
class EvaluationContext:
    repository_root: str
    mode: str = "offline"
    config: dict[str, Any] = field(default_factory=dict)
    run_id: str = ""


@dataclass
class EvaluationCase:
    """Ground-truth-bearing case. Unverified cases are excluded from definitive semantic accuracy."""
    case_id: str
    member: str
    category: str
    question: str | None = None
    difficulty: str | None = None
    dataset_split: str | None = None
    gold_tables: list[str] = field(default_factory=list)
    gold_columns: list[str] = field(default_factory=list)
    gold_rules: list[str] = field(default_factory=list)
    expected_value_entities: list[dict[str, Any]] = field(default_factory=list)
    reference_sql: str | None = None
    reference_execution_verified: bool = False
    answers_verified: bool = False
    expected_answer: Any = None
    answerability: bool | None = None
    ordering_policy: str = "unordered"
    column_policy: str = "strict"
    absolute_tolerance: float = 1e-6
    relative_tolerance: float = 0.0
    verification_status: str = "draft"
    verification_source: str | None = None


@dataclass
class FailureRecord:
    failure_id: str
    case_id: str
    member: str
    module: str
    pipeline_stage: str
    severity: str
    evidence: dict[str, Any]
    root_cause: str = "hypothesis requiring investigation"
    recommended_fix: str = "Review the recorded evidence."
    confidence_in_diagnosis: str = "low"


@dataclass
class SourceManifest:
    source: str
    revision: str
    content_hash: str | None = None
    availability: str = "available"


@dataclass
class CaseResult:
    case_id: str
    status: str
    message: str = ""
    severity: str = "info"
    evidence: dict[str, Any] = field(default_factory=dict)
    duration_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StageMetrics:
    name: str
    values: dict[str, float | int | str | None]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvaluationResult:
    metadata: AdapterMetadata
    availability: AdapterAvailability
    status: str
    cases: list[CaseResult] = field(default_factory=list)
    metrics: list[StageMetrics] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    duration_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "metadata": asdict(self.metadata), "availability": self.availability.value,
            "status": self.status, "cases": [c.to_dict() for c in self.cases],
            "metrics": [m.to_dict() for m in self.metrics], "diagnostics": self.diagnostics,
            "duration_ms": self.duration_ms,
        }


class EvaluationAdapter(ABC):
    """Permanent boundary between the runner and each member's implementation."""
    metadata: AdapterMetadata

    @abstractmethod
    def availability(self, context: EvaluationContext) -> tuple[AdapterAvailability, str]: ...

    @abstractmethod
    def evaluate(self, context: EvaluationContext) -> EvaluationResult: ...


