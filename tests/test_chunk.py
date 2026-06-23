from pipeline.chunk import _split_token_spans, chunk_document
from pipeline.schemas import ParsedDocument, Section


def test_split_token_spans_keeps_overlap() -> None:
    spans = _split_token_spans("abcdefghij", max_tokens=4, overlap_tokens=1)

    assert spans == [(0, 4), (3, 7), (6, 10)]


def test_chunk_document_injects_section_path_and_unique_ids() -> None:
    doc = ParsedDocument(
        doc_id="doc_0001",
        source_path="sample.md",
        file_type="md",
        parser="markdown_line_v0",
        title="Sample",
        canonical_text="# A\n\nhello world\n\n## B\n\nsecond section",
        sections=[
            Section(
                section_id="doc_0001::s001",
                section_path=["A"],
                level=1,
                start_char=0,
                end_char=15,
                text="# A\n\nhello world",
            ),
            Section(
                section_id="doc_0001::s002",
                section_path=["A", "B"],
                level=2,
                start_char=17,
                end_char=37,
                text="## B\n\nsecond section",
            ),
        ],
    )

    chunks, warnings = chunk_document(
        doc,
        {
            "strategy": "fixed_512_overlap_80",
            "max_tokens": 512,
            "overlap_tokens": 80,
            "include_section_path": True,
        },
    )

    assert warnings == []
    assert [chunk.chunk_id for chunk in chunks] == [
        "doc_0001::fixed_512_overlap_80::c0001",
        "doc_0001::fixed_512_overlap_80::c0002",
    ]
    assert chunks[1].section_path == ["A", "B"]
    assert chunks[1].text.startswith("标题路径: A > B")
