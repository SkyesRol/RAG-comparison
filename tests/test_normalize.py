from pipeline.normalize import normalize_text, normalize_tika_text


def test_normalize_text_keeps_technical_terms() -> None:
    text = "RAG   embedding  BM25\n\n\nQdrant\t \r\n"

    normalized = normalize_text(text)

    assert "RAG" in normalized
    assert "embedding" in normalized
    assert "BM25" in normalized
    assert "Qdrant" in normalized
    assert "\n\n\n" not in normalized


def test_normalize_tika_text_removes_image_placeholders() -> None:
    text = "[image: ]\nTitle\n\n[image: decorative]\nBody"

    normalized = normalize_tika_text(text)

    assert "[image:" not in normalized
    assert normalized.startswith("Title")
    assert "Body" in normalized


def test_normalize_tika_text_cleans_layout_noise() -> None:
    text = "·  AI Agent        10/2025 - 04/2026\nA\x00B"

    normalized = normalize_tika_text(text)

    assert normalized.splitlines()[0] == "- AI Agent 10/2025 - 04/2026"
    assert "A\x00B" not in normalized
    assert "AB" in normalized
