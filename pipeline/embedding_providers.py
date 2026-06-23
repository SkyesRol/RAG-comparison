from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Protocol


class EmbeddingProvider(Protocol):
    model_name: str
    dimension: int

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...

    def embed_query(self, query: str) -> list[float]:
        ...


@dataclass
class HashEmbeddingProvider:
    model_name: str = "hash-dense-v1"
    dimension: int = 256
    normalize_embeddings: bool = True

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._embed(query)

    def _embed(self, text: str) -> list[float]:
        tokens = _tokenize(text)
        if not tokens:
            return [0.0] * self.dimension

        vector = [0.0] * self.dimension
        for token in tokens:
            index = _stable_hash(token) % self.dimension
            vector[index] += 1.0

        if self.normalize_embeddings:
            length = math.sqrt(sum(value * value for value in vector))
            if length > 0:
                vector = [value / length for value in vector]
        return vector


class BgeM3EmbeddingProvider:
    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        batch_size: int = 16,
        normalize_embeddings: bool = True,
        device: str | None = "cpu",
    ) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.normalize_embeddings = normalize_embeddings
        self.batch_size = batch_size
        self._model = SentenceTransformer(model_name, device=device)
        get_dimension = getattr(self._model, "get_embedding_dimension", self._model.get_sentence_embedding_dimension)
        self.dimension = int(get_dimension())

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=self.normalize_embeddings,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [vector.astype(float).tolist() for vector in vectors]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


def build_embedding_provider(config: dict) -> tuple[EmbeddingProvider, dict[str, str]]:
    embedding = config.get("embedding", {})
    provider_name = str(embedding.get("provider", "bge_m3")).lower()
    model_name = str(embedding.get("model_name", "BAAI/bge-m3"))
    batch_size = int(embedding.get("batch_size", 16))
    normalize_embeddings = bool(embedding.get("normalize_embeddings", True))
    allow_fallback = bool(embedding.get("allow_fallback", True))

    try:
        if provider_name in {"bge_m3", "bge-m3", "sentence_transformer", "sentence-transformer"}:
            provider = BgeM3EmbeddingProvider(
                model_name=model_name,
                batch_size=batch_size,
                normalize_embeddings=normalize_embeddings,
            )
            return provider, {"provider": "bge_m3", "model_name": model_name}
        if provider_name in {"hash", "hash_dense", "hash-dense"}:
            provider = HashEmbeddingProvider(
                model_name=model_name,
                normalize_embeddings=normalize_embeddings,
            )
            return provider, {"provider": "hash", "model_name": model_name}
        raise ValueError(f"Unknown embedding provider: {provider_name}")
    except Exception as exc:
        if not allow_fallback:
            raise
        provider = HashEmbeddingProvider(
            model_name="hash-dense-v1",
            normalize_embeddings=normalize_embeddings,
        )
        return provider, {"provider": "hash", "model_name": provider.model_name, "fallback_reason": str(exc)}


def _tokenize(text: str) -> list[str]:
    return [token for token in "".join(ch.lower() if ch.isalnum() else " " for ch in text).split() if token]


def _stable_hash(token: str) -> int:
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return int(digest[:16], 16)
