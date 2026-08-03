from pydantic import BaseModel
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.app.scraper import scrape_article
from backend.app.summarizer import summarize_article

app = FastAPI(title="LLM Article Summarizer API")

# 프론트엔드와의 통신 CORS 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SummarizeRequest(BaseModel):
    url: str


class SummarizeResponse(BaseModel):
    title: str
    summary: list[str]
    tags: list[str]


@app.get("/")
def read_root():
    return {"message": "FastAPI 서버가 정상적으로 작동 중입니다."}


@app.post("/api/summarize", response_model=SummarizeResponse)
def summarize(request: SummarizeRequest):
    try:
        scraped_data = scrape_article(request.url)

        if not scraped_data.get("content"):
            raise HTTPException(
                status_code=400, detail="본문 내용을 읽어올 수 없는 URL입니다."
            )

        result = summarize_article(scraped_data["title"], scraped_data["content"])

        return SummarizeResponse(
            title=scraped_data["title"],
            summary=result.get("summary", []),
            tags=result.get("tags", []),
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"요약 처리 중 오류 발생: {str(e)}")
