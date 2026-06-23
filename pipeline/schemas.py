from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


Severity = Literal["info", "warning", "error"]


class ParseWarning(BaseModel):
    code: str
    message: str
    severity: Severity = "warning"


class Section(BaseModel):
    section_id: str
    section_path: list[str] = Field(default_factory=list)
    level: int = Field(ge=1, le=6)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=0)
    text: str

    @model_validator(mode="after")
    def validate_offsets(self) -> "Section":
        if self.end_char < self.start_char:
            raise ValueError("end_char must be greater than or equal to start_char")
        return self


class ParsedDocument(BaseModel):
    doc_id: str
    source_path: str
    file_type: str
    parser: str
    title: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    canonical_text: str = ""
    sections: list[Section] = Field(default_factory=list)
    parse_warnings: list[ParseWarning] = Field(default_factory=list)

    @field_validator("file_type")
    @classmethod
    def normalize_file_type(cls, value: str) -> str:
        return value.lower().lstrip(".")

    @model_validator(mode="after")
    def add_basic_warnings(self) -> "ParsedDocument":
        existing_codes = {warning.code for warning in self.parse_warnings}
        if not self.canonical_text.strip() and "empty_text" not in existing_codes:
            self.parse_warnings.append(
                ParseWarning(
                    code="empty_text",
                    message="Parsed canonical_text is empty.",
                    severity="error",
                )
            )
        return self


class Chunk(BaseModel):
    chunk_id: str
    doc_id: str
    source_path: str
    chunk_strategy: str
    parent_id: str | None = None
    section_path: list[str] = Field(default_factory=list)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=0)
    token_start: int = Field(ge=0)
    token_end: int = Field(ge=0)
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_ranges(self) -> "Chunk":
        if self.end_char < self.start_char:
            raise ValueError("end_char must be greater than or equal to start_char")
        if self.token_end < self.token_start:
            raise ValueError("token_end must be greater than or equal to token_start")
        if not self.text.strip():
            raise ValueError("text must not be empty")
        return self


class RelevantChunk(BaseModel):
    chunk_id: str
    relevance: int = Field(ge=0, le=2)
    notes: str | None = None


class EvalQuery(BaseModel):
    query_id: str
    query: str
    query_type: str
    source_doc_ids: list[str] = Field(default_factory=list)
    relevant_chunks: list[RelevantChunk] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_query(self) -> "EvalQuery":
        if not self.query.strip():
            raise ValueError("query must not be empty")
        if not self.query_id.strip():
            raise ValueError("query_id must not be empty")
        return self


class EmbeddingRecord(BaseModel):
    chunk_id: str
    doc_id: str
    model: str
    embedding_dim: int = Field(gt=0)
    vector: list[float]

    @model_validator(mode="after")
    def validate_vector(self) -> "EmbeddingRecord":
        if len(self.vector) != self.embedding_dim:
            raise ValueError("vector length must match embedding_dim")
        return self


class RetrievedChunk(BaseModel):
    rank: int = Field(ge=1)
    chunk_id: str
    doc_id: str
    score: float
    section_path: list[str] = Field(default_factory=list)
    text_preview: str
