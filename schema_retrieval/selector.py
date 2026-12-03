"""Deterministic normalization, weighted scoring, intent detection, and selection."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from .join_graph import expand_tables_with_bridges, list_join_hints, load_join_graph
    from .models import (
        ColumnSpec,
        ExampleSpec,
        RetrievalContext,
        RetrievalDebug,
        RuleSpec,
        TableContext,
        ValueHint,
    )
    from .value_lookup import find_value_hints_in_question, load_value_index, lookup_value
except ImportError:
    from join_graph import expand_tables_with_bridges, list_join_hints, load_join_graph
    from models import (
        ColumnSpec,
        ExampleSpec,
        RetrievalContext,
        RetrievalDebug,
        RuleSpec,
        TableContext,
        ValueHint,
    )
    from value_lookup import find_value_hints_in_question, load_value_index, lookup_value

logger = logging.getLogger(__name__)

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"

MONTH_TERMS: frozenset[str] = frozenset(
    {
        "jan",
        "january",
        "feb",
        "february",
        "mar",
        "march",
        "apr",
        "april",
        "may",
        "jun",
        "june",
        "jul",
        "july",
        "aug",
        "august",
        "sep",
        "sept",
        "september",
        "oct",
        "october",
        "nov",
        "november",
        "dec",
        "december",
    }
)

PERIOD_INDICATORS: frozenset[str] = MONTH_TERMS | frozenset(
    {
        "date",
        "dates",
        "day",
        "days",
        "daily",
        "month",
        "months",
        "monthly",
        "mtd",
        "period",
        "quarter",
        "week",
        "weekly",
        "year",
        "yearly",
        "today",
        "end",
    }
)

MONEY_UNIT_TERMS: frozenset[str] = frozenset(
    {
        "achieve",
        "achieved",
        "achievement",
        "amount",
        "amounts",
        "amt",
        "approved_amt",
        "assessed_amt",
        "crore",
        "crores",
        "disbursal",
        "disburse",
        "disbursed",
        "disbursement",
        "group_portfolio",
        "group_target",
        "indiv_portfolio",
        "indiv_target",
        "lakh",
        "lakhs",
        "paid",
        "paid_amt",
        "payout",
        "payout_amt",
        "payouts",
        "portfolio",
        "proposed_amt",
        "requested_amt",
        "rupee",
        "rupees",
        "sanctioned",
        "sanctioned_amt",
        "target",
        "targets",
        "value",
        "volume",
    }
)

PROTECTED_STEMS: frozenset[str] = frozenset(
    {
        "access",
        "address",
        "applied",
        "business",
        "class",
        "cross",
        "dues",
        "gross",
        "lending",
        "less",
        "loss",
        "opening",
        "plus",
        "process",
        "progress",
        "status",
        "success",
        "this",
        "wip",
    }
)

TYPO_STOPWORDS: frozenset[str] = frozenset(
    {
        "about",
        "above",
        "across",
        "after",
        "against",
        "among",
        "before",
        "being",
        "below",
        "between",
        "could",
        "count",
        "during",
        "every",
        "fewer",
        "first",
        "having",
        "higher",
        "latest",
        "lower",
        "month",
        "months",
        "number",
        "other",
        "overall",
        "share",
        "should",
        "since",
        "still",
        "their",
        "there",
        "these",
        "those",
        "total",
        "under",
        "until",
        "where",
        "which",
        "while",
        "whose",
        "would",
    }
)


@dataclass(frozen=True)
class SelectorConfig:
    """Configuration controlling retrieval stages, thresholds, and ablations."""

    use_baseline: bool = False
    use_keywords: bool = True
    use_value_linking: bool = True
    use_join_expansion: bool = True
    use_rule_selection: bool = True
    use_intent_flags: bool = True
    use_confidence_fallback: bool = True
    column_prune: bool = False
    max_examples: int = 3
    min_table_score: float = 2.0
    relative_score_ratio: float = 0.35
    confidence_threshold: float = 0.45
    min_top_score: float = 2.0


@dataclass(frozen=True)
class NormalizedQuestion:
    """Normalized tokens, stems, phrases, and temporal signals extracted from a question."""

    raw: str
    lowered_text: str
    space_text: str
    stemmed_space_text: str
    tokens: tuple[str, ...]
    stems: tuple[str, ...]
    exact_token_set: frozenset[str]
    stem_set: frozenset[str]
    period_tokens: tuple[str, ...]
    has_period: bool


def _stem_token(token: str) -> str:
    """Apply conservative plural and verb-suffix stemming without mangling acronyms."""
    if len(token) <= 3 or token in PROTECTED_STEMS or "/" in token or "_" in token:
        return token
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith(("ches", "shes", "xes", "ses")) and len(token) > 5:
        return token[:-2]
    if token.endswith("s") and not token.endswith(("ss", "us", "is")) and len(token) > 3:
        return token[:-1]
    if token.endswith("ed") and len(token) > 5:
        base = token[:-2]
        if base.endswith(("at", "ur", "iz", "rs")):
            return base + "e"
        return base
    return token


def normalize_question(question: str) -> NormalizedQuestion:
    """Normalize casing, punctuation, percentages, plurals/stems, and period cues."""
    raw = question.strip()
    lowered = raw.lower().replace("%", " pct ")
    cleaned = re.sub(r"[^a-z0-9_/\s-]+", " ", lowered)
    collapsed_spaces = re.sub(r"\s+", " ", cleaned).strip()

    raw_tokens = collapsed_spaces.split() if collapsed_spaces else []
    expanded_tokens: list[str] = []
    for tok in raw_tokens:
        expanded_tokens.append(tok)
        if "-" in tok:
            parts = [part for part in tok.split("-") if part]
            expanded_tokens.extend(parts)
            joined = "".join(parts)
            if joined:
                expanded_tokens.append(joined)

    dedup_tokens = tuple(dict.fromkeys(expanded_tokens))
    stems = tuple(dict.fromkeys(_stem_token(tok) for tok in dedup_tokens))
    space_text = " ".join(tok.replace("-", " ") for tok in raw_tokens)
    space_text = re.sub(r"\s+", " ", space_text).strip()
    stemmed_space_text = " ".join(_stem_token(tok) for tok in space_text.split())

    exact_set = frozenset(dedup_tokens)
    stem_set = frozenset(stems)
    period_hits = tuple(
        sorted(
            tok
            for tok in exact_set
            if tok in PERIOD_INDICATORS or re.fullmatch(r"20\d{2}", tok) is not None
        )
    )
    return NormalizedQuestion(
        raw=raw,
        lowered_text=collapsed_spaces,
        space_text=space_text,
        stemmed_space_text=stemmed_space_text,
        tokens=dedup_tokens,
        stems=stems,
        exact_token_set=exact_set,
        stem_set=stem_set,
        period_tokens=period_hits,
        has_period=bool(period_hits),
    )


def _damerau_levenshtein_is_one(a: str, b: str) -> bool:
    """Return True if two strings differ by a single edit (ins/del/sub/adjacent swap)."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    la, lb = len(a), len(b)
    if la == lb:
        diffs = [i for i in range(la) if a[i] != b[i]]
        if len(diffs) == 1:
            return True
        if len(diffs) == 2:
            i, j = diffs
            return j == i + 1 and a[i] == b[j] and a[j] == b[i]
        return False
    short, long = (a, b) if la < lb else (b, a)
    i = j = 0
    edits = 0
    while i < len(short) and j < len(long):
        if short[i] == long[j]:
            i += 1
            j += 1
        else:
            edits += 1
            if edits > 1:
                return False
            j += 1
    return True


def _phrase_matches(
    phrase: str,
    nq: NormalizedQuestion,
    case_sensitive: bool = False,
) -> bool:
    """Check whether a glossary or trigger phrase matches the normalized question."""
    if case_sensitive:
        pattern = r"(?<![A-Za-z0-9_])" + re.escape(phrase) + r"(?![A-Za-z0-9_])"
        return re.search(pattern, nq.raw) is not None

    norm_phrase = phrase.strip().lower().replace("%", " pct ")
    if " " in norm_phrase or "-" in norm_phrase or "/" in norm_phrase:
        if norm_phrase in nq.exact_token_set:
            return True
        space_phrase = norm_phrase.replace("-", " ")
        pattern = r"(?<![a-z0-9_])" + re.escape(space_phrase) + r"(?![a-z0-9_])"
        if re.search(pattern, nq.space_text) is not None:
            return True
        stemmed_phrase = " ".join(_stem_token(tok) for tok in space_phrase.split())
        stemmed_pattern = r"(?<![a-z0-9_])" + re.escape(stemmed_phrase) + r"(?![a-z0-9_])"
        return re.search(stemmed_pattern, nq.stemmed_space_text) is not None

    phrase_stem = _stem_token(norm_phrase)
    return norm_phrase in nq.exact_token_set or phrase_stem in nq.stem_set


def _load_json(path: Path, description: str) -> dict[str, Any]:
    """Load a JSON file from disk with a clear missing-file error."""
    if not path.exists():
        raise FileNotFoundError(f"Missing {description} file at '{path}'.")
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _score_tables_from_glossary(
    nq: NormalizedQuestion,
    glossary: dict[str, Any],
    all_tables: list[str],
) -> tuple[dict[str, float], set[str]]:
    """Score tables using weighted glossary matches plus 1-edit typo fallback."""
    scores: dict[str, float] = {tbl: 0.0 for tbl in all_tables}
    matched_tokens: set[str] = set()
    scored_canonicals: set[str] = set()
    single_word_terms: dict[str, dict[str, float]] = {}

    for entry in glossary.get("terms", []):
        phrase = str(entry["phrase"])
        case_sensitive = bool(entry.get("case_sensitive", False))
        weights: dict[str, float] = entry.get("tables", {})
        if not case_sensitive and " " not in phrase and "-" not in phrase and len(phrase) >= 5:
            single_word_terms[phrase.lower()] = weights

        canonical = phrase if case_sensitive else _stem_token(phrase.lower())
        if canonical in scored_canonicals:
            continue

        if _phrase_matches(phrase, nq, case_sensitive=case_sensitive):
            for tbl, weight in weights.items():
                if tbl in scores:
                    scores[tbl] += float(weight)
            scored_canonicals.add(canonical)
            matched_tokens.add(phrase.lower())
            if not case_sensitive:
                matched_tokens.add(canonical)

    # Deterministic 1-edit misspelling fallback on unmatched tokens of length >= 5.
    for tok in nq.tokens:
        if len(tok) < 5 or tok in TYPO_STOPWORDS or tok in matched_tokens:
            continue
        if _stem_token(tok) in matched_tokens:
            continue
        for term, weights in sorted(single_word_terms.items()):
            if _damerau_levenshtein_is_one(tok, term):
                canonical = _stem_token(term)
                if canonical not in scored_canonicals:
                    for tbl, weight in weights.items():
                        if tbl in scores:
                            scores[tbl] += float(weight) * 0.85
                    scored_canonicals.add(canonical)
                matched_tokens.add(term)
                break

    return scores, matched_tokens


def _link_values_with_typo_fallback(
    nq: NormalizedQuestion,
    value_index: dict[str, Any],
) -> list[ValueHint]:
    """Find categorical value hints via exact lookup plus 1-edit typo matching."""
    hints = find_value_hints_in_question(nq.raw, index=value_index)
    seen: set[tuple[str, str, str]] = {(h.table, h.column, h.canonical_value) for h in hints}

    value_map: dict[str, list[dict[str, str]]] = value_index.get("value_to_columns", {})
    candidate_keys = [k for k in sorted(value_map) if len(k) >= 5 and " " not in k]

    for tok in nq.tokens:
        if len(tok) < 5 or tok in TYPO_STOPWORDS or tok in value_map:
            continue
        for key in candidate_keys:
            if _damerau_levenshtein_is_one(tok, key):
                for hint in lookup_value(key, index=value_index):
                    dedup_key = (hint.table, hint.column, hint.canonical_value)
                    if dedup_key not in seen:
                        seen.add(dedup_key)
                        hints.append(hint.model_copy(update={"query_term": f"{tok} (~{key})"}))
                break

    return hints


def _detect_intent_flags(
    nq: NormalizedQuestion,
    value_hints: list[ValueHint],
) -> dict[str, bool]:
    """Detect domain intent flags (loan scope, cross-loan, geo aggregation, targets, etc.)."""
    has_group_signal = any(
        _phrase_matches(p, nq, case_sensitive=(p == "GO"))
        for p in (
            "group",
            "group loan",
            "group loans",
            "group file",
            "group files",
            "jlg",
            "grt",
            "GO",
            "group officer",
            "enrolment",
            "enrollment",
            "group training",
            "group validation",
            "bureau check",
            "credit review",
            "scheme",
            "stage_status",
            "paid_amt",
            "paid_at",
            "created_ts",
        )
    )
    has_indiv_signal = any(
        _phrase_matches(p, nq)
        for p in (
            "individual",
            "individual loan",
            "individual loans",
            "ind",
            "int",
            "io",
            "individual officer",
            "ntb",
            "rpt",
            "grd",
            "graduated",
            "loan_product",
            "customer_segment",
            "file_status",
            "underwriting",
            "underwriter",
            "credit ok",
            "ops check",
            "rjct",
            "wip",
            "payout_amt",
            "payout_at",
            "applied_at",
            "outlet_id",
        )
    )
    explicit_cross_phrases = (
        "both loan types",
        "both loans",
        "both group and individual",
        "group and individual",
        "individual and group",
        "across loan types",
        "all loan types",
        "across both",
        "jlg and ind",
        "ind and jlg",
        "loan types",
        "loan type",
        "overall payout",
        "total payouts",
        "combined payout",
        "combined payouts",
    )
    has_explicit_cross = any(_phrase_matches(p, nq) for p in explicit_cross_phrases)

    has_target_achievement = any(
        _phrase_matches(p, nq)
        for p in ("target", "targets", "achievement", "achieve", "achieved", "goal", "quota")
    )
    # Achievement/target without restricting to group-only or individual-only requires both loan
    # tables plus outlet_targets.
    cross_loan_type = has_explicit_cross or (
        (has_group_signal and has_indiv_signal)
        or (has_target_achievement and not has_group_signal and not has_indiv_signal)
    )

    group_only = has_group_signal and not has_indiv_signal and not cross_loan_type
    individual_only = has_indiv_signal and not has_group_signal and not cross_loan_type

    geo_terms = (
        "outlet",
        "outlets",
        "branch",
        "branches",
        "cluster",
        "clusters",
        "zone",
        "zones",
        "state",
        "states",
        "tier",
        "tiers",
        "portfolio",
        "by zone",
        "by cluster",
        "by outlet",
        "by branch",
        "by state",
        "by tier",
        "each zone",
        "each cluster",
        "each outlet",
        "per zone",
        "per cluster",
        "per outlet",
    )
    has_geo_value = any(h.table == "outlets" for h in value_hints)
    geo_aggregation = has_geo_value or any(_phrase_matches(p, nq) for p in geo_terms)

    overdue_intent = any(
        _phrase_matches(p, nq)
        for p in ("overdue", "cured", "dpd", "dues", "opening_current", "par", "delinquency")
    )
    attendance_intent = any(
        _phrase_matches(p, nq, case_sensitive=(p in {"PR", "AB", "CL", "SL", "HD"}))
        for p in (
            "attendance",
            "present",
            "absent",
            "absence",
            "leave",
            "half day",
            "holiday",
            "scheduled days",
            "working days",
            "lwp",
            "wo/pr",
            "ph/pr",
            "hd/cl",
            "PR",
            "AB",
            "CL",
            "SL",
            "HD",
        )
    )
    money_unit_intent = bool(nq.exact_token_set & MONEY_UNIT_TERMS) or bool(
        nq.stem_set & MONEY_UNIT_TERMS
    )
    period_filter_intent = nq.has_period

    return {
        "cross_loan_type": cross_loan_type,
        "group_only": group_only,
        "individual_only": individual_only,
        "geo_aggregation": geo_aggregation,
        "target_achievement": has_target_achievement,
        "overdue_intent": overdue_intent,
        "attendance_intent": attendance_intent,
        "money_unit": money_unit_intent,
        "period_filter": period_filter_intent,
    }


def _select_rules(
    nq: NormalizedQuestion,
    all_rules: list[RuleSpec],
    selected_tables: list[str],
    intents: dict[str, bool],
) -> list[RuleSpec]:
    """Select business rules by trigger keywords, selected tables, and safety intents."""
    selected_set = set(selected_tables)
    has_loan_table = bool(selected_set & {"group_loans", "individual_loans"})
    is_multi_table = len(selected_set) > 1
    chosen: list[RuleSpec] = []

    always_for_table: dict[str, set[str]] = {
        "overdue_daily": {"rule_overdue_daily_stock_and_rate"},
        "staff_attendance": {"rule_attendance_credit_and_pct"},
        "outlet_targets": {
            "rule_targets_daily_and_achievement",
            "rule_currency_units_and_rupee_to_crore",
        },
        "individual_loans": {"rule_individual_zone_and_summary_status"},
        "staff": {"rule_staff_positions_and_dirty_data"},
    }

    for rule in all_rules:
        include = False

        # Trigger keyword match against normalized question.
        if any(
            _phrase_matches(
                kw, nq, case_sensitive=(kw in {"go", "oh", "pr", "hd", "cl", "sl", "ab"})
            )
            for kw in rule.trigger_keywords
        ):
            # Only trigger rule if at least one related table is selected (or no table filter yet).
            if not selected_set or (set(rule.related_tables) & selected_set):
                include = True

        # Safety-net table-anchored rules.
        for tbl in selected_set:
            if rule.id in always_for_table.get(tbl, set()):
                include = True

        # Multi-table join rules when relevant pairs are present.
        if is_multi_table and rule.id == "rule_joins_outlet_id" and "outlets" in selected_set:
            include = True
        if (
            is_multi_table
            and rule.id == "rule_joins_staff_and_snapshots"
            and "staff" in selected_set
        ):
            include = True

        # Mandatory safety rules from specification (1d & 1f).
        if intents.get("money_unit") and rule.id == "rule_currency_units_and_rupee_to_crore":
            include = True
        if (
            intents.get("period_filter")
            and has_loan_table
            and rule.id in {"rule_event_timestamps_over_stage", "rule_date_coverage"}
        ):
            include = True
        if intents.get("cross_loan_type") and rule.id in {
            "rule_paid_out_definition",
            "rule_currency_units_and_rupee_to_crore",
            "rule_event_timestamps_over_stage",
        }:
            include = True
        if intents.get("target_achievement") and rule.id in {
            "rule_targets_daily_and_achievement",
            "rule_paid_out_definition",
            "rule_currency_units_and_rupee_to_crore",
        }:
            include = True

        if include:
            chosen.append(rule)

    return chosen


def _prune_table_columns(
    table: TableContext,
    nq: NormalizedQuestion,
    value_hints: list[ValueHint],
) -> TableContext:
    """Conservatively prune non-essential columns when column_prune=True."""
    hinted_cols = {h.column for h in value_hints if h.table == table.name}
    key_cols = set(table.key_columns)
    kept: list[ColumnSpec] = []

    always_status_or_dim = {
        "stage",
        "stage_status",
        "file_status",
        "staff_status",
        "attendance_code",
        "loan_type",
        "position",
        "zone_name",
        "zone",
        "cluster_name",
        "outlet_name",
        "loan_product",
        "scheme",
        "customer_segment",
    }

    for col in table.columns:
        if col.name == "summary_status":
            continue
        is_key = col.is_key or col.name in key_cols
        is_time = (
            "timestamp" in col.type
            or col.type == "date"
            or col.name.endswith(("_at", "_ts", "_on", "_day", "_date"))
        )
        is_amount_or_metric = col.unit in {"rupees", "crore"} or any(
            k in col.name
            for k in ("amt", "target", "portfolio", "overdue", "opening", "dues", "cured")
        )
        is_status_or_core_dim = col.name in always_status_or_dim
        is_mentioned = (
            col.name in nq.exact_token_set
            or col.name in hinted_cols
            or any(_phrase_matches(word, nq) for word in col.name.split("_") if len(word) >= 4)
        )
        if is_key or is_time or is_amount_or_metric or is_status_or_core_dim or is_mentioned:
            kept.append(col)

    if not kept:
        kept = list(table.columns)
    return table.model_copy(update={"columns": kept})


def _select_top_examples(
    nq: NormalizedQuestion,
    all_examples: list[ExampleSpec],
    selected_tables: list[str],
    selected_rule_ids: set[str],
    max_examples: int,
) -> list[ExampleSpec]:
    """Rank examples by table, keyword, and rule overlap and return top-k."""
    if max_examples <= 0 or not all_examples:
        return []
    selected_set = set(selected_tables)
    scored: list[tuple[float, str, ExampleSpec]] = []

    for ex in all_examples:
        ex_tables = set(ex.tables_used)
        union_tables = ex_tables | selected_set
        table_jaccard = len(ex_tables & selected_set) / len(union_tables) if union_tables else 0.0

        ex_nq = normalize_question(ex.question)
        q_stems = nq.stem_set - TYPO_STOPWORDS
        ex_stems = ex_nq.stem_set - TYPO_STOPWORDS
        kw_overlap = (
            len(q_stems & ex_stems) / len(q_stems | ex_stems) if (q_stems | ex_stems) else 0.0
        )

        ex_rules = set(ex.rules_applied)
        rule_overlap = len(ex_rules & selected_rule_ids) / len(ex_rules) if ex_rules else 0.0

        total = 3.0 * table_jaccard + 2.0 * kw_overlap + 1.0 * rule_overlap
        scored.append((total, ex.id, ex))

    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored[:max_examples]]


def _compute_confidence(
    scores: dict[str, float],
    selected_tables: list[str],
    config: SelectorConfig,
) -> tuple[float, str | None]:
    """Compute confidence from top score and margin over best unselected table."""
    if not scores:
        return 0.0, "no_table_matched"

    selected_set = set(selected_tables)
    top_score = max(scores.values(), default=0.0)
    if top_score <= 0.0 or not selected_set:
        return 0.0, "no_table_matched"

    unselected_scores = [val for tbl, val in scores.items() if tbl not in selected_set]
    best_unselected = max(unselected_scores, default=0.0)
    lowest_selected = min((scores[tbl] for tbl in selected_set), default=top_score)
    margin = max(0.0, lowest_selected - best_unselected) if unselected_scores else top_score

    top_norm = min(1.0, top_score / 6.0)
    margin_norm = min(1.0, margin / 4.0)
    confidence = round(0.65 * top_norm + 0.35 * margin_norm, 4)

    if top_score < config.min_top_score or confidence < config.confidence_threshold:
        return confidence, "low_confidence"
    return confidence, None


def select_context(
    question: str,
    data_dir: Path | None = None,
    config: SelectorConfig | None = None,
) -> RetrievalContext:
    """Run deterministic normalization, scoring, value linking, join expansion, and fallback."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string.")

    cfg = config or SelectorConfig()
    resolved_dir = data_dir or DATA_DIR
    cleaned_question = question.strip()
    nq = normalize_question(cleaned_question)

    schema_payload = _load_json(resolved_dir / "schema_cards.json", "schema cards")
    tables_dict = schema_payload.get("tables", {})
    all_table_names = sorted(tables_dict)
    all_cards = {name: TableContext.model_validate(tables_dict[name]) for name in all_table_names}

    join_graph = load_join_graph(resolved_dir / "join_graph.json")
    rules_payload = _load_json(resolved_dir / "rules.json", "business rules")
    all_rules = [RuleSpec.model_validate(item) for item in rules_payload.get("rules", [])]

    value_index = load_value_index(resolved_dir / "value_index.json")
    examples_payload = _load_json(resolved_dir / "examples.json", "few-shot examples")
    all_examples = [
        ExampleSpec.model_validate(item) for item in examples_payload.get("examples", [])
    ]

    glossary = _load_json(resolved_dir / "glossary.json", "glossary")

    # Baseline mode (Day 1 exact parity for ablations and comparison).
    if cfg.use_baseline:
        all_hints = list_join_hints(graph=join_graph, primary_only=False)
        raw_value_hints = find_value_hints_in_question(cleaned_question, index=value_index)
        all_tables = [all_cards[name] for name in all_table_names]
        return RetrievalContext(
            question=cleaned_question,
            tables=all_tables,
            join_hints=all_hints,
            rules=all_rules,
            value_hints=raw_value_hints,
            examples=all_examples,
            confidence=1.0,
            scores={name: 1.0 for name in all_table_names},
            debug=RetrievalDebug(
                mode="baseline_full_schema",
                table_count=len(all_tables),
                rule_count=len(all_rules),
                example_count=len(all_examples),
                value_hint_count=len(raw_value_hints),
                join_hint_count=len(all_hints),
                table_scores={name: 1.0 for name in all_table_names},
                selected_tables_before_join=all_table_names,
                bridge_tables_added=[],
                intent_flags=[],
                fallback_reason=None,
                column_prune_enabled=False,
                normalized_question=nq.space_text,
            ),
        )

    # Step 1b: Glossary keyword scoring.
    if cfg.use_keywords:
        scores, _ = _score_tables_from_glossary(nq, glossary=glossary, all_tables=all_table_names)
    else:
        scores = {name: 0.0 for name in all_table_names}

    # Step 1c: Value linking + table score boost.
    raw_value_hints = (
        _link_values_with_typo_fallback(nq, value_index=value_index)
        if cfg.use_value_linking
        else []
    )
    if cfg.use_value_linking and raw_value_hints:
        table_boosts: dict[str, float] = {}
        for hint in raw_value_hints:
            if hint.table in scores:
                if hint.table == "overdue_daily" and hint.column == "loan_type":
                    boost = 1.0
                elif hint.column in {"stage_status", "file_status"}:
                    boost = 1.5
                elif hint.column in {"zone", "zone_name"}:
                    boost = 2.2
                else:
                    boost = 3.0
                table_boosts[hint.table] = max(table_boosts.get(hint.table, 0.0), boost)
        for tbl, boost in table_boosts.items():
            scores[tbl] += boost

    # Step 1f: Intent detection and loan-type / geo adjustments.
    intents = _detect_intent_flags(nq, raw_value_hints) if cfg.use_intent_flags else {}
    active_intent_flags = sorted(k for k, v in intents.items() if v)

    if cfg.use_intent_flags:
        if intents.get("cross_loan_type"):
            scores["group_loans"] += 4.0
            scores["individual_loans"] += 4.0
        elif intents.get("group_only"):
            scores["group_loans"] += 2.0
            # Suppress generic shared-loan score on individual_loans when query is group-only.
            scores["individual_loans"] = 0.0
        elif intents.get("individual_only"):
            scores["individual_loans"] += 2.0
            scores["group_loans"] = 0.0

        if intents.get("geo_aggregation"):
            scores["outlets"] += 3.0
        if intents.get("target_achievement"):
            scores["outlet_targets"] += 3.5
            scores["outlets"] += 2.0
        if intents.get("overdue_intent"):
            scores["overdue_daily"] += 2.5
        if intents.get("attendance_intent"):
            scores["staff_attendance"] += 2.5

    top_score = max(scores.values(), default=0.0)
    cutoff = max(cfg.min_table_score, top_score * cfg.relative_score_ratio)
    initial_selected = [
        name for name in all_table_names if top_score > 0.0 and scores[name] >= cutoff
    ]

    # Force mandatory tables for detected intents before join expansion.
    if cfg.use_intent_flags and initial_selected:
        if intents.get("cross_loan_type"):
            for tbl in ("group_loans", "individual_loans"):
                if tbl not in initial_selected:
                    initial_selected.append(tbl)
        if intents.get("geo_aggregation") and "outlets" not in initial_selected:
            initial_selected.append("outlets")
        if intents.get("target_achievement"):
            for tbl in ("outlet_targets", "outlets"):
                if tbl not in initial_selected:
                    initial_selected.append(tbl)
        initial_selected = sorted(set(initial_selected))

    # Step 1i: Confidence and fallback check.
    confidence, fallback_reason = _compute_confidence(
        scores=scores,
        selected_tables=initial_selected,
        config=cfg,
    )

    if cfg.use_confidence_fallback and fallback_reason is not None:
        final_table_names = list(all_table_names)
        bridge_tables: list[str] = []
        join_hints = list_join_hints(graph=join_graph, primary_only=False)
        selected_rules = list(all_rules)
        filtered_value_hints = list(raw_value_hints)
        mode = "fallback_full_schema"
    else:
        mode = "scored_retrieval"
        fallback_reason = None
        if cfg.use_join_expansion and initial_selected:
            # Sibling loan fact tables alone combine via UNION ALL and do not need outlets bridge.
            if set(initial_selected) == {"group_loans", "individual_loans"}:
                final_table_names = sorted(initial_selected)
                bridge_tables = []
                join_hints = []
            else:
                final_table_names, bridge_tables, join_hints = expand_tables_with_bridges(
                    initial_selected, graph=join_graph
                )
        else:
            final_table_names = sorted(initial_selected)
            bridge_tables = []
            final_set = set(final_table_names)
            join_hints = [
                hint
                for hint in list_join_hints(graph=join_graph, primary_only=False)
                if hint.from_table in final_set and hint.to_table in final_set
            ]

        final_set = set(final_table_names)
        filtered_value_hints = [h for h in raw_value_hints if h.table in final_set]

        if cfg.use_rule_selection:
            selected_rules = _select_rules(
                nq=nq,
                all_rules=all_rules,
                selected_tables=final_table_names,
                intents=intents,
            )
        else:
            selected_rules = list(all_rules)

    # Step 1g: Column handling (all columns by default; optional conservative prune).
    selected_tables: list[TableContext] = []
    for name in final_table_names:
        card = all_cards[name]
        if cfg.column_prune:
            card = _prune_table_columns(card, nq=nq, value_hints=filtered_value_hints)
        selected_tables.append(card)

    # Step 1h: Top 2-3 few-shot examples.
    selected_rule_ids = {r.id for r in selected_rules}
    selected_examples = _select_top_examples(
        nq=nq,
        all_examples=all_examples,
        selected_tables=final_table_names,
        selected_rule_ids=selected_rule_ids,
        max_examples=cfg.max_examples,
    )

    rounded_scores = {k: round(v, 4) for k, v in sorted(scores.items())}
    return RetrievalContext(
        question=cleaned_question,
        tables=selected_tables,
        join_hints=join_hints,
        rules=selected_rules,
        value_hints=filtered_value_hints,
        examples=selected_examples,
        confidence=confidence,
        scores=rounded_scores,
        debug=RetrievalDebug(
            mode=mode,
            table_count=len(selected_tables),
            rule_count=len(selected_rules),
            example_count=len(selected_examples),
            value_hint_count=len(filtered_value_hints),
            join_hint_count=len(join_hints),
            table_scores=rounded_scores,
            selected_tables_before_join=sorted(initial_selected),
            bridge_tables_added=bridge_tables,
            intent_flags=active_intent_flags,
            fallback_reason=fallback_reason,
            column_prune_enabled=cfg.column_prune,
            normalized_question=nq.space_text,
        ),
    )
