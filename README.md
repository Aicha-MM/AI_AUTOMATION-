# 🤖 AI Automation Agent — Project Documentation

> **University Academic Project | AI Engineering & Data Analysis | Year 3**
> Team of 4 Members — Project #8

---

## 📋 Table of Contents
1. [Team Roles](#team-roles)
2. [Project Structure](#project-structure)
3. [Environment Variables & Shared Conventions](#environment-variables)
4. [API Endpoints](#api-endpoints)
5. [Function Contracts Between Team](#function-contracts)
6. [How to Run the Project](#how-to-run)
7. [Update Log](#update-log)

---

## 👥 Team Roles

1. **Teammate 1** — FastAPI + Python Backend
   - Backend lead, API design, routing, and integration of all components

2. **Teammate 2** — n8n Automation
   - Building automation workflows and coordinating data flow between components

3. **Teammate 3** — Ollama (AI Models)
   - Running local language models, preparing classification and summarization functions

4. **Teammate 4** — PostgreSQL (Database)
   - Database schema design, preparing save and retrieval functions

---

## 📁 Project Structure

```text
AI_Automation_Agent/
│
├── README.md                  ← This file (shared documentation)
├── requirements.txt           ← Required libraries
├── .env                       ← Secret environment variables (never upload!)
├── .gitignore                 ← Files excluded from upload
│
└── app/
    ├── main.py                ← Main server entry point
    ├── config.py              ← General settings and variable reading
    ├── dependencies.py        ← Security system and API key validation
    │
    ├── routers/
    │   ├── __init__.py
    │   └── documents.py       ← Five API endpoints (Teammate 1)
    │
    ├── schemas/
    │   ├── __init__.py
    │   └── document.py        ← Data validation models
    │
    ├── services/
    │   ├── __init__.py
    │   ├── pdf_extractor.py   ← Text extraction service (Teammate 1)
    │   ├── ai_service.py      ← AI service (Teammate 3 - Ollama)
    │   └── db_service.py      ← Database service (Teammate 4 - PostgreSQL)
    │
    └── storage/
        ├── inbox/             ← Uploaded files (temporary)
        └── processed/         ← Processed files (permanent)
```

---

## ⚙️ Environment Variables & Shared Conventions

> **Important:** The `.env` file must NEVER be uploaded to the repository. Each member creates their own copy on their local machine.

### Required `.env` file content for all members:
```env
# ===== Security Settings =====
API_KEY=secret_api_key_123

# ===== AI Model Settings (Teammate 3 - Ollama) =====
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.1:8b

# ===== Database Settings (Teammate 4 - PostgreSQL) =====
DATABASE_PATH=./app/database/automation.db

# ===== Storage Settings =====
MAX_FILE_SIZE_MB=10
INBOX_DIR=app/storage/inbox
PROCESSED_DIR=app/storage/processed
```

---

## 🔗 API Endpoints

### Connection Info (for all team members):

| Item | Value |
|:-----|:------|
| Local Server URL | `http://127.0.0.1:8000` |
| Interactive Docs Page | `http://127.0.0.1:8000/docs` |
| Security Header Name | `X-API-Key` |
| API Key Value | `secret_api_key_123` |

---

### The Five Endpoints (especially for n8n teammate):

| # | Method | Endpoint | Function | Input | Key Outputs |
|:--|:-------|:---------|:---------|:------|:------------|
| 1 | `POST` | `/documents/upload` | Upload document file | PDF file | `document_id`, `filename`, `status` |
| 2 | `POST` | `/documents/{doc_id}/extract` | Extract text | `doc_id` in URL | `pages_count`, `characters_count`, `text_preview` |
| 3 | `POST` | `/documents/{doc_id}/classify` | Classify document | `doc_id` in URL | `category`, `confidence`, `requires_human_review` |
| 4 | `POST` | `/documents/{doc_id}/summarize` | Summarize & metadata | `doc_id` in URL | `title`, `authors`, `keywords`, `summary` |
| 5 | `POST` | `/documents/{doc_id}/store` | Final storage | `doc_id` + `approved` (boolean) | `final_path`, `database_id`, `status` |

### Health Check Endpoint (no API key required):
```text
GET /health
```

---

### Unified Error Response Format:
```json
{
  "error": "Description of the error",
  "code": "ERROR_CODE_HERE"
}
```

### HTTP Status Codes Reference:

| Code | Meaning | When It Occurs |
|:-----|:--------|:--------------|
| `200` | Success | Processing completed successfully |
| `400` | Bad Request | Invalid file or unsupported extension |
| `403` | Forbidden | Missing or incorrect API key |
| `404` | Not Found | Incorrect document ID |
| `409` | Conflict | Document needs human review before storing |
| `413` | Payload Too Large | File exceeds allowed limit (10 MB) |
| `422` | Unprocessable | Scanned document with no readable text |
| `503` | Service Unavailable | AI model server not responding |

---

## 📜 Function Contracts Between Team

### 🔵 For the Ollama Teammate (Teammate 3):
Please implement the following two functions in `app/services/ai_service.py`:

#### Function 1: Document Classification
```python
async def classify_document_with_ai(text: str) -> dict:
    """
    Input:  text (str) — extracted document text
    Required Output (dict):
    {
        "category": str,      # one of: educational_material / exams / research_paper / report / legal_document / administration / other
        "confidence": float,  # value between 0.0 and 1.0
        "model_used": str     # name of the model used
    }
    """
    pass  # ← Write your code here
```

#### Function 2: Document Summarization & Metadata Extraction
```python
async def summarize_document_with_ai(text: str) -> dict:
    """
    Input:  text (str) — extracted document text
    Required Output (dict):
    {
        "title": str,         # document title
        "authors": list,      # list of authors ["Name 1", "Name 2"]
        "date": str,          # date in format YYYY-MM-DD
        "keywords": list,     # list of keywords ["word1", "word2"]
        "summary": str        # full summary text
    }
    """
    pass  # ← Write your code here
```

---

### 🟢 For the PostgreSQL Teammate (Teammate 4):
Please implement the following two functions in `app/services/db_service.py`:

#### Function 1: Save Document Record
```python
def save_document_record(data: dict) -> int:
    """
    Input: dictionary containing:
    {
        "doc_id": str,
        "filename": str,
        "file_path": str,
        "sha256_hash": str,
        "category": str,
        "confidence": float,
        "title": str,
        "summary": str,
        "keywords": str,    # comma-separated text
        "status": str
    }
    Output: row ID in the database (int)
    """
    pass  # ← Write your code here
```

#### Function 2: Retrieve Document Record by ID
```python
def get_document_by_id(doc_id: str) -> dict:
    """
    Input:  doc_id (str) — document identifier
    Output: dictionary with all document data, or None if not found
    """
    pass  # ← Write your code here
```

---

## 🚀 How to Run the Project

### Prerequisites:
- Python 3.11 or newer
- A configured `.env` file on your local machine

### Steps:
```bash
# 1. Install all required libraries
pip install -r requirements.txt

# 2. Start the server
uvicorn app.main:app --reload

# 3. Open the interactive documentation in your browser
http://127.0.0.1:8000/docs
```

### Required libraries in `requirements.txt`:
```text
fastapi
uvicorn
python-multipart
pydantic
python-dotenv
pymupdf
httpx
```

---

## 📝 Update Log

| Date | Member | Update Description |
|:-----|:-------|:------------------|
| 2026-10-19 | Teammate 1 | Initial project setup: full FastAPI structure with 5 protected endpoints |
| | | |
| | | |

> **Instructions for all team members:** Whenever you make a significant change to your code, add a new row to this table with today's date, your name, and a brief description of what you changed.

---

*Last updated: October 2026*
