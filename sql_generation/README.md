# SQL Generation (`sql_generation`) - Member 2

Turns a natural-language question into **validated, executed PostgreSQL** using Gemini, on top of
Member 3's `schema_retrieval`. If a query fails, the error is fed back to Gemini and it retries.

## Pipeline

```
question
  -> schema_retrieval.retrieve(question)           (Member 3: tables, joins, rules, value hints, examples)
  -> context.py  format_schema() + format_extras() (dict -> prompt text)
  -> engine.TextToSQLEngine.run():
        1. Gemini writes SQL
        2. validator: single read-only statement, parses as Postgres      (stage "validation")
        3. EXPLAIN dry run: bad columns/tables caught before running      (stage "dry_run")
        4. execute read-only (30s timeout, row cap)                       (stage "execution")
        5. on any failure -> prompt = question + context + failed SQL + exact error -> retry (max 3)
  -> pipeline.answer_question(): if all retries fail and retrieval was NOT the full schema,
        retry once with all 7 tables (SelectorConfig(use_baseline=True)).
  -> SQLResult
```

## Setup

From the repo root:

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r schema_retrieval/requirements.txt -r sql_generation/requirements.txt
echo "GEMINI_API_KEY=your_key" > .env                   # .env is git-ignored
cp schema_retrieval/.env.example schema_retrieval/.env  # fill in DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
pytest sql_generation                                   # offline, no keys needed
```

## Usage

```python
from dotenv import load_dotenv
from sql_generation import TextToSQLEngine, answer_question
from sql_generation.executor import PostgresExecutor
from sql_generation.llm_client import GeminiClient

load_dotenv()
executor = PostgresExecutor()
engine = TextToSQLEngine(GeminiClient(), executor, dialect="postgres")
res = answer_question("How many group loans were paid out in June 2026?", engine)
print(res.success, res.sql, res.rows, res.retries_used)
executor.close()
```

CLI: `python -m sql_generation.demo "your question"`

Batch evaluation over the 46 shared questions (writes `sql_generation/eval/results.json` + `.md`):

```bash
python -m sql_generation.run_batch --baseline             # schema + brief only, NO retrieval (measure first)
python -m sql_generation.run_batch --dry                  # plumbing test, no keys
python -m sql_generation.run_batch --split sample --limit 5
python -m sql_generation.run_batch --rpm 3                # all 46; free Gemini tier allows ~5 calls/min per model
python -m sql_generation.run_batch --no-escalate          # ablation: disable full-schema escalation
python -m sql_generation.run_batch --rpm 3 --resume       # keep already-successful questions, re-run only failed ones
```

## Baseline vs full pipeline

The project brief asks teams to measure a baseline first: the raw schema plus the brief in the prompt.
`--baseline` does exactly that (`baseline.py`: `schema_retrieval/inputs/schema_columns.csv` +
`data/brief.txt`, no rules/value hints/examples). Run it, save the output
(`--out sql_generation/eval/baseline.json`), then run the normal pipeline and compare. The difference is
what Member 3's retrieval adds. `data/brief.txt` deliberately contains no credentials.

## Why own-example hiding matters

Member 3's retriever puts verified reference SQL into the prompt as few-shot examples, and for the 10
`sample` questions that includes the question's *own* answer. Scoring those with the answer in the prompt
inflates the result. `run_batch` therefore hides a question's own example by default
(`--keep-own-example` turns that off, and the report then carries a WARNING). `dev` and `held_out`
questions never had this leak, but they have no reference results, so only execution success can be
measured on them.

## How results are compared

`rows_match` follows the stated grading rule: row order ignored, numeric cells may differ by +/-0.1,
text must match exactly. Only the 10 sample questions have reference SQL, so `reference_match_rate`
covers those. The graders hold 19 hidden questions; targets are 100% easy, >=85% medium, >=65% hard,
>=80% overall.

## `SQLResult` fields (use `result.to_dict()`)

| Field | Meaning |
| --- | --- |
| `question`, `sql`, `success`, `error` | Final SQL and outcome (`error` = last failure if unsuccessful) |
| `columns`, `rows` | Query output (capped at 1000 rows) |
| `attempts` | List of `{sql, stage, error}`; `stage` is `validation` / `dry_run` / `execution` / `ok` |
| `retries_used` | `len(attempts) - 1` (includes the escalation round) |
| `llm_calls`, `prompt_tokens`, `output_tokens` | Cost inputs (summed across all rounds) |
| `latency_s` | Total wall time for generation + validation + execution + retries |
| `retrieval` | `{mode, confidence, low_confidence, tables, escalated, first_round_tables?}` |

## For Member 4 (evaluation / frontend)

- **Frontend:** call `answer_question(q, engine).to_dict()`; show `sql`, `columns`/`rows`, `attempts`
  (to explain corrections), and `retrieval.tables`.
- **Evaluation:** `eval/results.json` has one row per question with `success`, `failed_stages`
  (error category: validation = syntax/safety, dry_run = schema/column errors, execution = runtime),
  `retries_used`, tokens, latency, `retrieval_mode`, `tables_retrieved` vs `gold_tables`
  (`table_recall`), and `result_matches_reference` (compared with verified SQL in
  `schema_retrieval/data/examples.json`, sample questions only).
- `summary` gives execution success rate, first-try rate, recovered-by-correction count, escalations,
  average retries/tokens/latency, and breakdowns by split and difficulty.
- **Financial correctness is NOT measured here.** Execution success only means the SQL ran;
  `answers_verified` is false in Member 3's data, so row matching on the 10 sample questions is the
  only correctness signal. Member 4 should add gold answers for the rest.

## Files

`engine.py` (loop) - `pipeline.py` (retrieve + escalate) - `context.py` (prompt formatting) -
`prompts.py` - `llm_client.py` (Gemini + retry/backoff on 429/5xx) - `validator.py` (sqlglot) -
`executor.py` (Postgres via `schema_retrieval/db.py`; SQLite for tests) - `models.py` -
`run_batch.py` - `demo.py` - `tests/`

## Known limitations

- Not validated against live Gemini/Postgres by the author of this package at build time: first real
  run may need small config fixes (model name, SSL).
- The Postgres executor reconnects automatically (once per call) if the connection dies while idle,
  e.g. during a long Gemini rate-limit wait. Bad SQL and statement timeouts are not treated as lost connections.
- `validator.py` is static (sqlglot); `db.py` adds its own regex read-only check and a read-only
  session, so writes are blocked in layers.
- Temperature 0 makes output mostly, not perfectly, deterministic.
- Multi-query chaining (growth/ratio across queries) is not implemented; it would call
  `engine.run()` once per sub-query.
- The Gemini model defaults to `gemini-3.6-flash`. Change it without editing code by adding
  `GEMINI_MODEL=<name>` to the root `.env`. Model availability changes (older models stop being
  offered to new accounts), so if you get a 404, list your models and pick another.
- Free-tier Gemini limits (about 5 requests/min per model) are handled: the client waits as long as
  Google asks on a 429, and `run_batch` records an API/DB failure as stage `runtime_error` and keeps going.
  Use `--rpm 3` to stay under the limit, or enable billing for higher limits.
