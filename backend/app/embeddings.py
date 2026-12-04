from __future__ import annotations

from threading import Lock
from typing import Any

from backend.app.config import EMBEDDINGS_ENABLED

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

_model: Any | None = None
_model_lock = Lock()


def get_embedding_model_name() -> str:
    return MODEL_NAME


def embeddings_enabled() -> bool:
    return EMBEDDINGS_ENABLED


def get_model() -> Any:
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is None:
            # Lazy import: torch/sentence-transformers are heavy and slow startup.
            from sentence_transformers import SentenceTransformer

            _model = SentenceTransformer(MODEL_NAME)
    return _model


def build_embedding_text(
    title: str,
    summary: list[str],
    tags: list[str],
    *,
    use_case: list[str] | None = None,
    action_point: str = "",
) -> str:
    parts = [title.strip(), *[line.strip() for line in summary if line.strip()]]
    if tags:
        parts.append(" ".join(tag.strip() for tag in tags if tag.strip()))
    if use_case:
        parts.append(" ".join(item.strip() for item in use_case if item.strip()))
    if action_point.strip():
        parts.append(action_point.strip())
    return "\n".join(parts)


def embed_text(text: str) -> list[float] | None:
    if not embeddings_enabled():
        return None
    vector = get_model().encode(text, normalize_embeddings=True)
    return vector.tolist()


def embed_article(
    title: str,
    summary: list[str],
    tags: list[str],
    *,
    use_case: list[str] | None = None,
    action_point: str = "",
) -> list[float] | None:
    if not embeddings_enabled():
        return None
    return embed_text(
        build_embedding_text(
            title,
            summary,
            tags,
            use_case=use_case,
            action_point=action_point,
        )
    )


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return float(sum(x * y for x, y in zip(a, b)))
