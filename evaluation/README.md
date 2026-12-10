# Financial Text-to-SQL Evaluation Framework

This package is deliberately independent of the members' source modules. The runner discovers adapters via `evaluation.registry`, evaluates only available components, and records timestamped, non-destructive outputs under `evaluation/reports/history/`.

## Commands

```powershell
python -m evaluation.cli adapters
python -m evaluation.cli run --member member1 --mode offline
python -m evaluation.cli run --member member3 --mode offline
python -m evaluation.cli run --member all --mode offline
python -m evaluation.cli run --member member2 --mode offline --member2-plugin my_generator.adapter:create
python -m evaluation.cli run --member integrated --mode live --split sample --rpm 3 --enable-live-sql-generation
python -m evaluation.cli history
python -m unittest discover -s evaluation/tests -v
python -m evaluation.cli regression --baseline evaluation/reports/history/<baseline> --candidate evaluation/reports/history/<candidate>
```

Live mode is intentionally opt-in. The current Member 1 live adapter is a safe scaffold: it never reads, logs, or embeds credentials, and it will skip rather than attempt a connection until the project supplies a verified read-only PostgreSQL connector. All SQL used for future execution must pass the single-statement read-only guard.

## Member 2 plug-in contract

Configure `EvaluationContext.config["member2_plugin"]` as `module.path:factory_name`. The factory may expose any internal implementation, but its wrapper must normalise output to `GenerationResult` fields:

```python
status: str  # generated | clarification | abstained | error
sql: str | None
error: dict | None
stage_timings_ms: dict[str, float] | None
token_usage: dict | None
retry_count: int
```

The core runner, reporting, metrics, and registry do not need to change when that adapter is connected. SQL execution correctness must compare generated and independently verified reference queries against the same controlled database state; exact SQL text is only a secondary measure. In the current checkout, Member 2 is present only on `origin/sql-generation`; the evaluator records this as unavailable rather than checking out or merging that branch.

## Important interpretation constraints

- Unavailable adapters are **skipped**, never failures.
- Retrieval benchmark results are not end-to-end SQL correctness.
- Offline latency is not database or model latency.
- `serialized_context` length divided by four is an estimate only, not a tokenizer measurement.
- Existing Member 3 results are never overwritten.


