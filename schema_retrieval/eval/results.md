# Schema Retrieval Evaluation Results

> **Caveat**: Evaluation questions are self-written from domain rules; results are optimistic compared to the 19 unseen hidden grading questions.
> **Token note**: Approximate token counts are computed deterministically as len(json) / 4.

Evaluated **72** questions: `sample` (10), `dev` (18), `tuned` (2), `held_out` (16), `held_out_2 (mostly unseen)` (14), `held_out_3 (unseen)` (12).

## Before (Pre-Recall Pass) vs After (Fuzzy Typos, Staff/Col Triggers & Recall Gates)

| Split | Stage | Count | Table Recall | Table Prec | Exact Set | Rule Recall | Rule Prec | Value Hit | Value Prec | Approx Tokens (`chars/4`) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sample` | `before` | 10 | 100.0% | 100.0% | 100.0% | 100.0% | 98.3% | 100.0% | 75.0% | 3619 |
| `sample` | `after` | 10 | 100.0% | 100.0% | 100.0% | 100.0% | 64.1% | 100.0% | 75.0% | 3991 |
| `dev` | `before` | 18 | 100.0% | 92.1% | 83.3% | 100.0% | 87.1% | 100.0% | 62.5% | 3382 |
| `dev` | `after` | 18 | 100.0% | 92.1% | 83.3% | 100.0% | 53.0% | 100.0% | 62.5% | 3683 |
| `tuned` | `before` | 2 | 100.0% | 75.0% | 50.0% | 100.0% | 100.0% | N/A | N/A | 3715 |
| `tuned` | `after` | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 75.0% | N/A | N/A | 3310 |
| `held_out` | `before` | 16 | 100.0% | 96.4% | 87.5% | 100.0% | 93.2% | 100.0% | 72.2% | 3623 |
| `held_out` | `after` | 16 | 100.0% | 96.4% | 87.5% | 100.0% | 55.9% | 100.0% | 72.2% | 3899 |
| `held_out_2 (mostly unseen)` | `before` | 14 | 92.9% | 100.0% | 85.7% | 90.5% | 96.2% | 100.0% | 72.2% | 3100 |
| `held_out_2 (mostly unseen)` | `after` | 14 | 100.0% | 100.0% | 100.0% | 100.0% | 67.1% | 100.0% | 72.2% | 3416 |
| `all_previous_60` | `before` | 60 | 98.3% | 95.8% | 86.7% | 97.8% | 93.2% | 100.0% | 68.9% | 3431 |
| `all_previous_60` | `after` | 60 | 100.0% | 96.7% | 91.7% | 100.0% | 59.6% | 100.0% | 68.9% | 3717 |

## Separate Evaluation on New `held_out_3` (Unseen, Not Tuned)

| Config | Count | Table Recall | Table Prec | Exact Set | Rule Recall | Rule Prec | Value Hit | Value Prec | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 12 | 100.0% | 30.9% | 0.0% | 100.0% | 20.6% | 85.7% | 51.5% | 7.00 | 12056 | 0.0% |
| `final` | 12 | 95.8% | 93.7% | 75.0% | 95.3% | 60.2% | 100.0% | 77.1% | 2.33 | 4239 | 64.8% |

## Split Summary: Baseline vs Final (`column_prune=False`)

| Split | Config | Count | Table Recall | Table Prec | Exact Set | Rule Recall | Rule Prec | Value Hit | Value Prec | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sample` | `baseline` | 10 | 100.0% | 28.6% | 0.0% | 100.0% | 22.0% | 100.0% | 33.3% | 7.00 | 11992 | 0.0% |
| `sample` | `final` | 10 | 100.0% | 100.0% | 100.0% | 100.0% | 64.1% | 100.0% | 75.0% | 2.00 | 3991 | 66.7% |
| `dev` | `baseline` | 18 | 100.0% | 23.8% | 0.0% | 100.0% | 16.3% | 83.3% | 35.0% | 7.00 | 12014 | 0.0% |
| `dev` | `final` | 18 | 100.0% | 92.1% | 83.3% | 100.0% | 53.0% | 100.0% | 62.5% | 1.94 | 3683 | 69.3% |
| `tuned` | `baseline` | 2 | 100.0% | 28.6% | 0.0% | 100.0% | 20.0% | N/A | N/A | 7.00 | 11961 | 0.0% |
| `tuned` | `final` | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 75.0% | N/A | N/A | 2.00 | 3310 | 72.3% |
| `held_out` | `baseline` | 16 | 100.0% | 26.8% | 0.0% | 100.0% | 18.3% | 100.0% | 51.7% | 7.00 | 12016 | 0.0% |
| `held_out` | `final` | 16 | 100.0% | 96.4% | 87.5% | 100.0% | 55.9% | 100.0% | 72.2% | 2.00 | 3899 | 67.5% |
| `held_out_2 (mostly unseen)` | `baseline` | 14 | 100.0% | 26.5% | 0.0% | 100.0% | 18.6% | 100.0% | 66.7% | 7.00 | 11986 | 0.0% |
| `held_out_2 (mostly unseen)` | `final` | 14 | 100.0% | 100.0% | 100.0% | 100.0% | 67.1% | 100.0% | 72.2% | 1.86 | 3416 | 71.5% |
| `held_out_3 (unseen)` | `baseline` | 12 | 100.0% | 30.9% | 0.0% | 100.0% | 20.6% | 85.7% | 51.5% | 7.00 | 12056 | 0.0% |
| `held_out_3 (unseen)` | `final` | 12 | 95.8% | 93.7% | 75.0% | 95.3% | 60.2% | 100.0% | 77.1% | 2.33 | 4239 | 64.8% |
| `all` | `baseline` | 72 | 100.0% | 27.0% | 0.0% | 100.0% | 18.8% | 92.3% | 45.5% | 7.00 | 12012 | 0.0% |
| `all` | `final` | 72 | 99.3% | 96.2% | 88.9% | 99.2% | 59.7% | 100.0% | 71.1% | 2.01 | 3804 | 68.3% |

## Metrics by Question Type (Final)

| Question Type | Count | Table Recall | Table Prec | Exact Set | Rule Recall | Rule Prec | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `column_mention` | 9 | 100.0% | 100.0% | 100.0% | 100.0% | 48.9% | 1.33 | 3420 | 71.4% |
| `cross_loan_type` | 7 | 92.9% | 96.4% | 71.4% | 94.3% | 63.3% | 3.00 | 5537 | 53.8% |
| `geo_aggregation` | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 2.00 | 3068 | 74.3% |
| `mixed_tables` | 3 | 100.0% | 100.0% | 100.0% | 100.0% | 88.9% | 2.33 | 3650 | 69.6% |
| `multi_table_join` | 8 | 100.0% | 100.0% | 100.0% | 100.0% | 81.2% | 2.50 | 3764 | 68.7% |
| `paraphrase_synonym` | 11 | 100.0% | 100.0% | 100.0% | 98.5% | 63.3% | 1.55 | 3120 | 74.0% |
| `single_table` | 8 | 100.0% | 93.8% | 87.5% | 100.0% | 41.5% | 1.12 | 3039 | 74.7% |
| `typo_or_abbrev` | 9 | 100.0% | 94.4% | 88.9% | 100.0% | 77.2% | 2.11 | 3634 | 69.7% |
| `vague_or_ambiguous` | 4 | 100.0% | 78.6% | 50.0% | 100.0% | 6.7% | 4.00 | 6158 | 48.5% |
| `value_entity_link` | 12 | 100.0% | 94.5% | 83.3% | 100.0% | 54.2% | 1.83 | 3688 | 69.5% |

## Ablations (All, Held-Out, Held-Out 2, and Held-Out 3)

| Ablation | All Table Recall | All Table Prec | All Rule Recall | All Rule Prec | Held-Out Recall | Held-Out 2 Recall | Held-Out 3 Recall | Avg Tables | Approx Tokens (`chars/4`) | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline_all` | 100.0% | 27.0% | 100.0% | 18.8% | 100.0% | 100.0% | 100.0% | 7.00 | 12012 | 0.0% |
| `keyword_only` | 87.0% | 84.7% | 100.0% | 18.8% | 89.6% | 89.3% | 82.6% | 1.78 | 5600 | 53.4% |
| `keyword_plus_value` | 89.3% | 82.9% | 100.0% | 18.8% | 89.6% | 95.2% | 86.8% | 1.90 | 5788 | 51.8% |
| `keyword_value_plus_join` | 91.2% | 81.6% | 100.0% | 18.8% | 89.6% | 95.2% | 89.6% | 2.04 | 5908 | 50.8% |
| `keyword_value_join_plus_rules_intent` | 96.5% | 94.6% | 96.4% | 59.4% | 100.0% | 100.0% | 87.5% | 1.82 | 3541 | 70.5% |
| `full_day3_column_prune_off` | 99.3% | 96.2% | 99.2% | 59.7% | 100.0% | 100.0% | 95.8% | 2.01 | 3804 | 68.3% |
| `full_day3_column_prune_on` | 99.3% | 96.2% | 99.2% | 59.7% | 100.0% | 100.0% | 95.8% | 2.01 | 3608 | 70.0% |

## Failure Breakdown by Cause (Final)

| Cause Category | Count |
| --- | ---: |
| missing synonym | 0 |
| ambiguous term | 0 |
| value not linked | 0 |
| join bridge missing | 0 |
| wrong intent flag | 1 |
| other | 1 |

### Individual Missed Questions

| ID | Split | Cause | Missed Tables | Missed Rules | Question |
| --- | --- | --- | --- | --- | --- |
| `q_66` | `held_out_3` | wrong intent flag | group_loans, individual_loans | rule_event_timestamps_over_stage, rule_paid_out_definition | Rank zones by total attainment vs budget across both group and individual lending in May. |
| `q_68` | `held_out_3` | other | - | rule_date_coverage | Breakdown of top-up JLG money disbursed in crores across Andhra Pradesh outlets during Apr-Jul. |
