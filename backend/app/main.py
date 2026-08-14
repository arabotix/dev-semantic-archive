from threading import Thread

from pydantic import BaseModel, Field
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend.app.db import (
    get_article_by_url,
    init_db,
    list_articles,
    list_articles_for_embedding,
    list_articles_with_embeddings,
    save_article,
    update_article_embedding,
)
from backend.app.embeddings import (
    cosine_similarity,
    embed_article,
    embed_text,
    get_embedding_model_name,
)
from backend.app.rag import answer_question
from backend.app.scraper import scrape_article
from backend.app.summarizer import summarize_article

app = FastAPI(title="LLM Article Summarizer API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SummarizeRequest(BaseModel):
    url: str
    force: bool = False


class SummarizeResponse(BaseModel):
    id: int | None = None
    title: str
    summary: list[str]
    tags: list[str]
    cached: bool = False
    created_at: str | None = None


class ArticleItem(BaseModel):
    id: int
    url: str
    title: str
    summary: list[str]
    tags: list[str]
    created_at: str


class SearchResultItem(ArticleItem):
    score: float = Field(description="cosine similarity (0~1)")


class AskRequest(BaseModel):
    question: str
    limit: int = Field(default=3, ge=1, le=10)
    min_score: float = Field(default=0.25, ge=0.0, le=1.0)


class AskResponse(BaseModel):
    answer: str
    sources: list[SearchResultItem]


def retrieve_articles(
    query: str,
    *,
    limit: int = 5,
    min_score: float = 0.25,
) -> list[SearchResultItem]:
    model_name = get_embedding_model_name()
    query_vec = embed_text(query)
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
                tags=article["tags"],
                created_at=article["created_at"],
                score=round(score, 4),
            )
        )

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:limit]


def backfill_embeddings() -> int:
    model_name = get_embedding_model_name()
    pending = list_articles_for_embedding(current_model=model_name, missing_only=True)
    for article in pending:
        vector = embed_article(article["title"], article["summary"], article["tags"])
        update_article_embedding(article["id"], vector, model_name)
    return len(pending)


def embed_saved_article(
    article_id: int, title: str, summary: list[str], tags: list[str]
) -> None:
    try:
        model_name = get_embedding_model_name()
        vector = embed_article(title, summary, tags)
        update_article_embedding(article_id, vector, model_name)
    except Exception as exc:
        print(f"[embed] failed for article {article_id}: {exc}")


@app.on_event("startup")
def on_startup() -> None:
    init_db()

    def _warm_embeddings() -> None:
        try:
            count = backfill_embeddings()
            print(f"[startup] embedding backfill done: {count} article(s)")
        except Exception as exc:
            print(f"[startup] embedding backfill skipped: {exc}")

    Thread(target=_warm_embeddings, daemon=True).start()


@app.get("/")
def read_root():
    return {"message": "FastAPI 서버가 정상적으로 작동 중입니다."}


@app.get("/api/articles", response_model=list[ArticleItem])
def get_articles(limit: int = Query(default=20, ge=1, le=100)):
    return list_articles(limit=limit)


@app.get("/api/search", response_model=list[SearchResultItem])
def search_articles(
    q: str = Query(..., min_length=1, description="자연어 검색어"),
    limit: int = Query(default=5, ge=1, le=20),
    min_score: float = Query(default=0.25, ge=0.0, le=1.0),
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


@app.post("/api/ask", response_model=AskResponse)
def ask_knowledge(request: AskRequest):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="질문이 비어 있습니다.")

    try:
        sources = retrieve_articles(
            question,
            limit=request.limit,
            min_score=request.min_score,
        )
        answer = answer_question(
            question,
            [source.model_dump() for source in sources],
        )
        return AskResponse(answer=answer, sources=sources)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"RAG 답변 중 오류 발생: {exc}"
        ) from exc


@app.post("/api/summarize", response_model=SummarizeResponse)
def summarize(request: SummarizeRequest, background_tasks: BackgroundTasks):
    url = request.url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL이 비어 있습니다.")

    try:
        if not request.force:
            existing = get_article_by_url(url)
            if existing:
                return SummarizeResponse(
                    id=existing["id"],
                    title=existing["title"],
                    summary=existing["summary"],
                    tags=existing["tags"],
                    cached=True,
                    created_at=existing["created_at"],
                )

        scraped_data = scrape_article(url)

        if not scraped_data.get("content"):
            raise HTTPException(
                status_code=400, detail="본문 내용을 읽어올 수 없는 URL입니다."
            )

        result = summarize_article(scraped_data["title"], scraped_data["content"])
        summary = result.get("summary", [])
        tags = result.get("tags", [])

        saved = save_article(
            url=url,
            title=scraped_data["title"],
            summary=summary,
            tags=tags,
            embedding=None,
            embedding_model=None,
        )
        background_tasks.add_task(
            embed_saved_article,
            saved["id"],
            saved["title"],
            saved["summary"],
            saved["tags"],
        )

        return SummarizeResponse(
            id=saved["id"],
            title=saved["title"],
            summary=saved["summary"],
            tags=saved["tags"],
            cached=False,
            created_at=saved["created_at"],
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"요약 처리 중 오류 발생: {str(e)}")
