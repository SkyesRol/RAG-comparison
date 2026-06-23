from pipeline.retrieve import cosine_similarity, rank_chunks
from pipeline.schemas import Chunk, EmbeddingRecord


def test_cosine_similarity_ranks_identical_vector_highest() -> None:
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == 0.0


def test_rank_chunks_orders_by_score() -> None:
    chunk_a = _chunk("c1", "doc_1")
    chunk_b = _chunk("c2", "doc_1")
    ranked = rank_chunks(
        query_vector=[1.0, 0.0],
        chunk_by_id={"c1": chunk_a, "c2": chunk_b},
        embedding_by_id={
            "c1": EmbeddingRecord(chunk_id="c1", doc_id="doc_1", model="test", embedding_dim=2, vector=[0.0, 1.0]),
            "c2": EmbeddingRecord(chunk_id="c2", doc_id="doc_1", model="test", embedding_dim=2, vector=[1.0, 0.0]),
        },
        top_k=2,
    )

    assert [item.chunk_id for item in ranked] == ["c2", "c1"]
    assert ranked[0].rank == 1


def _chunk(chunk_id: str, doc_id: str) -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        doc_id=doc_id,
        source_path="sample.md",
        chunk_strategy="test",
        start_char=0,
        end_char=4,
        token_start=0,
        token_end=4,
        text="text",
    )
