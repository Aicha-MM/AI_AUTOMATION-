"""
Database Service — SQLite persistence for processed document records.

Manages the documents table in SQLite, serializes list and boolean
fields cleanly on write, deserializes them back to native Python types
on read, and generates auto-incremented database_id values.

All key names follow snake_case and match SHARED_VARIABLES.md.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.config import DATABASE_PATH

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def get_database_path() -> Path:
    """Resolve the SQLite database path from app.config."""
    return DATABASE_PATH


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class DatabaseError(Exception):
    """Raised when a SQLite persistence or retrieval operation fails."""


# ---------------------------------------------------------------------------
# Connection management
# ---------------------------------------------------------------------------


@contextmanager
def _get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """
    Yield a configured sqlite3.Connection with Row factory enabled.
    Creates parent directory if needed and commits/rollbacks cleanly.
    """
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


# ---------------------------------------------------------------------------
# Serialization / Deserialization helpers
# ---------------------------------------------------------------------------


def _serialize_list(value: Any) -> str:
    """Serialize a list (or comma-separated string) as a JSON array string."""
    if isinstance(value, list):
        cleaned = [str(item).strip() for item in value if item is not None and str(item).strip()]
        return json.dumps(cleaned, ensure_ascii=False)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return json.dumps([])
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return json.dumps([str(item).strip() for item in parsed if item is not None and str(item).strip()], ensure_ascii=False)
            except json.JSONDecodeError:
                pass
        return json.dumps([part.strip() for part in stripped.split(",") if part.strip()], ensure_ascii=False)
    return json.dumps([])


def _deserialize_list(raw_value: Any) -> list[str]:
    """Deserialize a JSON array string into list[str]."""
    if isinstance(raw_value, list):
        return [str(item).strip() for item in raw_value if item is not None and str(item).strip()]
    if not isinstance(raw_value, str) or not raw_value.strip():
        return []
    try:
        parsed = json.loads(raw_value)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if item is not None and str(item).strip()]
    except json.JSONDecodeError:
        pass
    return [part.strip() for part in raw_value.split(",") if part.strip()]


def _serialize_bool(value: Any) -> int:
    """Convert a Python boolean to SQLite integer 0 or 1."""
    return 1 if bool(value) else 0


def _deserialize_bool(raw_value: Any) -> bool:
    """Convert a SQLite integer back to Python bool."""
    return bool(raw_value)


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
        "authors": _deserialize_list(row["authors"]),
        "date": row["date"] or "unknown",
        "keywords": _deserialize_list(row["keywords"]),
        "summary": row["summary"] or "",
        "status": row["status"] or "stored",
        "requires_human_review": _deserialize_bool(row["requires_human_review"]),
        "approved": _deserialize_bool(row["approved"]),
        "final_path": row["final_path"] or "",
    }


# ---------------------------------------------------------------------------
# Schema initialization
# ---------------------------------------------------------------------------

_CREATE_DOCUMENTS_TABLE_SQL = """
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

_CREATE_DOC_ID_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_documents_doc_id ON documents (doc_id);
"""


def init_db(db_path: Path | None = None) -> None:
    """Create the documents table and index if they do not exist."""
    with _get_connection(db_path) as conn:
        conn.execute(_CREATE_DOCUMENTS_TABLE_SQL)
        conn.execute(_CREATE_DOC_ID_INDEX_SQL)
    logger.info("SQLite database initialized at %s", db_path or get_database_path())


# ---------------------------------------------------------------------------
# CRUD operations
# ---------------------------------------------------------------------------


def save_document_record(data: dict[str, Any], db_path: Path | None = None) -> int:
    """
    Persist a full document record in SQLite and return its database_id.
    """
    doc_id = str(data.get("doc_id") or data.get("document_id") or "").strip()
    if not doc_id:
        raise ValueError("Document record must include a non-empty 'doc_id'.")

    init_db(db_path)

    final_path = str(data.get("final_path") or data.get("file_path") or "")
    status_value = "stored"

    params = {
        "doc_id": doc_id,
        "filename": str(data.get("filename") or ""),
        "sha256_hash": str(data.get("sha256_hash") or ""),
        "pages_count": int(data.get("pages_count") or 0),
        "characters_count": int(data.get("characters_count") or 0),
        "category": str(data.get("category") or "other"),
        "confidence": float(data.get("confidence") if data.get("confidence") is not None else 0.0),
        "title": str(data.get("title") or ""),
        "authors": _serialize_list(data.get("authors")),
        "date": str(data.get("date") or "unknown"),
        "keywords": _serialize_list(data.get("keywords")),
        "summary": str(data.get("summary") or ""),
        "status": status_value,
        "requires_human_review": _serialize_bool(data.get("requires_human_review", False)),
        "approved": _serialize_bool(data.get("approved", False)),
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

    with _get_connection(db_path) as conn:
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


def get_document_by_id(doc_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """
    Retrieve a document record by its doc_id.
    """
    init_db(db_path)
    with _get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE doc_id = ?",
            (doc_id,),
        ).fetchone()
    return _row_to_dict(row) if row is not None else None


def get_document_by_database_id(database_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """
    Retrieve a document record by its integer database_id.
    """
    init_db(db_path)
    with _get_connection(db_path) as conn:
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
    """
    List stored document records with optional filtering.
    """
    init_db(db_path)

    clauses: list[str] = []
    params: list[Any] = []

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

    with _get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    return [_row_to_dict(row) for row in rows]