from pipeline.parse_markdown import parse_markdown_text


def test_markdown_headings_create_sections() -> None:
    doc = parse_markdown_text(
        "# 项目记录\n\n## 解析\n\n保留标题。\n\n## 检索\n\n后续做 Recall@k。",
        source_path="sample.md",
        doc_id="doc_0001",
    )

    assert doc.title == "项目记录"
    assert len(doc.sections) == 3
    assert doc.sections[1].section_path == ["项目记录", "解析"]
    assert "Recall@k" in doc.canonical_text


def test_markdown_without_headings_warns() -> None:
    doc = parse_markdown_text("只有普通段落。", source_path="sample.md", doc_id="doc_0001")

    assert any(warning.code == "no_sections_detected" for warning in doc.parse_warnings)
