"""
Database Service — Dual-mode persistence (SQLite default + PostgreSQL).

Uses SQLite automatically when DATABASE_URL is not configured, and switches
to PostgreSQL (supporting the 4-table schema: categories, documents,
document_pages, document_analysis) when DATABASE_URL starts with
postgresql:// or postgres://.

All returned keys follow snake_case and match SHARED_VARIABLES.md.
"""

from __future__ import annotations

import datetime
import json
import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.config import DATABASE_PATH, DATABASE_URL

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class DatabaseError(Exception):
    """Raised when a database persistence or retrieval operation fails."""


# ---------------------------------------------------------------------------
# Engine selection
# ---------------------------------------------------------------------------


def get_database_path() -> Path:
    """Resolve the SQLite database path from app.config."""
    return DATABASE_PATH


def _is_postgres(db_path: Path | None = None) -> bool:
    """Return True when PostgreSQL should be used instead of SQLite."""
    if db_path is not None:
        return False
    return DATABASE_URL.lower().startswith(("postgresql://", "postgres://"))


# ---------------------------------------------------------------------------
# Shared normalization helpers
# ---------------------------------------------------------------------------


def _serialize_list(value: Any) -> str:
    """Serialize a list (or comma-separated string) as a JSON array string."""
    cleaned = _normalize_str_list(value)
    return json.dumps(cleaned, ensure_ascii=False)


def _normalize_str_list(raw_value: Any) -> list[str]:
    """Normalize a list, JSON array string, or CSV string into list[str]."""
    if isinstance(raw_value, list):
        return [str(item).strip() for item in raw_value if item is not None and str(item).strip()]
    if not isinstance(raw_value, str) or not raw_value.strip():
        return []
    stripped = raw_value.strip()
    if stripped.startswith("["):
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if item is not None and str(item).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in stripped.split(",") if part.strip()]


def _parse_pg_date(raw_value: Any) -> datetime.date | None:
    """Convert YYYY-MM-DD string to date, or None if 'unknown'/empty/invalid."""
    if isinstance(raw_value, datetime.date):
        return raw_value
    if not isinstance(raw_value, str):
        return None
    cleaned = raw_value.strip()
    if not cleaned or cleaned.lower() == "unknown":
        return None
    try:
        return datetime.date.fromisoformat(cleaned)
    except ValueError:
        return None


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite Row into the full Document Record dict."""
    return {
        "database_id": int(row["database_id"]),
        "doc_id": row["doc_id"],
        "filename": row["filename"] or "",
        "sha256_hash": row["sha256_hash"] or "",
        "pages_count": int(row["pages_count"]) if row["pages_count"] is not None else 0,
        "characters_count": int(row["characters_count"]) if row["characters_count"] is not None else 0,
        "category": row["category"] or "other",
        "confidence": float(row["confidence"]) if row["confidence"] is not None else 0.0,
        "title": row["title"] or "",
        "authors": _normalize_str_list(row["authors"]),
        "date": row["date"] or "unknown",
        "keywords": _normalize_str_list(row["keywords"]),
        "summary": row["summary"] or "",
        "status": row["status"] or "stored",
        "requires_human_review": bool(row["requires_human_review"]),
        "approved": bool(row["approved"]),
        "final_path": row["final_path"] or "",
    }


# ---------------------------------------------------------------------------
# SQLite implementation (default local mode)
# ---------------------------------------------------------------------------


@contextmanager
def _get_sqlite_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    resolved_path = db_path or get_database_path()
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(resolved_path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("SQLite operation failed: %s", exc)
        raise DatabaseError(f"Database error: {exc}") from exc
    finally:
        conn.close()


_CREATE_SQLITE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS documents (
    database_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id                TEXT    NOT NULL UNIQUE,
    filename              TEXT    NOT NULL DEFAULT '',
    sha256_hash           TEXT    NOT NULL DEFAULT '',
    pages_count           INTEGER NOT NULL DEFAULT 0,
    characters_count      INTEGER NOT NULL DEFAULT 0,
    category              TEXT    NOT NULL DEFAULT 'other',
    confidence            REAL    NOT NULL DEFAULT 0.0,
    title                 TEXT    NOT NULL DEFAULT '',
    authors               TEXT    NOT NULL DEFAULT '[]',
    date                  TEXT    NOT NULL DEFAULT 'unknown',
    keywords              TEXT    NOT NULL DEFAULT '[]',
    summary               TEXT    NOT NULL DEFAULT '',
    status                TEXT    NOT NULL DEFAULT 'stored',
    requires_human_review INTEGER NOT NULL DEFAULT 0,
    approved              INTEGER NOT NULL DEFAULT 0,
    final_path            TEXT    NOT NULL DEFAULT '',
    created_at            TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at            TEXT    NOT NULL DEFAULT (datetime('now'))
);
"""

_CREATE_SQLITE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_documents_doc_id ON documents (doc_id);
"""


# ---------------------------------------------------------------------------
# PostgreSQL implementation (team schema: categories, documents, pages, analysis)
# ---------------------------------------------------------------------------


@contextmanager
def _get_pg_connection():
    try:
        import psycopg2
        import psycopg2.extras
    except ImportError as exc:
        raise DatabaseError(
            "psycopg2-binary is required for PostgreSQL. Run: pip install psycopg2-binary"
        ) from exc

    conn = None
    try:
        conn = psycopg2.connect(DATABASE_URL)
        yield conn, psycopg2.extras
        conn.commit()
    except Exception as exc:
        if conn is not None:
            conn.rollback()
        logger.error("PostgreSQL operation failed: %s", exc)
        raise DatabaseError(f"PostgreSQL error: {exc}") from exc
    finally:
        if conn is not None:
            conn.close()


_PG_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS categories (
    id   SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS documents (
    id            SERIAL PRIMARY KEY,
    doc_id        VARCHAR(64) UNIQUE,
    sha256        CHAR(64) NOT NULL UNIQUE,
    file_name     TEXT NOT NULL,
    file_path     TEXT NOT NULL,
    file_size     BIGINT,
    page_count    INTEGER,
    status        VARCHAR(20) NOT NULL DEFAULT 'uploaded',
    category_id   INTEGER REFERENCES categories(id),
    confidence    REAL,
    error_message TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE documents ADD COLUMN IF NOT EXISTS doc_id VARCHAR(64);
CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_pg_doc_id ON documents (doc_id);

CREATE TABLE IF NOT EXISTS document_pages (
    id          SERIAL PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    text        TEXT,
    UNIQUE (document_id, page_number)
);

CREATE TABLE IF NOT EXISTS document_analysis (
    id          SERIAL PRIMARY KEY,
    document_id INTEGER NOT NULL UNIQUE REFERENCES documents(id) ON DELETE CASCADE,
    summary     TEXT,
    title       TEXT,
    authors     TEXT[],
    doc_date    DATE,
    keywords    TEXT[],
    metadata    JSONB,
    model_name  VARCHAR(80),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO categories (name) VALUES
    ('Educational_Material'),
    ('Exams'),
    ('Research_Paper'),
    ('Report'),
    ('Legal_Document'),
    ('Administration'),
    ('Other')
ON CONFLICT (name) DO NOTHING;
"""


def _pg_resolve_category_id(cur, category: str) -> int:
    """Resolve category_id case-insensitively from PostgreSQL categories table."""
    cur.execute("SELECT id FROM categories WHERE LOWER(name) = LOWER(%s)", (category,))
    row = cur.fetchone()
    if row:
        return int(row[0])
    cur.execute("SELECT id FROM categories WHERE LOWER(name) = 'other'")
    other_row = cur.fetchone()
    if other_row:
        return int(other_row[0])
    cur.execute("INSERT INTO categories (name) VALUES (%s) RETURNING id", (category,))
    return int(cur.fetchone()[0])


def _pg_row_to_dict(row: dict[str, Any]) -> dict[str, Any]:
    """Convert a joined PostgreSQL row into the SHARED_VARIABLES Document Record dict."""
    meta = row.get("metadata") or {}
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except json.JSONDecodeError:
            meta = {}

    doc_date = row.get("doc_date")
    date_str = doc_date.isoformat() if isinstance(doc_date, datetime.date) else "unknown"
    raw_cat = row.get("category_name") or "other"

    return {
        "database_id": int(row["database_id"]),
        "doc_id": row.get("doc_id") or meta.get("doc_id") or "",
        "filename": row.get("file_name") or "",
        "sha256_hash": (row.get("sha256") or "").strip(),
        "pages_count": int(row["page_count"]) if row.get("page_count") is not None else 0,
        "characters_count": int(meta.get("characters_count", 0)),
        "category": str(raw_cat).strip().lower(),
        "confidence": float(row["confidence"]) if row.get("confidence") is not None else 0.0,
        "title": row.get("title") or "",
        "authors": _normalize_str_list(row.get("authors")),
        "date": date_str,
        "keywords": _normalize_str_list(row.get("keywords")),
        "summary": row.get("summary") or "",
        "status": row.get("status") or "stored",
        "requires_human_review": bool(meta.get("requires_human_review", False)),
        "approved": bool(meta.get("approved", False)),
        "final_path": row.get("file_path") or "",
    }


# ---------------------------------------------------------------------------
# Public API — Schema initialization & CRUD operations
# ---------------------------------------------------------------------------


def init_db(db_path: Path | None = None) -> None:
    """Create tables and indexes in the active database (SQLite or PostgreSQL)."""
    if _is_postgres(db_path):
        with _get_pg_connection() as (conn, _):
            with conn.cursor() as cur:
                cur.execute(_PG_SCHEMA_SQL)
        logger.info("PostgreSQL database initialized.")
        return

    with _get_sqlite_connection(db_path) as conn:
        conn.execute(_CREATE_SQLITE_TABLE_SQL)
        conn.execute(_CREATE_SQLITE_INDEX_SQL)
    logger.info("SQLite database initialized at %s", db_path or get_database_path())


def save_document_record(data: dict[str, Any], db_path: Path | None = None) -> int:
    """
    Persist a full document record in SQLite or PostgreSQL and return its database_id.
    """
    doc_id = str(data.get("doc_id") or data.get("document_id") or "").strip()
    if not doc_id:
        raise ValueError("Document record must include a non-empty 'doc_id'.")

    init_db(db_path)

    final_path = str(data.get("final_path") or data.get("file_path") or "")
    filename = str(data.get("filename") or "")
    sha256_hash = str(data.get("sha256_hash") or "")
    pages_count = int(data.get("pages_count") or 0)
    characters_count = int(data.get("characters_count") or 0)
    category = str(data.get("category") or "other")
    confidence = float(data.get("confidence") if data.get("confidence") is not None else 0.0)
    title = str(data.get("title") or "")
    authors = _normalize_str_list(data.get("authors"))
    date_str = str(data.get("date") or "unknown")
    keywords = _normalize_str_list(data.get("keywords"))
    summary = str(data.get("summary") or "")
    status_value = "stored"
    requires_human_review = bool(data.get("requires_human_review", False))
    approved = bool(data.get("approved", False))

    if _is_postgres(db_path):
        sha_key = sha256_hash.strip() or doc_id.ljust(64, "0")[:64]
        file_size = int(data["file_size"]) if data.get("file_size") is not None else None
        model_name = str(data.get("model_used") or data.get("model_name") or "")[:80] or None
        pages = data.get("pages") or []

        with _get_pg_connection() as (conn, extras):
            with conn.cursor() as cur:
                category_id = _pg_resolve_category_id(cur, category)

                cur.execute(
                    """
                    INSERT INTO documents (
                        doc_id, sha256, file_name, file_path, file_size,
                        page_count, status, category_id, confidence
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (sha256) DO UPDATE SET
                        doc_id      = EXCLUDED.doc_id,
                        file_name   = EXCLUDED.file_name,
                        file_path   = EXCLUDED.file_path,
                        file_size   = EXCLUDED.file_size,
                        page_count  = EXCLUDED.page_count,
                        status      = EXCLUDED.status,
                        category_id = EXCLUDED.category_id,
                        confidence  = EXCLUDED.confidence
                    RETURNING id;
                    """,
                    (doc_id, sha_key, filename, final_path, file_size, pages_count, status_value, category_id, confidence),
                )
                database_id = int(cur.fetchone()[0])

                if pages:
                    cur.execute("DELETE FROM document_pages WHERE document_id = %s", (database_id,))
                    page_rows = [
                        (database_id, int(p["page_number"]), str(p.get("text") or ""))
                        for p in pages
                        if isinstance(p, dict) and p.get("page_number") is not None
                    ]
                    if page_rows:
                        extras.execute_values(
                            cur,
                            "INSERT INTO document_pages (document_id, page_number, text) VALUES %s",
                            page_rows,
                        )

                metadata_payload = {
                    "doc_id": doc_id,
                    "characters_count": characters_count,
                    "requires_human_review": requires_human_review,
                    "approved": approved,
                }
                cur.execute(
                    """
                    INSERT INTO document_analysis (
                        document_id, summary, title, authors, doc_date, keywords, metadata, model_name
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (document_id) DO UPDATE SET
                        summary    = EXCLUDED.summary,
                        title      = EXCLUDED.title,
                        authors    = EXCLUDED.authors,
                        doc_date   = EXCLUDED.doc_date,
                        keywords   = EXCLUDED.keywords,
                        metadata   = EXCLUDED.metadata,
                        model_name = EXCLUDED.model_name;
                    """,
                    (
                        database_id,
                        summary,
                        title,
                        authors,
                        _parse_pg_date(date_str),
                        keywords,
                        extras.Json(metadata_payload),
                        model_name,
                    ),
                )

        logger.info("Document %s saved to PostgreSQL (database_id=%d).", doc_id, database_id)
        return database_id

    # --- SQLite path ---
    params = {
        "doc_id": doc_id,
        "filename": filename,
        "sha256_hash": sha256_hash,
        "pages_count": pages_count,
        "characters_count": characters_count,
        "category": category,
        "confidence": confidence,
        "title": title,
        "authors": json.dumps(authors, ensure_ascii=False),
        "date": date_str,
        "keywords": json.dumps(keywords, ensure_ascii=False),
        "summary": summary,
        "status": status_value,
        "requires_human_review": 1 if requires_human_review else 0,
        "approved": 1 if approved else 0,
        "final_path": final_path,
    }

    upsert_sql = """
    INSERT INTO documents (
        doc_id, filename, sha256_hash, pages_count, characters_count,
        category, confidence, title, authors, date, keywords, summary,
        status, requires_human_review, approved, final_path
    ) VALUES (
        :doc_id, :filename, :sha256_hash, :pages_count, :characters_count,
        :category, :confidence, :title, :authors, :date, :keywords, :summary,
        :status, :requires_human_review, :approved, :final_path
    )
    ON CONFLICT(doc_id) DO UPDATE SET
        filename              = excluded.filename,
        sha256_hash           = excluded.sha256_hash,
        pages_count           = excluded.pages_count,
        characters_count      = excluded.characters_count,
        category              = excluded.category,
        confidence            = excluded.confidence,
        title                 = excluded.title,
        authors               = excluded.authors,
        date                  = excluded.date,
        keywords              = excluded.keywords,
        summary               = excluded.summary,
        status                = excluded.status,
        requires_human_review = excluded.requires_human_review,
        approved              = excluded.approved,
        final_path            = excluded.final_path,
        updated_at            = datetime('now');
    """

    with _get_sqlite_connection(db_path) as conn:
        conn.execute(upsert_sql, params)
        row = conn.execute(
            "SELECT database_id FROM documents WHERE doc_id = ?",
            (doc_id,),
        ).fetchone()

    if row is None:
        raise DatabaseError(f"Failed to retrieve database_id after saving '{doc_id}'.")

    database_id = int(row["database_id"])
    logger.info("Document %s saved to SQLite (database_id=%d, status=%s).", doc_id, database_id, status_value)
    return database_id


_PG_SELECT_BASE = """
    SELECT
        d.id AS database_id,
        d.doc_id,
        d.sha256,
        d.file_name,
        d.file_path,
        d.page_count,
        d.status,
        d.confidence,
        c.name AS category_name,
        a.summary,
        a.title,
        a.authors,
        a.doc_date,
        a.keywords,
        a.metadata
    FROM documents d
    LEFT JOIN categories c ON d.category_id = c.id
    LEFT JOIN document_analysis a ON a.document_id = d.id
"""


def get_document_by_id(doc_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Retrieve a document record by its doc_id."""
    init_db(db_path)
    if _is_postgres(db_path):
        with _get_pg_connection() as (conn, extras):
            with conn.cursor(cursor_factory=extras.RealDictCursor) as cur:
                cur.execute(
                    f"{_PG_SELECT_BASE} WHERE d.doc_id = %s OR a.metadata->>'doc_id' = %s",
                    (doc_id, doc_id),
                )
                row = cur.fetchone()
        return _pg_row_to_dict(dict(row)) if row is not None else None

    with _get_sqlite_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE doc_id = ?",
            (doc_id,),
        ).fetchone()
    return _row_to_dict(row) if row is not None else None


def get_document_by_database_id(database_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """Retrieve a document record by its integer database_id."""
    init_db(db_path)
    if _is_postgres(db_path):
        with _get_pg_connection() as (conn, extras):
            with conn.cursor(cursor_factory=extras.RealDictCursor) as cur:
                cur.execute(f"{_PG_SELECT_BASE} WHERE d.id = %s", (database_id,))
                row = cur.fetchone()
        return _pg_row_to_dict(dict(row)) if row is not None else None

    with _get_sqlite_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE database_id = ?",
            (database_id,),
        ).fetchone()
    return _row_to_dict(row) if row is not None else None


def list_documents(
    category: str | None = None,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """List stored document records with optional filtering."""
    init_db(db_path)
    clauses: list[str] = []
    params: list[Any] = []

    if _is_postgres(db_path):
        if category is not None:
            clauses.append("LOWER(c.name) = LOWER(%s)")
            params.append(category)
        if status is not None:
            clauses.append("d.status = %s")
            params.append(status)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"{_PG_SELECT_BASE} {where_sql} ORDER BY d.id DESC LIMIT %s OFFSET %s"
        params.extend([limit, offset])
        with _get_pg_connection() as (conn, extras):
            with conn.cursor(cursor_factory=extras.RealDictCursor) as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
        return [_pg_row_to_dict(dict(r)) for r in rows]

    if category is not None:
        clauses.append("category = ?")
        params.append(category)
    if status is not None:
        clauses.append("status = ?")
        params.append(status)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT * FROM documents
        {where_sql}
        ORDER BY database_id DESC
        LIMIT ? OFFSET ?
    """
    params.extend([limit, offset])

    with _get_sqlite_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    return [_row_to_dict(row) for row in rows]