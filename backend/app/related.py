from __future__ import annotations

from backend.app.config import RELATED_LIMIT, RELATED_MIN_SCORE
from backend.app.db import list_articles_for_embedding
from backend.app.embeddings import cosine_similarity, get_embedding_model_name


def find_related_articles(
    *,
    article_id: int | None,
    tags: list[str],
    embedding: list[float] | None,
    limit: int = RELATED_LIMIT,
    min_score: float = RELATED_MIN_SCORE,
) -> list[dict]:
    """공통 태그 또는 임베딩 유사도로 연관 지식을 찾습니다."""
    try:
        model_name = get_embedding_model_name()
        # 벡터가 아직 없는 글도 태그 연관은 바로 보여 준다.
        candidates = list_articles_for_embedding(current_model=model_name, missing_only=False)
    except Exception as exc:
        print(f"[related] embedding lookup skipped: {exc}")
        return []

    tag_set = {str(tag).casefold() for tag in (tags or []) if str(tag).strip()}

    scored: list[dict] = []
    for article in candidates:
        if article_id is not None and article.get("id") == article_id:
            continue

        other_tags = article.get("tags") or []
        if not isinstance(other_tags, list):
            other_tags = []

        shared = sorted(
            {
                str(tag)
                for tag in other_tags
                if str(tag).strip() and str(tag).casefold() in tag_set
            },
            key=str.casefold,
        )

        emb_score = 0.0
        other_emb = article.get("embedding")
        if embedding and other_emb and isinstance(other_emb, list):
            try:
                emb_score = cosine_similarity(embedding, other_emb)
            except Exception:
                emb_score = 0.0

        has_shared = bool(shared)
        has_emb = emb_score >= min_score
        if not has_shared and not has_emb:
            continue

        if has_shared and has_emb:
            match_reason = "both"
            rank = max(emb_score, 0.55) + 0.15 * min(len(shared), 3)
        elif has_shared:
            match_reason = "shared_tag"
            rank = 0.48 + 0.12 * min(len(shared), 3)
        else:
            match_reason = "embedding"
            rank = emb_score

        scored.append(
            {
                "id": article["id"],
                "url": article.get("url") or "",
                "title": article.get("title") or "제목 없음",
                "summary": article.get("summary") or [],
                "tags": other_tags,
                "created_at": article.get("created_at") or "",
                "score": round(emb_score, 4) if has_emb else None,
                "match_reason": match_reason,
                "shared_tags": shared,
                "_rank": rank,
            }
        )

    scored.sort(key=lambda item: item["_rank"], reverse=True)
    related: list[dict] = []
    for item in scored[: max(1, limit)]:
        item.pop("_rank", None)
        related.append(item)
    return related
