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
        _ensure_column(conn, "articles", "embedding", "embedding TEXT")
        _ensure_column(conn, "articles", "embedding_model", "embedding_model TEXT")
        conn.commit()


def _row_to_article(row: sqlite3.Row, *, include_embedding: bool = False) -> dict:
    article = {
        "id": row["id"],
        "url": row["url"],
        "title": row["title"],
        "summary": json.loads(row["summary"]),
        "tags": json.loads(row["tags"]),
        "created_at": row["created_at"],
    }
    if include_embedding:
        raw = row["embedding"]
        article["embedding"] = json.loads(raw) if raw else None
        article["embedding_model"] = row["embedding_model"]
    return article


def get_article_by_url(url: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, url, title, summary, tags, created_at, embedding, embedding_model
            FROM articles
            WHERE url = ?
            """,
            (url,),
        ).fetchone()

    if row is None:
        return None
    return _row_to_article(row)


def save_article(
    url: str,
    title: str,
    summary: list[str],
    tags: list[str],
    embedding: list[float] | None = None,
    embedding_model: str | None = None,
) -> dict:
    created_at = datetime.now(timezone.utc).isoformat()
    summary_json = json.dumps(summary, ensure_ascii=False)
    tags_json = json.dumps(tags, ensure_ascii=False)
    embedding_json = json.dumps(embedding) if embedding is not None else None

    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO articles (
                url, title, summary, tags, created_at, embedding, embedding_model
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                title = excluded.title,
                summary = excluded.summary,
                tags = excluded.tags,
                created_at = excluded.created_at,
                embedding = excluded.embedding,
                embedding_model = excluded.embedding_model
            """,
            (
                url,
                title,
                summary_json,
                tags_json,
                created_at,
                embedding_json,
                embedding_model,
            ),
        )
        conn.commit()
        row = conn.execute(
            """
            SELECT id, url, title, summary, tags, created_at, embedding, embedding_model
            FROM articles
            WHERE url = ?
            """,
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


def list_articles(limit: int = 20) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, url, title, summary, tags, created_at, embedding, embedding_model
            FROM articles
            ORDER BY datetime(created_at) DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [_row_to_article(row) for row in rows]


def list_articles_for_embedding(
    *,
    current_model: str,
    missing_only: bool = False,
) -> list[dict]:
    with _connect() as conn:
        if missing_only:
            rows = conn.execute(
                """
                SELECT id, url, title, summary, tags, created_at, embedding, embedding_model
                FROM articles
                WHERE embedding IS NULL
                   OR embedding_model IS NULL
                   OR embedding_model != ?
                """,
                (current_model,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, url, title, summary, tags, created_at, embedding, embedding_model
                FROM articles
                """
            ).fetchall()

    return [_row_to_article(row, include_embedding=True) for row in rows]


def list_articles_with_embeddings(current_model: str) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, url, title, summary, tags, created_at, embedding, embedding_model
            FROM articles
            WHERE embedding IS NOT NULL
              AND embedding_model = ?
            """,
            (current_model,),
        ).fetchall()

    return [_row_to_article(row, include_embedding=True) for row in rows]
