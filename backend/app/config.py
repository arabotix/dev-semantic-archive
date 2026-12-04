from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
CLAUDE_MODEL_NAME = os.getenv("CLAUDE_MODEL_NAME", "claude-haiku-4-5-20251001").strip()

# Extraction
MIN_CONTENT_CHARS = int(os.getenv("MIN_CONTENT_CHARS", "100"))
MAX_CONTENT_CHARS = int(os.getenv("MAX_CONTENT_CHARS", "6000"))

# 로컬 임베딩 모델은 메모리를 크게 씁니다. Render 소형 인스턴스에서는 false로 둡니다.
EMBEDDINGS_ENABLED = os.getenv("EMBEDDINGS_ENABLED", "true").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}

# Retrieval / related knowledge
RELATED_LIMIT = int(os.getenv("RELATED_LIMIT", "3"))
RELATED_MIN_SCORE = float(os.getenv("RELATED_MIN_SCORE", "0.40"))
ASK_DEFAULT_MIN_SCORE = float(os.getenv("ASK_DEFAULT_MIN_SCORE", "0.40"))
SEARCH_DEFAULT_MIN_SCORE = float(os.getenv("SEARCH_DEFAULT_MIN_SCORE", "0.30"))

# Analyzer
ANALYZE_MAX_RETRIES = int(os.getenv("ANALYZE_MAX_RETRIES", "1"))


def require_api_key() -> str:
    if not ANTHROPIC_API_KEY:
        raise RuntimeError(
            "ANTHROPIC_API_KEY가 설정되지 않았습니다. .env 파일을 확인해 주세요."
        )
    return ANTHROPIC_API_KEY
