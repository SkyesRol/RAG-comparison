from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pipeline.parse_markdown import parse_markdown_file
from pipeline.parse_tika import DEFAULT_ENDPOINT, check_tika_available, parse_tika_file
from pipeline.schemas import ParsedDocument, ParseWarning


MARKDOWN_EXTENSIONS = {".md", ".markdown"}
TIKA_EXTENSIONS = {".doc", ".docx", ".pdf", ".html", ".htm", ".txt", ".rtf", ".pptx", ".xlsx"}


DEFAULT_CONFIG: dict[str, Any] = {
    "paths": {
        "raw_dir": "data/raw/samples",
        "parsed_output": "data/parsed/docs.v0.jsonl",
        "parse_errors": "results/parse_errors.v0.jsonl",
        "parse_quality": "results/parse_quality.v0.json",
    },
    "parsers": {
        "markdown": {"enabled": True},
        "tika": {"enabled": True, "endpoint": DEFAULT_ENDPOINT},
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse raw documents into ParsedDocument JSONL.")
    parser.add_argument("--config", default="configs/v0.yaml")
    args = parser.parse_args()
    config = load_config(args.config)
    result = run_parse(config)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_parse(config: dict[str, Any]) -> dict[str, Any]:
    paths = config.get("paths", {})
    raw_dir = Path(paths.get("raw_dir", DEFAULT_CONFIG["paths"]["raw_dir"]))
    parsed_output = Path(paths.get("parsed_output", DEFAULT_CONFIG["paths"]["parsed_output"]))
    parse_errors = Path(paths.get("parse_errors", DEFAULT_CONFIG["paths"]["parse_errors"]))
    tika_endpoint = (
        config.get("parsers", {})
        .get("tika", {})
        .get("endpoint", DEFAULT_ENDPOINT)
    )

    parsed_output.parent.mkdir(parents=True, exist_ok=True)
    parse_errors.parent.mkdir(parents=True, exist_ok=True)
    parsed_output.write_text("", encoding="utf-8")
    parse_errors.write_text("", encoding="utf-8")

    files = [path for path in sorted(raw_dir.rglob("*")) if path.is_file()]
    tika_available = check_tika_available(tika_endpoint)
    num_parsed = 0
    num_failed = 0

    for index, path in enumerate(files, start=1):
        doc_id = f"doc_{index:04d}"
        try:
            document = parse_one(path, doc_id, config, tika_available)
            _append_jsonl(parsed_output, document.model_dump(mode="json"))
            if any(warning.severity == "error" for warning in document.parse_warnings):
                num_failed += 1
                _append_error(parse_errors, path, document.parse_warnings)
            else:
                num_parsed += 1
        except Exception as exc:  # noqa: BLE001 - parse runner must keep batch processing alive.
            num_failed += 1
            _append_jsonl(
                parse_errors,
                {
                    "source_path": str(path),
                    "code": "parse_exception",
                    "message": str(exc),
                    "severity": "error",
                },
            )

    return {
        "num_files": len(files),
        "num_parsed": num_parsed,
        "num_failed": num_failed,
        "parsed_output": str(parsed_output),
        "parse_errors": str(parse_errors),
        "tika_available": tika_available,
    }


def parse_one(path: Path, doc_id: str, config: dict[str, Any], tika_available: bool) -> ParsedDocument:
    suffix = path.suffix.lower()
    parsers = config.get("parsers", {})
    markdown_enabled = parsers.get("markdown", {}).get("enabled", True)
    tika_config = parsers.get("tika", {})
    tika_enabled = tika_config.get("enabled", True)
    tika_endpoint = tika_config.get("endpoint", DEFAULT_ENDPOINT)

    if suffix in MARKDOWN_EXTENSIONS and markdown_enabled:
        return parse_markdown_file(path, doc_id=doc_id)

    if suffix in TIKA_EXTENSIONS and tika_enabled:
        if not tika_available:
            return _tika_unavailable_document(path, doc_id, tika_endpoint)
        return parse_tika_file(path, doc_id=doc_id, endpoint=tika_endpoint)

    return ParsedDocument(
        doc_id=doc_id,
        source_path=str(path),
        file_type=suffix.lstrip("."),
        parser="unsupported_v0",
        title=path.stem,
        canonical_text="",
        parse_warnings=[
            ParseWarning(
                code="unsupported_file_type",
                message=f"Unsupported file type: {suffix or '<none>'}.",
                severity="error",
            )
        ],
    )


def load_config(config_path: str | Path) -> dict[str, Any]:
    path = Path(config_path)
    if not path.exists():
        return DEFAULT_CONFIG
    try:
        import yaml  # type: ignore[import-not-found]

        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return _deep_merge(DEFAULT_CONFIG, loaded)
    except ModuleNotFoundError:
        return _deep_merge(DEFAULT_CONFIG, _load_simple_v0_yaml(path))


def _load_simple_v0_yaml(path: Path) -> dict[str, Any]:
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    current: list[str] = []

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        key, _, value = raw_line.strip().partition(":")
        level = indent // 2
        current = current[:level]
        if value.strip() == "":
            current.append(key)
            continue
        target = config
        for part in current:
            target = target.setdefault(part, {})
        target[key] = _parse_scalar(value.strip())

    return config


def _parse_scalar(value: str) -> Any:
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    try:
        return int(value)
    except ValueError:
        return value


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = json.loads(json.dumps(base))
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _tika_unavailable_document(path: Path, doc_id: str, endpoint: str) -> ParsedDocument:
    return ParsedDocument(
        doc_id=doc_id,
        source_path=str(path),
        file_type=path.suffix.lstrip("."),
        parser="tika_unavailable_v0",
        title=path.stem,
        canonical_text="",
        parse_warnings=[
            ParseWarning(
                code="tika_server_unavailable",
                message=f"Tika Server is not available at {endpoint}.",
                severity="error",
            )
        ],
    )


def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(row, ensure_ascii=False) + "\n")


def _append_error(path: Path, source_path: Path, warnings: list[ParseWarning]) -> None:
    for warning in warnings:
        if warning.severity == "error":
            _append_jsonl(
                path,
                {
                    "source_path": str(source_path),
                    **warning.model_dump(mode="json"),
                },
            )


if __name__ == "__main__":
    main()
