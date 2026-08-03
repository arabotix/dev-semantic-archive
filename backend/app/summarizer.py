import os
import re
import json
import traceback
import anthropic
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
MODEL_NAME = os.getenv("CLAUDE_MODEL_NAME", "claude-haiku-4-5-20251001")


def summarize_article(title: str, content: str) -> dict:
    if not content or len(content) < 30:
        return {
            "summary": ["본문 내용이 너무 적거나 가져올 수 없습니다."],
            "tags": ["기타"],
        }

    prompt = f"""
다음 개발/기술 아티클 본문을 읽고 핵심 내용을 요약하고 태그를 추출해줘.

제목: {title}
본문:
{content}

[요구사항]
1. summary: 아티클의 핵심 내용을 간결하게 '한글 3줄 문장'으로 요약할 것. 각 줄은 완결된 문장이어야 함.
2. tags: 기술 스택, 핵심 주제 관련 단어로 3~5개의 핵심 태그를 추출할 것. (예: ["Python", "FastAPI", "백엔드"])
3. 반드시 아래 지정된 JSON 포맷으로만 응답할 것 (다른 부연 설명 금지).

JSON 포맷 예시:
{{
    "summary": [
        "첫 번째 요약 문장",
        "두 번째 요약 문장",
        "세 번째 요약 문장"
    ],
    "tags": ["태그1", "태그2", "태그3"]
}}
"""

    try:
        response = client.messages.create(
            model=MODEL_NAME,
            max_tokens=1000,
            temperature=0.2,
            messages=[{"role": "user", "content": prompt}],
        )

        print("\n================ [Claude API Raw Response] ================")
        print(f"Content Block 갯수: {len(response.content)}")
        for idx, block in enumerate(response.content):
            print(f"Block {idx} type: {block.type}")
            if block.type == "text":
                print(f"Text: {block.text}")
        print("===========================================================\n")

        result_text = "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()

        if not result_text:
            raise ValueError("Claude로부터 텍스트 응답을 받지 못했습니다.")

        json_match = re.search(r"\{.*\}", result_text, re.DOTALL)
        if json_match:
            clean_json_str = json_match.group(0)
            return json.loads(clean_json_str)
        else:
            return json.loads(result_text)

    except Exception as e:
        print("\n================ 상세 에러 ================")
        traceback.print_exc()
        return {"summary": ["요약 생성 중 에러가 발생했습니다."], "tags": ["에러"]}
