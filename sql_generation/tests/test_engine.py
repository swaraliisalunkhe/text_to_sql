from sql_generation.engine import TextToSQLEngine
from sql_generation.executor import SQLiteExecutor
from sql_generation.models import LLMResponse
from sql_generation.validator import extract_sql, validate_sql


class FakeLLM:
    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def generate(self, system, prompt):
        self.prompts.append(prompt)
        return LLMResponse(self.replies.pop(0), 10, 5)


def make_db(tmp_path):
    import sqlite3

    p = str(tmp_path / "t.db")
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE financials(company TEXT, fiscal_year INT, value REAL)")
    c.execute("INSERT INTO financials VALUES ('AAPL', 2023, 383.0)")
    c.commit()
    return p


def test_extract_and_validate():
    assert extract_sql("```sql\nSELECT 1;\n```") == "SELECT 1"
    assert not validate_sql("DROP TABLE x").ok
    assert not validate_sql("SELECT 1; SELECT 2").ok
    assert validate_sql("WITH a AS (SELECT 1 x) SELECT x FROM a").ok


def test_self_correction(tmp_path):
    llm = FakeLLM(
        [
            "```sql\nSELECT revenue FROM financials\n```",
            "```sql\nSELECT value FROM financials WHERE fiscal_year = 2023\n```",
        ]
    )
    eng = TextToSQLEngine(llm, SQLiteExecutor(make_db(tmp_path)), dialect="sqlite")
    r = eng.run("revenue 2023?", "financials(company, fiscal_year, value)")
    assert r.success and r.rows == [[383.0]]
    assert r.retries_used == 1 and r.attempts[0].stage == "dry_run"
    assert "no such column" in llm.prompts[1]  # error fed back to LLM
    assert r.llm_calls == 2 and r.prompt_tokens == 20


def test_gives_up_and_blocks_writes(tmp_path):
    llm = FakeLLM(["DROP TABLE financials"] * 4)
    eng = TextToSQLEngine(llm, SQLiteExecutor(make_db(tmp_path)), dialect="sqlite")
    r = eng.run("x", "financials(...)")
    assert not r.success and len(r.attempts) == 4 and r.error


def test_pipeline_with_real_retriever():
    from sql_generation.pipeline import answer_question

    class FakeExec:
        def dry_run(self, sql):
            pass

        def execute(self, sql, max_rows=1000):
            return ["n"], [[42]]

    llm = FakeLLM(["```sql\nSELECT COUNT(*) AS n FROM group_loans\n```"])
    eng = TextToSQLEngine(llm, FakeExec(), dialect="postgres")
    r = answer_question("How many group loans were paid out in June 2026?", eng)
    assert r.success and r.rows == [[42]]
    assert "group_loans" in r.retrieval["tables"]
    assert "## Business rules" in llm.prompts[0] and "Table `group_loans`" in llm.prompts[0]
