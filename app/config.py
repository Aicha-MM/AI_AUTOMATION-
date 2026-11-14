import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent #path principle of project select directly

# configuration security:check it automatic
API_KEY_NAME = "X-API-Key"
API_KEY = os.getenv("API_KEY", "secret_api_key_123") #"secret_api_key_123" is default value

# path storage files
STORAGE_DIR = BASE_DIR / "app" / "storage"
INBOX_DIR = STORAGE_DIR / "inbox"
PROCESSED_DIR = STORAGE_DIR / "processed"

# craete automaticly folder of project if not exist
INBOX_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

# capacity of file choosing 10MB in begning
MAX_FILE_SIZE_MB = 10
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

# allow temporary just .pdf
ALLOWED_EXTENSIONS = {".pdf"}