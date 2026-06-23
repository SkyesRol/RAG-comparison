from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pipeline.normalize import normalize_newlines
from pipeline.schemas import Chunk, ParsedDocument, Section


DEFAULT_CONFIG: dict[str, Any] = {
    "paths": {
        "parsed_docs": "data/parsed/docs.v0.jsonl",
        "chunks_output": "data/chunks/chunks.fixed_512_overlap_80.v1.jsonl",
    },
    "chunking": {
        "strategy": "fixed_512_overlap_80",
        "max_tokens": 512,
        "overlap_tokens": 80,
        "include_section_path": True,
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Chunk parsed documents into retrieval units.")
    parser.add_argument("--config", default="configs/v1.yaml")
    args = parser.parse_args()
    config = load_config(args.config)
    result = run_chunk(config)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_chunk(config: dict[str, Any]) -> dict[str, Any]:
    paths = config.get("paths", {})
    chunking = config.get("chunking", {})
    parsed_docs_path = Path(paths.get("parsed_docs", DEFAULT_CONFIG["paths"]["parsed_docs"]))
    chunks_output = Path(paths.get("chunks_output", DEFAULT_CONFIG["paths"]["chunks_output"]))

    chunks_output.parent.mkdir(parents=True, exist_ok=True)
    chunks_output.write_text("", encoding="utf-8")

    documents = [_load_document(line) for line in _iter_jsonl(parsed_docs_path)]
    chunk_rows: list[Chunk] = []
    warnings: list[dict[str, Any]] = []

    for document in documents:
        produced, produced_warnings = chunk_document(document, chunking)
        chunk_rows.extend(produced)
        warnings.extend(produced_warnings)

    for chunk in chunk_rows:
        _append_jsonl(chunks_output, chunk.model_dump(mode="json"))

    return {
        "num_docs": len(documents),
        "num_chunks": len(chunk_rows),
        "chunks_output": str(chunks_output),
        "warnings": warnings,
    }


def chunk_document(document: ParsedDocument, chunking: dict[str, Any]) -> tuple[list[Chunk], list[dict[str, Any]]]:
    strategy = str(chunking.get("strategy", "fixed_512_overlap_80"))
    max_tokens = int(chunking.get("max_tokens", 512))
    overlap_tokens = int(chunking.get("overlap_tokens", 80))
    include_section_path = bool(chunking.get("include_section_path", True))

    if document.sections:
        chunks, warnings = _chunk_sections(document, strategy, max_tokens, overlap_tokens, include_section_path)
        if chunks:
            return _renumber_chunks(chunks, document.doc_id, strategy), warnings

    return _chunk_full_text(document, strategy, max_tokens, overlap_tokens, include_section_path)


def _chunk_sections(
    document: ParsedDocument,
    strategy: str,
    max_tokens: int,
    overlap_tokens: int,
    include_section_path: bool,
) -> tuple[list[Chunk], list[dict[str, Any]]]:
    chunks: list[Chunk] = []
    warnings: list[dict[str, Any]] = []

    for section in document.sections:
        section_chunks = _chunk_text(
            document=document,
            text=section.text,
            strategy=strategy,
            base_section_path=section.section_path,
            parent_id=section.section_id,
            max_tokens=max_tokens,
            overlap_tokens=overlap_tokens,
            include_section_path=include_section_path,
            source_start=section.start_char,
            metadata={"section_id": section.section_id, "section_level": section.level},
        )
        if not section_chunks and section.text.strip():
            warnings.append({"doc_id": document.doc_id, "section_id": section.section_id, "code": "empty_chunk"})
        chunks.extend(section_chunks)

    return chunks, warnings


def _chunk_full_text(
    document: ParsedDocument,
    strategy: str,
    max_tokens: int,
    overlap_tokens: int,
    include_section_path: bool,
) -> tuple[list[Chunk], list[dict[str, Any]]]:
    text = normalize_newlines(document.canonical_text).strip()
    if not text:
        return [], [{"doc_id": document.doc_id, "code": "empty_document"}]

    chunks = _chunk_text(
        document=document,
        text=text,
        strategy=strategy,
        base_section_path=[],
        parent_id=None,
        max_tokens=max_tokens,
        overlap_tokens=overlap_tokens,
        include_section_path=include_section_path,
        source_start=0,
        metadata={"parser": document.parser, "title": document.title or document.doc_id},
    )
    return chunks, []


def _chunk_text(
    document: ParsedDocument,
    text: str,
    strategy: str,
    base_section_path: list[str],
    parent_id: str | None,
    max_tokens: int,
    overlap_tokens: int,
    include_section_path: bool,
    source_start: int,
    metadata: dict[str, Any],
) -> list[Chunk]:
    normalized = normalize_newlines(text).strip()
    if not normalized:
        return []

    chunks: list[Chunk] = []
    token_spans = _split_token_spans(normalized, max_tokens=max_tokens, overlap_tokens=overlap_tokens)
    prefix = _section_prefix(base_section_path) if include_section_path and base_section_path else ""

    for index, (start_char, end_char) in enumerate(token_spans, start=1):
        body = normalized[start_char:end_char].strip()
        if not body:
            continue
        chunk_text = f"{prefix}\n\n{body}".strip() if prefix else body
        chunk_id = f"{document.doc_id}::{strategy}::c{index:04d}"
        chunks.append(
            Chunk(
                chunk_id=chunk_id,
                doc_id=document.doc_id,
                source_path=document.source_path,
                chunk_strategy=strategy,
                parent_id=parent_id,
                section_path=list(base_section_path),
                start_char=source_start + start_char,
                end_char=source_start + end_char,
                token_start=start_char,
                token_end=end_char,
                text=chunk_text,
                metadata=metadata,
            )
        )

    return chunks


def _split_token_spans(text: str, max_tokens: int, overlap_tokens: int) -> list[tuple[int, int]]:
    if not text:
        return []
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    if overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be smaller than max_tokens")

    token_count = len(text)
    if token_count <= max_tokens:
        return [(0, token_count)]

    spans: list[tuple[int, int]] = []
    start = 0
    step = max_tokens - overlap_tokens
    while start < token_count:
        end = min(token_count, start + max_tokens)
        spans.append((start, end))
        if end >= token_count:
            break
        start += step
    return spans


def _renumber_chunks(chunks: list[Chunk], doc_id: str, strategy: str) -> list[Chunk]:
    return [
        chunk.model_copy(update={"chunk_id": f"{doc_id}::{strategy}::c{index:04d}"})
        for index, chunk in enumerate(chunks, start=1)
    ]


def _section_prefix(section_path: list[str]) -> str:
    return "标题路径: " + " > ".join(section_path)


def load_config(config_path: str | Path) -> dict[str, Any]:
    path = Path(config_path)
    if not path.exists():
        return DEFAULT_CONFIG
    try:
        import yaml  # type: ignore[import-not-found]

        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return _deep_merge(DEFAULT_CONFIG, loaded)
    except ModuleNotFoundError:
        return _deep_merge(DEFAULT_CONFIG, json.loads(path.read_text(encoding="utf-8")))


def _load_document(row: dict[str, Any]) -> ParsedDocument:
    return ParsedDocument.model_validate(row)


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
