"""Execute and verify all SQL queries in data/examples.json against PostgreSQL."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

PACKAGE_DIR = Path(__file__).resolve().parent.parent
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

from db import execute_readonly_query, get_readonly_connection  # noqa: E402
from models import ExampleSpec  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_EXAMPLES_PATH = PACKAGE_DIR / "data" / "examples.json"


def verify_examples(
    examples_path: Path = DEFAULT_EXAMPLES_PATH,
    env_path: Path | None = None,
    write_back: bool = True,
) -> dict[str, Any]:
    """Run every example SQL read-only with a 30s timeout and record row counts."""
    if not examples_path.exists():
        raise FileNotFoundError(f"Examples file not found at '{examples_path}'.")

    payload = json.loads(examples_path.read_text(encoding="utf-8"))
    raw_examples = payload.get("examples", [])
    if not raw_examples:
        raise ValueError(f"No examples found in '{examples_path}'.")

    verified_examples: list[dict[str, Any]] = []
    with get_readonly_connection(env_path=env_path) as conn:
        for item in raw_examples:
            spec = ExampleSpec.model_validate(item)
            cols, rows = execute_readonly_query(conn, spec.sql)
            row_count = len(rows)
            updated = spec.model_copy(
                update={
                    "row_count": row_count,
                    "execution_verified": True,
                    "answers_verified": False,
                }
            )
            verified_examples.append(updated.model_dump())
            logger.info(
                "Example '%s' executed cleanly: %d row(s), columns=%s.",
                spec.id,
                row_count,
                cols,
            )

    new_payload = {
        "answers_verified": False,
        "examples": verified_examples,
    }
    if write_back:
        rendered = json.dumps(new_payload, indent=2, sort_keys=True) + "\n"
        examples_path.write_text(rendered, encoding="utf-8")
        logger.info("Updated '%s' with execution verification results.", examples_path)
    return new_payload


def main() -> None:
    """CLI entry point for example SQL verification."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Verify example SQL queries against PostgreSQL.")
    parser.add_argument("--examples", type=Path, default=DEFAULT_EXAMPLES_PATH)
    parser.add_argument("--no-write", action="store_true", help="Do not update examples.json.")
    args = parser.parse_args()
    verify_examples(examples_path=args.examples, write_back=not args.no_write)


if __name__ == "__main__":
    main()
