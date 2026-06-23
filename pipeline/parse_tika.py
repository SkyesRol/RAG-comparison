from __future__ import annotations

import json
import mimetypes
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from pipeline.normalize import normalize_tika_text, stable_title
from pipeline.schemas import ParsedDocument, ParseWarning


DEFAULT_ENDPOINT = "http://127.0.0.1:9998"


def check_tika_available(endpoint: str = DEFAULT_ENDPOINT, timeout: float = 2.0) -> bool:
    url = endpoint.rstrip("/") + "/version"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 300
    except (OSError, urllib.error.URLError):
        return False


def parse_tika_file(path: str | Path, doc_id: str, endpoint: str = DEFAULT_ENDPOINT) -> ParsedDocument:
    path = Path(path)
    warnings: list[ParseWarning] = []

    if not check_tika_available(endpoint):
        warnings.append(
            ParseWarning(
                code="tika_server_unavailable",
                message=f"Tika Server is not available at {endpoint}.",
                severity="error",
            )
        )
        return ParsedDocument(
            doc_id=doc_id,
            source_path=str(path),
            file_type=path.suffix.lstrip("."),
            parser="tika_unavailable_v0",
            title=path.stem,
            metadata={},
            canonical_text="",
            sections=[],
            parse_warnings=warnings,
        )

    text = _request_tika_text(path, endpoint)
    metadata = _request_tika_metadata(path, endpoint)
    canonical_text = normalize_tika_text(text)

    if not canonical_text:
        warnings.append(ParseWarning(code="empty_text", message="Tika returned empty text.", severity="error"))
    elif path.suffix.lower() == ".pdf" and len(canonical_text) < 200:
        warnings.append(
            ParseWarning(
                code="possible_scanned_pdf",
                message="PDF parsed text is short; it may be scanned or image-based.",
            )
        )

    title = metadata.get("title") or metadata.get("dc:title") or stable_title(canonical_text, path.stem)
    return ParsedDocument(
        doc_id=doc_id,
        source_path=str(path),
        file_type=path.suffix.lstrip("."),
        parser="tika_server_v0",
        title=str(title),
        metadata=metadata,
        canonical_text=canonical_text,
        sections=[],
        parse_warnings=warnings,
    )


def _request_tika_text(path: Path, endpoint: str) -> str:
    url = endpoint.rstrip("/") + "/tika"
    request = urllib.request.Request(
        url,
        data=path.read_bytes(),
        method="PUT",
        headers={"Accept": "text/plain", "Content-Type": _content_type(path)},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def _request_tika_metadata(path: Path, endpoint: str) -> dict[str, Any]:
    url = endpoint.rstrip("/") + "/meta"
    request = urllib.request.Request(
        url,
        data=path.read_bytes(),
        method="PUT",
        headers={"Accept": "application/json", "Content-Type": _content_type(path)},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read().decode("utf-8", errors="replace")
            value = json.loads(payload)
            return value if isinstance(value, dict) else {}
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return {}


def _content_type(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"
