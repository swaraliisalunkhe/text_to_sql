"""Ask one question end to end.

    python -m sql_generation.demo "How many group loans were paid out in June 2026?"

Needs GEMINI_API_KEY (repo-root .env) and DB credentials in schema_retrieval/.env.
"""

from __future__ import annotations

import sys

from dotenv import load_dotenv

from .engine import TextToSQLEngine
from .executor import PostgresExecutor
from .llm_client import GeminiClient, MissingConfigError
from .pipeline import answer_question


def main(argv: list[str]) -> int:
    load_dotenv()
    question = " ".join(argv) or "How many group loans were paid out in June 2026?"
    try:
        llm = GeminiClient()
        executor = PostgresExecutor()
    except MissingConfigError as exc:
        print(f"Config error: {exc}")
        return 2
    except (FileNotFoundError, ValueError) as exc:
        print(f"Database config error: {exc}")
        return 2
    except ConnectionError as exc:
        print(f"Could not connect to the database: {exc}")
        return 2

    try:
        engine = TextToSQLEngine(llm, executor, dialect="postgres")
        res = answer_question(question, engine)
    finally:
        executor.close()

    print(f"Question : {res.question}")
    print(f"Retrieval: {res.retrieval}")
    print(f"\nSQL ({'OK' if res.success else 'FAILED'}):\n{res.sql}\n")
    if res.success:
        print("Columns:", res.columns)
        for row in res.rows[:10]:
            print("  ", row)
        if len(res.rows) > 10:
            print(f"   ... {len(res.rows)} rows total")
    else:
        print("Error:", res.error)
    print(
        f"\nretries={res.retries_used}  llm_calls={res.llm_calls}  "
        f"tokens={res.prompt_tokens}+{res.output_tokens}  latency={res.latency_s:.2f}s"
    )
    for i, a in enumerate(res.attempts, 1):
        print(f"  attempt {i}: {a.stage}" + (f" - {a.error[:120]}" if a.error else ""))
    return 0 if res.success else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
