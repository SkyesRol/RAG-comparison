from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pipeline.embedding_providers import build_embedding_provider
from pipeline.schemas import Chunk, EmbeddingRecord


DEFAULT_CONFIG: dict[str, Any] = {
    "paths": {
        "chunks_output": "data/chunks/chunks.fixed_512_overlap_80.v1.jsonl",
        "embeddings_output": "data/embeddings/embeddings.bge_m3.v1.jsonl",
    },
    "embedding": {
        "provider": "bge_m3",
        "model_name": "BAAI/bge-m3",
        "batch_size": 16,
        "normalize_embeddings": True,
        "allow_fallback": True,
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate chunk embeddings.")
    parser.add_argument("--config", default="configs/v1.yaml")
    args = parser.parse_args()
    config = load_config(args.config)
    result = run_embed(config)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_embed(config: dict[str, Any]) -> dict[str, Any]:
    paths = config.get("paths", {})
    embedding = config.get("embedding", {})
    chunks_path = Path(paths.get("chunks_output", DEFAULT_CONFIG["paths"]["chunks_output"]))
    embeddings_output = Path(paths.get("embeddings_output", DEFAULT_CONFIG["paths"]["embeddings_output"]))
    provider, provider_meta = build_embedding_provider(config)

    embeddings_output.parent.mkdir(parents=True, exist_ok=True)
    embeddings_output.write_text("", encoding="utf-8")

    chunks = [_load_chunk(line) for line in _iter_jsonl(chunks_path)]
    records: list[EmbeddingRecord] = []
    vectors = provider.embed_texts([chunk.text for chunk in chunks])
    for chunk, vector in zip(chunks, vectors):
        records.append(
            EmbeddingRecord(
                chunk_id=chunk.chunk_id,
                doc_id=chunk.doc_id,
                model=provider.model_name,
                embedding_dim=provider.dimension,
                vector=vector,
            )
        )

    for record in records:
        _append_jsonl(embeddings_output, record.model_dump(mode="json"))

    return {
        "num_chunks": len(chunks),
        "num_embeddings": len(records),
        "embedding_dim": provider.dimension,
        "embedding_provider": provider_meta,
        "embeddings_output": str(embeddings_output),
    }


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


def _load_chunk(row: dict[str, Any]) -> Chunk:
    return Chunk.model_validate(row)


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
