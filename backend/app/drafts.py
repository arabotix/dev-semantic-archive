from __future__ import annotations

from backend.app.db import get_article_by_id

_PUBLIC_URL_PREFIXES = ("http://", "https://")


def _clean(text: object) -> str:
    return " ".join(str(text or "").split()).strip()


def _summary_lines(article: dict) -> list[str]:
    lines = article.get("summary") or []
    if not isinstance(lines, list):
        return []
    cleaned = [_clean(line) for line in lines]
    return [line for line in cleaned if line]


def _use_cases(article: dict) -> str:
    values = article.get("use_case") or []
    if not isinstance(values, list):
        return "업무 참고"
    labels = [_clean(item) for item in values if _clean(item)]
    return ", ".join(labels) if labels else "업무 참고"


def _action_point(article: dict) -> str:
    return (
        _clean(article.get("action_point"))
        or "관련 내용을 팀 맥락에 맞춰 적용 여부를 검토해 주세요."
    )


def _display_url(article: dict) -> str | None:
    url = _clean(article.get("url"))
    if not url or url.startswith("paste://"):
        return None
    if url.startswith(_PUBLIC_URL_PREFIXES):
        return url
    return None


def _join_numbered(lines: list[str]) -> str:
    return "\n".join(f"{idx}. {line}" for idx, line in enumerate(lines, start=1))


def _article_block_share(article: dict, index: int | None = None) -> str:
    title = _clean(article.get("title")) or "제목 없음"
    prefix = f"[{index}] " if index is not None else ""
    summary = _summary_lines(article)
    summary_block = _join_numbered(summary) if summary else "1. (요약 없음)"
    url = _display_url(article)

    parts = [
        f"{prefix}{title}",
        f"활용 업무: {_use_cases(article)}",
        "핵심 요약:",
        summary_block,
        f"바로 적용: {_action_point(article)}",
    ]
    if url:
        parts.append(f"참고 링크: {url}")
    return "\n".join(parts)


def _article_block_review(article: dict, index: int) -> str:
    title = _clean(article.get("title")) or "제목 없음"
    summary = _summary_lines(article) or ["(요약 없음)"]
    tags = article.get("tags") or []
    tag_text = ", ".join(_clean(tag) for tag in tags if _clean(tag)) or "-"
    url = _display_url(article) or "(직접 입력/내부 메모)"

    return "\n".join(
        [
            f"{index}) {title}",
            f"   - 활용 업무: {_use_cases(article)}",
            f"   - 키워드: {tag_text}",
            "   - 핵심 요약:",
            *[f"     · {line}" for line in summary],
            f"   - 검토/적용 포인트: {_action_point(article)}",
            f"   - 참고: {url}",
        ]
    )


def build_team_share_draft(articles: list[dict]) -> str:
    """슬랙/팀즈에 바로 올릴 수 있는 팀 공유용 요약."""
    if not articles:
        return "선택된 지식이 없습니다. 지식 창고에서 항목을 선택한 뒤 다시 시도해 주세요."

    if len(articles) == 1:
        article = articles[0]
        return "\n".join(
            [
                "【팀 공유】",
                f"핵심: {_action_point(article)}",
                "",
                _article_block_share(article),
                "",
                "필요 시 댓글로 적용 여부/후속 액션을 남겨 주세요.",
            ]
        )

    actions = [_action_point(article) for article in articles]
    core = actions[0]
    if len(actions) > 1:
        core += f" / {actions[1]}"

    blocks = [
        _article_block_share(article, index=idx)
        for idx, article in enumerate(articles, start=1)
    ]
    header = "\n".join(
        [
            "【팀 공유】",
            f"관련 지식 {len(articles)}건을 묶었습니다.",
            f"핵심: {core}",
        ]
    )
    return "\n\n".join(
        [
            header,
            *blocks,
            "필요 시 댓글로 적용 여부/후속 액션을 남겨 주세요.",
        ]
    )


def build_review_memo_draft(articles: list[dict]) -> str:
    """기획·운영·비즈니스 검토에 바로 쓰는 메모 초안."""
    if not articles:
        return "선택된 지식이 없습니다. 지식 창고에서 항목을 선택한 뒤 다시 시도해 주세요."

    titles = [_clean(article.get("title")) or "제목 없음" for article in articles]
    title_line = ", ".join(titles[:3])
    if len(titles) > 3:
        title_line += f" 외 {len(titles) - 3}건"

    focus_points = [_action_point(article) for article in articles[:3]]
    focus_lines = (
        [f"- 검토 초점: {focus_points[0]}"]
        if len(focus_points) == 1
        else ["- 검토 초점:"] + [f"  - {point}" for point in focus_points]
    )

    body = "\n\n".join(
        _article_block_review(article, idx)
        for idx, article in enumerate(articles, start=1)
    )

    return "\n".join(
        [
            "[기획/검토 메모]",
            "",
            "1. 검토 배경",
            f"- 대상 자료: {title_line}",
            *focus_lines,
            "",
            "2. 자료별 핵심 요약 및 적용 포인트",
            body,
            "",
            "3. 다음 액션 (체크리스트)",
            "- [ ] 우리 업무/프로세스에 바로 적용 가능한지 확인",
            "- [ ] 기대 효과·리스크·필요 리소스 정리",
            "- [ ] 관련 팀 공유 범위와 일정 결정",
            "- [ ] 필요 시 파일럿/PoC 범위와 성공 기준 정의",
        ]
    )


def create_draft(article_ids: list[int], fmt: str) -> dict:
    if not article_ids:
        raise ValueError("초안을 만들 지식을 선택해 주세요.")

    articles: list[dict] = []
    missing: list[int] = []
    for article_id in article_ids:
        try:
            aid = int(article_id)
        except (TypeError, ValueError):
            missing.append(article_id)  # type: ignore[arg-type]
            continue
        article = get_article_by_id(aid)
        if article is None:
            missing.append(aid)
        else:
            articles.append(article)

    if missing:
        raise ValueError(f"아티클을 찾을 수 없습니다: {missing}")
    if not articles:
        raise ValueError("선택된 지식이 없습니다.")

    if fmt == "team_share":
        return {
            "format": "team_share",
            "title": "팀 공유용 요약",
            "content": build_team_share_draft(articles),
        }
    if fmt == "review_memo":
        return {
            "format": "review_memo",
            "title": "기획/검토 메모",
            "content": build_review_memo_draft(articles),
        }
    raise ValueError(f"지원하지 않는 포맷입니다: {fmt}")
