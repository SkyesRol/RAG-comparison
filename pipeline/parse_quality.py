from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median
from typing import Any

from pipeline.parse import DEFAULT_CONFIG, load_config
from pipeline.parse_tika import DEFAULT_ENDPOINT, check_tika_available


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate v0 parse quality report.")
    parser.add_argument("--config", default="configs/v0.yaml")
    args = parser.parse_args()
    config = load_config(args.config)
    report = generate_parse_quality(config)
    output = Path(config.get("paths", {}).get("parse_quality", DEFAULT_CONFIG["paths"]["parse_quality"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def generate_parse_quality(config: dict[str, Any]) -> dict[str, Any]:
    paths = config.get("paths", {})
    raw_dir = Path(paths.get("raw_dir", DEFAULT_CONFIG["paths"]["raw_dir"]))
    parsed_output = Path(paths.get("parsed_output", DEFAULT_CONFIG["paths"]["parsed_output"]))
    parse_errors = Path(paths.get("parse_errors", DEFAULT_CONFIG["paths"]["parse_errors"]))
    tika_endpoint = (
        config.get("parsers", {})
        .get("tika", {})
        .get("endpoint", DEFAULT_ENDPOINT)
    )

    raw_files = [path for path in raw_dir.rglob("*") if path.is_file()] if raw_dir.exists() else []
    docs = _read_jsonl(parsed_output)
    errors = _read_jsonl(parse_errors)
    text_lengths = [len(doc.get("canonical_text", "")) for doc in docs]
    warnings = Counter(
        warning.get("code", "unknown")
        for doc in docs
        for warning in doc.get("parse_warnings", [])
    )
    markdown_docs = [doc for doc in docs if doc.get("file_type") in {"md", "markdown"}]
    markdown_docs_with_sections = [doc for doc in markdown_docs if doc.get("sections")]

    num_files = len(raw_files)
    num_parsed = len([doc for doc in docs if not _has_error_warning(doc)])
    num_failed = len({error.get("source_path") for error in errors})
    non_empty_docs = len([doc for doc in docs if doc.get("canonical_text", "").strip()])
    docs_with_sections = len([doc for doc in docs if doc.get("sections")])

    return {
        "num_files": num_files,
        "num_parsed": num_parsed,
        "num_failed": num_failed,
        "parse_success_rate": _rate(num_parsed, num_files),
        "non_empty_text_rate": _rate(non_empty_docs, len(docs)),
        "avg_canonical_text_chars": mean(text_lengths) if text_lengths else 0,
        "median_canonical_text_chars": median(text_lengths) if text_lengths else 0,
        "num_docs_with_sections": docs_with_sections,
        "section_detection_rate": _rate(docs_with_sections, len(docs)),
        "num_warnings_by_code": dict(sorted(warnings.items())),
        "markdown_heading_detection_rate": _rate(len(markdown_docs_with_sections), len(markdown_docs)),
        "tika_available": check_tika_available(tika_endpoint),
    }


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _has_error_warning(doc: dict[str, Any]) -> bool:
    return any(warning.get("severity") == "error" for warning in doc.get("parse_warnings", []))


def _rate(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(numerator / denominator, 4)


if __name__ == "__main__":
    main()
