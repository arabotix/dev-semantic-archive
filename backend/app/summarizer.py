"""하위 호환 래퍼 — 실제 분석은 analyzer.analyze_article 을 사용합니다."""

from backend.app.analyzer import analyze_article, summarize_article

__all__ = ["analyze_article", "summarize_article"]
