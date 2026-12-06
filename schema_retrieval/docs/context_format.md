# Retriever Output Contract (`retrieve(question) -> dict`)

The schema retrieval module exposes its public Python API in [`retriever.py`](../retriever.py):

```python
from schema_retrieval import retrieve

context = retrieve("Deccan's month-to-date group-loan achievement as of 15 July?")
```

Every response is validated once against `RetrievalContext` in [`models.py`](../models.py) before being returned as a plain JSON-serializable `dict`. All Day 1 fields remain unchanged; Day 2 adds only optional additive fields (`scores` and diagnostic fields inside `debug`).

## Top-Level Fields

| Field | Type | Description |
| --- | --- | --- |
| `question` | `string` | Trimmed natural-language input question. |
| `tables` | `list[TableContext]` | Selected table schema cards with `name`, `description`, `columns`, `key_columns`, and `keywords`. |
| `join_hints` | `list[JoinHint]` | Exact SQL join conditions filtered strictly to pairs within the selected `tables`. |
| `rules` | `list[RuleSpec]` | Relevant business rules, schema gotchas, and SQL formula templates (`always_relevant_tables` and `weight` are additive metadata fields). |
| `value_hints` | `list[ValueHint]` | Case-aware categorical value matches detected for the selected tables (`query_term`, `matched_value`, `table`, `column`, `canonical_value`, `case_note`). |
| `examples` | `list[ExampleSpec]` | Top 2–3 matching reference questions with SQL queries verified executable against PostgreSQL (`answers_verified: false`). |
| `confidence` | `float` (`0.0..1.0`) | Retrieval confidence computed from top table score and margin over unselected tables. |
| `debug` | `RetrievalDebug` | Mode, item counts, and optional diagnostics (`table_scores`, `selected_tables_before_join`, `bridge_tables_added`, `intent_flags`, `fallback_reason`, `column_prune_enabled`, `normalized_question`, `low_weight_rules_dropped`). |
| `scores` | `dict[str, float]` *(optional)* | Per-table relevance scores assigned by the Day 2 selector. |

## Day 2 Retrieval Behavior

`retrieve()` executes deterministic normalization, weighted glossary scoring (`data/glossary.json`), case-aware value linking (`data/value_index.json`), intent detection, join-bridge expansion (`data/join_graph.json`), safety rule selection (`data/rules.json`), and top-`3` example ranking (`data/examples.json`). If no table matches or confidence falls below threshold, it automatically falls back to all 7 tables (`debug.mode = "fallback_full_schema"`).

## Example Output JSON

The sample payload below validates against `RetrievalContext`:

```json
{
  "question": "Deccan's month-to-date group-loan achievement as of 15 July?",
  "tables": [
    {
      "name": "group_loans",
      "description": "Group-loan (JLG) applications and payouts (Apr-Jul 2026) with stage/stage_status tracking, event timestamps (created_ts, ready_at, paid_at, rejected_at), amounts in rupees, officer/head snapshots, and rejection metadata.",
      "columns": [
        {
          "name": "loan_ref",
          "type": "bigint",
          "nullable": false,
          "meaning": "Unique group loan reference number.",
          "unit": null,
          "gotchas": [],
          "is_key": true
        },
        {
          "name": "paid_amt",
          "type": "double precision",
          "nullable": true,
          "meaning": "Paid-out/disbursed loan amount.",
          "unit": "rupees",
          "gotchas": [
            "Stored in rupees; divide by 1e7 (10000000.0) to convert to crores."
          ],
          "is_key": false
        }
      ],
      "key_columns": [
        "loan_ref",
        "outlet_code",
        "officer_id"
      ],
      "keywords": [
        "group",
        "paid_amt",
        "payout"
      ]
    },
    {
      "name": "outlet_targets",
      "description": "Daily disbursement targets per outlet for group and individual loans (May-Jul 2026) stored in crores. Sum across days for monthly or MTD targets.",
      "columns": [
        {
          "name": "outlet_code",
          "type": "text",
          "nullable": false,
          "meaning": "Outlet code joining to outlets.outlet_code.",
          "unit": null,
          "gotchas": [],
          "is_key": true
        },
        {
          "name": "target_day",
          "type": "date",
          "nullable": false,
          "meaning": "Calendar date for the daily target (May-Jul 2026).",
          "unit": null,
          "gotchas": [
            "Targets are daily rows; monthly target = SUM over month, MTD = SUM up to date."
          ],
          "is_key": true
        },
        {
          "name": "group_target",
          "type": "double precision",
          "nullable": true,
          "meaning": "Daily group-loan payout target for the outlet.",
          "unit": "crore",
          "gotchas": [
            "Stored in crores; convert group_loans.paid_amt from rupees (/ 1e7) before dividing by target."
          ],
          "is_key": false
        }
      ],
      "key_columns": [
        "outlet_code",
        "target_day"
      ],
      "keywords": [
        "achievement",
        "mtd",
        "target"
      ]
    }
  ],
  "join_hints": [
    {
      "from_table": "group_loans",
      "to_table": "outlets",
      "on": "group_loans.outlet_code = outlets.outlet_code",
      "relationship": "many-to-one",
      "notes": "Links group loan records to their outlet master attributes (zone_name, cluster_name, state_name, tier)."
    },
    {
      "from_table": "outlet_targets",
      "to_table": "outlets",
      "on": "outlet_targets.outlet_code = outlets.outlet_code",
      "relationship": "many-to-one",
      "notes": "Links daily outlet targets to outlets master attributes."
    }
  ],
  "rules": [
    {
      "id": "rule_targets_daily_and_achievement",
      "category": "formula",
      "text": "outlet_targets rows are daily per outlet: monthly target = SUM(target) over the month; MTD target = SUM(target) from month start up to the as-of date. Achievement = payout (converted from rupees to crore by dividing by 1e7) / target (multiply by 100 for achievement %).",
      "trigger_keywords": [
        "achievement",
        "mtd",
        "target"
      ],
      "related_tables": [
        "group_loans",
        "individual_loans",
        "outlet_targets",
        "outlets"
      ],
      "formula_template": "ROUND(((COALESCE(SUM(payout_rupees), 0) / 10000000.0) / NULLIF(SUM(target_crore), 0) * 100.0)::numeric, 2) AS achievement_pct"
    }
  ],
  "value_hints": [
    {
      "query_term": "deccan",
      "matched_value": "Deccan",
      "table": "group_loans",
      "column": "zone_name",
      "canonical_value": "Deccan",
      "case_note": "group_loans.zone_name stores 'Deccan' (title); other columns use different casing for this value."
    },
    {
      "query_term": "deccan",
      "matched_value": "Deccan",
      "table": "outlets",
      "column": "zone_name",
      "canonical_value": "Deccan",
      "case_note": "outlets.zone_name stores 'Deccan' (title); other columns use different casing for this value."
    }
  ],
  "examples": [
    {
      "id": "ex_08_hard_deccan_mtd_group_achievement_jul15",
      "difficulty": "hard",
      "question": "Deccan's month-to-date group-loan achievement as of 15 July?",
      "sql": "WITH mtd_target AS (\n  SELECT SUM(COALESCE(t.group_target, 0)) AS target_crore\n  FROM outlet_targets t\n  JOIN outlets o ON t.outlet_code = o.outlet_code\n  WHERE o.zone_name = 'Deccan'\n    AND t.target_day >= DATE '2026-07-01'\n    AND t.target_day <= DATE '2026-07-15'\n),\nmtd_payout AS (\n  SELECT SUM(COALESCE(g.paid_amt, 0)) / 10000000.0 AS payout_crore\n  FROM group_loans g\n  JOIN outlets o ON g.outlet_code = o.outlet_code\n  WHERE o.zone_name = 'Deccan'\n    AND g.stage = 'Payout'\n    AND g.stage_status = 'Settled'\n    AND g.paid_at >= TIMESTAMP '2026-07-01 00:00:00'\n    AND g.paid_at < TIMESTAMP '2026-07-16 00:00:00'\n)\nSELECT\n  ROUND(p.payout_crore::numeric, 4) AS mtd_group_payout_crore,\n  ROUND(t.target_crore::numeric, 4) AS mtd_group_target_crore,\n  ROUND((p.payout_crore / NULLIF(t.target_crore, 0) * 100.0)::numeric, 2) AS achievement_pct\nFROM mtd_payout p\nCROSS JOIN mtd_target t;",
      "tables_used": [
        "group_loans",
        "outlet_targets",
        "outlets"
      ],
      "rules_applied": [
        "rule_joins_outlet_id",
        "rule_paid_out_definition",
        "rule_event_timestamps_over_stage",
        "rule_currency_units_and_rupee_to_crore",
        "rule_targets_daily_and_achievement"
      ],
      "row_count": 1,
      "execution_verified": true,
      "answers_verified": false
    }
  ],
  "confidence": 1.0,
  "scores": {
    "group_loans": 8.7,
    "individual_loans": 0.0,
    "outlet_targets": 7.7,
    "outlets": 7.2,
    "overdue_daily": 0.0,
    "staff": 0.0,
    "staff_attendance": 0.0
  },
  "debug": {
    "mode": "scored_retrieval",
    "table_count": 2,
    "rule_count": 1,
    "example_count": 1,
    "value_hint_count": 2,
    "join_hint_count": 2,
    "table_scores": {
      "group_loans": 8.7,
      "individual_loans": 0.0,
      "outlet_targets": 7.7,
      "outlets": 7.2,
      "overdue_daily": 0.0,
      "staff": 0.0,
      "staff_attendance": 0.0
    },
    "selected_tables_before_join": [
      "group_loans",
      "outlet_targets",
      "outlets"
    ],
    "bridge_tables_added": [],
    "intent_flags": [
      "geo_aggregation",
      "group_only",
      "money_unit",
      "period_filter",
      "target_achievement"
    ],
    "fallback_reason": null,
    "column_prune_enabled": false,
    "normalized_question": "deccan s month to date group loan achievement as of 15 july"
  }
}
```

## Canonical JSON Schema (`models.RetrievalContext.model_json_schema()`)

```json
{
  "$defs": {
    "ColumnSpec": {
      "description": "Schema metadata for a single database column.",
      "properties": {
        "gotchas": {
          "items": {
            "type": "string"
          },
          "title": "Gotchas",
          "type": "array"
        },
        "is_key": {
          "default": false,
          "title": "Is Key",
          "type": "boolean"
        },
        "meaning": {
          "title": "Meaning",
          "type": "string"
        },
        "name": {
          "title": "Name",
          "type": "string"
        },
        "nullable": {
          "title": "Nullable",
          "type": "boolean"
        },
        "type": {
          "title": "Type",
          "type": "string"
        },
        "unit": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Unit"
        }
      },
      "required": [
        "name",
        "type",
        "nullable",
        "meaning"
      ],
      "title": "ColumnSpec",
      "type": "object"
    },
    "ExampleSpec": {
      "description": "Sample question with verified-executable reference SQL.",
      "properties": {
        "answers_verified": {
          "default": false,
          "title": "Answers Verified",
          "type": "boolean"
        },
        "difficulty": {
          "enum": [
            "easy",
            "medium",
            "hard"
          ],
          "title": "Difficulty",
          "type": "string"
        },
        "execution_verified": {
          "default": false,
          "title": "Execution Verified",
          "type": "boolean"
        },
        "id": {
          "title": "Id",
          "type": "string"
        },
        "question": {
          "title": "Question",
          "type": "string"
        },
        "row_count": {
          "anyOf": [
            {
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Row Count"
        },
        "rules_applied": {
          "items": {
            "type": "string"
          },
          "title": "Rules Applied",
          "type": "array"
        },
        "sql": {
          "title": "Sql",
          "type": "string"
        },
        "tables_used": {
          "items": {
            "type": "string"
          },
          "minItems": 1,
          "title": "Tables Used",
          "type": "array"
        }
      },
      "required": [
        "id",
        "difficulty",
        "question",
        "sql",
        "tables_used"
      ],
      "title": "ExampleSpec",
      "type": "object"
    },
    "JoinHint": {
      "description": "Directed or bidirectional join relationship between two tables.",
      "properties": {
        "from_table": {
          "title": "From Table",
          "type": "string"
        },
        "notes": {
          "default": "",
          "title": "Notes",
          "type": "string"
        },
        "on": {
          "title": "On",
          "type": "string"
        },
        "relationship": {
          "title": "Relationship",
          "type": "string"
        },
        "to_table": {
          "title": "To Table",
          "type": "string"
        }
      },
      "required": [
        "from_table",
        "to_table",
        "on",
        "relationship"
      ],
      "title": "JoinHint",
      "type": "object"
    },
    "RetrievalDebug": {
      "description": "Diagnostics attached to every retrieve() response.",
      "properties": {
        "bridge_tables_added": {
          "items": {
            "type": "string"
          },
          "title": "Bridge Tables Added",
          "type": "array"
        },
        "column_prune_enabled": {
          "default": false,
          "title": "Column Prune Enabled",
          "type": "boolean"
        },
        "example_count": {
          "title": "Example Count",
          "type": "integer"
        },
        "fallback_reason": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Fallback Reason"
        },
        "intent_flags": {
          "items": {
            "type": "string"
          },
          "title": "Intent Flags",
          "type": "array"
        },
        "join_hint_count": {
          "title": "Join Hint Count",
          "type": "integer"
        },
        "low_weight_rules_dropped": {
          "default": 0,
          "title": "Low Weight Rules Dropped",
          "type": "integer"
        },
        "mode": {
          "title": "Mode",
          "type": "string"
        },
        "normalized_question": {
          "default": "",
          "title": "Normalized Question",
          "type": "string"
        },
        "rule_count": {
          "title": "Rule Count",
          "type": "integer"
        },
        "selected_tables_before_join": {
          "items": {
            "type": "string"
          },
          "title": "Selected Tables Before Join",
          "type": "array"
        },
        "table_count": {
          "title": "Table Count",
          "type": "integer"
        },
        "table_scores": {
          "additionalProperties": {
            "type": "number"
          },
          "title": "Table Scores",
          "type": "object"
        },
        "value_hint_count": {
          "title": "Value Hint Count",
          "type": "integer"
        }
      },
      "required": [
        "mode",
        "table_count",
        "rule_count",
        "example_count",
        "value_hint_count",
        "join_hint_count"
      ],
      "title": "RetrievalDebug",
      "type": "object"
    },
    "RuleSpec": {
      "description": "Business rule or metric formula snippet.",
      "properties": {
        "always_relevant_tables": {
          "items": {
            "type": "string"
          },
          "title": "Always Relevant Tables",
          "type": "array"
        },
        "category": {
          "title": "Category",
          "type": "string"
        },
        "formula_template": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Formula Template"
        },
        "id": {
          "title": "Id",
          "type": "string"
        },
        "related_tables": {
          "items": {
            "type": "string"
          },
          "minItems": 1,
          "title": "Related Tables",
          "type": "array"
        },
        "text": {
          "title": "Text",
          "type": "string"
        },
        "trigger_keywords": {
          "items": {
            "type": "string"
          },
          "minItems": 1,
          "title": "Trigger Keywords",
          "type": "array"
        },
        "weight": {
          "default": 1.0,
          "minimum": 0.0,
          "title": "Weight",
          "type": "number"
        }
      },
      "required": [
        "id",
        "category",
        "text",
        "trigger_keywords",
        "related_tables"
      ],
      "title": "RuleSpec",
      "type": "object"
    },
    "TableContext": {
      "description": "Schema card for a database table.",
      "properties": {
        "columns": {
          "items": {
            "$ref": "#/$defs/ColumnSpec"
          },
          "title": "Columns",
          "type": "array"
        },
        "description": {
          "title": "Description",
          "type": "string"
        },
        "key_columns": {
          "items": {
            "type": "string"
          },
          "title": "Key Columns",
          "type": "array"
        },
        "keywords": {
          "items": {
            "type": "string"
          },
          "title": "Keywords",
          "type": "array"
        },
        "name": {
          "title": "Name",
          "type": "string"
        }
      },
      "required": [
        "name",
        "description",
        "columns"
      ],
      "title": "TableContext",
      "type": "object"
    },
    "ValueHint": {
      "description": "Resolved categorical value hint linking a question term to a column.",
      "properties": {
        "canonical_value": {
          "title": "Canonical Value",
          "type": "string"
        },
        "case_note": {
          "default": "",
          "title": "Case Note",
          "type": "string"
        },
        "column": {
          "title": "Column",
          "type": "string"
        },
        "matched_value": {
          "title": "Matched Value",
          "type": "string"
        },
        "query_term": {
          "title": "Query Term",
          "type": "string"
        },
        "table": {
          "title": "Table",
          "type": "string"
        }
      },
      "required": [
        "query_term",
        "matched_value",
        "table",
        "column",
        "canonical_value"
      ],
      "title": "ValueHint",
      "type": "object"
    }
  },
  "description": "Public output contract returned by retrieve(question).",
  "properties": {
    "confidence": {
      "maximum": 1.0,
      "minimum": 0.0,
      "title": "Confidence",
      "type": "number"
    },
    "debug": {
      "$ref": "#/$defs/RetrievalDebug"
    },
    "examples": {
      "items": {
        "$ref": "#/$defs/ExampleSpec"
      },
      "title": "Examples",
      "type": "array"
    },
    "join_hints": {
      "items": {
        "$ref": "#/$defs/JoinHint"
      },
      "title": "Join Hints",
      "type": "array"
    },
    "question": {
      "minLength": 1,
      "title": "Question",
      "type": "string"
    },
    "rules": {
      "items": {
        "$ref": "#/$defs/RuleSpec"
      },
      "title": "Rules",
      "type": "array"
    },
    "scores": {
      "additionalProperties": {
        "type": "number"
      },
      "title": "Scores",
      "type": "object"
    },
    "tables": {
      "items": {
        "$ref": "#/$defs/TableContext"
      },
      "title": "Tables",
      "type": "array"
    },
    "value_hints": {
      "items": {
        "$ref": "#/$defs/ValueHint"
      },
      "title": "Value Hints",
      "type": "array"
    }
  },
  "required": [
    "question",
    "tables",
    "join_hints",
    "rules",
    "value_hints",
    "examples",
    "confidence",
    "debug"
  ],
  "title": "RetrievalContext",
  "type": "object"
}
```
