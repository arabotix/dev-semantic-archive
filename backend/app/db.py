from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "archive.db"


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    existing = {
        row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    }
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")


def init_db() -> None:
    """기존 archive.db가 있어도 새 컬럼을 ALTER TABLE로 안전하게 추가합니다."""
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                tags TEXT NOT NULL,
                created_at TEXT NOT NULL,
                embedding TEXT,
                embedding_model TEXT
            )
            """
        )
        # 하위 호환 마이그레이션: 컬럼이 없을 때만 ADD COLUMN
        migrations = [
            ("embedding", "embedding TEXT"),
            ("embedding_model", "embedding_model TEXT"),
            ("use_case", "use_case TEXT"),
            ("action_point", "action_point TEXT"),
            ("source_type", "source_type TEXT"),
        ]
        for column, ddl in migrations:
            _ensure_column(conn, "articles", column, ddl)

        # 기존 행 NULL 보정 (기동 시 스키마 읽기/응답 안정화)
        conn.execute(
            "UPDATE articles SET source_type = 'url' "
            "WHERE source_type IS NULL OR TRIM(source_type) = ''"
        )
        conn.execute(
            "UPDATE articles SET use_case = '[]' WHERE use_case IS NULL"
        )
        conn.execute(
            "UPDATE articles SET action_point = '' WHERE action_point IS NULL"
        )
        conn.commit()


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        value = json.loads(raw)
        if isinstance(value, list):
            return [str(item) for item in value]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
    except json.JSONDecodeError:
        pass
    return []


def _row_to_article(row: sqlite3.Row, *, include_embedding: bool = False) -> dict:
    keys = set(row.keys())
    article = {
        "id": row["id"],
        "url": row["url"],
        "title": row["title"],
        "summary": json.loads(row["summary"]),
        "tags": json.loads(row["tags"]),
        "use_case": _parse_json_list(row["use_case"]) if "use_case" in keys else [],
        "action_point": (row["action_point"] or "") if "action_point" in keys else "",
        "source_type": (row["source_type"] or "url") if "source_type" in keys else "url",
        "created_at": row["created_at"],
    }
    if include_embedding:
        raw = row["embedding"]
        article["embedding"] = json.loads(raw) if raw else None
        article["embedding_model"] = row["embedding_model"]
    return article


_SELECT_COLS = (
    "id, url, title, summary, tags, created_at, embedding, embedding_model, "
    "use_case, action_point, source_type"
)


def get_article_by_url(url: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            f"SELECT {_SELECT_COLS} FROM articles WHERE url = ?",
            (url,),
        ).fetchone()

    if row is None:
        return None
    return _row_to_article(row)


def get_article_by_id(article_id: int) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            f"SELECT {_SELECT_COLS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
    if row is None:
        return None
    return _row_to_article(row)


def save_article(
    url: str,
    title: str,
    summary: list[str],
    tags: list[str],
    *,
    use_case: list[str] | None = None,
    action_point: str = "",
    source_type: str = "url",
    embedding: list[float] | None = None,
    embedding_model: str | None = None,
) -> dict:
    created_at = datetime.now(timezone.utc).isoformat()
    summary_json = json.dumps(summary, ensure_ascii=False)
    tags_json = json.dumps(tags, ensure_ascii=False)
    use_case_json = json.dumps(use_case or [], ensure_ascii=False)
    embedding_json = json.dumps(embedding) if embedding is not None else None

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO articles (
                url, title, summary, tags, created_at, embedding, embedding_model,
                use_case, action_point, source_type
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                title = excluded.title,
                summary = excluded.summary,
                tags = excluded.tags,
                created_at = excluded.created_at,
                embedding = excluded.embedding,
                embedding_model = excluded.embedding_model,
                use_case = excluded.use_case,
                action_point = excluded.action_point,
                source_type = excluded.source_type
            """,
            (
                url,
                title,
                summary_json,
                tags_json,
                created_at,
                embedding_json,
                embedding_model,
                use_case_json,
                action_point or "",
                source_type or "url",
            ),
        )
        conn.commit()
        row = conn.execute(
            f"SELECT {_SELECT_COLS} FROM articles WHERE url = ?",
            (url,),
        ).fetchone()

    return _row_to_article(row)


def update_article_embedding(
    article_id: int, embedding: list[float], embedding_model: str
) -> None:
    with _connect() as conn:
        conn.execute(
            """
            UPDATE articles
            SET embedding = ?, embedding_model = ?
            WHERE id = ?
            """,
            (json.dumps(embedding), embedding_model, article_id),
        )
        conn.commit()


def update_article_tags(article_id: int, tags: list[str]) -> dict | None:
    with _connect() as conn:
        conn.execute(
            "UPDATE articles SET tags = ? WHERE id = ?",
            (json.dumps(tags, ensure_ascii=False), article_id),
        )
        conn.commit()
        row = conn.execute(
            f"SELECT {_SELECT_COLS} FROM articles WHERE id = ?",
            (article_id,),
        ).fetchone()
    if row is None:
        return None
    return _row_to_article(row)


def list_articles(
    limit: int = 20,
    *,
    q: str | None = None,
    tag: str | None = None,
    demo_only: bool = False,
    demo_first: bool = True,
) -> list[dict]:
    from backend.app.demo_seed import SEED_URL_PREFIX

    query = f"SELECT {_SELECT_COLS} FROM articles WHERE 1=1"
    params: list[object] = []

    if q and q.strip():
        query += " AND (LOWER(title) LIKE ? OR LOWER(summary) LIKE ? OR LOWER(tags) LIKE ?)"
        needle = f"%{q.strip().casefold()}%"
        params.extend([needle, needle, needle])

    query += " ORDER BY datetime(created_at) DESC"

    with _connect() as conn:
        rows = conn.execute(query, params).fetchall()

    articles = [_row_to_article(row) for row in rows]
    if tag and tag.strip():
        wanted = tag.strip().casefold()
        articles = [
            article
            for article in articles
            if any(t.casefold() == wanted for t in article.get("tags", []))
        ]

    if demo_only:
        articles = [
            article
            for article in articles
            if str(article.get("url", "")).startswith(SEED_URL_PREFIX)
        ]
    elif demo_first:
        articles.sort(
            key=lambda article: (
                0 if str(article.get("url", "")).startswith(SEED_URL_PREFIX) else 1,
                # 최신순 유지(이미 DESC 조회했으므로 안정 정렬용 보조키)
                str(article.get("created_at") or ""),
            )
        )
        # created_at DESC within each group
        seed = [a for a in articles if str(a.get("url", "")).startswith(SEED_URL_PREFIX)]
        other = [a for a in articles if not str(a.get("url", "")).startswith(SEED_URL_PREFIX)]
        seed.sort(key=lambda a: a.get("created_at") or "", reverse=True)
        other.sort(key=lambda a: a.get("created_at") or "", reverse=True)
        articles = seed + other

    return articles[:limit]


def list_articles_for_embedding(
    *,
    current_model: str,
    missing_only: bool = False,
) -> list[dict]:
    with _connect() as conn:
        if missing_only:
            rows = conn.execute(
                f"""
                SELECT {_SELECT_COLS}
                FROM articles
                WHERE embedding IS NULL
                   OR embedding_model IS NULL
                   OR embedding_model != ?
                """,
                (current_model,),
            ).fetchall()
        else:
            rows = conn.execute(f"SELECT {_SELECT_COLS} FROM articles").fetchall()

    return [_row_to_article(row, include_embedding=True) for row in rows]


def list_articles_with_embeddings(current_model: str) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            f"""
            SELECT {_SELECT_COLS}
            FROM articles
            WHERE embedding IS NOT NULL
              AND embedding_model = ?
            """,
            (current_model,),
        ).fetchall()

    return [_row_to_article(row, include_embedding=True) for row in rows]


def list_distinct_tags() -> list[str]:
    with _connect() as conn:
        rows = conn.execute("SELECT tags FROM articles").fetchall()

    seen: dict[str, str] = {}
    for row in rows:
        try:
            tags = json.loads(row["tags"])
        except json.JSONDecodeError:
            continue
        if not isinstance(tags, list):
            continue
        for tag in tags:
            text = str(tag).strip()
            if not text:
                continue
            key = text.casefold()
            if key not in seen:
                seen[key] = text
    return sorted(seen.values(), key=lambda item: item.casefold())
