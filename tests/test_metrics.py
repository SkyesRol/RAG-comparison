from eval.metrics import evaluate_query, mrr_at_k, ndcg_at_k, precision_at_k, recall_at_k


def test_recall_precision_and_mrr() -> None:
    retrieved = ["c1", "c2", "c3", "c4"]
    relevant = {"c2", "c4"}

    assert recall_at_k(retrieved, relevant, 2) == 0.5
    assert precision_at_k(retrieved, relevant, 2) == 0.5
    assert mrr_at_k(retrieved, relevant, 4) == 0.5


def test_ndcg_rewards_higher_rank() -> None:
    retrieved = ["c1", "c2", "c3"]
    relevance_map = {"c1": 0, "c2": 2, "c3": 1}

    assert ndcg_at_k(retrieved, relevance_map, 3) > 0.0
    assert ndcg_at_k(["c2", "c3", "c1"], relevance_map, 3) > ndcg_at_k(retrieved, relevance_map, 3)


def test_evaluate_query_returns_expected_keys() -> None:
    metrics = evaluate_query(["c1", "c2", "c3"], {"c2": 2, "c3": 1}, ks=(5, 10))

    assert set(metrics) == {"recall@5", "recall@10", "precision@5", "precision@10", "mrr@10", "ndcg@10"}
