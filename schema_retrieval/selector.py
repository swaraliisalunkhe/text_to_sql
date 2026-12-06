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

EXPLICIT_MONEY_TERMS: frozenset[str] = frozenset(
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
        "group_portfolio",
        "group_target",
        "how much",
        "indiv_portfolio",
        "indiv_target",
        "lakh",
        "lakhs",
        "money",
        "paid_amt",
        "payout_amt",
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

PAYOUT_ACTION_TERMS: frozenset[str] = frozenset(
    {
        "disbursal",
        "disburse",
        "disbursed",
        "disbursement",
        "paid",
        "payout",
        "payouts",
    }
)

COUNT_ONLY_PHRASES: tuple[str, ...] = (
    "how many",
    "count",
    "number of",
    "fewer than",
    "more than",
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
        "almost",
        "along",
        "already",
        "always",
        "among",
        "another",
        "anything",
        "around",
        "average",
        "because",
        "before",
        "being",
        "below",
        "between",
        "broken",
        "close",
        "closed",
        "common",
        "compare",
        "complete",
        "could",
        "count",
        "detail",
        "details",
        "during",
        "earliest",
        "either",
        "empty",
        "ended",
        "ending",
        "entire",
        "every",
        "everything",
        "example",
        "exceptions",
        "execution",
        "extra",
        "fewer",
        "figure",
        "figures",
        "filter",
        "final",
        "first",
        "following",
        "format",
        "further",
        "general",
        "getting",
        "gives",
        "giving",
        "greater",
        "happening",
        "having",
        "header",
        "higher",
        "highest",
        "history",
        "however",
        "ignore",
        "include",
        "including",
        "inside",
        "instead",
        "items",
        "keeping",
        "largest",
        "lately",
        "later",
        "latest",
        "least",
        "level",
        "levels",
        "likely",
        "listed",
        "little",
        "looking",
        "lower",
        "lowest",
        "making",
        "maximum",
        "median",
        "metric",
        "metrics",
        "minimum",
        "missing",
        "month",
        "months",
        "nearly",
        "neither",
        "never",
        "newest",
        "normal",
        "normally",
        "nothing",
        "number",
        "numbers",
        "oldest",
        "order",
        "other",
        "others",
        "outside",
        "overall",
        "overview",
        "particular",
        "parts",
        "passed",
        "percent",
        "percentage",
        "perform",
        "performance",
        "period",
        "periods",
        "place",
        "places",
        "point",
        "points",
        "possible",
        "prevent",
        "prevented",
        "prevents",
        "previous",
        "prior",
        "process",
        "produce",
        "produced",
        "produces",
        "provide",
        "quarter",
        "quarterly",
        "quick",
        "quickly",
        "quote",
        "quotes",
        "range",
        "ranges",
        "ranked",
        "ranking",
        "ratio",
        "ratios",
        "reads",
        "reading",
        "recent",
        "recently",
        "record",
        "records",
        "related",
        "remaining",
        "report",
        "reported",
        "reports",
        "require",
        "result",
        "results",
        "return",
        "returned",
        "review",
        "running",
        "sample",
        "second",
        "section",
        "separate",
        "separately",
        "separator",
        "several",
        "share",
        "shared",
        "shares",
        "short",
        "should",
        "showing",
        "shown",
        "shows",
        "similar",
        "simple",
        "simply",
        "since",
        "single",
        "small",
        "smaller",
        "smallest",
        "sometimes",
        "somewhat",
        "sorted",
        "specific",
        "split",
        "standard",
        "started",
        "starting",
        "starts",
        "stated",
        "statement",
        "statements",
        "status",
        "still",
        "stuff",
        "summary",
        "table",
        "tables",
        "taken",
        "taking",
        "their",
        "there",
        "these",
        "thing",
        "things",
        "third",
        "those",
        "though",
        "three",
        "through",
        "times",
        "together",
        "total",
        "totals",
        "trailing",
        "trend",
        "trends",
        "under",
        "unique",
        "unless",
        "until",
        "update",
        "updated",
        "using",
        "usual",
        "usually",
        "values",
        "various",
        "versus",
        "where",
        "whether",
        "which",
        "while",
        "whose",
        "within",
        "without",
        "worked",
        "working",
        "works",
        "would",
        "wrong",
        "yesterday",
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
    low_weight_rule_threshold: float = 0.7
    max_low_weight_rules: int = 3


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


def _damerau_levenshtein(a: str, b: str, max_dist: int = 2) -> int | None:
    """Compute bounded restricted Damerau-Levenshtein distance up to max_dist."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if abs(la - lb) > max_dist:
        return None
    dp = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        dp[i][0] = i
    for j in range(lb + 1):
        dp[0][j] = j
    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            best = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                best = min(best, dp[i - 2][j - 2] + 1)
            dp[i][j] = best
    dist = dp[la][lb]
    return dist if dist <= max_dist else None


def _fuzzy_match_distance(tok: str, candidate: str) -> int | None:
    """Conservatively match 1 edit for 5+ char words and up to 2 edits for 9+ char words."""
    if len(tok) < 5 or len(candidate) < 5:
        return None
    allow_two = len(tok) >= 9 and len(candidate) >= 8 and "_" not in tok and "_" not in candidate
    max_dist = 2 if allow_two else 1
    dist = _damerau_levenshtein(tok, candidate, max_dist=max_dist)
    if dist is None or dist == 0:
        return None
    if dist == 2:
        same_head = tok[0] == candidate[0]
        swapped_head = len(tok) >= 2 and len(candidate) >= 2 and tok[:2] == candidate[1::-1]
        if not (same_head or swapped_head):
            return None
    return dist


def _augment_nq_with_terms(nq: NormalizedQuestion, extra_terms: set[str]) -> NormalizedQuestion:
    """Fold fuzzy-resolved canonical terms into NormalizedQuestion for downstream intents/rules."""
    if not extra_terms:
        return nq
    ordered_extra = tuple(sorted(t for t in extra_terms if t))
    new_tokens = tuple(dict.fromkeys([*nq.tokens, *ordered_extra]))
    new_stems = tuple(dict.fromkeys([*nq.stems, *(_stem_token(t) for t in ordered_extra)]))
    new_space_text = " ".join(
        [nq.space_text, *(t.replace("-", " ") for t in ordered_extra)]
    ).strip()
    new_stemmed_space = " ".join(
        [nq.stemmed_space_text, *(_stem_token(t) for t in ordered_extra)]
    ).strip()
    return NormalizedQuestion(
        raw=nq.raw,
        lowered_text=nq.lowered_text,
        space_text=new_space_text,
        stemmed_space_text=new_stemmed_space,
        tokens=new_tokens,
        stems=new_stems,
        exact_token_set=frozenset(new_tokens),
        stem_set=frozenset(new_stems),
        period_tokens=nq.period_tokens,
        has_period=nq.has_period,
    )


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
    all_cards: dict[str, TableContext] | None = None,
) -> tuple[dict[str, float], set[str], set[str], set[str]]:
    """Score tables via glossary terms, fuzzy typo matching, and explicit schema column hits."""
    scores: dict[str, float] = {tbl: 0.0 for tbl in all_tables}
    matched_tokens: set[str] = set()
    fuzzy_resolved_terms: set[str] = set()
    column_matched_tables: set[str] = set()
    scored_canonicals: set[str] = set()
    single_word_terms: dict[str, dict[str, float]] = {}

    for entry in glossary.get("terms", []):
        phrase = str(entry["phrase"])
        case_sensitive = bool(entry.get("case_sensitive", False))
        weights: dict[str, float] = entry.get("tables", {})
        if not case_sensitive and " " not in phrase and "-" not in phrase and len(phrase) >= 5:
            single_word_terms[phrase.lower()] = weights

        if case_sensitive:
            canonical = phrase
        else:
            norm_words = phrase.lower().replace("-", " ").split()
            canonical = (
                " ".join(_stem_token(w) for w in norm_words) if norm_words else phrase.lower()
            )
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

    # Deterministic conservative fuzzy fallback: dist 1 for 5+ chars, dist 2 for 9+ chars.
    sorted_terms = sorted(
        single_word_terms.items(),
        key=lambda item: (-max((float(w) for w in item[1].values()), default=0.0), item[0]),
    )
    for raw_tok in nq.tokens:
        stem_tok = _stem_token(raw_tok)
        if raw_tok in TYPO_STOPWORDS or stem_tok in TYPO_STOPWORDS:
            continue
        if raw_tok in matched_tokens or stem_tok in matched_tokens:
            continue
        candidates_to_try = [t for t in dict.fromkeys((raw_tok, stem_tok)) if len(t) >= 5]
        if not candidates_to_try:
            continue

        best_match: tuple[int, float, str, dict[str, float]] | None = None
        for probe in candidates_to_try:
            for term, weights in sorted_terms:
                dist = _fuzzy_match_distance(probe, term)
                if dist is not None:
                    top_w = max((float(w) for w in weights.values()), default=0.0)
                    cand_tuple = (dist, -top_w, term, weights)
                    if best_match is None or cand_tuple[:3] < best_match[:3]:
                        best_match = cand_tuple
        if best_match is not None:
            dist, _, term, weights = best_match
            penalty = 0.85 if dist == 1 else 0.70
            canonical = _stem_token(term)
            if canonical not in scored_canonicals:
                for tbl, weight in weights.items():
                    if tbl in scores:
                        scores[tbl] += float(weight) * penalty
                scored_canonicals.add(canonical)
            matched_tokens.add(term)
            fuzzy_resolved_terms.add(term)

    # Generalized column-name triggers from schema_cards.json (snake_case columns).
    if all_cards:
        col_owners: dict[str, set[str]] = {}
        for tbl_name, card in all_cards.items():
            for col in card.columns:
                cname = col.name.lower()
                if "_" in cname:
                    col_owners.setdefault(cname, set()).add(tbl_name)

        for col_name, owners in sorted(col_owners.items()):
            if col_name not in nq.exact_token_set:
                continue
            if col_name == "outlet_code":
                target_tables = {"outlets"}
            elif col_name in {
                "officer_id",
                "officer_name",
                "outlet_head_id",
                "cluster_head_id",
                "zonal_head_id",
            }:
                target_tables = (owners & {"group_loans", "individual_loans"}) | {"staff"}
            elif col_name == "staff_no":
                target_tables = {"staff"}
            else:
                target_tables = set(owners)

            for tbl in target_tables:
                if tbl in scores:
                    scores[tbl] = max(scores[tbl], 4.0)
                    column_matched_tables.add(tbl)

    return scores, matched_tokens, fuzzy_resolved_terms, column_matched_tables


def _link_values_with_typo_fallback(
    nq: NormalizedQuestion,
    value_index: dict[str, Any],
) -> tuple[list[ValueHint], set[str]]:
    """Find categorical value hints via exact lookup plus conservative fuzzy matching."""
    hints = find_value_hints_in_question(
        nq.raw,
        index=value_index,
        filter_ambiguous_prose=True,
    )
    seen: set[tuple[str, str, str]] = {(h.table, h.column, h.canonical_value) for h in hints}
    fuzzy_entities: set[str] = set()

    value_map: dict[str, list[dict[str, str]]] = value_index.get("value_to_columns", {})
    entity_columns = {
        "zone",
        "zone_name",
        "cluster_name",
        "state_name",
        "outlet_name",
        "scheme",
        "loan_product",
    }
    candidate_keys = [
        k
        for k in sorted(value_map)
        if len(k) >= 5
        and " " not in k
        and any(entry["column"] in entity_columns for entry in value_map[k])
    ]

    raw_word_tokens = re.findall(r"[a-z0-9_-]+", nq.raw.lower())
    for tok in dict.fromkeys(raw_word_tokens):
        stem_tok = _stem_token(tok)
        if len(tok) < 5 or tok in TYPO_STOPWORDS or stem_tok in TYPO_STOPWORDS:
            continue
        if tok in value_map or stem_tok in value_map:
            continue
        best_hit: tuple[int, str] | None = None
        for key in candidate_keys:
            dist = _fuzzy_match_distance(tok, key)
            if dist is not None:
                cand = (dist, key)
                if best_hit is None or cand < best_hit:
                    best_hit = cand
        if best_hit is not None:
            _, matched_key = best_hit
            fuzzy_entities.add(matched_key)
            for hint in lookup_value(matched_key, index=value_index):
                if hint.column not in entity_columns:
                    continue
                dedup_key = (hint.table, hint.column, hint.canonical_value)
                if dedup_key not in seen:
                    seen.add(dedup_key)
                    hints.append(hint.model_copy(update={"query_term": f"{tok} (~{matched_key})"}))

    return hints, fuzzy_entities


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
            "group lending",
            "group file",
            "group files",
            "jlg",
            "grt",
            "GO",
            "group officer",
            "group-loan officer",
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
            "reject_reason",
            "requested_amt",
            "approved_amt",
            "settled",
            "declined",
        )
    )
    has_indiv_signal = any(
        _phrase_matches(p, nq, case_sensitive=(p == "LEAD"))
        for p in (
            "individual",
            "individual loan",
            "individual loans",
            "individual lending",
            "ind",
            "int",
            "io",
            "individual officer",
            "individual-loan officer",
            "ntb",
            "rpt",
            "grd",
            "graduated",
            "loan_product",
            "customer_segment",
            "file_status",
            "summary_status",
            "underwriting",
            "underwriter",
            "underwriter_id",
            "underwritten_at",
            "credit ok",
            "ops check",
            "rjct",
            "wip",
            "LEAD",
            "payout_amt",
            "payout_at",
            "applied_at",
            "outlet_id",
            "reject_remarks",
            "sanctioned",
            "sanctioned_amt",
            "assessed_amt",
            "proposed_amt",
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

    has_target_mention = any(
        _phrase_matches(p, nq)
        for p in (
            "target",
            "targets",
            "group_target",
            "indiv_target",
            "target_day",
            "goal",
            "quota",
            "budget",
        )
    )
    has_achievement_mention = any(
        _phrase_matches(p, nq)
        for p in (
            "achievement",
            "achieve",
            "achieved",
            "shortfall",
            "vs target",
            "against target",
        )
    )
    has_loan_action = any(
        _phrase_matches(p, nq)
        for p in (
            "loan",
            "loans",
            "payout",
            "payouts",
            "paid",
            "paid out",
            "disburse",
            "disbursed",
            "disbursement",
            "disbursal",
            "ready",
            "ready_at",
            "reject",
            "rejected",
            "rejection",
            "applied",
            "application",
            "file",
            "stage",
            "scheme",
            "product",
            "sanctioned",
            "approved",
            "requested",
        )
    )
    target_only = has_target_mention and not has_achievement_mention and not has_loan_action
    has_target_achievement = has_target_mention or has_achievement_mention

    # Achievement/target without restricting to group-only or individual-only requires both loan
    # tables plus outlet_targets, unless the question asks purely about targets (target_only).
    cross_loan_type = not target_only and (
        has_explicit_cross
        or (has_group_signal and has_indiv_signal)
        or (has_achievement_mention and not has_group_signal and not has_indiv_signal)
    )

    group_only = (
        has_group_signal and not has_indiv_signal and not cross_loan_type and not target_only
    )
    individual_only = (
        has_indiv_signal and not has_group_signal and not cross_loan_type and not target_only
    )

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
        "group_portfolio",
        "indiv_portfolio",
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
        for p in (
            "overdue",
            "cured",
            "cured_today",
            "cured_mtd",
            "dpd",
            "dues",
            "dues_today",
            "dues_mtd",
            "opening_current",
            "opening_1_30",
            "opening_31_60",
            "opening_61_90",
            "opening_90_plus",
            "par",
            "delinquency",
            "delinquent",
            "arrears",
            "cure rate",
        )
    )
    attendance_intent = any(
        _phrase_matches(
            p,
            nq,
            case_sensitive=(p in {"PR", "AB", "CL", "SL", "HD", "NJ", "EXT", "WO", "PH"}),
        )
        for p in (
            "attendance",
            "attendance rate",
            "attendance pct",
            "present",
            "present rate",
            "absent",
            "absentee",
            "absenteeism",
            "absence",
            "leave",
            "unpaid leave",
            "casual leave",
            "sick leave",
            "half day",
            "half-day",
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
            "NJ",
            "EXT",
            "WO",
            "PH",
        )
    )
    has_explicit_money = (
        bool(nq.exact_token_set & EXPLICIT_MONEY_TERMS)
        or bool(nq.stem_set & EXPLICIT_MONEY_TERMS)
        or _phrase_matches("how much", nq)
    )
    has_payout_action = bool(nq.exact_token_set & PAYOUT_ACTION_TERMS) or bool(
        nq.stem_set & PAYOUT_ACTION_TERMS
    )
    is_count_only = any(_phrase_matches(p, nq) for p in COUNT_ONLY_PHRASES)
    money_unit_intent = has_explicit_money or (has_payout_action and not is_count_only)
    period_filter_intent = nq.has_period

    staff_role_intent = any(
        _phrase_matches(p, nq, case_sensitive=(p in {"GO", "OH"}))
        for p in (
            "officer",
            "officers",
            "officer_id",
            "officer_name",
            "loan officer",
            "group officer",
            "individual officer",
            "group-loan officer",
            "individual-loan officer",
            "io",
            "GO",
            "OH",
            "ch",
            "zh",
            "oversaw",
            "oversee",
            "oversees",
            "overseeing",
            "head",
            "heads",
            "manager",
            "managers",
            "manager_id",
            "zonal head",
            "cluster head",
            "outlet head",
            "outlet_head_id",
            "cluster_head_id",
            "zonal_head_id",
            "staff",
            "staff_no",
            "full_name",
            "employee",
            "employees",
            "headcount",
            "workforce",
            "manpower",
            "supervisor",
            "subordinate",
            "subordinates",
            "direct report",
            "direct reports",
            "reports to",
            "report directly",
            "reporting",
            "on roll",
            "on-roll",
            "onroll",
            "in service",
            "separated",
            "resigned",
            "attrition",
            "joined_on",
            "exit_date",
            "staff_status",
        )
    )

    return {
        "cross_loan_type": cross_loan_type,
        "group_only": group_only,
        "individual_only": individual_only,
        "geo_aggregation": geo_aggregation,
        "target_achievement": has_target_achievement,
        "target_only": target_only,
        "overdue_intent": overdue_intent,
        "attendance_intent": attendance_intent,
        "staff_role": staff_role_intent,
        "money_unit": money_unit_intent,
        "period_filter": period_filter_intent,
    }


def _select_rules(
    nq: NormalizedQuestion,
    all_rules: list[RuleSpec],
    selected_tables: list[str],
    intents: dict[str, bool],
    value_hints: list[ValueHint],
    config: SelectorConfig,
) -> tuple[list[RuleSpec], int]:
    """Select business rules toward high recall, keeping low-weight contextual rule cap."""
    selected_set = set(selected_tables)
    has_loan_table = bool(selected_set & {"group_loans", "individual_loans"})
    is_multi_table = len(selected_set) > 1

    stage_status_terms = (
        "stage",
        "stage_status",
        "file_status",
        "status",
        "summary_status",
        "workflow",
        "pipeline",
        "settled",
        "declined",
        "exception",
        "on hold",
        "enrolment",
        "enrollment",
        "enrol",
        "enrolled",
        "bureau",
        "bureau check",
        "training",
        "group training",
        "validation",
        "group validation",
        "credit review",
        "credit ok",
        "ops check",
        "underwriting",
        "underwritten",
        "lead",
        "wip",
        "rjct",
        "DONE",
        "active",
        "ready",
        "paid",
        "paid out",
        "payout",
        "disburse",
        "disbursed",
        "disbursement",
        "disbursal",
        "approved",
        "sanctioned",
        "requested",
        "assessed",
        "proposed",
        "applied",
        "reject",
        "rejected",
        "rejection",
        "reject_reason",
        "reject_remarks",
        "rejected_by",
        "stuck",
    )
    has_stage_status_concept = any(
        _phrase_matches(p, nq, case_sensitive=(p in {"DONE"})) for p in stage_status_terms
    )
    has_date_concept = intents.get("period_filter", False) or any(
        _phrase_matches(p, nq)
        for p in (
            "created_ts",
            "ready_at",
            "paid_at",
            "rejected_at",
            "applied_at",
            "payout_at",
            "underwritten_at",
            "as_of_date",
            "target_day",
            "attendance_date",
            "joined_on",
            "exit_date",
            "opened_on",
            "date",
            "dates",
            "month",
            "week",
            "day",
            "year",
            "mtd",
            "turnaround",
            "tat",
        )
    )
    has_officer_concept = intents.get("staff_role", False) or any(
        _phrase_matches(p, nq) for p in ("underwriter", "underwriter_id")
    )
    has_recall_concept = has_stage_status_concept or has_date_concept or has_officer_concept

    matched_candidates: list[tuple[RuleSpec, int, bool]] = []

    for rule in all_rules:
        trigger_hits = sum(
            1
            for kw in rule.trigger_keywords
            if _phrase_matches(
                kw,
                nq,
                case_sensitive=(
                    kw in {"go", "oh", "pr", "hd", "cl", "sl", "ab", "nj", "ext", "wo", "ph"}
                ),
            )
        )
        is_always_relevant = bool(set(rule.always_relevant_tables) & selected_set)
        related_selected = bool(set(rule.related_tables) & selected_set)

        # Trigger hits apply only when at least one related table is in the selected set.
        trigger_applies = trigger_hits > 0 and (not selected_set or related_selected)

        # Loosened recall gates and domain intent safety triggers.
        intent_applies = False
        if (
            rule.id
            in {
                "rule_joins_outlet_id",
                "rule_joins_staff_and_snapshots",
                "rule_stage_workflows",
            }
            and related_selected
        ):
            if has_recall_concept or trigger_hits > 0:
                intent_applies = True
            elif rule.id == "rule_joins_outlet_id" and is_multi_table and "outlets" in selected_set:
                intent_applies = True
            elif (
                rule.id == "rule_joins_staff_and_snapshots"
                and is_multi_table
                and "staff" in selected_set
            ):
                intent_applies = True
        if intents.get("money_unit") and rule.id == "rule_currency_units_and_rupee_to_crore":
            intent_applies = True
        if has_date_concept and has_loan_table and rule.id == "rule_event_timestamps_over_stage":
            intent_applies = True
        if intents.get("cross_loan_type") and rule.id in {
            "rule_paid_out_definition",
            "rule_event_timestamps_over_stage",
        }:
            intent_applies = True
        if intents.get("target_achievement") and rule.id in {
            "rule_targets_daily_and_achievement",
            "rule_currency_units_and_rupee_to_crore",
        }:
            intent_applies = True
        if (
            intents.get("target_achievement")
            and not intents.get("target_only")
            and has_loan_table
            and rule.id == "rule_paid_out_definition"
        ):
            intent_applies = True
        if rule.id == "rule_staff_positions_and_dirty_data" and {"staff", "outlets"}.issubset(
            selected_set
        ):
            # Joining staff to outlets requires awareness of the 27 NULL outlet_code staff.
            intent_applies = True
        if (
            rule.id == "rule_individual_zone_and_summary_status"
            and "individual_loans" in selected_set
            and any(h.table == "individual_loans" and h.column == "zone" for h in value_hints)
        ):
            intent_applies = True

        if is_always_relevant or trigger_applies or intent_applies:
            effective_hits = max(trigger_hits, 1 if intent_applies else 0)
            matched_candidates.append((rule, effective_hits, is_always_relevant))

    high_weight_ids: set[str] = set()
    low_weight_pool: list[tuple[int, float, str]] = []

    for rule, hits, is_always in matched_candidates:
        if is_always or rule.weight >= config.low_weight_rule_threshold:
            high_weight_ids.add(rule.id)
        else:
            low_weight_pool.append((hits, rule.weight, rule.id))

    low_weight_pool.sort(key=lambda item: (-item[0], -item[1], item[2]))
    cap = max(0, config.max_low_weight_rules)
    kept_low_ids = {item[2] for item in low_weight_pool[:cap]}
    dropped_low = max(0, len(low_weight_pool) - len(kept_low_ids))

    kept_ids = high_weight_ids | kept_low_ids
    chosen = [rule for rule in all_rules if rule.id in kept_ids]
    return chosen, dropped_low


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

    # Step 1b: Glossary keyword scoring, fuzzy typo resolution, and column-name hits.
    if cfg.use_keywords:
        scores, _, glossary_fuzzy, column_matched_tables = _score_tables_from_glossary(
            nq, glossary=glossary, all_tables=all_table_names, all_cards=all_cards
        )
    else:
        scores = {name: 0.0 for name in all_table_names}
        glossary_fuzzy = set()
        column_matched_tables = set()

    # Step 1c: Value linking + table score boost.
    if cfg.use_value_linking:
        raw_value_hints, entity_fuzzy = _link_values_with_typo_fallback(nq, value_index=value_index)
    else:
        raw_value_hints, entity_fuzzy = [], set()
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

    nq_effective = _augment_nq_with_terms(nq, glossary_fuzzy | entity_fuzzy)

    # Step 1f: Intent detection and loan-type / geo / staff adjustments.
    intents = _detect_intent_flags(nq_effective, raw_value_hints) if cfg.use_intent_flags else {}
    active_intent_flags = sorted(k for k, v in intents.items() if v)

    if cfg.use_intent_flags:
        if intents.get("cross_loan_type"):
            scores["group_loans"] += 4.0
            scores["individual_loans"] += 4.0
        elif intents.get("group_only"):
            scores["group_loans"] += 2.0
            # Suppress generic shared-loan score on individual_loans when query is group-only.
            scores["individual_loans"] = 0.0
            column_matched_tables.discard("individual_loans")
        elif intents.get("individual_only"):
            scores["individual_loans"] += 2.0
            scores["group_loans"] = 0.0
            column_matched_tables.discard("group_loans")

        if intents.get("geo_aggregation"):
            scores["outlets"] += 3.0
        if intents.get("target_achievement"):
            scores["outlet_targets"] += 3.5
            if intents.get("geo_aggregation") or not intents.get("target_only"):
                scores["outlets"] += 2.0
        if intents.get("target_only"):
            scores["group_loans"] = 0.0
            scores["individual_loans"] = 0.0
            column_matched_tables.discard("group_loans")
            column_matched_tables.discard("individual_loans")
        if intents.get("overdue_intent"):
            scores["overdue_daily"] += 2.5
        if intents.get("attendance_intent"):
            scores["staff_attendance"] += 2.5
        if intents.get("staff_role"):
            scores["staff"] += 3.0

    top_score = max(scores.values(), default=0.0)
    cutoff = max(cfg.min_table_score, top_score * cfg.relative_score_ratio)
    initial_selected = [
        name for name in all_table_names if top_score > 0.0 and scores[name] >= cutoff
    ]

    # Include non-suppressed column-matched and mandatory intent tables before join expansion.
    if cfg.use_keywords and column_matched_tables and initial_selected:
        for tbl in sorted(column_matched_tables):
            if tbl not in initial_selected and scores.get(tbl, 0.0) > 0.0:
                initial_selected.append(tbl)
    if cfg.use_intent_flags and initial_selected:
        if intents.get("cross_loan_type"):
            for tbl in ("group_loans", "individual_loans"):
                if tbl not in initial_selected:
                    initial_selected.append(tbl)
        elif intents.get("group_only") and "group_loans" not in initial_selected:
            initial_selected.append("group_loans")
        elif intents.get("individual_only") and "individual_loans" not in initial_selected:
            initial_selected.append("individual_loans")
        if intents.get("geo_aggregation") and "outlets" not in initial_selected:
            initial_selected.append("outlets")
        if intents.get("target_achievement") and "outlet_targets" not in initial_selected:
            initial_selected.append("outlet_targets")
        if (
            intents.get("target_achievement")
            and not intents.get("target_only")
            and "outlets" not in initial_selected
        ):
            initial_selected.append("outlets")
        if intents.get("overdue_intent") and "overdue_daily" not in initial_selected:
            initial_selected.append("overdue_daily")
        if intents.get("attendance_intent") and "staff_attendance" not in initial_selected:
            initial_selected.append("staff_attendance")
        if intents.get("staff_role") and "staff" not in initial_selected:
            initial_selected.append("staff")
        initial_selected = sorted(set(initial_selected))

    # Step 1i: Confidence and fallback check.
    confidence, fallback_reason = _compute_confidence(
        scores=scores,
        selected_tables=initial_selected,
        config=cfg,
    )

    dropped_low_rules = 0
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
            selected_rules, dropped_low_rules = _select_rules(
                nq=nq_effective,
                all_rules=all_rules,
                selected_tables=final_table_names,
                intents=intents,
                value_hints=filtered_value_hints,
                config=cfg,
            )
        else:
            selected_rules = list(all_rules)

    # Step 1g: Column handling (all columns by default; optional conservative prune).
    selected_tables: list[TableContext] = []
    for name in final_table_names:
        card = all_cards[name]
        if cfg.column_prune:
            card = _prune_table_columns(card, nq=nq_effective, value_hints=filtered_value_hints)
        selected_tables.append(card)

    # Step 1h: Top 2-3 few-shot examples.
    selected_rule_ids = {r.id for r in selected_rules}
    selected_examples = _select_top_examples(
        nq=nq_effective,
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
            low_weight_rules_dropped=dropped_low_rules,
        ),
    )
