import logging
import re
import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, UploadFile, File, HTTPException, status
from pydantic import BaseModel

from app.config import INBOX_DIR, ALLOWED_EXTENSIONS, MAX_FILE_SIZE_BYTES
from app.services.pdf_extractor import compute_file_hash, extract_text_and_stats
from app.services.ai_service import (
    classify_document_with_ai,
    summarize_document_with_ai,
    OllamaConnectionError,
    OllamaTimeoutError,
    OllamaResponseError,
)
from app.services.report_service import (
    archive_document_file,
    build_document_report,
    InvalidCategoryError,
)
from app.services.db_service import save_document_record, get_document_by_id, DatabaseError
from app.services.review_service import (
    evaluate_confidence,
    assert_ready_for_summarisation,
    set_status,
    approve_document,
    get_document,
)

logger = logging.getLogger(__name__)

router = APIRouter()

_DOC_ID_PATTERN = re.compile(r"doc_[0-9a-f]{8}")


def _find_inbox_file(doc_id: str) -> list[Path]:
    """
    Locate the uploaded PDF of *doc_id* in the inbox folder.

    * doc_id must look like what /upload generates (doc_ + 8 hex chars), so a
      value such as "*" or "../x" can never be used as a glob pattern.
    * the extension check is case-insensitive (TEST.PDF works on Linux/Docker too).
    """
    if not _DOC_ID_PATTERN.fullmatch(doc_id):
        return []
    candidates = list(INBOX_DIR.glob(f"{doc_id}_*")) + list(INBOX_DIR.glob(f"{doc_id}.*"))
    return [p for p in candidates if p.is_file() and p.suffix.lower() in ALLOWED_EXTENSIONS]


def _normalise_category(value: str) -> str:
    """Same normalisation used by report_service.archive_document_file."""
    return value.strip().lower().replace(" ", "_").replace("-", "_")


@router.post("/upload", status_code=status.HTTP_201_CREATED)  # receiving the file from the HTTP request
async def upload_document(file: UploadFile = File(...)):
    # check the file extension
    original_name = file.filename or ""
    file_ext = Path(original_name).suffix.lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "Invalid file type. Only PDF files are supported.",
                "code": "INVALID_FILE_TYPE",
            },
        )

    # create identifier and destination path inside the inbox
    doc_id = f"doc_{uuid.uuid4().hex[:8]}"
    saved_filename = f"{doc_id}_{original_name}"
    file_path = INBOX_DIR / saved_filename

    # save the content of the file
    try:
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": f"Failed to save file: {str(e)}",
                "code": "FILE_SAVE_ERROR",
            },
        )
    finally:
        file.file.close()

    # check capacity
    if file_path.stat().st_size > MAX_FILE_SIZE_BYTES:
        file_path.unlink()
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={
                "error": "File size exceeds the allowed limit.",
                "code": "FILE_TOO_LARGE",
            },
        )

    return {
        "document_id": doc_id,
        "filename": original_name,
        "status": "uploaded",
        "file_path": str(file_path),
        "message": "File uploaded and stored in inbox successfully",
    }


@router.post("/{doc_id}/extract")
async def extract_text(doc_id: str):
    matching_files = _find_inbox_file(doc_id)
    if not matching_files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": f"Document with ID '{doc_id}' not found in inbox storage.",
                "code": "DOCUMENT_NOT_FOUND",
            },
        )
    file_path = matching_files[0]
    file_hash = compute_file_hash(file_path)

    extraction_result = extract_text_and_stats(file_path)
    if not extraction_result["is_valid"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "Document contains no readable text. It might be scanned or image-only. OCR is required.",
                "code": "NO_EXTRACTABLE_TEXT",
            },
        )

    return {
        "document_id": doc_id,
        "sha256_hash": file_hash,
        "pages_count": extraction_result["pages_count"],
        "characters_count": extraction_result["characters_count"],
        "text_preview": extraction_result["preview"],
        "is_valid": extraction_result["is_valid"],
        "status": "extracted",
    }


@router.post("/{doc_id}/classify")
async def classify_document(doc_id: str):
    """
    Classify a document using local Ollama LLM and apply Human-in-the-Loop review gate.
    """
    matching_files = _find_inbox_file(doc_id)
    if not matching_files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": f"Document '{doc_id}' not found in inbox.", "code": "DOC_NOT_FOUND"},
        )
    file_path = matching_files[0]

    extracted = extract_text_and_stats(file_path)
    if not extracted["is_valid"] or not extracted["full_text"].strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "Document contains insufficient readable text for AI classification.",
                "code": "UNPROCESSABLE_DOCUMENT",
            },
        )

    try:
        ai_result = await classify_document_with_ai(extracted["full_text"])
    except OllamaConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": str(exc), "code": "AI_SERVICE_UNAVAILABLE"},
        )
    except OllamaTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"error": str(exc), "code": "AI_TIMEOUT"},
        )
    except OllamaResponseError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": str(exc), "code": "AI_PARSE_ERROR"},
        )

    review_record = evaluate_confidence(
        doc_id=doc_id,
        confidence=ai_result["confidence"],
        category=ai_result["category"],
        model_used=ai_result["model_used"],
    )

    return {
        "doc_id": doc_id,
        "category": review_record["category"],
        "confidence": review_record["confidence"],
        "requires_human_review": review_record["requires_human_review"],
        "approved": review_record["approved"],
        "status": review_record["status"],
        "model_used": review_record["model_used"],
    }


@router.post("/{doc_id}/summarize")
async def summarize_document(doc_id: str):
    """
    Generate an executive summary and extract metadata using Ollama LLM.
    Guarded by the Human-in-the-Loop review gate.
    """
    try:
        assert_ready_for_summarisation(doc_id)
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": str(exc), "code": "REVIEW_GATE_VIOLATION"},
        )

    matching_files = _find_inbox_file(doc_id)
    if not matching_files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": f"Document '{doc_id}' not found in inbox.", "code": "DOC_NOT_FOUND"},
        )
    file_path = matching_files[0]
    extracted = extract_text_and_stats(file_path)
    if not extracted["is_valid"] or not extracted["full_text"].strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "Document contains insufficient readable text for summarization.",
                "code": "UNPROCESSABLE_DOCUMENT",
            },
        )

    try:
        summary_result = await summarize_document_with_ai(extracted["full_text"])
    except OllamaConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": str(exc), "code": "AI_SERVICE_UNAVAILABLE"},
        )
    except OllamaTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"error": str(exc), "code": "AI_TIMEOUT"},
        )
    except OllamaResponseError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": str(exc), "code": "AI_PARSE_ERROR"},
        )

    try:
        set_status(doc_id, "summarized")
    except KeyError:
        pass

    return {
        "doc_id": doc_id,
        "title": summary_result["title"],
        "authors": summary_result["authors"],
        "date": summary_result["date"],
        "keywords": summary_result["keywords"],
        "summary": summary_result["summary"],
        "status": "summarized",
    }


class DocumentStoreRequest(BaseModel):
    approved: bool = True
    category: Optional[str] = None
    confidence: Optional[float] = None
    title: Optional[str] = None
    authors: Optional[list[str]] = None
    date: Optional[str] = None
    keywords: Optional[list[str]] = None
    summary: Optional[str] = None


@router.post("/{doc_id}/store")
async def store_document(doc_id: str, payload: DocumentStoreRequest = DocumentStoreRequest()):
    """
    Final pipeline stage: Archive PDF file to processed/{category}/ and persist metadata to SQLite.
    Guarded by the Human-in-the-Loop review gate (requires approved=True).
    """
    if not payload.approved:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": f"Document '{doc_id}' requires human approval before it can be stored.",
                "code": "DOCUMENT_NOT_APPROVED",
            },
        )

    matching_files = _find_inbox_file(doc_id)
    if not matching_files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": f"Document '{doc_id}' not found in inbox.", "code": "DOC_NOT_FOUND"},
        )
    file_path = matching_files[0]
    original_path = file_path

    file_stats = extract_text_and_stats(file_path)
    file_hash = compute_file_hash(file_path)

    tracked_record = get_document(doc_id) or {}
    category = _normalise_category(
        payload.category or tracked_record.get("category") or "other"
    )
    confidence = (
        payload.confidence
        if payload.confidence is not None
        else tracked_record.get("confidence", 0.0)
    )

    try:
        final_path = archive_document_file(doc_id=doc_id, current_path=file_path, category=category)
    except InvalidCategoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": str(exc), "code": "INVALID_CATEGORY"},
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": f"Failed to archive document: {exc}", "code": "ARCHIVE_FAILED"},
        )

    full_record = {
        "doc_id": doc_id,
        "filename": file_path.name,
        "sha256_hash": file_hash,
        "pages_count": file_stats["pages_count"],
        "characters_count": file_stats["characters_count"],
        "category": category,
        "confidence": confidence,
        "title": payload.title or tracked_record.get("title") or "Untitled Document",
        "authors": payload.authors or tracked_record.get("authors") or [],
        "date": payload.date or tracked_record.get("date") or "unknown",
        "keywords": payload.keywords or tracked_record.get("keywords") or [],
        "summary": payload.summary or tracked_record.get("summary") or "",
        "status": "stored",
        "requires_human_review": tracked_record.get("requires_human_review", False),
        "approved": True,
        "final_path": str(final_path),
    }

    try:
        database_id = save_document_record(full_record)
    except (DatabaseError, ValueError) as exc:
        # give the file back to the inbox so it is not orphaned in processed/
        try:
            shutil.move(str(final_path), str(original_path))
        except Exception as move_exc:
            logger.error("Could not return %s to inbox after DB failure: %s", final_path, move_exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": f"Failed to save document record: {exc}", "code": "DB_SAVE_FAILED"},
        )

    try:
        set_status(doc_id, "stored")
    except KeyError:
        pass

    return {
        "doc_id": doc_id,
        "database_id": database_id,
        "status": "stored",
        "final_path": str(final_path),
        "approved": True,
        "message": "Document successfully archived and stored in SQLite database.",
    }


@router.post("/{doc_id}/approve")
async def approve_classification(doc_id: str):
    """
    Human-in-the-Loop: a reviewer confirms a low-confidence classification
    (status awaiting_review -> classified) so the pipeline can continue.
    """
    try:
        record = approve_document(doc_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": str(exc), "code": "DOC_NOT_TRACKED"},
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": str(exc), "code": "REVIEW_GATE_VIOLATION"},
        )
    return {
        "doc_id": doc_id,
        "approved": True,
        "requires_human_review": False,
        "status": record["status"],
    }


@router.get("/{doc_id}/report")
async def get_document_report(doc_id: str):
    """
    Last step of the pipeline: build the Markdown report of a stored document.
    """
    record = get_document_by_id(doc_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": f"Document '{doc_id}' not found in the database.", "code": "DOC_NOT_FOUND"},
        )
    return {
        "doc_id": doc_id,
        "report_markdown": build_document_report(record),
    }