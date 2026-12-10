import os
from pathlib import Path
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# المسار الرئيسي للمشروع (الجذر)
BASE_DIR = Path(__file__).resolve().parent.parent

# إعدادات الحماية والـ API Key
API_KEY_NAME = "X-API-Key"
API_KEY = os.getenv("API_KEY", "secret_api_key_123")

# مسارات التخزين
STORAGE_DIR = BASE_DIR / "app" / "storage"
INBOX_DIR = STORAGE_DIR / "inbox"
PROCESSED_DIR = STORAGE_DIR / "processed"

# مسار قاعدة البيانات
DATABASE_DIR = BASE_DIR / "app" / "database"
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(DATABASE_DIR / "automation.db")))
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# إنشاء المجلدات تلقائياً إذا لم تكن موجودة
INBOX_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_DIR.mkdir(parents=True, exist_ok=True)

# القيود المفروضة على الملفات
MAX_FILE_SIZE_MB = 10
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf"}

# إعدادات نموذج الذكاء الاصطناعي (Ollama)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_TIMEOUT_SECONDS = float(os.getenv("OLLAMA_TIMEOUT", "120"))

# عتبة الثقة لبوابة المراجعة البشرية (Human-in-the-Loop)
CONFIDENCE_THRESHOLD = 0.70

# التصنيفات السبعة المعتمدة رسمياً (المصدر الوحيد للحقيقة)
VALID_CATEGORIES = {
    "educational_material",
    "exams",
    "research_paper",
    "report",
    "legal_document",
    "administration",
    "other",
}