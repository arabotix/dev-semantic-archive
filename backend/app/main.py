from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from threading import Thread

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse

from backend.app.analyzer import analyze_article
from backend.app.config import (
    ASK_DEFAULT_MIN_SCORE,
    MIN_CONTENT_CHARS,
    SEARCH_DEFAULT_MIN_SCORE,
)
from backend.app.demo_seed import seed_demo_articles
from backend.app.db import (
    get_article_by_id,
    get_article_by_url,
    init_db,
    list_articles,
    list_articles_for_embedding,
    list_articles_with_embeddings,
    list_distinct_tags,
    save_article,
    update_article_embedding,
    update_article_tags,
)
from backend.app.drafts import create_draft
from backend.app.embeddings import (
    build_embedding_text,
    cosine_similarity,
    embed_article,
    embeddings_enabled,
    embed_text,
    get_embedding_model_name,
)
from backend.app.rag import answer_question, iter_answer_tokens
from backend.app.related import find_related_articles
from backend.app.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    ArticleItem,
    AskRequest,
    AskResponse,
    DraftRequest,
    DraftResponse,
    ExtractRequest,
    ExtractResponse,
    RelatedArticle,
    SearchResultItem,
    SeedResponse,
    SummarizeRequest,
    SummarizeResponse,
    TagUpdateRequest,
)
from backend.app.scraper import scrape_article
from backend.app.semantic_cache import (
    cache_ask_result,
    find_similar_article,
    find_similar_ask,
    is_redis_available,
    upsert_article_cache,
)

app = FastAPI(title="Dev Semantic Archive API")
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _article_item(data: dict) -> ArticleItem:
    return ArticleItem(
        id=data["id"],
        url=data["url"],
        title=data["title"],
        summary=data["summary"],
        tags=data.get("tags") or [],
        use_case=data.get("use_case") or [],
        action_point=data.get("action_point") or "",
        source_type=data.get("source_type") or "url",
        created_at=data["created_at"],
    )


def _related_models(rows: list[dict]) -> list[RelatedArticle]:
    return [RelatedArticle(**row) for row in rows]


def _paste_url(content: str, title: str) -> str:
    digest = hashlib.sha1(f"{title}\n{content}".encode("utf-8")).hexdigest()[:16]
    return f"paste://{digest}"


def retrieve_articles(
    query: str,
    *,
    limit: int = 5,
    min_score: float = SEARCH_DEFAULT_MIN_SCORE,
) -> list[SearchResultItem]:
    query_vec = embed_text(query)
    if not query_vec:
        return []
    model_name = get_embedding_model_name()
    candidates = list_articles_with_embeddings(model_name)

    scored: list[SearchResultItem] = []
    for article in candidates:
        embedding = article.get("embedding")
        if not embedding:
            continue
        score = cosine_similarity(query_vec, embedding)
        if score < min_score:
            continue
        scored.append(
            SearchResultItem(
                id=article["id"],
                url=article["url"],
                title=article["title"],
                summary=article["summary"],
                tags=article.get("tags") or [],
                use_case=article.get("use_case") or [],
                action_point=article.get("action_point") or "",
                source_type=article.get("source_type") or "url",
                created_at=article["created_at"],
                score=round(score, 4),
            )
        )

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:limit]


def backfill_embeddings() -> int:
    if not embeddings_enabled():
        return 0
    model_name = get_embedding_model_name()
    pending = list_articles_for_embedding(current_model=model_name, missing_only=True)
    for article in pending:
        vector = embed_article(
            article["title"],
            article["summary"],
            article["tags"],
            use_case=article.get("use_case") or [],
            action_point=article.get("action_point") or "",
        )
        update_article_embedding(article["id"], vector, model_name)
        upsert_article_cache(article, vector)
    return len(pending)


def sync_existing_articles_to_redis() -> int:
    model_name = get_embedding_model_name()
    articles = list_articles_with_embeddings(model_name)
    for article in articles:
        embedding = article.get("embedding")
        if embedding:
            upsert_article_cache(article, embedding)
    return len(articles)


def _persist_analysis(
    *,
    url: str,
    analysis,
    source_type: str,
) -> tuple[dict, list[float] | None]:
    """요약만 저장합니다. 이 요청에서 임베딩 모델을 올리면 512MB 프로세스가 죽습니다."""
    saved = save_article(
        url=url,
        title=analysis.title,
        summary=analysis.summary_lines,
        tags=analysis.tags,
        use_case=analysis.use_case,
        action_point=analysis.action_point,
        source_type=source_type,
        embedding=None,
        embedding_model=None,
    )
    return saved, None


def _analyze_and_store(
    *,
    url: str,
    title: str,
    content: str,
    source_type: str,
) -> AnalyzeResponse:
    existing_tags = list_distinct_tags()
    analysis = analyze_article(title, content, existing_tags=existing_tags)
    saved, vector = _persist_analysis(
        url=url,
        analysis=analysis,
        source_type=source_type,
    )
    related = find_related_articles(
        article_id=saved["id"],
        tags=saved["tags"],
        embedding=vector,
    )
    return AnalyzeResponse(
        id=saved["id"],
        url=saved["url"],
        title=saved["title"],
        summary=saved["summary"],
        summary_lines=saved["summary"],
        tags=saved["tags"],
        use_case=saved.get("use_case") or [],
        action_point=saved.get("action_point") or "",
        source_type=saved.get("source_type") or source_type,
        cached=False,
        cache_source=None,
        created_at=saved["created_at"],
        related=_related_models(related),
    )


@app.on_event("startup")
def on_startup() -> None:
    init_db()

    def _warm_caches() -> None:
        try:
            count = backfill_embeddings()
            print(f"[startup] embedding backfill done: {count} article(s)")
        except Exception as exc:
            print(f"[startup] embedding backfill skipped: {exc}")

        if is_redis_available():
            try:
                synced = sync_existing_articles_to_redis()
                print(f"[startup] redis semantic sync done: {synced} article(s)")
            except Exception as exc:
                print(f"[startup] redis semantic sync skipped: {exc}")
        else:
            print("[startup] redis unavailable - semantic cache offline")

    Thread(target=_warm_caches, daemon=True).start()


def _frontend_file(relative_path: str) -> Path | None:
    if not FRONTEND_DIST.is_dir():
        return None
    root = FRONTEND_DIST.resolve()
    candidate = (root / relative_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    if candidate.is_file():
        return candidate
    return None


@app.head("/")
def head_root():
    """Render 상태 확인은 HEAD / 를 보냅니다. GET만 있으면 405가 나고 인스턴스가 재시작됩니다."""
    return Response(status_code=200)


@app.get("/")
def read_root():
    index = _frontend_file("index.html")
    if index is not None:
        return FileResponse(index)
    return {
        "message": "FastAPI 서버가 정상적으로 작동 중입니다.",
        "redis_semantic_cache": is_redis_available(),
    }


@app.get("/api/articles", response_model=list[ArticleItem])
def get_articles(
    limit: int = Query(default=20, ge=1, le=100),
    q: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    demo_only: bool = Query(default=False),
    demo_first: bool = Query(default=True),
):
    return [
        _article_item(item)
        for item in list_articles(
            limit=limit,
            q=q,
            tag=tag,
            demo_only=demo_only,
            demo_first=demo_first,
        )
    ]


@app.get("/api/tags", response_model=list[str])
def get_tags():
    return list_distinct_tags()


@app.patch("/api/articles/{article_id}/tags", response_model=ArticleItem)
def patch_article_tags(article_id: int, request: TagUpdateRequest):
    updated = update_article_tags(article_id, request.tags)
    if updated is None:
        raise HTTPException(status_code=404, detail="아티클을 찾을 수 없습니다.")

    # 태그 변경 후 임베딩·Redis를 동기화해 연관 검색 품질을 유지합니다.
    try:
        model_name = get_embedding_model_name()
        vector = embed_article(
            updated["title"],
            updated["summary"],
            updated["tags"],
            use_case=updated.get("use_case") or [],
            action_point=updated.get("action_point") or "",
        )
        if vector:
            update_article_embedding(article_id, vector, model_name)
            upsert_article_cache(updated, vector)
    except Exception as exc:
        print(f"[tags] embedding refresh failed for {article_id}: {exc}")

    refreshed = get_article_by_id(article_id) or updated
    return _article_item(refreshed)


@app.get("/api/articles/{article_id}/related", response_model=list[RelatedArticle])
def get_related_articles(
    article_id: int,
    limit: int = Query(default=3, ge=1, le=10),
):
    article = get_article_by_id(article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="아티클을 찾을 수 없습니다.")

    model_name = get_embedding_model_name()
    with_emb = next(
        (
            item
            for item in list_articles_with_embeddings(model_name)
            if item["id"] == article_id
        ),
        None,
    )
    embedding = with_emb.get("embedding") if with_emb else None
    related = find_related_articles(
        article_id=article_id,
        tags=article.get("tags") or [],
        embedding=embedding,
        limit=limit,
    )
    return _related_models(related)


@app.get("/api/search", response_model=list[SearchResultItem])
def search_articles(
    q: str = Query(..., min_length=1, description="자연어 검색어"),
    limit: int = Query(default=5, ge=1, le=20),
    min_score: float = Query(default=SEARCH_DEFAULT_MIN_SCORE, ge=0.0, le=1.0),
):
    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="검색어가 비어 있습니다.")

    try:
        return retrieve_articles(query, limit=limit, min_score=min_score)
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"임베딩 검색 중 오류 발생: {exc}"
        ) from exc


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.post("/api/ask", response_model=AskResponse)
def ask_knowledge(request: AskRequest):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="질문이 비어 있습니다.")

    min_score = request.min_score if request.min_score is not None else ASK_DEFAULT_MIN_SCORE

    try:
        question_embedding = embed_text(question)
        cached = find_similar_ask(question_embedding) if question_embedding else None
        if cached is not None:
            payload, score = cached
            sources = [
                SearchResultItem(**source) for source in payload.get("sources", [])
            ]
            return AskResponse(
                answer=payload["answer"],
                sources=sources,
                cached=True,
                cache_source="redis_semantic",
                cache_score=round(score, 4),
            )

        sources = retrieve_articles(
            question,
            limit=request.limit,
            min_score=min_score,
        )
        source_payloads = [source.model_dump() for source in sources]
        answer = answer_question(question, source_payloads)
        if question_embedding:
            cache_ask_result(question, question_embedding, answer, source_payloads)
        return AskResponse(
            answer=answer,
            sources=sources,
            cached=False,
            cache_source=None,
            cache_score=None,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"RAG 답변 중 오류 발생: {exc}"
        ) from exc


@app.post("/api/ask/stream")
def ask_knowledge_stream(request: AskRequest):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="질문이 비어 있습니다.")

    min_score = request.min_score if request.min_score is not None else ASK_DEFAULT_MIN_SCORE

    def event_stream() -> Iterator[str]:
        try:
            question_embedding = embed_text(question)
            cached = find_similar_ask(question_embedding) if question_embedding else None
            if cached is not None:
                payload, score = cached
                sources = [
                    SearchResultItem(**source) for source in payload.get("sources", [])
                ]
                yield _sse(
                    {
                        "type": "meta",
                        "sources": [source.model_dump() for source in sources],
                        "cached": True,
                        "cache_source": "redis_semantic",
                        "cache_score": round(score, 4),
                    }
                )
                answer = str(payload.get("answer", ""))
                if answer:
                    yield _sse({"type": "token", "text": answer})
                yield _sse({"type": "done"})
                return

            sources = retrieve_articles(
                question,
                limit=request.limit,
                min_score=min_score,
            )
            source_payloads = [source.model_dump() for source in sources]
            yield _sse(
                {
                    "type": "meta",
                    "sources": source_payloads,
                    "cached": False,
                    "cache_source": None,
                    "cache_score": None,
                }
            )

            chunks: list[str] = []
            for text in iter_answer_tokens(question, source_payloads):
                chunks.append(text)
                yield _sse({"type": "token", "text": text})

            answer = "".join(chunks).strip()
            if answer and question_embedding:
                cache_ask_result(question, question_embedding, answer, source_payloads)
            yield _sse({"type": "done"})
        except Exception as exc:
            yield _sse({"type": "error", "detail": f"RAG 답변 중 오류 발생: {exc}"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/extract", response_model=ExtractResponse)
def extract_article(request: ExtractRequest):
    url = request.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL이 비어 있습니다.")

    scraped = scrape_article(url)
    return ExtractResponse(
        ok=bool(scraped.get("ok")),
        needs_fallback=bool(scraped.get("needs_fallback")),
        reason=scraped.get("reason"),
        url=url,
        title=scraped.get("title") or "",
        content=scraped.get("content") or "",
        char_count=int(scraped.get("char_count") or 0),
    )


@app.post("/api/analyze", response_model=AnalyzeResponse)
def analyze_and_save(request: AnalyzeRequest):
    source_type = request.source_type
    url = (request.url or "").strip()
    title = (request.title or "").strip()
    content = (request.content or "").strip()

    try:
        if source_type == "url":
            if not url:
                raise HTTPException(status_code=400, detail="URL이 비어 있습니다.")

            if not request.force:
                existing = get_article_by_url(url)
                if existing:
                    model_name = get_embedding_model_name()
                    with_emb = next(
                        (
                            item
                            for item in list_articles_with_embeddings(model_name)
                            if item["id"] == existing["id"]
                        ),
                        None,
                    )
                    related = find_related_articles(
                        article_id=existing["id"],
                        tags=existing.get("tags") or [],
                        embedding=(with_emb or {}).get("embedding"),
                    )
                    return AnalyzeResponse(
                        id=existing["id"],
                        url=existing["url"],
                        title=existing["title"],
                        summary=existing["summary"],
                        summary_lines=existing["summary"],
                        tags=existing.get("tags") or [],
                        use_case=existing.get("use_case") or [],
                        action_point=existing.get("action_point") or "",
                        source_type=existing.get("source_type") or "url",
                        cached=True,
                        cache_source="sqlite_url",
                        created_at=existing["created_at"],
                        related=_related_models(related),
                    )

            if not content:
                scraped = scrape_article(url)
                if scraped.get("needs_fallback") or not scraped.get("ok"):
                    raise HTTPException(
                        status_code=422,
                        detail={
                            "code": "needs_fallback",
                            "message": scraped.get("reason")
                            or "본문 추출에 실패했습니다. 직접 붙여넣어 주세요.",
                            "title": scraped.get("title") or "",
                            "partial_content": scraped.get("content") or "",
                        },
                    )
                title = scraped.get("title") or title or "제목 없음"
                content = scraped.get("content") or ""

            if not request.force and is_redis_available():
                probe_text = build_embedding_text(
                    title or url,
                    [content[:500]],
                    [],
                )
                probe_embedding = embed_text(probe_text)
                similar = find_similar_article(probe_embedding) if probe_embedding else None
                if similar is not None:
                    article, score = similar
                    related = find_related_articles(
                        article_id=article.get("id"),
                        tags=article.get("tags") or [],
                        embedding=None,
                    )
                    return AnalyzeResponse(
                        id=int(article["id"]),
                        url=article["url"],
                        title=article["title"],
                        summary=article["summary"],
                        summary_lines=article["summary"],
                        tags=article.get("tags") or [],
                        use_case=article.get("use_case") or [],
                        action_point=article.get("action_point") or "",
                        source_type=article.get("source_type") or "url",
                        cached=True,
                        cache_source="redis_semantic",
                        created_at=article.get("created_at"),
                        related=_related_models(related),
                    )
        else:
            # paste fallback
            if len(content) < MIN_CONTENT_CHARS:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"본문이 너무 짧습니다. 최소 {MIN_CONTENT_CHARS}자 이상 "
                        "붙여넣어 주세요."
                    ),
                )
            if not url:
                url = _paste_url(content, title or "수동 입력")
            if not title:
                title = "수동 입력 아티클"

        return _analyze_and_store(
            url=url,
            title=title or "제목 없음",
            content=content,
            source_type=source_type,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"분석 처리 중 오류 발생: {exc}"
        ) from exc


@app.post("/api/summarize", response_model=SummarizeResponse)
def summarize(request: SummarizeRequest):
    """하위 호환 오케스트레이션: extract → analyze(+save/embed/related)."""
    url = request.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL이 비어 있습니다.")

    result = analyze_and_save(
        AnalyzeRequest(url=url, source_type="url", force=request.force)
    )
    return SummarizeResponse(
        id=result.id,
        title=result.title,
        summary=result.summary,
        tags=result.tags,
        use_case=result.use_case,
        action_point=result.action_point,
        cached=result.cached,
        cache_source=result.cache_source,
        created_at=result.created_at,
        related=result.related,
    )


@app.post("/api/demo/seed", response_model=SeedResponse)
def seed_demo():
    """발표용 샘플 지식 4건을 바로 저장합니다. 임베딩 모델은 이 요청에서 올리지 않습니다."""
    try:
        result = seed_demo_articles()
        return SeedResponse(
            inserted=result["inserted"],
            updated=result["updated"],
            articles=[_article_item(item) for item in result["articles"]],
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"샘플 시드 중 오류 발생: {exc}"
        ) from exc


@app.post("/api/drafts", response_model=DraftResponse)
def generate_draft(request: DraftRequest):
    try:
        draft = create_draft(request.article_ids, request.format)
        return DraftResponse(**draft)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"초안 생성 중 오류 발생: {exc}"
        ) from exc


@app.get("/{full_path:path}")
def frontend_app(full_path: str):
    """빌드된 프론트가 있으면 화면 파일과 SPA 경로를 같은 서버에서 엽니다."""
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not Found")
    asset = _frontend_file(full_path)
    if asset is not None:
        return FileResponse(asset)
    index = _frontend_file("index.html")
    if index is not None:
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="Not Found")
