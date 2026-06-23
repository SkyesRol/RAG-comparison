from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from eval.metrics import evaluate_query
from pipeline.embedding_providers import build_embedding_provider
from pipeline.retrieve import load_config as load_retrieve_config, rank_chunks
from pipeline.schemas import Chunk, EmbeddingRecord, EvalQuery


DEFAULT_CONFIG: dict[str, Any] = {
    "paths": {
        "chunks_output": "data/chunks/chunks.fixed_512_overlap_80.v1.jsonl",
        "embeddings_output": "data/embeddings/embeddings.bge_m3.v1.jsonl",
        "query_file": "eval/queries.v1.smoke.jsonl",
        "retrieval_output": "results/retrieval.v1.dense.jsonl",
        "metrics_output": "results/metrics.v1.dense.json",
    },
    "embedding": {
        "normalize_embeddings": True,
        "provider": "bge_m3",
        "model_name": "BAAI/bge-m3",
        "batch_size": 16,
    },
    "retrieval": {
        "top_k": 10,
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run retrieval evaluation.")
    parser.add_argument("--config", default="configs/v1.yaml")
    args = parser.parse_args()
    config = load_config(args.config)
    result = run_eval(config)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_eval(config: dict[str, Any]) -> dict[str, Any]:
    paths = config.get("paths", {})
    embedding = config.get("embedding", {})
    retrieval = config.get("retrieval", {})
    chunks_path = Path(paths.get("chunks_output", DEFAULT_CONFIG["paths"]["chunks_output"]))
    embeddings_path = Path(paths.get("embeddings_output", DEFAULT_CONFIG["paths"]["embeddings_output"]))
    query_path = Path(paths.get("query_file", DEFAULT_CONFIG["paths"]["query_file"]))
    retrieval_output = Path(paths.get("retrieval_output", DEFAULT_CONFIG["paths"]["retrieval_output"]))
    metrics_output = Path(paths.get("metrics_output", DEFAULT_CONFIG["paths"]["metrics_output"]))
    top_k = int(retrieval.get("top_k", DEFAULT_CONFIG["retrieval"]["top_k"]))

    chunks = load_chunks(chunks_path)
    embeddings = load_embeddings(embeddings_path)
    queries = load_queries(query_path)
    chunk_by_id = {chunk.chunk_id: chunk for chunk in chunks}
    embedding_by_id = {embedding.chunk_id: embedding for embedding in embeddings}
    provider, provider_meta = build_embedding_provider(config)
    provider_name = str(provider_meta.get("provider", "hash"))

    all_metrics: list[dict[str, float]] = []
    retrieval_rows: list[dict[str, Any]] = []

    for query in queries:
        query_vector = provider.embed_query(query.query)
        ranked = rank_chunks(query_vector, chunk_by_id, embedding_by_id, top_k=top_k)
        retrieved_ids = [item.chunk_id for item in ranked]
        relevance_map = {item.chunk_id: item.relevance for item in query.relevant_chunks}
        metrics = evaluate_query(retrieved_ids, relevance_map, ks=(5, 10))
        all_metrics.append(metrics)
        retrieval_rows.append(
            {
                "query_id": query.query_id,
                "query": query.query,
                "retriever": "dense_bge_m3_numpy_v1" if provider_name == "bge_m3" else "dense_hash_numpy_v1",
                "top_k": top_k,
                "results": [item.model_dump(mode="json") for item in ranked],
            }
        )

    retrieval_output.parent.mkdir(parents=True, exist_ok=True)
    metrics_output.parent.mkdir(parents=True, exist_ok=True)
    retrieval_output.write_text("", encoding="utf-8")
    for row in retrieval_rows:
        _append_jsonl(retrieval_output, row)

    aggregate = _aggregate_metrics(all_metrics)
    model_label = str(provider_meta.get("model_name", "BAAI/bge-m3")).replace("/", "_").replace("-", "_").lower()
    metrics_payload = {
        "run_id": f"v1_dense_{model_label}_fixed_512_overlap_80",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "chunk_strategy": config.get("chunking", {}).get("strategy", "fixed_512_overlap_80"),
            "embedding_model": provider_meta.get("model_name", "BAAI/bge-m3"),
            "retriever": "dense_numpy",
            "top_k": top_k,
            "query_file": str(query_path),
        },
        "dataset": {
            "num_docs": len({chunk.doc_id for chunk in chunks}),
            "num_chunks": len(chunks),
            "num_queries": len(queries),
            "embedding_provider": provider_meta,
        },
        "metrics": aggregate,
        "notes": [],
    }

    metrics_output.write_text(json.dumps(metrics_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return metrics_payload


def load_config(config_path: str | Path) -> dict[str, Any]:
    return load_retrieve_config(config_path)


def load_chunks(path: Path) -> list[Chunk]:
    return [Chunk.model_validate(row) for row in _iter_jsonl(path)]


def load_embeddings(path: Path) -> list[EmbeddingRecord]:
    return [EmbeddingRecord.model_validate(row) for row in _iter_jsonl(path)]


def load_queries(path: Path) -> list[EvalQuery]:
    return [EvalQuery.model_validate(row) for row in _iter_jsonl(path)]


def _aggregate_metrics(rows: list[dict[str, float]]) -> dict[str, float]:
    if not rows:
        return {
            "recall@5": 0.0,
            "recall@10": 0.0,
            "mrr@10": 0.0,
            "ndcg@10": 0.0,
            "precision@5": 0.0,
            "precision@10": 0.0,
        }

    keys = rows[0].keys()
    return {key: sum(row[key] for row in rows) / len(rows) for key in keys}


def _iter_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rows.append(json.loads(line))
    return rows


def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
