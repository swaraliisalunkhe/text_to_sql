from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class LLMResponse:
    text: str
    prompt_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Attempt:
    sql: str
    stage: str  # "validation" | "dry_run" | "execution" | "ok"
    error: str | None = None


@dataclass
class SQLResult:
    question: str
    success: bool = False
    sql: str | None = None
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    error: str | None = None
    attempts: list = field(default_factory=list)  # list[Attempt]
    llm_calls: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    retrieval: dict = field(default_factory=dict)

    @property
    def retries_used(self) -> int:
        return max(0, len(self.attempts) - 1)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["retries_used"] = self.retries_used
        return d
