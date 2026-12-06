# text_to_sql

## Team modules

- [`schema_retrieval/`](schema_retrieval/README.md) - schema retrieval, rules, value hints (Member 3)
- [`sql_generation/`](sql_generation/README.md) - Gemini text-to-SQL, validation, execution, auto-correction, batch evaluation (Member 2)

### SQL generation quickstart

```bash
pip install -r schema_retrieval/requirements.txt -r sql_generation/requirements.txt
echo "GEMINI_API_KEY=your_key" > .env
python -m sql_generation.demo "How many group loans were paid out in June 2026?"
```
