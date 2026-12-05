import time

from .executor import Executor, SQLExecutionError
from .llm_client import LLMClient
from .models import Attempt, SQLResult
from .prompts import SYSTEM_PROMPT, build_correction_prompt, build_generation_prompt
from .validator import extract_sql, validate_sql


class TextToSQLEngine:
    """Question + schema context -> validated, executed SQL, with an
    error-feedback loop that asks Gemini to repair failed queries."""

    def __init__(
        self,
        llm: LLMClient,
        executor: Executor,
        dialect: str = "postgres",
        max_retries: int = 3,
        max_rows: int = 1000,
    ):
        self.llm, self.executor = llm, executor
        self.dialect, self.max_retries, self.max_rows = dialect, max_retries, max_rows
        self.system = SYSTEM_PROMPT.format(dialect=dialect)

    def _ask(self, prompt: str, result: SQLResult) -> str:
        resp = self.llm.generate(self.system, prompt)
        result.llm_calls += 1
        result.prompt_tokens += resp.prompt_tokens
        result.output_tokens += resp.output_tokens
        return extract_sql(resp.text)

    def run(self, question: str, schema_context: str, extra_context: str = "") -> SQLResult:
        t0 = time.perf_counter()
        result = SQLResult(question=question)
        prompt = build_generation_prompt(question, schema_context, extra_context)

        for _ in range(self.max_retries + 1):
            sql = self._ask(prompt, result)
            result.sql = sql

            error, stage = None, "ok"
            v = validate_sql(sql, self.dialect)
            if not v.ok:
                error, stage = v.error, "validation"
            else:
                try:
                    self.executor.dry_run(sql)
                except SQLExecutionError as e:
                    error, stage = str(e), "dry_run"
            if error is None:
                try:
                    result.columns, result.rows = self.executor.execute(sql, self.max_rows)
                except SQLExecutionError as e:
                    error, stage = str(e), "execution"

            result.attempts.append(Attempt(sql=sql, stage=stage, error=error))
            if error is None:
                result.success = True
                break
            prompt = build_correction_prompt(question, schema_context, sql, error, extra_context)

        if not result.success:
            result.error = result.attempts[-1].error
        result.latency_s = time.perf_counter() - t0
        return result
