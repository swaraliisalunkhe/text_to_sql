from __future__ import annotations

from statistics import mean, median


def set_scores(predicted: set[str], gold: set[str]) -> dict[str, float]:
    tp = len(predicted & gold)
    precision = tp / len(predicted) if predicted else (1.0 if not gold else 0.0)
    recall = tp / len(gold) if gold else 1.0
    return {"precision": precision, "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "exact_match": float(predicted == gold), "missing": len(gold - predicted),
            "unnecessary": len(predicted - gold)}


def latency_summary(values_ms: list[float]) -> dict[str, float | None]:
    if not values_ms:
        return {k: None for k in ("mean_ms", "median_ms", "p90_ms", "p95_ms", "p99_ms", "min_ms", "max_ms")}
    ordered = sorted(values_ms)
    def percentile(p: float) -> float:
        return ordered[min(len(ordered) - 1, max(0, int((len(ordered) - 1) * p)))]
    return {"mean_ms": mean(ordered), "median_ms": median(ordered), "p90_ms": percentile(.90),
            "p95_ms": percentile(.95), "p99_ms": percentile(.99), "min_ms": ordered[0], "max_ms": ordered[-1]}


