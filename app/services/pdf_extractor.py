import hashlib
import fitz
from pathlib import Path

"""
1^st : Calculating the cryptographic digital fingerprint of a file's contentto prevent redundant processing of the same document.
"""
def compute_file_hash(file_path: Path) -> str:
   
    #1. Create an encryption object
    hasher = hashlib.sha256()

    # 2.Open the file in binary byte-reading mode
    with open(file_path, "rb") as f:
    # 3. Reading the file in small chunks (64 KB per chunk) to save memory
        while chunk := f.read(65536):
            hasher.update(chunk)

    return hasher.hexdigest()
""" 2^nd :Deconstructing document pages, extracting text, and calculating the number of pages, characters, and the sample."""
def extract_text_and_stats(file_path: Path) -> dict:

    # 1.Verifying the actual existence of the file on the disk
    if not file_path.exists():
        raise FileNotFoundError(f"File not found at path: {file_path}")

    full_text_parts = []
    pages_list = []

    # 2. Open the document using the fast 'fitz' engine, with automatic closure guaranteed
    with fitz.open(file_path) as doc:
        pages_count = len(doc)

        # 3. through each page and extract its text.
        for page_index in range(pages_count):
            page = doc[page_index]
            page_text = page.get_text("text")  # extract the text
            cleaned_page = page_text.strip() if page_text else ""
            if cleaned_page:
                full_text_parts.append(cleaned_page)
            pages_list.append({
                "page_number": page_index + 1,
                "text": cleaned_page,
            })

    # 4. Consolidating all page texts into a single, unified text
    full_text = "\n\n".join(full_text_parts)
    characters_count = len(full_text)

    preview = full_text[:250].strip() if characters_count > 0 else ""
    is_valid = validate_extracted_text(full_text)
    return {
        "full_text": full_text,
        "pages_count": pages_count,
        "characters_count": characters_count,
        "preview": preview,
        "is_valid": is_valid,
        "pages": pages_list,
    }
"""3rd:validate extract text like check is not only photos"""
def validate_extracted_text(text: str, min_chars: int = 50) -> bool:
   
    # 1. if text is not exist 
    if not text:
        return False
    # 2. cleaned from spaces 
    cleaned_text = text.strip()
    
    return len(cleaned_text) >= min_chars