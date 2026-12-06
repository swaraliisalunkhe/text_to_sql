# Schema Retrieval Evaluation Results

> **Caveat**: Evaluation questions are self-written from domain rules; results are optimistic compared to the 19 unseen hidden grading questions.
> **Token note**: Approximate token counts are computed deterministically as len(json) / 4.

Evaluated **60** questions: `sample` (10), `dev` (18), `tuned` (2), `held_out` (16), `held_out_2` (14).

## Before (Day 2) vs After (Day 3 Precision + Recall Improvements)

| Split | Stage | Count | Table Recall | Table Prec | Exact Set | Rule Recall | Rule Prec | Value Hit | Value Prec | Approx Tokens (`chars/4`) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sample` | `before` | 10 | 100.0% | 100.0% | 100.0% | 100.0% | 61.6% | 100.0% | 20.0% | 3824 |
| `sample` | `after` | 10 | 100.0% | 100.0% | 100.0% | 100.0% | 98.3% | 100.0% | 75.0% | 3619 |
| `dev` | `before` | 18 | 100.0% | 92.1% | 83.3% | 100.0% | 54.0% | 100.0% | 41.7% | 3508 |
| `dev` | `after` | 18 | 100.0% | 92.1% | 83.3% | 100.0% | 87.1% | 100.0% | 62.5% | 3382 |
| `tuned` | `before` | 2 | 83.3% | 75.0% | 0.0% | 62.5% | 66.7% | N/A | N/A | 3385 |
| `tuned` | `after` | 2 | 100.0% | 75.0% | 50.0% | 100.0% | 100.0% | N/A | N/A | 3715 |
| `held_out` | `before` | 16 | 100.0% | 93.2% | 81.2% | 100.0% | 62.8% | 100.0% | 47.0% | 3983 |
| `held_out` | `after` | 16 | 100.0% | 96.4% | 87.5% | 100.0% | 93.2% | 100.0% | 72.2% | 3623 |
| `all_original_46` | `before` | 46 | 99.3% | 93.5% | 82.6% | 98.4% | 59.3% | 100.0% | 39.7% | 3737 |
| `all_original_46` | `after` | 46 | 100.0% | 94.5% | 87.0% | 100.0% | 92.2% | 100.0% | 68.4% | 3532 |

## Split Summary: Baseline vs Final (`column_prune=False`)

| Split | Config | Count | Table Recall | Table Prec | Exact Set | Rule Recall | Rule Prec | Value Hit | Value Prec | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sample` | `baseline` | 10 | 100.0% | 28.6% | 0.0% | 100.0% | 22.0% | 100.0% | 33.3% | 7.00 | 11992 | 0.0% |
| `sample` | `final` | 10 | 100.0% | 100.0% | 100.0% | 100.0% | 98.3% | 100.0% | 75.0% | 2.00 | 3619 | 69.8% |
| `dev` | `baseline` | 18 | 100.0% | 23.8% | 0.0% | 100.0% | 16.3% | 83.3% | 35.0% | 7.00 | 12014 | 0.0% |
| `dev` | `final` | 18 | 100.0% | 92.1% | 83.3% | 100.0% | 87.1% | 100.0% | 62.5% | 1.94 | 3382 | 71.8% |
| `tuned` | `baseline` | 2 | 100.0% | 28.6% | 0.0% | 100.0% | 20.0% | N/A | N/A | 7.00 | 11961 | 0.0% |
| `tuned` | `final` | 2 | 100.0% | 75.0% | 50.0% | 100.0% | 100.0% | N/A | N/A | 2.50 | 3715 | 68.9% |
| `held_out` | `baseline` | 16 | 100.0% | 26.8% | 0.0% | 100.0% | 18.3% | 100.0% | 51.7% | 7.00 | 12016 | 0.0% |
| `held_out` | `final` | 16 | 100.0% | 96.4% | 87.5% | 100.0% | 93.2% | 100.0% | 72.2% | 2.00 | 3623 | 69.8% |
| `held_out_2` | `baseline` | 14 | 100.0% | 26.5% | 0.0% | 100.0% | 18.6% | 100.0% | 66.7% | 7.00 | 11986 | 0.0% |
| `held_out_2` | `final` | 14 | 92.9% | 100.0% | 85.7% | 90.5% | 96.2% | 100.0% | 72.2% | 1.71 | 3100 | 74.1% |
| `all` | `baseline` | 60 | 100.0% | 26.2% | 0.0% | 100.0% | 18.4% | 94.7% | 43.8% | 7.00 | 12003 | 0.0% |
| `all` | `final` | 60 | 98.3% | 95.8% | 86.7% | 97.8% | 93.2% | 100.0% | 68.9% | 1.93 | 3431 | 71.4% |

## Metrics by Question Type (Final)

| Question Type | Count | Table Recall | Table Prec | Exact Set | Rule Recall | Rule Prec | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `column_mention` | 6 | 91.7% | 100.0% | 83.3% | 86.1% | 94.5% | 1.17 | 2806 | 76.5% |
| `cross_loan_type` | 6 | 100.0% | 95.8% | 83.3% | 100.0% | 88.9% | 3.17 | 5532 | 53.8% |
| `geo_aggregation` | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 2.00 | 3068 | 74.3% |
| `mixed_tables` | 3 | 100.0% | 100.0% | 100.0% | 100.0% | 93.3% | 2.33 | 3656 | 69.5% |
| `multi_table_join` | 7 | 100.0% | 100.0% | 100.0% | 100.0% | 96.4% | 2.43 | 3420 | 71.5% |
| `paraphrase_synonym` | 9 | 100.0% | 100.0% | 100.0% | 100.0% | 97.2% | 1.56 | 2709 | 77.4% |
| `single_table` | 7 | 100.0% | 92.9% | 85.7% | 100.0% | 89.3% | 1.14 | 2694 | 77.5% |
| `typo_or_abbrev` | 7 | 92.9% | 85.7% | 57.1% | 92.9% | 93.6% | 2.00 | 3637 | 69.7% |
| `vague_or_ambiguous` | 3 | 100.0% | 85.7% | 66.7% | 100.0% | 71.1% | 3.00 | 4619 | 61.3% |
| `value_entity_link` | 11 | 100.0% | 97.0% | 90.9% | 100.0% | 97.0% | 1.73 | 3208 | 73.5% |

## Ablations (All, Held-Out, and Held-Out 2)

| Ablation | All Table Recall | All Table Prec | All Rule Recall | All Rule Prec | Held-Out Recall | Held-Out 2 Recall | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline_all` | 100.0% | 26.2% | 100.0% | 18.4% | 100.0% | 100.0% | 7.00 | 12003 | 0.0% |
| `keyword_only` | 87.6% | 87.5% | 100.0% | 18.4% | 89.6% | 89.3% | 1.72 | 5481 | 54.3% |
| `keyword_plus_value` | 89.9% | 85.1% | 100.0% | 18.4% | 89.6% | 95.2% | 1.83 | 5655 | 52.9% |
| `keyword_value_plus_join` | 91.5% | 84.3% | 100.0% | 18.4% | 89.6% | 95.2% | 1.93 | 5742 | 52.2% |
| `keyword_value_join_plus_rules_intent` | 96.7% | 94.9% | 96.1% | 92.9% | 100.0% | 92.9% | 1.82 | 3276 | 72.7% |
| `full_day3_column_prune_off` | 98.3% | 95.8% | 97.8% | 93.2% | 100.0% | 92.9% | 1.93 | 3431 | 71.4% |
| `full_day3_column_prune_on` | 98.3% | 95.8% | 97.8% | 93.2% | 100.0% | 92.9% | 1.93 | 3232 | 73.1% |

## Failure Breakdown by Cause (Final)

| Cause Category | Count |
| --- | ---: |
| missing synonym | 0 |
| ambiguous term | 0 |
| value not linked | 0 |
| join bridge missing | 2 |
| wrong intent flag | 0 |
| other | 1 |

### Individual Missed Questions

| ID | Split | Cause | Missed Tables | Missed Rules | Question |
| --- | --- | --- | --- | --- | --- |
| `q_50` | `held_out_2` | other | - | rule_stage_workflows | Break down rejected group loans in July by reject_reason and rejected_at date. |
| `q_52` | `held_out_2` | join bridge missing | staff | rule_joins_staff_and_snapshots | Which officer_id had the highest total payout_amt in July? |
| `q_55` | `held_out_2` | join bridge missing | outlets | rule_joins_outlet_id | Which clustr had the most opening_90_plus overdue accounts on 31 July? |
