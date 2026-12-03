# Schema Retrieval Day 2 Evaluation Results

> **Caveat**: Evaluation questions are self-written from domain rules; results are optimistic compared to the 19 unseen hidden grading questions.
> **Token note**: Approximate token counts are computed deterministically as len(json) / 4.

Evaluated **46** questions: `sample` (10), `dev` (18), `held_out` (18).

## Split Summary: Baseline vs Day 2 Final (`column_prune=False`)

| Split | Config | Count | Table Recall | Table Precision | Exact Set | Rule Recall | Value Hit Rate | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sample` | `baseline` | 10 | 100.0% | 28.6% | 0.0% | 100.0% | 100.0% | 7.00 | 11610 | 0.0% |
| `sample` | `final` | 10 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 2.00 | 3824 | 67.1% |
| `dev` | `baseline` | 18 | 100.0% | 23.8% | 0.0% | 100.0% | 83.3% | 7.00 | 11642 | 0.0% |
| `dev` | `final` | 18 | 100.0% | 92.1% | 83.3% | 100.0% | 100.0% | 1.94 | 3508 | 69.9% |
| `held_out` | `baseline` | 18 | 100.0% | 27.0% | 0.0% | 100.0% | 100.0% | 7.00 | 11638 | 0.0% |
| `held_out` | `final` | 18 | 98.2% | 91.2% | 72.2% | 95.8% | 100.0% | 2.11 | 3917 | 66.3% |
| `all` | `baseline` | 46 | 100.0% | 26.1% | 0.0% | 100.0% | 93.8% | 7.00 | 11633 | 0.0% |
| `all` | `final` | 46 | 99.3% | 93.5% | 82.6% | 98.4% | 100.0% | 2.02 | 3737 | 67.9% |

## Metrics by Question Type (Day 2 Final)

| Question Type | Count | Table Recall | Table Precision | Exact Set | Rule Recall | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cross_loan_type` | 6 | 100.0% | 95.8% | 83.3% | 100.0% | 3.17 | 5832 | 49.7% |
| `geo_aggregation` | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 2.00 | 3090 | 73.3% |
| `multi_table_join` | 7 | 95.2% | 100.0% | 85.7% | 96.4% | 2.29 | 3514 | 69.7% |
| `paraphrase_synonym` | 7 | 100.0% | 100.0% | 100.0% | 100.0% | 1.14 | 2590 | 77.7% |
| `single_table` | 7 | 100.0% | 92.9% | 85.7% | 100.0% | 1.14 | 2898 | 75.1% |
| `typo_or_abbrev` | 5 | 100.0% | 80.0% | 60.0% | 90.0% | 2.20 | 3802 | 67.3% |
| `vague_or_ambiguous` | 2 | 100.0% | 78.6% | 50.0% | 100.0% | 4.00 | 5879 | 49.2% |
| `value_entity_link` | 11 | 100.0% | 92.4% | 81.8% | 100.0% | 1.91 | 3638 | 69.0% |

## Ablations (All Questions & Held-Out)

| Ablation | All Table Recall | All Precision | All Rule Recall | Held-Out Table Recall | Held-Out Rule Recall | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline_all` | 100.0% | 26.1% | 100.0% | 100.0% | 100.0% | 7.00 | 11633 | 0.0% |
| `keyword_only` | 87.0% | 84.2% | 100.0% | 88.9% | 100.0% | 1.76 | 5190 | 55.4% |
| `keyword_plus_value` | 89.1% | 83.2% | 100.0% | 88.9% | 100.0% | 1.83 | 5335 | 54.1% |
| `keyword_value_plus_join` | 91.3% | 82.4% | 100.0% | 88.9% | 100.0% | 1.93 | 5429 | 53.3% |
| `keyword_value_join_plus_rules_intent` | 97.1% | 92.2% | 96.2% | 98.2% | 95.8% | 1.87 | 3545 | 69.5% |
| `full_day2_column_prune_off` | 99.3% | 93.5% | 98.4% | 98.2% | 95.8% | 2.02 | 3737 | 67.9% |
| `full_day2_column_prune_on` | 99.3% | 93.5% | 98.4% | 98.2% | 95.8% | 2.02 | 3519 | 69.8% |

## Failure Breakdown by Cause (Day 2 Final)

| Cause Category | Count |
| --- | ---: |
| missing synonym | 1 |
| ambiguous term | 0 |
| value not linked | 0 |
| join bridge missing | 0 |
| wrong intent flag | 0 |
| other | 1 |

### Individual Missed Questions

| ID | Split | Cause | Missed Tables | Missed Rules | Question |
| --- | --- | --- | --- | --- | --- |
| `q_40` | `held_out` | other | - | rule_stage_workflows | How many indivdual applications reached ready_at in June? |
| `q_45` | `held_out` | missing synonym | staff_attendance | rule_attendance_credit_and_pct | Which cluster has the highest staff headcount and lowest absenteeism in July? |
