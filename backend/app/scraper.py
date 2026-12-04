from __future__ import annotations

import requests
from bs4 import BeautifulSoup

from backend.app.config import MAX_CONTENT_CHARS, MIN_CONTENT_CHARS


def scrape_article(url: str) -> dict:
    """
    URL에서 제목·본문을 추출합니다.
    반환: title, content, ok, needs_fallback, reason, char_count
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.encoding = "utf-8"
        if response.status_code >= 400:
            return {
                "ok": False,
                "needs_fallback": True,
                "reason": f"URL 응답 오류 (HTTP {response.status_code})",
                "title": "",
                "content": "",
                "char_count": 0,
            }

        soup = BeautifulSoup(response.text, "html.parser")
        title = soup.title.string.strip() if soup.title and soup.title.string else ""

        for element in soup(
            ["script", "style", "nav", "header", "footer", "aside", "form"]
        ):
            element.decompose()

        paragraphs = soup.find_all("p")
        content = "\n".join(
            p.get_text().strip()
            for p in paragraphs
            if len(p.get_text().strip()) > 15
        )

        if len(content) < MIN_CONTENT_CHARS:
            content = soup.get_text(separator="\n", strip=True)

        content = content[:MAX_CONTENT_CHARS].strip()
        char_count = len(content)

        if char_count < MIN_CONTENT_CHARS:
            return {
                "ok": False,
                "needs_fallback": True,
                "reason": (
                    f"본문이 너무 짧거나 추출되지 않았습니다 "
                    f"({char_count}자, 최소 {MIN_CONTENT_CHARS}자)."
                ),
                "title": title or "제목을 가져올 수 없음",
                "content": content,
                "char_count": char_count,
            }

        return {
            "ok": True,
            "needs_fallback": False,
            "reason": None,
            "title": title or "제목 없음",
            "content": content,
            "char_count": char_count,
        }

    except requests.Timeout:
        return {
            "ok": False,
            "needs_fallback": True,
            "reason": "URL 요청 시간이 초과되었습니다.",
            "title": "",
            "content": "",
            "char_count": 0,
        }
    except Exception as exc:
        print(f"[크롤링 에러] {exc}")
        return {
            "ok": False,
            "needs_fallback": True,
            "reason": f"본문 추출 실패: {exc}",
            "title": "",
            "content": "",
            "char_count": 0,
        }
