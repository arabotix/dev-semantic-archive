from __future__ import annotations

from backend.app.db import get_article_by_url, save_article
from backend.app.embeddings import embed_article, get_embedding_model_name
from backend.app.semantic_cache import upsert_article_cache

SEED_URL_PREFIX = "https://demo.dev-semantic-archive.local/seed/"

SEED_ARTICLES: list[dict] = [
    {
        "url": "https://demo.dev-semantic-archive.local/seed/hybrid-search-rag",
        "title": "Hybrid Search 기반 RAG 검색 품질 개선",
        "summary": [
            "키워드 검색과 의미 검색을 함께 쓰면 질문 표현이 달라도 관련 자료를 더 안정적으로 찾을 수 있습니다.",
            "유사도 기준을 조정하면 관련 없는 자료가 답변에 섞이는 문제를 줄일 수 있습니다.",
            "FAQ·정책·기술문서처럼 자료 유형별로 검색 설정을 나누면 답변 품질이 더 일정해집니다.",
        ],
        "tags": ["RAG", "Hybrid Search", "검색품질", "임베딩", "지식재사용"],
        "use_case": ["기술검토", "운영개선"],
        "action_point": "지식 검색 도입 전에 '관련 없는 결과'를 줄이는 유사도 기준부터 맞추세요.",
        "source_type": "url",
    },
    {
        "url": "https://demo.dev-semantic-archive.local/seed/vector-db-indexing",
        "title": "Vector DB 선택 및 인덱싱 전략",
        "summary": [
            "자료 양과 업데이트 빈도에 따라 가벼운 로컬 저장소와 전용 검색 DB 선택이 달라집니다.",
            "제목·태그·출처 같은 메타데이터를 함께 저장해야 나중에 필터링과 재사용이 쉬워집니다.",
            "분석 모델이 바뀌면 검색용 벡터도 다시 만들어야 하므로 버전 관리가 필요합니다.",
        ],
        "tags": ["Vector DB", "임베딩", "인덱싱", "RAG", "지식재사용"],
        "use_case": ["기획검토", "기술검토"],
        "action_point": "초기에는 간단한 저장 방식으로 시작하고, 자료가 늘면 전용 검색 체계 이관을 검토하세요.",
        "source_type": "url",
    },
    {
        "url": "https://demo.dev-semantic-archive.local/seed/fastapi-async-pipeline",
        "title": "업무 자동화 파이프라인 단계 분리 가이드",
        "summary": [
            "추출·분석·저장을 나누면 어디서 실패했는지 바로 알 수 있고 대체 입력(Fallback)을 붙이기 쉽습니다.",
            "시간이 오래 걸리는 작업은 단계별로 진행 상태를 보여 주면 사용자가 대기 이유를 이해합니다.",
            "실패 시에도 붙여넣기 입력으로 이어지게 하면 현장 시연과 실무 적용이 끊기지 않습니다.",
        ],
        "tags": ["파이프라인", "자동화", "운영", "Fallback", "백엔드"],
        "use_case": ["운영개선", "업무공유"],
        "action_point": "자동화 흐름은 '실패해도 다음 행동이 보이게' 설계해 현장 사용성을 확보하세요.",
        "source_type": "url",
    },
    {
        "url": "https://demo.dev-semantic-archive.local/seed/enterprise-genai-checklist",
        "title": "사내 생성형 AI 도입 보안·운영 체크리스트",
        "summary": [
            "API 키, 로그, 원문 보관 범위를 먼저 정해야 파일럿 단계에서 보안 이슈를 줄일 수 있습니다.",
            "요약·태그 형식을 표준화하면 팀마다 결과물 품질이 들쭉날쭉해지는 문제를 막을 수 있습니다.",
            "시연용 샘플과 재사용 초안을 준비해 두면 효과를 비개발 구성원에게도 빠르게 설명할 수 있습니다.",
        ],
        "tags": ["생성형AI", "보안", "운영", "사내도입", "체크리스트"],
        "use_case": ["의사결정참고", "기획검토"],
        "action_point": "도입 설득 전에는 '추출→저장→공유 초안' 한 사이클을 바로 보여줄 샘플을 준비하세요.",
        "source_type": "url",
    },
]


def seed_demo_articles() -> dict:
    """발표용 샘플 4건을 upsert하고 임베딩까지 생성합니다."""
    model_name = get_embedding_model_name()
    inserted = 0
    updated = 0
    articles: list[dict] = []

    for item in SEED_ARTICLES:
        existed = get_article_by_url(item["url"]) is not None
        vector = embed_article(
            item["title"],
            item["summary"],
            item["tags"],
            use_case=item["use_case"],
            action_point=item["action_point"],
        )
        saved = save_article(
            url=item["url"],
            title=item["title"],
            summary=item["summary"],
            tags=item["tags"],
            use_case=item["use_case"],
            action_point=item["action_point"],
            source_type=item["source_type"],
            embedding=vector,
            embedding_model=model_name,
        )
        try:
            upsert_article_cache(saved, vector)
        except Exception as exc:
            print(f"[seed] redis upsert skipped: {exc}")
        articles.append(saved)
        if existed:
            updated += 1
        else:
            inserted += 1

    return {
        "inserted": inserted,
        "updated": updated,
        "articles": articles,
    }
