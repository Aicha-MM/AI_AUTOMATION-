"""
Review Service — Human-in-the-Loop gate for the document pipeline.

Tracks per-document state and decides whether a document can proceed
automatically or must pause for human approval based on the AI
confidence score.

All key names follow snake_case and match SHARED_VARIABLES.md.
"""

from __future__ import annotations

import logging
from typing import Any

from app.config import CONFIDENCE_THRESHOLD

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valid status transitions
# ---------------------------------------------------------------------------

VALID_STATUSES: tuple[str, ...] = (
    "uploaded",
    "extracted",
    "classified",
    "awaiting_review",   # parked — confidence was below threshold
    "approved",          # human accepted the classification
    "summarized",
    "stored",
)

# ---------------------------------------------------------------------------
# In-memory document tracker
# ---------------------------------------------------------------------------

_documents: dict[str, dict[str, Any]] = {}

# ---------------------------------------------------------------------------
# Initialisation helpers
# ---------------------------------------------------------------------------


def init_document(doc_id: str) -> dict[str, Any]:
    """
    Register a new document with safe defaults.
    """
    record: dict[str, Any] = {
        "doc_id": doc_id,
        "document_id": doc_id,  # for compatibility
        "status": "uploaded",
        "category": None,
        "confidence": None,
        "requires_human_review": False,
        "approved": False,
        "model_used": None,
    }
    _documents[doc_id] = record
    logger.info("Document %s registered in review tracker.", doc_id)
    return record


def get_document(doc_id: str) -> dict[str, Any] | None:
    """Return the tracked record for doc_id, or None."""
    return _documents.get(doc_id)


def set_status(doc_id: str, new_status: str) -> None:
    """Update the status field for a tracked document."""
    record = _documents.get(doc_id)
    if record is None:
        raise KeyError(f"Document '{doc_id}' is not tracked by the review service.")
    record["status"] = new_status
    logger.info("Document %s → status = %s", doc_id, new_status)


# ---------------------------------------------------------------------------
# Core gate logic
# ---------------------------------------------------------------------------


def evaluate_confidence(doc_id: str, confidence: float, category: str, model_used: str) -> dict[str, Any]:
    """
    Apply the Human-in-the-Loop gate after classification.
    """
    record = _documents.get(doc_id)
    if record is None:
        record = init_document(doc_id)

    record["confidence"] = round(confidence, 4)
    record["category"] = category
    record["model_used"] = model_used

    if confidence < CONFIDENCE_THRESHOLD:
        record["requires_human_review"] = True
        record["approved"] = False
        record["status"] = "awaiting_review"
        logger.warning(
            "Document %s flagged for human review (confidence=%.2f < %.2f).",
            doc_id,
            confidence,
            CONFIDENCE_THRESHOLD,
        )
    else:
        record["requires_human_review"] = False
        record["approved"] = True
        record["status"] = "classified"
        logger.info(
            "Document %s auto-approved (confidence=%.2f >= %.2f).",
            doc_id,
            confidence,
            CONFIDENCE_THRESHOLD,
        )

    return record


# ---------------------------------------------------------------------------
# Human approval action
# ---------------------------------------------------------------------------


def approve_document(doc_id: str) -> dict[str, Any]:
    """
    Record that a human reviewer has approved the classification.
    """
    record = _documents.get(doc_id)
    if record is None:
        raise KeyError(f"Document '{doc_id}' is not tracked by the review service.")

    if record["status"] != "awaiting_review":
        raise ValueError(
            f"Document '{doc_id}' is not awaiting review "
            f"(current status: '{record['status']}')."
        )

    record["approved"] = True
    record["requires_human_review"] = False
    record["status"] = "classified"
    logger.info("Document %s approved by human reviewer.", doc_id)
    return record


def reject_document(doc_id: str, reason: str = "") -> dict[str, Any]:
    """
    Record that a human reviewer has rejected the classification.
    """
    record = _documents.get(doc_id)
    if record is None:
        raise KeyError(f"Document '{doc_id}' is not tracked by the review service.")

    record["approved"] = False
    record["requires_human_review"] = False
    record["status"] = "rejected"
    record["rejection_reason"] = reason
    logger.info("Document %s rejected by human reviewer. Reason: %s", doc_id, reason or "(none)")
    return record


# ---------------------------------------------------------------------------
# Pipeline guard helpers
# ---------------------------------------------------------------------------


def assert_ready_for_summarisation(doc_id: str) -> dict[str, Any]:
    """
    Raise ValueError if the document has not passed the review gate.
    """
    record = _documents.get(doc_id)
    if record is None:
        raise KeyError(f"Document '{doc_id}' is not tracked by the review service.")

    if record["status"] == "awaiting_review":
        raise ValueError(
            f"Document '{doc_id}' is awaiting human review and cannot be "
            "summarised until approved."
        )
    if record["status"] not in ("classified", "summarized"):
        raise ValueError(
            f"Document '{doc_id}' must be classified before summarisation "
            f"(current status: '{record['status']}')."
        )
    return record


def assert_ready_for_storage(doc_id: str) -> dict[str, Any]:
    """
    Raise ValueError if the document is not ready for final storage.
    """
    record = _documents.get(doc_id)
    if record is None:
        raise KeyError(f"Document '{doc_id}' is not tracked by the review service.")

    if not record.get("approved"):
        raise ValueError(
            f"Document '{doc_id}' has not been approved and cannot be stored."
        )
    if record["status"] == "awaiting_review":
        raise ValueError(
            f"Document '{doc_id}' is awaiting human review and cannot be "
            "stored until approved."
        )
    if record["status"] not in ("summarized",):
        raise ValueError(
            f"Document '{doc_id}' must be summarised before storage "
            f"(current status: '{record['status']}')."
        )
    return record