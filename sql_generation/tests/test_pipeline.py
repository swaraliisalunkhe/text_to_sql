from sql_generation.engine import TextToSQLEngine
from sql_generation.models import LLMResponse
from sql_generation.pipeline import answer_question


def _ctx(mode="scored_retrieval", confidence=0.9, tables=("group_loans",)):
    return {
        "question": "q",
        "tables": [
            {"name": t, "description": "d", "columns": [], "key_columns": [], "keywords": []}
            for t in tables
        ],
        "join_hints": [],
        "rules": [],
        "value_hints": [],
        "examples": [],
        "confidence": confidence,
        "debug": {"mode": mode},
    }


class SeqLLM:
    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def generate(self, system, prompt):
        self.prompts.append(prompt)
        return LLMResponse(self.replies.pop(0), 10, 5)


class FlakyExec:
    """Fails any SQL mentioning 'bad_col'."""

    def dry_run(self, sql):
        from sql_generation.executor import SQLExecutionError

        if "bad_col" in sql:
            raise SQLExecutionError('column "bad_col" does not exist')

    def execute(self, sql, max_rows=1000):
        return ["n"], [[1]]


def test_no_escalation_when_first_round_succeeds():
    llm = SeqLLM(["SELECT 1 AS n"])
    eng = TextToSQLEngine(llm, FlakyExec(), max_retries=1)
    res = answer_question(
        "q",
        eng,
        retrieve_fn=lambda q: _ctx(),
        full_schema_fn=lambda q: (_ for _ in ()).throw(AssertionError),
    )
    assert res.success and res.retrieval["escalated"] is False


def test_escalates_to_full_schema_and_merges_costs():
    llm = SeqLLM(["SELECT bad_col FROM t", "SELECT bad_col FROM t", "SELECT 1 AS n"])
    eng = TextToSQLEngine(llm, FlakyExec(), max_retries=1)
    full = _ctx("baseline_full_schema", 1.0, tables=("a", "b", "c"))
    res = answer_question("q", eng, retrieve_fn=lambda q: _ctx(), full_schema_fn=lambda q: full)
    assert res.success
    assert res.retrieval["escalated"] is True and len(res.retrieval["tables"]) == 3
    assert res.retrieval["first_round_tables"] == ["group_loans"]
    assert res.llm_calls == 3 and res.prompt_tokens == 30
    assert len(res.attempts) == 3 and res.retries_used == 2


def test_no_escalation_if_already_full_schema_or_disabled():
    for kwargs, ctx in [
        ({}, _ctx("fallback_full_schema", 0.2)),
        ({"escalate_to_full_schema": False}, _ctx()),
    ]:
        llm = SeqLLM(["SELECT bad_col"] * 2)
        eng = TextToSQLEngine(llm, FlakyExec(), max_retries=1)
        res = answer_question(
            "q",
            eng,
            retrieve_fn=lambda q, c=ctx: c,
            full_schema_fn=lambda q: (_ for _ in ()).throw(AssertionError),
            **kwargs,
        )
        assert not res.success and res.retrieval["escalated"] is False


def test_low_confidence_flag():
    eng = TextToSQLEngine(SeqLLM(["SELECT 1 AS n"]), FlakyExec())
    res = answer_question("q", eng, retrieve_fn=lambda q: _ctx(confidence=0.3))
    assert res.retrieval["low_confidence"] is True
