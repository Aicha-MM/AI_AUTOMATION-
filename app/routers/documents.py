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
   #3rd endpoint:classification categories
    # استجابة نموذجية مؤقتة لمحاكاة قرار الذكاء الاصطناعي
    return {
        "document_id": doc_id,
        "category": "exams",
        "confidence": 0.95,
        "model_used": "llama3.1:8b",
        "status": "classified",
        "requires_human_review": False
    }
@router.post("/{doc_id}/summarize")
async def summarize_document(doc_id: str):
   #4th endpoint : summrizing and meta data extraction
    # استجابة نموذجية مؤقتة لما سيولده الذكاء الاصطناعي لاحقاً for n8n
    return {
        "document_id": doc_id,
        "title": "Introduction to Artificial Intelligence and Machine Learning",
        "authors": ["Dr. Smith", "Dr. Alan"],
        "date": "2026-05-12",
        "keywords": ["AI", "Neural Networks", "FastAPI", "Automation"],
        "summary": "This document provides a comprehensive overview of AI workflows, document classification pipelines, and local LLM deployment strategies in academic environments.",
        "status": "summarized"
    }
@router.post("/{doc_id}/store")
async def store_document(doc_id: str, approved: bool = True):
    
    #5th endpoint: storage data in database and archive the file in final folder
    # In the event that the document requires human review and has not been approved
    if not approved: 
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "Document classification requires human review before storing.",
                "code": "REVIEW_REQUIRED"
            }
        )

    
    return {
        "document_id": doc_id,
        "database_id": 1,
        "final_path": f"storage/processed/exams/{doc_id}.pdf",
        "category": "exams",
        "status": "stored",
        "message": "Document record saved to database and file archived successfully"
    }