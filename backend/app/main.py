from pydantic import BaseModel
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend.app.db import get_article_by_url, init_db, list_articles, save_article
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


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/")
def read_root():
    return {"message": "FastAPI 서버가 정상적으로 작동 중입니다."}


@app.get("/api/articles", response_model=list[ArticleItem])
def get_articles(limit: int = Query(default=20, ge=1, le=100)):
    return list_articles(limit=limit)


@app.post("/api/summarize", response_model=SummarizeResponse)
def summarize(request: SummarizeRequest):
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
