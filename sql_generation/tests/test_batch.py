import json

from sql_generation import run_batch
from sql_generation.run_batch import rows_match


def test_rows_match_is_order_and_float_tolerant():
    assert rows_match([[1, 2.00001], [3, 4]], [[3, 4], [1, 2.0]])
    assert not rows_match([[1]], [[2]])


def test_dry_batch_writes_results(tmp_path):
    out = tmp_path / "res.json"
    run_batch.main(["--dry", "--split", "sample", "--limit", "4", "--out", str(out)])
    data = json.loads(out.read_text())
    assert data["dry_run"] is True and data["summary"]["questions"] == 4
    assert data["summary"]["execution_success_rate"] == 1.0
    row = data["results"][0]
    for key in (
        "success",
        "retries_used",
        "failed_stages",
        "prompt_tokens",
        "latency_s",
        "retrieval_mode",
        "tables_retrieved",
        "gold_tables",
        "table_recall",
    ):
        assert key in row
    assert out.with_suffix(".md").exists()


def test_rows_match_grader_tolerance():
    assert rows_match([["a", 10.04]], [["a", 10.0]])  # within +/-0.1
    assert not rows_match([["a", 10.3]], [["a", 10.0]])  # outside tolerance
    assert not rows_match([["a", 1]], [["b", 1]])  # text must match exactly
    assert rows_match([[1, "x"], [2, "y"]], [[2, "y"], [1, "x"]])  # order ignored
    assert not rows_match([[1]], [[1], [1]])


def test_baseline_text_and_dry_run(tmp_path):
    from sql_generation.baseline import brief_text, raw_schema_text

    schema = raw_schema_text()
    assert "Table group_loans(" in schema and "Table staff_attendance(" in schema
    brief = brief_text()
    assert "Paid out:" in brief and "35.200" not in brief and "Password" not in brief

    out = tmp_path / "base.json"
    run_batch.main(["--dry", "--baseline", "--limit", "3", "--out", str(out)])
    data = json.loads(out.read_text())
    assert data["results"][0]["retrieval_mode"] == "baseline_schema_plus_brief"


def test_batch_survives_llm_errors_and_saves_progress(tmp_path, monkeypatch):
    calls = {"n": 0}
    real = run_batch.answer_question

    def flaky(question, engine, **kw):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return real(question, engine, **kw)

    monkeypatch.setattr(run_batch, "answer_question", flaky)
    out = tmp_path / "r.json"
    run_batch.main(["--dry", "--split", "sample", "--limit", "3", "--out", str(out)])
    data = json.loads(out.read_text())
    rows = data["results"]
    assert len(rows) == 3
    assert rows[1]["success"] is False and rows[1]["failed_stages"] == ["runtime_error"]
    assert rows[0]["success"] and rows[2]["success"]


def test_resume_reruns_only_failed_questions(tmp_path, monkeypatch):
    out = tmp_path / "r.json"
    real = run_batch.answer_question
    state = {"calls": 0, "fail_second": True}

    def flaky(question, engine, **kw):
        state["calls"] += 1
        if state["fail_second"] and state["calls"] == 2:
            raise RuntimeError("db hiccup")
        return real(question, engine, **kw)

    monkeypatch.setattr(run_batch, "answer_question", flaky)
    args = ["--dry", "--split", "sample", "--limit", "3", "--out", str(out)]
    run_batch.main(args)
    assert json.loads(out.read_text())["summary"]["execution_success_rate"] < 1

    state.update(calls=0, fail_second=False)
    run_batch.main([*args, "--resume"])
    assert state["calls"] == 1  # only the failed question re-ran
    data = json.loads(out.read_text())
    assert data["summary"]["execution_success_rate"] == 1.0
    assert [r["id"] for r in data["results"]] == ["q_01", "q_02", "q_03"]
    assert data["results"][1]["latency_s"] >= 0


def test_own_reference_example_is_hidden_by_default():
    from schema_retrieval import retrieve

    q = "How many group loans were paid out in June 2026?"
    assert any(e["question"] == q for e in retrieve(q)["examples"])  # the leak
    hidden = run_batch.without_own_example(retrieve)(q)
    assert all(e["question"] != q for e in hidden["examples"])
    assert hidden["examples"]  # others remain


def test_batch_records_own_example_flag_and_median(tmp_path):
    out = tmp_path / "r.json"
    run_batch.main(["--dry", "--limit", "2", "--out", str(out)])
    data = json.loads(out.read_text())
    assert data["own_example_excluded"] is True
    assert "median_latency_s" in data["summary"]
    run_batch.main(["--dry", "--limit", "2", "--keep-own-example", "--out", str(out)])
    assert json.loads(out.read_text())["own_example_excluded"] is False
    assert "WARNING" in out.with_suffix(".md").read_text()
