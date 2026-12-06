# Schema Retrieval (`schema_retrieval`)

Deterministic Python schema-retrieval module for the `lending_sample` PostgreSQL text-to-SQL project (May–Jul 2026 synthetic microfinance lender).

## Quickstart (5 Commands, Offline-Ready)

Pre-extracted deterministic JSON artifacts live in `data/`, so teammates can run retrieval, tests, and the evaluation suite offline without database credentials:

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

## Running the Evaluation & Ablations

Run the deterministic evaluation harness across all 72 questions (`sample`, `dev`, `tuned`, `held_out`, `held_out_2 (mostly unseen)`, `held_out_3`) and generate `eval/results.json` and `eval/results.md`:

```powershell
.\.venv\Scripts\python eval\run_eval.py
```

Latest measured summary (`eval/results.md`):
- **`sample` (10)**: `100.0%` table recall, `100.0%` table precision, `100.0%` rule recall, `64.1%` rule precision, `66.7%` approx token reduction (`chars/4`).
- **`dev` (18)**: `100.0%` table recall, `92.1%` table precision, `100.0%` rule recall, `53.0%` rule precision, `69.3%` approx token reduction.
- **`tuned` (2)**: `100.0%` table recall, `100.0%` table precision, `100.0%` rule recall, `75.0%` rule precision.
- **`held_out` (16)**: `100.0%` table recall, `96.4%` table precision, `100.0%` rule recall, `55.9%` rule precision, `67.5%` approx token reduction.
- **`held_out_2 (mostly unseen)` (14)**: `100.0%` table recall, `100.0%` table precision, `100.0%` rule recall, `67.1%` rule precision, `71.5%` approx token reduction.
- **`held_out_3` (12, unseen)**: `95.8%` table recall, `93.7%` table precision, `95.3%` rule recall, `60.2%` rule precision, `64.8%` approx token reduction.
- **All (72)**: `99.3%` table recall vs `100.0%` baseline, `96.2%` table precision vs `27.0%`, `99.2%` rule recall, `59.7%` rule precision vs `18.8%`, `68.3%` approx token reduction (`3804` vs `12012` tokens).

## Regenerating Data Artifacts (Requires PostgreSQL `.env`)

Copy `.env.example` to `schema_retrieval/.env`, fill in `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`, then run the idempotent read-only scripts (SSL + 30s `statement_timeout`):

```powershell
copy .env.example .env
.\.venv\Scripts\python scripts\extract_schema.py
.\.venv\Scripts\python scripts\extract_values.py
.\.venv\Scripts\python scripts\verify_examples.py
```

## Output Format & Architecture

`retrieve(question: str) -> dict` returns a dictionary validated against `models.RetrievalContext`:

`{question, tables:[{name, columns:[...], description, ...}], join_hints:[...], rules:[...], value_hints:[...], examples:[...], confidence, debug, scores}`

- Contract & JSON Schema: [`docs/context_format.md`](docs/context_format.md)
- Architecture, scoring, fallback, and Member 2 / Member 4 integration guides: [`docs/design.md`](docs/design.md)
- Evaluation results & failure breakdown: [`eval/results.md`](eval/results.md)

## Repository Layout

- `retriever.py`: Public `retrieve(question, data_dir=None, config=None) -> dict` API.
- `selector.py`: Question normalization, glossary scoring, 1-edit typo fallback, intent flags, rule selection, example ranking, column pruning, and confidence fallback.
- `llm_fallback.py`: Optional, OFF-by-default Gemini table fallback using schema cards only (`GEMINI_API_KEY` read only when enabled).
- `models.py`: Single source of truth Pydantic models (`RetrievalContext`, etc.).
- `db.py`: Read-only SSL PostgreSQL connector loading credentials solely from `schema_retrieval/.env`.
- `join_graph.py`: Join-graph loader, shortest-path finder (`find_join_path`), and bridge expansion (`expand_tables_with_bridges`).
- `value_lookup.py`: Case-insensitive categorical value resolver (`lookup_value`, `find_value_hints_in_question`).
- `data/`: Deterministic JSON files (`schema_cards.json`, `join_graph.json`, `value_index.json`, `rules.json`, `examples.json`, `glossary.json`, `eval_questions.json`).
- `eval/`: Offline evaluation harness (`run_eval.py`) and outputs (`results.json`, `results.md`).
- `scripts/`: `extract_schema.py`, `extract_values.py`, `verify_examples.py`.
- `tests/`: Offline `pytest` suite requiring no database or network access.

## Known Limitations / Assumptions

- **Self-written evaluation set**: The 72 questions in `data/eval_questions.json` were constructed from the domain rules, so metrics are optimistic compared to the 19 hidden grading questions.
- **Unseen `held_out_3` misses**: Two un-tuned misses remain documented in `eval/results.md` (`q_66` missed loan tables due to `"budget"`/`target_only` vs `"attainment"`; `q_68` missed `rule_date_coverage` on `"Apr-Jul"`).
- **No declared DB constraints**: PostgreSQL defines no primary/foreign keys; all joins in `data/join_graph.json` come from documented domain rules.
- **Answers not ground-truthed**: All 10 queries in `data/examples.json` are `execution_verified: true`, while `answers_verified` is `false`.
- **Approximate token metric**: Context reduction in `eval/results.md` uses `len(json.dumps(...)) / 4`, not a model-specific tokenizer.
- **Inferred implementation choices**:
  - Added `group_loans.zone_name` to `extract_values.py` so zone resolution covers all three zone-bearing tables.
  - Parallel loan fact tables (`group_loans` + `individual_loans` alone) are not bridged via `outlets` because cross-loan totals use `UNION ALL`, not outlet joins.
  - Margin in confidence calculation compares the lowest selected table against the highest unselected table so legitimate multi-table ties do not trigger false fallbacks.
  - `column_prune` is OFF by default to maximize recall; when enabled, it keeps keys, dates/timestamps, status columns (excluding `summary_status`), amounts/targets/portfolios, and question-mentioned columns.
  - 2-character codes (`GO`, `OH`, `PR`, `HD`, `CL`, `SL`, `AB`) require canonical uppercase in prose to avoid false matches on English words like `"go"`.
