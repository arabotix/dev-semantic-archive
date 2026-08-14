import os
import traceback
from collections.abc import Iterator

import anthropic
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
MODEL_NAME = os.getenv("CLAUDE_MODEL_NAME", "claude-haiku-4-5-20251001")

EMPTY_SOURCES_ANSWER = (
    "저장된 지식에서 관련 아티클을 찾지 못했습니다. URL을 요약해 지식을 더 쌓아 주세요."
)
FALLBACK_EMPTY_ANSWER = "답변을 생성하지 못했습니다. 잠시 후 다시 시도해 주세요."
FALLBACK_ERROR_ANSWER = "답변 생성 중 오류가 발생했습니다."


def _format_sources(sources: list[dict]) -> str:
    blocks: list[str] = []
    for idx, source in enumerate(sources, start=1):
        summary_lines = "\n".join(f"- {line}" for line in source.get("summary", []))
        tags = ", ".join(source.get("tags", []))
        blocks.append(
            f"""[{idx}] {source.get("title", "")}
URL: {source.get("url", "")}
유사도: {source.get("score", 0):.4f}
태그: {tags}
요약:
{summary_lines}"""
        )
    return "\n\n".join(blocks)


def _build_prompt(question: str, sources: list[dict]) -> str:
    return f"""당신은 개인 개발 지식 창고의 도우미입니다.
아래 [참고 자료]만 근거로 사용자 질문에 한국어로 답하세요.

[규칙]
1. 참고 자료에 없는 내용은 추측하지 말고, 부족하면 부족하다고 말하세요.
2. 답변 끝에 사용한 자료 번호를 [1], [2] 형태로 인용하세요.
3. 3~8문장 정도로 간결하게 작성하세요.
4. 참고 자료 밖의 일반론은 최소화하세요.

[질문]
{question}

[참고 자료]
{_format_sources(sources)}
"""


def answer_question(question: str, sources: list[dict]) -> str:
    if not sources:
        return EMPTY_SOURCES_ANSWER

    try:
        response = client.messages.create(
            model=MODEL_NAME,
            max_tokens=1200,
            temperature=0.2,
            messages=[{"role": "user", "content": _build_prompt(question, sources)}],
        )
        answer = "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()
        if not answer:
            return FALLBACK_EMPTY_ANSWER
        return answer
    except Exception:
        traceback.print_exc()
        return FALLBACK_ERROR_ANSWER


def iter_answer_tokens(question: str, sources: list[dict]) -> Iterator[str]:
    """Yield answer text chunks for streaming responses."""
    if not sources:
        yield EMPTY_SOURCES_ANSWER
        return

    try:
        with client.messages.stream(
            model=MODEL_NAME,
            max_tokens=1200,
            temperature=0.2,
            messages=[{"role": "user", "content": _build_prompt(question, sources)}],
        ) as stream:
            for text in stream.text_stream:
                if text:
                    yield text
    except Exception:
        traceback.print_exc()
        yield FALLBACK_ERROR_ANSWER
