"""
Report Service — Markdown report generation and safe file archiving.

Provides two pure-logic functions used by the pipeline endpoints:

* build_document_report  — render a structured Markdown report from
  the combined document + AI metadata dict.
* archive_document_file  — validate the category and move the file
  from storage/inbox into storage/processed/{category}/.

All key names follow snake_case and match SHARED_VARIABLES.md.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any

from app.config import PROCESSED_DIR, VALID_CATEGORIES

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class InvalidCategoryError(ValueError):
    """Raised when a category value is not one of the 7 approved strings."""


class ArchiveError(OSError):
    """Raised when the file move operation fails."""


# ---------------------------------------------------------------------------
# 1. Markdown report builder
# ---------------------------------------------------------------------------


def _safe_get(data: dict[str, Any], key: str, default: Any = "") -> Any:
    """
    Return data[key] if present and truthy, otherwise default.
    Prevents KeyError and handles None gracefully.
    """
    value = data.get(key)
    if value is None:
        return default
    return value


def _format_list(items: Any) -> str:
    """Format a list as a comma-separated string, tolerating bad types."""
    if isinstance(items, list):
        cleaned = [str(i).strip() for i in items if i]
        return ", ".join(cleaned) if cleaned else "N/A"
    if isinstance(items, str) and items.strip():
        return items.strip()
    return "N/A"


def _format_bool(value: Any) -> str:
    """Human-readable Yes / No, tolerating missing values."""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return "N/A"


def _format_confidence(value: Any) -> str:
    """Format confidence as a percentage string, e.g. 0.87 (87%)."""
    if isinstance(value, (int, float)):
        return f"{value:.2f} ({value * 100:.0f}%)"
    return "N/A"


def build_document_report(doc_data: dict[str, Any]) -> str:
    """
    Combine document and AI fields into a clean, structured Markdown report.
    """
    doc_id = _safe_get(doc_data, "doc_id", "unknown")
    if doc_id == "unknown":
        doc_id = _safe_get(doc_data, "document_id", "unknown")

    title = _safe_get(doc_data, "title", "Untitled Document")
    filename = _safe_get(doc_data, "filename", "N/A")
    authors = _format_list(_safe_get(doc_data, "authors", []))
    date = _safe_get(doc_data, "date", "N/A")
    category = _safe_get(doc_data, "category", "N/A")
    confidence = _format_confidence(_safe_get(doc_data, "confidence"))
    keywords = _format_list(_safe_get(doc_data, "keywords", []))
    summary = _safe_get(doc_data, "summary", "No summary available.")
    status_val = _safe_get(doc_data, "status", "N/A")
    requires_review = _format_bool(_safe_get(doc_data, "requires_human_review"))
    approved = _format_bool(_safe_get(doc_data, "approved"))

    report_lines: list[str] = [
        f"# 📄 Document Report — {title}",
        "",
        "---",
        "",
        "## Identification",
        "",
        f"| Field           | Value            |",
        f"|:----------------|:-----------------|",
        f"| **Document ID** | `{doc_id}`       |",
        f"| **Filename**    | `{filename}`     |",
        f"| **Status**      | `{status_val}`   |",
        "",
        "## Classification",
        "",
        f"| Field                      | Value              |",
        f"|:---------------------------|:-------------------|",
        f"| **Category**               | `{category}`       |",
        f"| **Confidence**             | {confidence}       |",
        f"| **Requires Human Review**  | {requires_review}  |",
        f"| **Approved**               | {approved}         |",
        "",
        "## Metadata",
        "",
        f"| Field        | Value         |",
        f"|:-------------|:--------------|",
        f"| **Title**    | {title}       |",
        f"| **Authors**  | {authors}     |",
        f"| **Date**     | {date}        |",
        f"| **Keywords** | {keywords}    |",
        "",
        "## Summary",
        "",
        summary,
        "",
        "---",
        f"*Report generated for document `{doc_id}`.*",
    ]

    report = "\n".join(report_lines)
    logger.info("Markdown report built for document %s (%d chars).", doc_id, len(report))
    return report


# ---------------------------------------------------------------------------
# 2. Safe file archiver
# ---------------------------------------------------------------------------


def archive_document_file(
    doc_id: str,
    current_path: Path,
    category: str,
) -> Path:
    """
    Move a document file from inbox to storage/processed/{category}/.
    """
    # ── 1. Validate category ──────────────────────────────────────────────
    normalised_category = category.strip().lower().replace(" ", "_").replace("-", "_")
    if normalised_category not in VALID_CATEGORIES:
        raise InvalidCategoryError(
            f"Category '{category}' is not valid. "
            f"Must be one of: {', '.join(sorted(VALID_CATEGORIES))}."
        )

    # ── 2. Validate source file ───────────────────────────────────────────
    if not current_path.exists():
        raise FileNotFoundError(
            f"Source file does not exist: {current_path}"
        )

    # ── 3. Build destination path ─────────────────────────────────────────
    target_dir: Path = PROCESSED_DIR / normalised_category
    target_dir.mkdir(parents=True, exist_ok=True)

    suffix = current_path.suffix or ".pdf"
    final_path: Path = target_dir / f"{doc_id}{suffix}"

    # ── 4. Move the file ──────────────────────────────────────────────────
    try:
        shutil.move(str(current_path), str(final_path))
    except Exception as exc:
        logger.error(
            "Failed to archive document %s from %s to %s: %s",
            doc_id, current_path, final_path, exc,
        )
        raise ArchiveError(
            f"Could not move document '{doc_id}' to {final_path}: {exc}"
        ) from exc

    logger.info(
        "Document %s archived: %s → %s",
        doc_id, current_path, final_path,
    )
    return final_path