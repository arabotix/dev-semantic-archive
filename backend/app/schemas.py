from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


def _clean_str(value: str) -> str:
    return " ".join(value.strip().split())


def _clean_str_list(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        item = _clean_str(str(raw))
        if not item:
            continue
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item)
    return cleaned


class ArticleAnalysis(BaseModel):
    """Claude 분석 결과 — 반드시 이 스키마로 파싱됩니다."""

    title: str = Field(..., min_length=1)
    summary_lines: list[str] = Field(..., min_length=3, max_length=3)
    tags: list[str] = Field(..., min_length=3, max_length=5)
    use_case: list[str] = Field(..., min_length=1, max_length=2)
    action_point: str = Field(..., min_length=1)

    @field_validator("title", "action_point", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> str:
        if value is None:
            raise ValueError("값이 비어 있습니다.")
        text = _clean_str(str(value))
        if not text:
            raise ValueError("값이 비어 있습니다.")
        return text

    @field_validator("summary_lines", "tags", "use_case", mode="before")
    @classmethod
    def normalize_lists(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            raise ValueError("리스트 형태여야 합니다.")
        return _clean_str_list([str(item) for item in value])

    @model_validator(mode="after")
    def validate_lengths(self) -> ArticleAnalysis:
        if len(self.summary_lines) != 3:
            raise ValueError("summary_lines는 정확히 3개여야 합니다.")
        if not (3 <= len(self.tags) <= 5):
            raise ValueError("tags는 3~5개여야 합니다.")
        if not (1 <= len(self.use_case) <= 2):
            raise ValueError("use_case는 1~2개여야 합니다.")
        if any(len(line) < 5 for line in self.summary_lines):
            raise ValueError("summary_lines 각 문장은 충분히 구체적이어야 합니다.")
        return self


class ExtractRequest(BaseModel):
    url: str = Field(..., min_length=1)


class ExtractResponse(BaseModel):
    ok: bool
    needs_fallback: bool
    reason: str | None = None
    url: str
    title: str = ""
    content: str = ""
    char_count: int = 0


class AnalyzeRequest(BaseModel):
    url: str | None = None
    title: str | None = None
    content: str | None = None
    source_type: Literal["url", "paste"] = "url"
    force: bool = False


class RelatedArticle(BaseModel):
    id: int
    url: str
    title: str
    summary: list[str]
    tags: list[str]
    created_at: str
    score: float | None = None
    match_reason: Literal["shared_tag", "embedding", "both"] = "embedding"
    shared_tags: list[str] = Field(default_factory=list)


class AnalyzeResponse(BaseModel):
    id: int
    url: str
    title: str
    summary: list[str]
    summary_lines: list[str]
    tags: list[str]
    use_case: list[str]
    action_point: str
    source_type: str
    cached: bool = False
    cache_source: str | None = None
    created_at: str | None = None
    related: list[RelatedArticle] = Field(default_factory=list)


class ArticleItem(BaseModel):
    id: int
    url: str
    title: str
    summary: list[str]
    tags: list[str]
    use_case: list[str] = Field(default_factory=list)
    action_point: str = ""
    source_type: str = "url"
    created_at: str


class SearchResultItem(ArticleItem):
    score: float = Field(description="cosine similarity (0~1)")


class TagUpdateRequest(BaseModel):
    tags: list[str] = Field(..., min_length=1, max_length=12)

    @field_validator("tags", mode="before")
    @classmethod
    def normalize_tags(cls, value: object) -> list[str]:
        if not isinstance(value, list):
            raise ValueError("tags는 리스트여야 합니다.")
        cleaned = _clean_str_list([str(item) for item in value])
        if not cleaned:
            raise ValueError("태그가 비어 있습니다.")
        return cleaned


class DraftRequest(BaseModel):
    article_ids: list[int] = Field(..., min_length=1, max_length=10)
    format: Literal["team_share", "review_memo"]


class DraftResponse(BaseModel):
    format: Literal["team_share", "review_memo"]
    title: str
    content: str


class SummarizeRequest(BaseModel):
    url: str
    force: bool = False


class SummarizeResponse(BaseModel):
    id: int | None = None
    title: str
    summary: list[str]
    tags: list[str]
    use_case: list[str] = Field(default_factory=list)
    action_point: str = ""
    cached: bool = False
    cache_source: str | None = None
    created_at: str | None = None
    related: list[RelatedArticle] = Field(default_factory=list)


class AskRequest(BaseModel):
    question: str
    limit: int = Field(default=3, ge=1, le=10)
    min_score: float = Field(default=0.40, ge=0.0, le=1.0)


class AskResponse(BaseModel):
    answer: str
    sources: list[SearchResultItem]
    cached: bool = False
    cache_source: str | None = None
    cache_score: float | None = None


class SeedResponse(BaseModel):
    inserted: int
    updated: int
    articles: list[ArticleItem]
