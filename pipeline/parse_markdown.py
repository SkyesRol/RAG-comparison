from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pipeline.normalize import normalize_newlines, normalize_text
from pipeline.schemas import ParsedDocument, ParseWarning, Section


HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


@dataclass
class Heading:
    level: int
    title: str
    line_no: int
    path: list[str]


def parse_markdown_file(path: str | Path, doc_id: str) -> ParsedDocument:
    path = Path(path)
    raw_text = path.read_text(encoding="utf-8-sig")
    return parse_markdown_text(raw_text, source_path=str(path), doc_id=doc_id)


def parse_markdown_text(raw_text: str, source_path: str, doc_id: str) -> ParsedDocument:
    normalized_source = normalize_newlines(raw_text)
    canonical_text = normalize_text(normalized_source)
    headings = _extract_headings(normalized_source)
    sections = _build_sections(doc_id, normalized_source, canonical_text, headings)
    warnings = _warnings_for_markdown(canonical_text, sections)
    title = _title_from_headings(headings)

    return ParsedDocument(
        doc_id=doc_id,
        source_path=source_path,
        file_type=Path(source_path).suffix.lstrip(".") or "md",
        parser="markdown_line_v0",
        title=title or Path(source_path).stem,
        metadata={"num_headings": len(headings)},
        canonical_text=canonical_text,
        sections=sections,
        parse_warnings=warnings,
    )


def _extract_headings(text: str) -> list[Heading]:
    headings: list[Heading] = []
    stack: list[tuple[int, str]] = []
    in_fence = False

    for line_no, line in enumerate(text.split("\n")):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        match = HEADING_RE.match(stripped)
        if not match:
            continue

        level = len(match.group(1))
        title = match.group(2).strip()
        stack = [(stack_level, stack_title) for stack_level, stack_title in stack if stack_level < level]
        stack.append((level, title))
        headings.append(Heading(level=level, title=title, line_no=line_no, path=[item[1] for item in stack]))

    return headings


def _build_sections(
    doc_id: str,
    source_text: str,
    canonical_text: str,
    headings: list[Heading],
) -> list[Section]:
    if not headings:
        return []

    source_lines = source_text.split("\n")
    sections: list[Section] = []
    cursor = 0

    for index, heading in enumerate(headings):
        next_line = headings[index + 1].line_no if index + 1 < len(headings) else len(source_lines)
        section_raw = "\n".join(source_lines[heading.line_no:next_line])
        section_text = normalize_text(section_raw)
        start = canonical_text.find(section_text, cursor) if section_text else -1
        if start < 0:
            start = cursor
        end = min(len(canonical_text), start + len(section_text))
        cursor = end
        sections.append(
            Section(
                section_id=f"{doc_id}::s{index + 1:03d}",
                section_path=heading.path,
                level=heading.level,
                start_char=start,
                end_char=end,
                text=section_text,
            )
        )

    return sections


def _title_from_headings(headings: list[Heading]) -> str | None:
    for heading in headings:
        if heading.level == 1:
            return heading.title
    return headings[0].title if headings else None


def _warnings_for_markdown(canonical_text: str, sections: list[Section]) -> list[ParseWarning]:
    warnings: list[ParseWarning] = []
    if not canonical_text.strip():
        warnings.append(ParseWarning(code="empty_text", message="Markdown parsed text is empty.", severity="error"))
    elif len(canonical_text) < 20:
        warnings.append(ParseWarning(code="too_short", message="Markdown parsed text is very short."))
    if not sections:
        warnings.append(ParseWarning(code="no_sections_detected", message="No Markdown headings were detected."))
    return warnings
