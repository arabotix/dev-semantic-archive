from __future__ import annotations

import json

import requests
from bs4 import BeautifulSoup

from backend.app.config import MAX_CONTENT_CHARS, MIN_CONTENT_CHARS

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}


def _response_text(response: requests.Response) -> str:
    """charset이 없으면 UTF-8로 고정하지 않고 감지된 인코딩을 씁니다."""
    encoding = (response.encoding or "").lower()
    if encoding in {"", "iso-8859-1"}:
        response.encoding = response.apparent_encoding or "utf-8"
    return response.text


def _fetch(url: str) -> requests.Response:
    response: requests.Response | None = None
    for _ in range(2):
        response = requests.get(url, headers=_HEADERS, timeout=20)
        if response.status_code not in {403, 429, 503}:
            return response
    assert response is not None
    return response


def _jsonld_bodies(soup: BeautifulSoup) -> list[str]:
    bodies: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return
        body = node.get("articleBody") or node.get("text")
        if isinstance(body, str) and len(body.strip()) > 15:
            bodies.append(body.strip())
        for key in ("@graph", "mainEntity"):
            if key in node:
                walk(node[key])

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            walk(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return bodies


def _paragraphs(root: BeautifulSoup) -> str:
    lines = [
        p.get_text(" ", strip=True)
        for p in root.find_all(["p", "li"])
        if len(p.get_text(" ", strip=True)) > 15
    ]
    return "\n".join(lines)


def _extract_content(soup: BeautifulSoup) -> str:
    jsonld = _jsonld_bodies(soup)
    for element in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        element.decompose()

    container = (
        soup.find("article")
        or soup.find("main")
        or soup.find(attrs={"role": "main"})
        or soup.body
        or soup
    )
    candidates = [*jsonld, _paragraphs(container)]
    plain = container.get_text("\n", strip=True)
    if plain:
        candidates.append(plain)
    best = max(candidates, key=len, default="")
    return best[:MAX_CONTENT_CHARS].strip()


def _failure(reason: str, *, title: str = "", content: str = "") -> dict:
    print(f"[scrape] fallback: {reason}")
    return {
        "ok": False,
        "needs_fallback": True,
        "reason": reason,
        "title": title,
        "content": content,
        "char_count": len(content),
    }


def scrape_article(url: str) -> dict:
    """
    URL에서 제목·본문을 추출합니다.
    반환: title, content, ok, needs_fallback, reason, char_count
    """
    try:
        response = _fetch(url)
        if response.status_code >= 400:
            return _failure(f"URL 응답 오류 (HTTP {response.status_code})")

        soup = BeautifulSoup(_response_text(response), "html.parser")
        title = soup.title.string.strip() if soup.title and soup.title.string else ""
        content = _extract_content(soup)
        char_count = len(content)

        if char_count < MIN_CONTENT_CHARS:
            return _failure(
                (
                    f"본문이 너무 짧거나 추출되지 않았습니다 "
                    f"({char_count}자, 최소 {MIN_CONTENT_CHARS}자)."
                ),
                title=title or "제목을 가져올 수 없음",
                content=content,
            )

        return {
            "ok": True,
            "needs_fallback": False,
            "reason": None,
            "title": title or "제목 없음",
            "content": content,
            "char_count": char_count,
        }

    except requests.Timeout:
        return _failure("URL 요청 시간이 초과되었습니다.")
    except Exception as exc:
        print(f"[크롤링 에러] {exc}")
        return _failure(f"본문 추출 실패: {exc}")
