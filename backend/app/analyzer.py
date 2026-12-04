from __future__ import annotations

import json
import re
import traceback

import anthropic
from pydantic import ValidationError

from backend.app.config import (
    ANALYZE_MAX_RETRIES,
    CLAUDE_MODEL_NAME,
    MIN_CONTENT_CHARS,
    require_api_key,
)
from backend.app.schemas import ArticleAnalysis

_JSON_PATTERN = re.compile(r"\{.*\}", re.DOTALL)


def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=require_api_key())


def _build_prompt(
    title: str,
    content: str,
    existing_tags: list[str],
    *,
    repair_hint: str | None = None,
) -> str:
    tag_hint = (
        ", ".join(existing_tags[:40])
        if existing_tags
        else "(아직 저장된 태그 없음 - 새 태그 생성)"
    )
    repair_block = ""
    if repair_hint:
        repair_block = f"""
[이전 응답 오류 - 반드시 수정]
{repair_hint}
"""

    return f"""당신은 사내 공통 지식 아카이브 분석기입니다.
개발·기획·운영·비즈니스 구성원이 바로 재사용할 수 있도록 아티클을 구조화하세요.
지정 JSON 스키마만 출력하세요. 설명/마크다운 금지.

제목: {title}
본문:
{content}
{repair_block}
[기존 저장 태그 목록 - 동일 개념이면 이 표기를 재사용]
{tag_hint}

[필드 규칙]
1. title: 아티클 제목 (입력 제목이 빈약하면 본문 기반 보정)
2. summary_lines: 핵심 요약 문장 정확히 3개 (비전문가도 이해 가능한 완결형 한국어)
3. tags: 주제 태그 3~5개. 기존 태그와 의미가 같으면 철자·표기를 그대로 재사용
4. use_case: 활용 업무 유형 1~2개. 아래 중 우선 선택
   - 기획검토, 업무공유, 운영개선, 의사결정참고, 교육자료, 기술검토
5. action_point: 우리 팀에 바로 적용할 한 줄 실행 포인트 (전문 용어만으로 끝내지 말 것)

JSON만 출력:
{{
  "title": "제목",
  "summary_lines": ["문장1", "문장2", "문장3"],
  "tags": ["태그1", "태그2", "태그3"],
  "use_case": ["기획검토"],
  "action_point": "한 줄 실행 포인트"
}}
"""


def _extract_json(text: str) -> dict:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    match = _JSON_PATTERN.search(raw)
    if not match:
        raise ValueError("응답에서 JSON 객체를 찾지 못했습니다.")
    return json.loads(match.group(0))


def _prefer_existing_tags(tags: list[str], existing_tags: list[str]) -> list[str]:
    """대소문자 무시 매칭으로 기존 태그 표기를 우선 사용."""
    lookup = {tag.casefold(): tag for tag in existing_tags}
    normalized: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        key = tag.casefold()
        chosen = lookup.get(key, tag)
        if key in seen:
            continue
        seen.add(key)
        normalized.append(chosen)
    return normalized


def _call_claude(prompt: str) -> str:
    response = _client().messages.create(
        model=CLAUDE_MODEL_NAME,
        max_tokens=1200,
        temperature=0.1,
        messages=[{"role": "user", "content": prompt}],
    )
    text = "".join(
        block.text for block in response.content if block.type == "text"
    ).strip()
    if not text:
        raise ValueError("Claude로부터 텍스트 응답을 받지 못했습니다.")
    return text


def analyze_article(
    title: str,
    content: str,
    *,
    existing_tags: list[str] | None = None,
) -> ArticleAnalysis:
    """본문을 구조화 분석하고 Pydantic 스키마로 검증합니다."""
    body = (content or "").strip()
    if len(body) < MIN_CONTENT_CHARS:
        raise ValueError(
            f"본문이 너무 짧습니다 ({len(body)}자). "
            f"최소 {MIN_CONTENT_CHARS}자 이상 필요합니다."
        )

    known_tags = existing_tags or []
    last_error = "알 수 없는 분석 오류"
    attempts = ANALYZE_MAX_RETRIES + 1

    for attempt in range(attempts):
        repair_hint = None if attempt == 0 else last_error
        try:
            prompt = _build_prompt(
                title or "제목 없음",
                body,
                known_tags,
                repair_hint=repair_hint,
            )
            raw_text = _call_claude(prompt)
            payload = _extract_json(raw_text)
            if "summary_lines" not in payload and "summary" in payload:
                payload["summary_lines"] = payload.pop("summary")
            if not payload.get("title"):
                payload["title"] = title or "제목 없음"

            analysis = ArticleAnalysis.model_validate(payload)
            preferred_tags = _prefer_existing_tags(analysis.tags, known_tags)
            if preferred_tags != analysis.tags:
                analysis = analysis.model_copy(update={"tags": preferred_tags})
            return analysis
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            traceback.print_exc()
            continue
        except Exception as exc:
            last_error = f"Claude 호출 실패: {exc}"
            traceback.print_exc()
            continue

    raise RuntimeError(f"아티클 분석에 실패했습니다: {last_error}")


def summarize_article(title: str, content: str) -> dict:
    """하위 호환: 기존 summarizer 인터페이스."""
    try:
        from backend.app.db import list_distinct_tags

        existing = list_distinct_tags()
    except Exception:
        existing = []

    try:
        analysis = analyze_article(title, content, existing_tags=existing)
        return {
            "title": analysis.title,
            "summary": analysis.summary_lines,
            "summary_lines": analysis.summary_lines,
            "tags": analysis.tags,
            "use_case": analysis.use_case,
            "action_point": analysis.action_point,
        }
    except Exception:
        traceback.print_exc()
        return {
            "title": title or "제목 없음",
            "summary": ["요약 생성 중 에러가 발생했습니다.", "", ""],
            "summary_lines": ["요약 생성 중 에러가 발생했습니다.", "", ""],
            "tags": ["오류", "재시도필요", "기타"],
            "use_case": ["운영개선"],
            "action_point": "분석에 실패했습니다. 본문을 확인한 뒤 다시 시도해 주세요.",
        }
