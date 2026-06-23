from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from pipeline.embedding_providers import build_embedding_provider
from pipeline.schemas import Chunk, EmbeddingRecord, RetrievedChunk


DEFAULT_CONFIG: dict[str, Any] = {
    "paths": {
        "chunks_output": "data/chunks/chunks.fixed_512_overlap_80.v1.jsonl",
        "embeddings_output": "data/embeddings/embeddings.bge_m3.v1.jsonl",
        "query_file": "eval/queries.v1.smoke.jsonl",
        "retrieval_output": "results/retrieval.v1.dense.jsonl",
    },
    "embedding": {
        "normalize_embeddings": True,
    },
    "retrieval": {
        "backend": "numpy",
        "top_k": 10,
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run dense retrieval for eval queries.")
    parser.add_argument("--config", default="configs/v1.yaml")
    args = parser.parse_args()
    config = load_config(args.config)
    result = run_retrieve(config)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_retrieve(config: dict[str, Any]) -> dict[str, Any]:
    paths = config.get("paths", {})
    embedding = config.get("embedding", {})
    retrieval = config.get("retrieval", {})
    chunks_path = Path(paths.get("chunks_output", DEFAULT_CONFIG["paths"]["chunks_output"]))
    embeddings_path = Path(paths.get("embeddings_output", DEFAULT_CONFIG["paths"]["embeddings_output"]))
    query_path = Path(paths.get("query_file", DEFAULT_CONFIG["paths"]["query_file"]))
    retrieval_output = Path(paths.get("retrieval_output", DEFAULT_CONFIG["paths"]["retrieval_output"]))
    top_k = int(retrieval.get("top_k", DEFAULT_CONFIG["retrieval"]["top_k"]))

    retrieval_output.parent.mkdir(parents=True, exist_ok=True)
    retrieval_output.write_text("", encoding="utf-8")

    chunks = _load_chunks(chunks_path)
    embeddings = _load_embeddings(embeddings_path)
    chunk_by_id = {chunk.chunk_id: chunk for chunk in chunks}
    embedding_by_id = {embedding.chunk_id: embedding for embedding in embeddings}
    queries = _load_queries(query_path)
    provider, provider_meta = build_embedding_provider(config)

    results: list[dict[str, Any]] = []
    for query in queries:
        query_vector = provider.embed_query(query.query)
        ranked = rank_chunks(query_vector, chunk_by_id, embedding_by_id, top_k=top_k)
        results.append(
            {
                "query_id": query.query_id,
                "query": query.query,
                "retriever": "dense_bge_m3_numpy_v1" if provider_meta.get("provider") == "bge_m3" else "dense_hash_numpy_v1",
                "top_k": top_k,
                "results": [item.model_dump(mode="json") for item in ranked],
            }
        )

    for row in results:
        _append_jsonl(retrieval_output, row)

    return {
        "num_chunks": len(chunks),
        "num_queries": len(queries),
        "embedding_provider": provider_meta,
        "retrieval_output": str(retrieval_output),
    }


def rank_chunks(
    query_vector: list[float],
    chunk_by_id: dict[str, Chunk],
    embedding_by_id: dict[str, EmbeddingRecord],
    top_k: int = 10,
) -> list[RetrievedChunk]:
    ranked: list[tuple[float, Chunk]] = []
    for chunk_id, embedding in embedding_by_id.items():
        chunk = chunk_by_id.get(chunk_id)
        if chunk is None:
            continue
        score = cosine_similarity(query_vector, embedding.vector)
        ranked.append((score, chunk))

    ranked.sort(key=lambda item: item[0], reverse=True)
    output: list[RetrievedChunk] = []
    for index, (score, chunk) in enumerate(ranked[:top_k], start=1):
        output.append(
            RetrievedChunk(
                rank=index,
                chunk_id=chunk.chunk_id,
                doc_id=chunk.doc_id,
                score=score,
                section_path=chunk.section_path,
                text_preview=chunk.text[:240],
            )
        )
    return output


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("vector dimensions do not match")
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def load_config(config_path: str | Path) -> dict[str, Any]:
    path = Path(config_path)
    if not path.exists():
        return DEFAULT_CONFIG
    try:
        import yaml  # type: ignore[import-not-found]

        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return _deep_merge(DEFAULT_CONFIG, loaded)
    except ModuleNotFoundError:
        return DEFAULT_CONFIG


def _load_chunks(path: Path) -> list[Chunk]:
    return [Chunk.model_validate(row) for row in _iter_jsonl(path)]


def _load_embeddings(path: Path) -> list[EmbeddingRecord]:
    return [EmbeddingRecord.model_validate(row) for row in _iter_jsonl(path)]


def _load_queries(path: Path) -> list[Any]:
    from pipeline.schemas import EvalQuery

    return [EvalQuery.model_validate(row) for row in _iter_jsonl(path)]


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


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = json.loads(json.dumps(base))
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


if __name__ == "__main__":
    main()
