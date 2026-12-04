from __future__ import annotations

import json
import os
import uuid
from typing import Any

from dotenv import load_dotenv

from backend.app.embeddings import cosine_similarity

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
ARTICLE_HASH_KEY = "dsa:semantic:articles"
ASK_KEY_PREFIX = "dsa:semantic:ask:"
ASK_INDEX_KEY = "dsa:semantic:ask:index"
ASK_TTL_SECONDS = int(os.getenv("REDIS_ASK_TTL_SECONDS", str(7 * 24 * 3600)))
ARTICLE_THRESHOLD = float(os.getenv("REDIS_ARTICLE_THRESHOLD", "0.88"))
ASK_THRESHOLD = float(os.getenv("REDIS_ASK_THRESHOLD", "0.90"))

_redis_client: Any | None = None
_redis_disabled = False


def get_redis():
    global _redis_client, _redis_disabled
    if _redis_disabled:
        return None
    if _redis_client is not None:
        return _redis_client

    try:
        import redis

        client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
        client.ping()
        _redis_client = client
        return _redis_client
    except Exception as exc:
        print(f"[redis] unavailable, semantic cache disabled: {exc}")
        _redis_disabled = True
        _redis_client = None
        return None


def is_redis_available() -> bool:
    return get_redis() is not None


def _best_match(
    query_embedding: list[float],
    items: list[dict],
    *,
    threshold: float,
) -> tuple[dict, float] | None:
    best: tuple[dict, float] | None = None
    for item in items:
        embedding = item.get("embedding")
        if not embedding:
            continue
        score = cosine_similarity(query_embedding, embedding)
        if score < threshold:
            continue
        if best is None or score > best[1]:
            best = (item, score)
    return best


def upsert_article_cache(article: dict, embedding: list[float]) -> None:
    client = get_redis()
    if client is None:
        return

    article_id = str(article["id"])
    payload = {
        "id": article["id"],
        "url": article["url"],
        "title": article["title"],
        "summary": article["summary"],
        "tags": article["tags"],
        "use_case": article.get("use_case") or [],
        "action_point": article.get("action_point") or "",
        "source_type": article.get("source_type") or "url",
        "created_at": article["created_at"],
        "embedding": embedding,
    }
    client.hset(ARTICLE_HASH_KEY, article_id, json.dumps(payload, ensure_ascii=False))


def find_similar_article(
    query_embedding: list[float],
    *,
    threshold: float | None = None,
) -> tuple[dict, float] | None:
    client = get_redis()
    if client is None:
        return None

    raw_items = client.hvals(ARTICLE_HASH_KEY)
    items = [json.loads(raw) for raw in raw_items]
    return _best_match(
        query_embedding,
        items,
        threshold=ARTICLE_THRESHOLD if threshold is None else threshold,
    )


def cache_ask_result(
    question: str,
    question_embedding: list[float],
    answer: str,
    sources: list[dict],
) -> None:
    client = get_redis()
    if client is None:
        return

    entry_id = str(uuid.uuid4())
    key = f"{ASK_KEY_PREFIX}{entry_id}"
    payload = {
        "id": entry_id,
        "question": question,
        "answer": answer,
        "sources": sources,
        "embedding": question_embedding,
    }
    client.set(key, json.dumps(payload, ensure_ascii=False), ex=ASK_TTL_SECONDS)
    client.sadd(ASK_INDEX_KEY, key)


def find_similar_ask(
    question_embedding: list[float],
    *,
    threshold: float | None = None,
) -> tuple[dict, float] | None:
    client = get_redis()
    if client is None:
        return None

    keys = list(client.smembers(ASK_INDEX_KEY))
    items: list[dict] = []
    stale_keys: list[str] = []
    for key in keys:
        raw = client.get(key)
        if raw is None:
            stale_keys.append(key)
            continue
        items.append(json.loads(raw))

    if stale_keys:
        client.srem(ASK_INDEX_KEY, *stale_keys)

    return _best_match(
        question_embedding,
        items,
        threshold=ASK_THRESHOLD if threshold is None else threshold,
    )
