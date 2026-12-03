# Schema Retrieval (`schema_retrieval`)

Deterministic Python schema-retrieval module for the `lending_sample` PostgreSQL text-to-SQL project (May–Jul 2026 synthetic microfinance lender).

## Quickstart (5 Commands, Offline-Ready)

Pre-extracted deterministic JSON artifacts live in `data/`, so teammates can integrate and run tests immediately without database credentials:

```powershell
cd schema_retrieval
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\pytest
.\.venv\Scripts\python -c "from retriever import retrieve; print(retrieve('Deccan payout in July?')['debug'])"
```

*(On macOS/Linux, replace `.\.venv\Scripts\` with `./.venv/bin/`.)*

Teammates importing from the repository root can also call:

```python
from schema_retrieval import retrieve

ctx = retrieve("How many group loans were paid out in June 2026?")
```

## Regenerating Data Artifacts (Requires PostgreSQL `.env`)

Copy `.env.example` to `schema_retrieval/.env`, fill in `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`, then run the idempotent extraction/verification scripts (read-only SSL connections with a 30s `statement_timeout`):

```powershell
copy .env.example .env
.\.venv\Scripts\python scripts\extract_schema.py
.\.venv\Scripts\python scripts\extract_values.py
.\.venv\Scripts\python scripts\verify_examples.py
```

- `scripts/extract_schema.py`: Queries `information_schema.columns` (falling back to `inputs/schema_columns.csv` if DB is unreachable or `--from-csv` is passed) and writes `data/schema_cards.json`.
- `scripts/extract_values.py`: Runs `COUNT(DISTINCT)` per candidate column and only extracts `DISTINCT` values for columns with `<= 200` distinct entries (never person names or staff IDs), writing `data/value_index.json` with case-difference notes.
- `scripts/verify_examples.py`: Runs every query in `data/examples.json` as read-only `SELECT` and records `row_count` and `execution_verified: true` (`answers_verified` remains `false`).

## Output Format

`retrieve(question: str) -> dict` returns a dictionary validated against `models.RetrievalContext` with keys:

`{question, tables:[{name, columns:[...], description, ...}], join_hints:[...], rules:[...], value_hints:[...], examples:[...], confidence, debug}`

See [`docs/context_format.md`](docs/context_format.md) for the full contract, example payload, and canonical JSON Schema.

## Repository Layout

- `retriever.py`: Public `retrieve(question: str) -> dict` API (Day 1 full-schema baseline + live `value_hints`).
- `models.py`: Single source of truth Pydantic models (`RetrievalContext`, etc.).
- `db.py`: Read-only SSL PostgreSQL connector loading credentials solely from `schema_retrieval/.env`.
- `join_graph.py`: Join-graph loader and shortest-path finder (`find_join_path`).
- `value_lookup.py`: Case-insensitive categorical value resolver (`lookup_value`, `find_value_hints_in_question`).
- `data/`: Deterministic JSON files (`schema_cards.json`, `join_graph.json`, `value_index.json`, `rules.json`, `examples.json`).
- `scripts/`: `extract_schema.py`, `extract_values.py`, `verify_examples.py`.
- `tests/`: Offline `pytest` suite requiring no database access.

## Known Limitations / Assumptions

- **Day 1 baseline recall mode**: `retrieve()` currently returns all 7 tables, all 15 join edges, all 15 rules, and all 10 examples (`debug.mode = "baseline_full_schema"`). Keyword/glossary pruning and join-path slicing will be added on top of this contract in Day 2.
- **No declared DB constraints**: PostgreSQL defines no primary/foreign keys; all join relationships in `data/join_graph.json` come from the documented domain schema rules.
- **Answers not ground-truthed**: All 10 queries in `data/examples.json` are `execution_verified: true` against `lending_sample`, while `answers_verified` is `false` because no reference answer key is provided.
- **Inferred implementation choices (not explicitly specified in prompt facts)**:
  - *Added `group_loans.zone_name` to `extract_values.py`*: Included alongside the explicitly listed candidate columns (5 distinct values, non-PII) so zone terms like `"Deccan"` resolve across all three zone-bearing tables (`outlets.zone_name`, `group_loans.zone_name`, `individual_loans.zone`).
  - *Example SQL `ex_04` (attendance by cluster)*: Uses an inner join from `staff` to `outlets`, excluding the 27 staff with `NULL` `outlet_code` (observed via aggregate check: 810 June attendance rows have NULL `outlet_code`) because they have no cluster.
  - *Example SQL `ex_07` (July achievement by zone)*: Aggregates targets, group payouts, and individual payouts in separate CTEs grouped by `outlets.zone_name` before joining, avoiding target-to-loan row duplication and uppercase mismatch on `individual_loans.zone`.
  - *Example SQL `ex_09` (end-of-July overdue > 1.5%)*: Resolves "end of July" dynamically via `MAX(as_of_date)` in July (`2026-07-31`) and aggregates `JLG` + `IND` rows per outlet on that single snapshot date (`SUM(overdue_accounts) / SUM(opening_current)`).
  - *Example SQL `ex_10` (IO officers on roll all of July with < 10 payouts)*: Defines "on roll all of July" as `joined_on <= '2026-07-01' AND (exit_date IS NULL OR exit_date > '2026-07-31')` (observed: all `Separated` staff have non-null `exit_date`, all `In Service` staff have `NULL` `exit_date`) and joins `individual_loans` only (observed: `IO` staff have 0 rows in `group_loans`).
  - *2-character code matching*: `find_value_hints_in_question` matches 3+ character values case-insensitively and requires exact canonical uppercase for 2-character codes (e.g., `IO`, `PR`) to avoid false matches on common English words like `"go"`.
  - *`individual_loans.underwriter_id`*: Excluded from `join_graph.json` because no join relationship to `staff.staff_no` was specified in the known facts.
