from __future__ import annotations

import re


IMAGE_PLACEHOLDER_RE = re.compile(r"^\s*\[image:\s*[^\]]*\]\s*$", re.IGNORECASE)
BULLET_LINE_RE = re.compile(r"^\s*[•·]\s*")
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
LONG_SPACE_RE = re.compile(r"[ \t]{4,}")


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")


def normalize_text(text: str) -> str:
    text = normalize_newlines(text).replace("\u00a0", " ")
    lines = [re.sub(r"[ \t]+$", "", line) for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_tika_text(text: str) -> str:
    text = normalize_newlines(text).replace("\u00a0", " ")
    text = CONTROL_CHAR_RE.sub("", text)
    cleaned_lines: list[str] = []

    for line in text.split("\n"):
        if IMAGE_PLACEHOLDER_RE.match(line):
            continue
        line = BULLET_LINE_RE.sub("- ", line)
        line = LONG_SPACE_RE.sub(" ", line)
        cleaned_lines.append(re.sub(r"[ \t]+$", "", line))

    text = "\n".join(cleaned_lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def stable_title(text: str, fallback: str) -> str:
    for line in normalize_newlines(text).split("\n"):
        stripped = line.strip()
        if stripped:
            return stripped[:120]
    return fallback
