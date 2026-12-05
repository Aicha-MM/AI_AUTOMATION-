#المكان الذي سنضع فيه endpoints path
import uuid
import shutil
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException, status
from app.config import INBOX_DIR, ALLOWED_EXTENSIONS, MAX_FILE_SIZE_BYTES
from app.services.pdf_extractor import (
    compute_file_hash,
    extract_text_and_stats,
    validate_extracted_text
)
from app.services.ai_service import (
    classify_document_with_ai,
    summarize_document_with_ai,
    OllamaConnectionError,
    OllamaTimeoutError,
    OllamaResponseError,
)
from typing import Optional
from pydantic import BaseModel
from app.services.report_service import archive_document_file, InvalidCategoryError
from app.services.db_service import save_document_record
from app.services.review_service import (
    evaluate_confidence,
    assert_ready_for_summarisation,
    set_status,
    approve_document,
    get_document, 
)
router = APIRouter() #obj

@router.post("/upload", status_code=status.HTTP_201_CREATED) #reciving the file from request HTTP
async def upload_document(file: UploadFile = File(...)):
   #recive+check+save the file:
    # check the file extension
    file_ext = Path(file.filename).suffix.lower() 
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "Invalid file type. Only PDF files are supported.", #if the extension not allowed,extension!=pdf
                "code": "INVALID_FILE_TYPE"
            }
        )

    # create identifier=save for file
    doc_id = f"doc_{uuid.uuid4().hex[:8]}"
    saved_filename = f"{doc_id}_{file.filename}" #file name constraction
    file_path = INBOX_DIR / saved_filename  #select path that file storage in folder INBOX_DIR

    # SAVE CONTENT OF FILE WITH CHECKING THE CAPACITY :
    try:
        with file_path.open("wb") as buffer: #destination file
            shutil.copyfileobj(file.file, buffer)  # resource file
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error": f"Failed to save file: {str(e)}",
                "code": "FILE_SAVE_ERROR"
            }
        )
    finally:
        file.file.close()

    # check capacity
    if file_path.stat().st_size > MAX_FILE_SIZE_BYTES:
        file_path.unlink()  # delete file immediatele if it exceeds the allowed size
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={
                "error": "File size exceeds the allowed limit.",
                "code": "FILE_TOO_LARGE"
            }
        )

    # return a success result in n8n
    return {
        "document_id": doc_id,
        "filename": file.filename,
        "status": "uploaded",
        "file_path": str(file_path),
        "message": "File uploaded and stored in inbox successfully"
    }
#2^nd endpoint : extract text

@router.post("/{doc_id}/extract")
async def extract_text(doc_id: str):
   
    # 1.Search for the file matching the identifier within the inbox folder
    matching_files = list(INBOX_DIR.glob(f"{doc_id}_*"))
    if not matching_files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": f"Document with ID '{doc_id}' not found in inbox storage.",
                "code": "DOCUMENT_NOT_FOUND"
            }
        )
    file_path = matching_files[0]
    file_hash = compute_file_hash(file_path) #Calculating the cryptographic digital fingerprint of a file's content

    # 3. extract text and state
    extraction_result = extract_text_and_stats(file_path)

    
    is_valid = validate_extracted_text(extraction_result["full_text"])
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "Document contains no readable text. It might be scanned or image-only. OCR is required.",
                "code": "NO_EXTRACTABLE_TEXT"
            }
        )

    #deliverable:
    return {
        "document_id": doc_id,
        "sha256_hash": file_hash,
        "pages_count": extraction_result["pages_count"],
        "characters_count": extraction_result["characters_count"],
        "text_preview": extraction_result["preview"],
        "status": "extracted"
    }
@router.post("/{doc_id}/classify")
async def classify_document(doc_id: str):
    """
    Classify a document using local Ollama LLM and apply Human-in-the-Loop review gate.
    """
    # 1. البحث عن الملف في مجلد inbox
    matching_files = list(INBOX_DIR.glob(f"doc_{doc_id}_*.pdf")) + list(INBOX_DIR.glob(f"{doc_id}_*.pdf")) + list(INBOX_DIR.glob(f"{doc_id}.pdf"))
    if not matching_files:
        raise HTTPException(
            status_code=404,
            detail={"error": f"Document '{doc_id}' not found in inbox.", "code": "DOC_NOT_FOUND"}
        )

    file_path = matching_files[0]

    # 2. استخراج النص للتحقق من قابليته للقراءة
    extracted = extract_text_and_stats(file_path)
    if not extracted["is_valid"] or not extracted["full_text"].strip():
        raise HTTPException(
            status_code=422,
            detail={"error": "Document contains insufficient readable text for AI classification.", "code": "UNPROCESSABLE_DOCUMENT"}
        )

    # 3. إرسال النص إلى نموذج Ollama
    try:
        ai_result = await classify_document_with_ai(extracted["full_text"])
    except OllamaConnectionError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": str(exc), "code": "AI_SERVICE_UNAVAILABLE"}
        )
    except OllamaTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail={"error": str(exc), "code": "AI_TIMEOUT"}
        )
    except OllamaResponseError as exc:
        raise HTTPException(
            status_code=500,
            detail={"error": str(exc), "code": "AI_PARSE_ERROR"}
        )

    # 4. تقييم نسبة الثقة عبر بوابة المراجعة البشرية (Human-in-the-Loop)
    review_record = evaluate_confidence(
        doc_id=doc_id,
        confidence=ai_result["confidence"],
        category=ai_result["category"],
        model_used=ai_result["model_used"],
    )

    # 5. إرجاع الرد النهائي المتوافق مع SHARED_VARIABLES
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
    # 1. التحقق من جاهزية الوثيقة واجتيازها لبوابة المراجعة
    try:
        assert_ready_for_summarisation(doc_id)
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=409,
            detail={"error": str(exc), "code": "REVIEW_GATE_VIOLATION"}
        )

    # 2. البحث عن الملف في مجلد inbox
    matching_files = list(INBOX_DIR.glob(f"doc_{doc_id}_*.pdf")) + list(INBOX_DIR.glob(f"{doc_id}_*.pdf")) + list(INBOX_DIR.glob(f"{doc_id}.pdf"))
    if not matching_files:
        raise HTTPException(
            status_code=404,
            detail={"error": f"Document '{doc_id}' not found in inbox.", "code": "DOC_NOT_FOUND"}
        )

    file_path = matching_files[0]

    # 3. استخراج النص
    extracted = extract_text_and_stats(file_path)
    if not extracted["is_valid"] or not extracted["full_text"].strip():
        raise HTTPException(
            status_code=422,
            detail={"error": "Document contains insufficient readable text for summarization.", "code": "UNPROCESSABLE_DOCUMENT"}
        )

    # 4. استدعاء Ollama للتلخيص واستخراج البيانات
    try:
        summary_result = await summarize_document_with_ai(extracted["full_text"])
    except OllamaConnectionError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": str(exc), "code": "AI_SERVICE_UNAVAILABLE"}
        )
    except OllamaTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail={"error": str(exc), "code": "AI_TIMEOUT"}
        )
    except OllamaResponseError as exc:
        raise HTTPException(
            status_code=500,
            detail={"error": str(exc), "code": "AI_PARSE_ERROR"}
        )

    # 5. تحديث حالة الوثيقة إلى ملخصة
    try:
        set_status(doc_id, "summarized")
    except KeyError:
        pass

    # 6. إرجاع الرد النهائي المتوافق مع SHARED_VARIABLES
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
    # 1. التحقق من الموافقة البشرية
    if not payload.approved:
        raise HTTPException(
            status_code=409,
            detail={
                "error": f"Document '{doc_id}' requires human approval before it can be stored.",
                "code": "DOCUMENT_NOT_APPROVED"
            }
        )

    # 2. البحث عن الملف في inbox
    matching_files = list(INBOX_DIR.glob(f"doc_{doc_id}_*.pdf")) + list(INBOX_DIR.glob(f"{doc_id}_*.pdf")) + list(INBOX_DIR.glob(f"{doc_id}.pdf"))
    if not matching_files:
        raise HTTPException(
            status_code=404,
            detail={"error": f"Document '{doc_id}' not found in inbox.", "code": "DOC_NOT_FOUND"}
        )

    file_path = matching_files[0]

    # 3. استخراج الإحصائيات والبصمة الرقمية للملف
    file_stats = extract_text_and_stats(file_path)
    file_hash = compute_file_hash(file_path)

    # 4. جلب التصنيف والبيانات (من الطلب أو من الذاكرة المسجلة)
    tracked_record = get_document(doc_id) or {}
    category = payload.category or tracked_record.get("category") or "other"
    confidence = payload.confidence if payload.confidence is not None else tracked_record.get("confidence", 0.0)

    # 5. أرشفة ونقل الملف فيزيائياً إلى storage/processed/{category}/
    try:
        final_path = archive_document_file(doc_id=doc_id, current_path=file_path, category=category)
    except InvalidCategoryError as exc:
        raise HTTPException(
            status_code=400,
            detail={"error": str(exc), "code": "INVALID_CATEGORY"}
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={"error": f"Failed to archive document: {exc}", "code": "ARCHIVE_FAILED"}
        )

    # 6. تجهيز السجل الكامل المتوافق مع SHARED_VARIABLES لحفظه في SQLite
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

    # 7. الحفظ في قاعدة بيانات SQLite
    database_id = save_document_record(full_record)

    # 8. تحديث الحالة في مراجع الوثائق
    try:
        set_status(doc_id, "stored")
    except KeyError:
        pass

    # 9. إرجاع الرد النهائي المتفق عليه
    return {
        "doc_id": doc_id,
        "database_id": database_id,
        "status": "stored",
        "final_path": str(final_path),
        "approved": True,
        "message": "Document successfully archived and stored in SQLite database."
    }