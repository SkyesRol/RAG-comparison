from __future__ import annotations

import math
from collections.abc import Iterable


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    hits = set(retrieved[:k]) & relevant
    return len(hits) / len(relevant)


def precision_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        raise ValueError("k must be positive")
    hits = set(retrieved[:k]) & relevant
    return len(hits) / k


def mrr_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    for index, chunk_id in enumerate(retrieved[:k], start=1):
        if chunk_id in relevant:
            return 1.0 / index
    return 0.0


def ndcg_at_k(retrieved: list[str], relevance_map: dict[str, int], k: int) -> float:
    if k <= 0:
        raise ValueError("k must be positive")
    gains = [relevance_map.get(chunk_id, 0) for chunk_id in retrieved[:k]]
    dcg = _dcg(gains)
    ideal = _dcg(sorted(relevance_map.values(), reverse=True)[:k])
    if ideal == 0:
        return 0.0
    return dcg / ideal


def evaluate_query(
    retrieved: list[str],
    relevance_map: dict[str, int],
    ks: Iterable[int] = (5, 10),
) -> dict[str, float]:
    relevant = {chunk_id for chunk_id, score in relevance_map.items() if score >= 1}
    metrics: dict[str, float] = {}
    for k in ks:
        metrics[f"recall@{k}"] = recall_at_k(retrieved, relevant, k)
        metrics[f"precision@{k}"] = precision_at_k(retrieved, relevant, k)
    metrics["mrr@10"] = mrr_at_k(retrieved, relevant, 10)
    metrics["ndcg@10"] = ndcg_at_k(retrieved, relevance_map, 10)
    return metrics


def _dcg(gains: list[int]) -> float:
    score = 0.0
    for index, gain in enumerate(gains, start=1):
        score += (2**gain - 1) / math.log2(index + 1)
    return score
