from pipeline.schemas import ParsedDocument, Section


def test_parsed_document_adds_empty_text_warning() -> None:
    doc = ParsedDocument(
        doc_id="doc_0001",
        source_path="sample.md",
        file_type="md",
        parser="markdown_line_v0",
    )

    assert doc.parse_warnings[0].code == "empty_text"
    assert doc.parse_warnings[0].severity == "error"


def test_section_rejects_invalid_offsets() -> None:
    try:
        Section(
            section_id="doc_0001::s001",
            section_path=["A"],
            level=1,
            start_char=10,
            end_char=1,
            text="bad",
        )
    except ValueError as exc:
        assert "end_char" in str(exc)
    else:
        raise AssertionError("Section accepted invalid offsets")
