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


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                tags TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def get_article_by_url(url: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT id, url, title, summary, tags, created_at FROM articles WHERE url = ?",
            (url,),
        ).fetchone()

    if row is None:
        return None

    return {
        "id": row["id"],
        "url": row["url"],
        "title": row["title"],
        "summary": json.loads(row["summary"]),
        "tags": json.loads(row["tags"]),
        "created_at": row["created_at"],
    }


def save_article(url: str, title: str, summary: list[str], tags: list[str]) -> dict:
    created_at = datetime.now(timezone.utc).isoformat()
    summary_json = json.dumps(summary, ensure_ascii=False)
    tags_json = json.dumps(tags, ensure_ascii=False)

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO articles (url, title, summary, tags, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                title = excluded.title,
                summary = excluded.summary,
                tags = excluded.tags,
                created_at = excluded.created_at
            """,
            (url, title, summary_json, tags_json, created_at),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, url, title, summary, tags, created_at FROM articles WHERE url = ?",
            (url,),
        ).fetchone()

    return {
        "id": row["id"],
        "url": row["url"],
        "title": row["title"],
        "summary": json.loads(row["summary"]),
        "tags": json.loads(row["tags"]),
        "created_at": row["created_at"],
    }


def list_articles(limit: int = 20) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, url, title, summary, tags, created_at
            FROM articles
            ORDER BY datetime(created_at) DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [
        {
            "id": row["id"],
            "url": row["url"],
            "title": row["title"],
            "summary": json.loads(row["summary"]),
            "tags": json.loads(row["tags"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
