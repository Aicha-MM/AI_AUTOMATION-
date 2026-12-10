# 🤖 AI Automation Agent — Project Documentation

> **University Academic Project | AI Engineering & Data Analysis | Year 3**
> Team of 7 Members — Project #8

> A local system for processing academic and administrative PDF documents: reception, text extraction, classification, summarization, human review, and archiving.
> The backend is built with **FastAPI**, AI runs locally via **Ollama**, and workflow orchestration is handled by **n8n**.

---

## 📑 Table of Contents

1. [Project Overview](#1-project-overview)
2. [Team Roles](#2-team-roles)
3. [Features](#3-features)
4. [Project Structure](#4-project-structure)
5. [Backend Files Explained](#5-backend-files-explained)
6. [Processing Pipeline](#6-processing-pipeline)
7. [API Reference](#7-api-reference)
   - [Connection Info](#connection-info)
   - [The Five Core Endpoints](#the-five-core-endpoints)
   - [Error Response Format](#error-response-format)
   - [HTTP Status Codes](#http-status-codes)
8. [Function Contracts Between Team Members](#8-function-contracts-between-team-members)
9. [Database](#9-database)
10. [Environment Variables (.env)](#10-environment-variables-env)
11. [How to Run the Project](#11-how-to-run-the-project)
12. [n8n Integration](#12-n8n-integration)
13. [Security & Privacy](#13-security--privacy)
14. [Known Issues & Suggested Improvements](#14-known-issues--suggested-improvements)
15. [Reference Files](#15-reference-files)
16. [Update Log](#16-update-log)

---

## 1. Project Overview

Universities and administrative offices receive hundreds of PDF files every day: exams, lectures, and reports. Reading, classifying, summarizing, and archiving them by hand is slow, and files often get lost. Ready-made tools usually require an internet connection, a subscription, and sending documents to an outside party.

The project builds a "digital employee" that receives a file, then reads, classifies, summarizes, and archives it automatically — **locally and without internet** — and asks for human review when the AI confidence score drops below 70%.

---

## 2. Team Roles

### Team Members (from the presentation)
Aicha Maamri · Amna Benatallah · Assma Benmir · Firas Sader Eddine Degaa · Mebarka Guemmouda · Nour Elyakine Bekhaled · Sirin Malek Idir

### Core Responsibilities

| Area | Responsibility | Main Files |
|:-----|:---------------|:-----------|
| **1. Backend (FastAPI + Python)** | Backend lead, API design, routing, integration of all components | `app/main.py`, `app/routers/documents.py`, `app/config.py`, `app/dependencies.py` |
| **2. n8n Automation** | Building automation workflows and coordinating data flow between components | `Document pipeline (FastAPI v2).json` |
| **3. Ollama (AI Models)** | Running local language models, preparing classification and summarization functions | `app/services/ai_service.py` |
| **4. Database** | Database schema design, preparing save and retrieval functions | `app/services/db_service.py`, `app/database/` |
| **Text Extraction & Validation** | Text extraction, hashing, and quality checks | `app/services/pdf_extractor.py` |
| **Review & Reports** | Human-review gate logic, report generation, and archiving | `app/services/review_service.py`, `app/services/report_service.py` |

> **Note:** The project started with 4 teammates (as in the table above) and later grew to 7 members. The core responsibilities above were kept as originally defined.

---

## 3. Features

- ✅ Accepts PDF files up to **10 MB**.
- ✅ Extracts text, page count, and character count using **PyMuPDF**.
- ✅ Computes a **SHA-256** hash for every file.
- ✅ Classifies documents into **7 approved categories** with a confidence score (`confidence`).
- ✅ Extracts metadata: title, authors, date, keywords, and summary.
- ✅ **Human-in-the-Loop review gate**: if confidence is below `0.70`, the document waits for a human decision.
- ✅ Archives files into category folders and saves the record in the database.
- ✅ Generates a Markdown report for each document.
- ✅ Protects all endpoints (except `/health`) with an `X-API-Key` header.
- ✅ Runs fully locally with an Ollama model (default `qwen2.5:3b`).

---

## 4. Project Structure

```text
AI_Automation_Agent/
│
├── README.md                   ← This file (shared documentation)
├── requirements.txt            ← Required libraries
├── .env                        ← Secret environment variables (never upload!) — see Section 10
├── .gitignore                  ← Files excluded from upload (see Section 13)
├── SHARED_VARIABLES.md         ← Shared variables dictionary and team contracts
│
└── app/                        ← Application code
    ├── __init__.py             ← Makes app a Python package
    ├── main.py                 ← Main server entry point: creates FastAPI, registers router and /health
    ├── config.py               ← Settings, constants, and variable reading
    ├── dependencies.py         ← Security system and API key validation (X-API-Key)
    │
    ├── routers/                ← HTTP layer (endpoints)
    │   ├── __init__.py
    │   └── documents.py        ← All /documents routes (7 routes)
    │
    ├── schemas/                ← Data validation models (Pydantic)
    │   ├── __init__.py
    │   └── document.py         ← ⚠️ Listed in the original plan, not present in the current code
    │                             (the DocumentStoreRequest model currently lives inside documents.py)
    │
    ├── services/               ← Business logic
    │   ├── __init__.py
    │   ├── pdf_extractor.py    ← SHA-256 + text extraction + quality validation
    │   ├── ai_service.py       ← Ollama integration: classification & summarization + output validation
    │   ├── review_service.py   ← Confidence logic, status transitions, approve/reject
    │   ├── report_service.py   ← Markdown report building and file archiving
    │   └── db_service.py       ← Database layer (SQLite by default, PostgreSQL optional)
    │
    ├── database/
    │   └── automation.db       ← Default SQLite database (created automatically)
    │
    └── storage/                ← Created automatically on startup
        ├── inbox/              ← Uploaded files waiting for processing (doc_<id>_<name>.pdf)
        └── processed/          ← Archived files, organized by category
            ├── exams/
            ├── research_paper/
            ├── other/
            └── ...
```

> **Note:** The `env/` folder (Windows Python virtual environment), `.git/`, and `__pycache__/` are not part of the repository and are excluded from this map.

---

## 5. Backend Files Explained

### `app/main.py`
The application entry point. It creates a `FastAPI` object named **AI Automation Agent API**, version `1.0.0`, and adds:
- An open `GET /health` endpoint to check server status (no API key required).
- The `documents` router under the `/documents` prefix, protected by `verify_api_key`.

### `app/config.py`
The single source of truth for settings and constants:
- **Security:** the `X-API-Key` header name and the API key.
- **Storage:** `INBOX_DIR` and `PROCESSED_DIR`, created automatically if missing.
- **Database:** `DATABASE_PATH` and `DATABASE_URL`.
- **Limits:** `MAX_FILE_SIZE_MB = 10`, and only `.pdf` is allowed.
- **Ollama:** base URL, model name, and timeout.
- **Confidence:** `CONFIDENCE_THRESHOLD = 0.70`.
- **Categories:** `VALID_CATEGORIES`, containing the seven approved categories.

### `app/dependencies.py`
Contains `verify_api_key`, which reads the `X-API-Key` header and compares it to the stored key. On failure it returns `403` with the code `AUTH_FAILED`.

### `app/routers/documents.py`
Contains all document endpoints (Section 7). It connects the different services and keeps little complex logic itself. Helper functions include:
- `_find_inbox_file(doc_id)`: finds the file in the inbox by its ID.
- `_normalise_category(value)`: normalizes the category format.
- `DocumentStoreRequest`: the request model for the store endpoint.

### `app/services/pdf_extractor.py`
- `compute_file_hash(file_path)`: computes the SHA-256 fingerprint of the file.
- `extract_text_and_stats(file_path)`: extracts text, page count, and character count using PyMuPDF.
- `validate_extracted_text(text, min_chars=50)`: checks that there is enough text, i.e. the file is not a scanned image with no readable text.

### `app/services/ai_service.py`
The communication layer with **Ollama** through its REST API (`/api/generate`):
- `classify_document_with_ai(text)`: sends the first **3000 characters** for classification and returns the category, confidence, and related fields.
- `summarize_document_with_ai(text)`: sends up to **6000 characters** for summarization and metadata extraction.
- Custom exceptions: `OllamaConnectionError`, `OllamaTimeoutError`, `OllamaResponseError`.
- Validates model output before returning it: `_validate_category`, `_validate_confidence`, `_validate_date`, `_validate_string_list`, and extracts JSON from the raw reply with `_extract_json_from_response`.

### `app/services/review_service.py`
Handles **human review and status management**:
- `init_document`, `get_document`, `set_status`: track the status of each document.
- `evaluate_confidence(...)`: if confidence is `< 0.70` the status becomes `awaiting_review`, otherwise `classified`.
- `approve_document` and `reject_document`: the reviewer's decision.
- `assert_ready_for_summarisation` and `assert_ready_for_storage`: guards that prevent moving to a stage that is not ready.

### `app/services/report_service.py`
- `build_document_report(doc_data)`: builds a formatted Markdown report for the document.
- `archive_document_file(...)`: moves the file from `inbox` to `processed/<category>/`. Raises `InvalidCategoryError` or `ArchiveError` on failure.

### `app/services/db_service.py`
The database layer:
- **SQLite** (default): a `documents` table with an index on `doc_id`.
- **PostgreSQL** (optional): enabled when `DATABASE_URL` starts with `postgresql://` or `postgres://`. It has a richer schema: `categories`, `documents`, `document_pages`, and `document_analysis` tables.
- Main functions: `init_db`, `save_document_record`, `get_document_by_id`, `get_document_by_database_id`, `list_documents`.

### `app/database/automation.db`
The actual SQLite database file present in the uploaded copy, containing two records. **Do not upload it to GitHub** (see Section 13).

### `requirements.txt`
Main dependencies:

| Library | Purpose |
|:--------|:--------|
| `fastapi`, `starlette`, `uvicorn` | Web framework and server |
| `pydantic`, `pydantic_core` | Data validation and models |
| `pymupdf` | Reading PDF files and extracting text |
| `httpx` | Asynchronous communication with Ollama |
| `python-multipart` | Receiving `multipart/form-data` files |
| `python-dotenv` | Reading the `.env` file |
| `psycopg2-binary` | Connecting to PostgreSQL |
| `PyYAML`, `watchfiles`, `websockets`, `httptools` | Additional uvicorn support |

### `SHARED_VARIABLES.md`
The official document that standardizes variable names and types between team members (extraction, AI, and database). It contains the dictionaries, required fields, and enum values. Details in Section 15.

---

## 6. Processing Pipeline

```text
 PDF
  │
  ▼
[1] Upload      ── Validate extension and size, save to inbox, create doc_id
  │               status: uploaded
  ▼
[2] Extract     ── SHA-256 + text extraction (PyMuPDF) + quality check
  │               status: extracted
  ▼
[3] Classify    ── Ollama assigns one of 7 categories and a confidence score
  │               status: classified  or  awaiting_review (if < 0.70)
  ▼
  ├── confidence < 0.70 ──► [Human review] approve / reject
  │                          reject ──► status: rejected (stop)
  ▼
[4] Summarize   ── Ollama extracts title, authors, date, keywords, and summary
  │               status: summarized
  ▼
[5] Store       ── Archive file in processed/<category>/ + save record in DB
  │               status: stored   (requires approved=true, otherwise 409)
  ▼
[6] Report      ── Generate Markdown report for the document
```

### Status Lifecycle (`status`)

| Status | Meaning |
|:-------|:--------|
| `uploaded` | File uploaded to the inbox |
| `extracted` | Text extracted and quality checked |
| `classified` | Classified, and confidence accepted (≥ 0.70) or approved by a human |
| `awaiting_review` | Low confidence, waiting for a human decision |
| `summarized` | Summary and metadata extracted |
| `stored` | Archived and record saved in the database |
| `rejected` | Rejected by the reviewer; not summarized or stored |

---

## 7. API Reference

### Connection Info

| Item | Value |
|:-----|:------|
| Local Server URL | `http://127.0.0.1:8000` |
| Interactive Docs (Swagger) | `http://127.0.0.1:8000/docs` |
| Security Header Name | `X-API-Key` |
| Default API Key | `secret_api_key_123` ⚠️ change it in production |

**Authentication:** every route under `/documents` requires this header:
```http
X-API-Key: <your-key>
```

### The Five Core Endpoints

| # | Method | Endpoint | Function | Input | Key Outputs (per original plan) | Protected |
|:--|:-------|:---------|:---------|:------|:--------------------------------|:----------|
| 1 | `POST` | `/documents/upload` | Upload PDF file | PDF file (`multipart`, field `file`) | `document_id`, `filename`, `status` | 🔑 |
| 2 | `POST` | `/documents/{doc_id}/extract` | Extract text | `doc_id` in URL | `pages_count`, `characters_count`, `text_preview` | 🔑 |
| 3 | `POST` | `/documents/{doc_id}/classify` | Classify document | `doc_id` in URL | `category`, `confidence`, `requires_human_review` | 🔑 |
| 4 | `POST` | `/documents/{doc_id}/summarize` | Summarize & metadata | `doc_id` in URL | `title`, `authors`, `keywords`, `summary` | 🔑 |
| 5 | `POST` | `/documents/{doc_id}/store` | Final storage | `doc_id` + `approved` (boolean) | `final_path`, `database_id`, `status` | 🔑 |

**Additional routes in the current implementation:**

| Method | Endpoint | Function | Protected |
|:-------|:---------|:---------|:----------|
| `POST` | `/documents/{doc_id}/approve` | Human approval of a low-confidence classification (moves `awaiting_review` to `classified`) | 🔑 |
| `GET` | `/documents/{doc_id}/report` | Markdown report for the document | 🔑 |
| `GET` | `/health` | Server health check, returns `{"status": "ok"}` | Open |

### Error Response Format

**Format proposed in the original plan:**
```json
{
  "error": "Description of the error",
  "code": "ERROR_CODE_HERE"
}
```

**Actual format in the current implementation:** wrapped in a `detail` key, as FastAPI does:
```json
{
  "detail": {
    "error": "Invalid or missing API Key",
    "code": "AUTH_FAILED"
  }
}
```

> ⚠️ When handling errors from n8n or any other client, read the `detail` field, not the root object.

### HTTP Status Codes

| Code | Meaning | Error codes used with it |
|:-----|:--------|:-------------------------|
| `200` | Success | — |
| `201` | Resource created (successful upload) | — |
| `400` | Bad request | `INVALID_FILE_TYPE` (not a PDF), `INVALID_CATEGORY` |
| `403` | Forbidden: missing or incorrect API key | `AUTH_FAILED` |
| `404` | Document not found | `DOCUMENT_NOT_FOUND`, `DOC_NOT_FOUND`, `DOC_NOT_TRACKED` |
| `409` | Conflict: requires human review or approval before storing | `DOCUMENT_NOT_APPROVED`, `REVIEW_GATE_VIOLATION` |
| `413` | File exceeds the allowed limit (10 MB) | `FILE_TOO_LARGE` |
| `422` | File has no readable text (e.g. scanned image) | `NO_EXTRACTABLE_TEXT`, `UNPROCESSABLE_DOCUMENT` |
| `500` | Internal error | `FILE_SAVE_ERROR`, `AI_PARSE_ERROR`, `ARCHIVE_FAILED`, `DB_SAVE_FAILED` |
| `503` | Ollama server not available | `AI_SERVICE_UNAVAILABLE` |
| `504` | Ollama response timed out | `AI_TIMEOUT` |

---

## 8. Function Contracts Between Team Members

> These contracts were written at the start of the project so each member could work independently. The current implementation lives in the files below under the same function names.

### 🔵 Ollama Contracts (`app/services/ai_service.py`)

**Function 1: Document Classification**
```python
async def classify_document_with_ai(text: str) -> dict:
    """
    Input:  text (str) — extracted document text
    Output (dict):
    {
        "category": str,      # one of: educational_material / exams / research_paper / report / legal_document / administration / other
        "confidence": float,  # value between 0.0 and 1.0
        "model_used": str     # name of the model used
    }
    """
```

**Function 2: Document Summarization & Metadata Extraction**
```python
async def summarize_document_with_ai(text: str) -> dict:
    """
    Input:  text (str) — extracted document text
    Output (dict):
    {
        "title": str,         # document title
        "authors": list,      # list of authors ["Name 1", "Name 2"]
        "date": str,          # date in format YYYY-MM-DD
        "keywords": list,     # list of keywords ["word1", "word2"]
        "summary": str        # full summary text
    }
    """
```

### 🟢 Database Contracts (`app/services/db_service.py`)

**Function 1: Save Document Record**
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
        "keywords": str,    # comma-separated text (original plan)
        "status": str
    }
    Output: row ID in the database (int)
    """
```

**Function 2: Retrieve Document Record by ID**
```python
def get_document_by_id(doc_id: str) -> dict:
    """
    Input:  doc_id (str) — document identifier
    Output: dictionary with all document data, or None if not found
    """
```

> ⚠️ **Differences between the original contract and the current implementation:**
> - `keywords` is now a `list[str]` stored as JSON text, not a comma-separated string.
> - Records now include extra fields such as `final_path`, `approved`, `requires_human_review`, `pages_count`, and `characters_count`.
> - `save_document_record` accepts `document_id` as an alternative to `doc_id`.

---

## 9. Database

### A) SQLite (Default)

`documents` table:

| Column | Type | Description |
|:-------|:-----|:------------|
| `database_id` | INTEGER (PK) | Auto-increment row ID |
| `doc_id` | TEXT (UNIQUE) | Document identifier in the system |
| `filename` | TEXT | Original file name |
| `sha256_hash` | TEXT | File fingerprint |
| `pages_count` / `characters_count` | INTEGER | Page and character counts |
| `category` | TEXT | One of the seven categories |
| `confidence` | REAL | Confidence score (0.0 – 1.0) |
| `title` | TEXT | Title |
| `authors` / `keywords` | TEXT (JSON) | Lists stored as JSON text |
| `date` | TEXT | Date (default `unknown`) |
| `summary` | TEXT | Summary |
| `status` | TEXT | Status (default `stored`) |
| `requires_human_review` / `approved` | INTEGER | Boolean values 0/1 |
| `final_path` | TEXT | Path of the archived file |
| `created_at` / `updated_at` | TEXT | Creation and update timestamps |

### B) PostgreSQL (Optional)

Enabled via `DATABASE_URL`. The schema consists of:
- `categories`: the categories (`id`, `name`).
- `documents`: file data (`sha256` unique, `file_path`, `file_size`, `page_count`, `status`, `category_id`, `confidence`, `error_message`).
- `document_pages`: the text of each page separately.
- `document_analysis`: summary, title, authors, date, and keywords, with `metadata` as JSONB and the model name used.

---

## 10. Environment Variables (`.env`)

> **Important:** the `.env` file must **never** be uploaded to the repository. Each member creates their own copy on their local machine.

Variables are read from the `.env` file in the project root or from the system environment.

| Variable | Default | Description |
|:---------|:--------|:------------|
| `API_KEY` | `secret_api_key_123` | Security key. **Change it in production** |
| `DATABASE_PATH` | `./app/database/automation.db` | SQLite file path |
| `DATABASE_URL` | empty | PostgreSQL connection string. When set, it is used instead of SQLite |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server address |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Model name |
| `OLLAMA_TIMEOUT` | `120` | Ollama response timeout in seconds |

**Storage settings from the original plan** (`MAX_FILE_SIZE_MB`, `INBOX_DIR`, `PROCESSED_DIR`): in the current implementation they are constants inside `config.py`, not read from `.env`:
- `MAX_FILE_SIZE_MB = 10`
- `INBOX_DIR = app/storage/inbox`
- `PROCESSED_DIR = app/storage/processed`
- `ALLOWED_EXTENSIONS = {".pdf"}`
- `CONFIDENCE_THRESHOLD = 0.70`

**Example `.env` file:**
```env
# ===== Security Settings =====
API_KEY=put_a_strong_key_here

# ===== AI Model Settings (Ollama) =====
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_TIMEOUT=120

# ===== Database Settings =====
DATABASE_PATH=./app/database/automation.db
# DATABASE_URL=postgresql://user:password@localhost:5432/automation
```

---

## 11. How to Run the Project

### Prerequisites
- Python **3.11** or newer (`__pycache__` files suggest an earlier run on Python 3.14).
- A configured `.env` file on your local machine.
- [Ollama](https://ollama.com) installed and running locally.
- (Optional) PostgreSQL, and n8n for orchestration.

### Steps

```bash
# 1) Create and activate a virtual environment (recommended)
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux / macOS:
source venv/bin/activate

# 2) Install all required libraries
pip install -r requirements.txt

# 3) Download the model and start Ollama
ollama pull qwen2.5:3b
ollama serve

# 4) Start the server (from the project root)
uvicorn app.main:app --reload

# 5) Open the interactive documentation in your browser
#    http://127.0.0.1:8000/docs
```

After starting:
- Health check: `http://127.0.0.1:8000/health`
- Interactive docs: `http://127.0.0.1:8000/docs` (click **Authorize** and enter `X-API-Key`)

### Quick Example with curl

```bash
# Upload a file
curl -X POST "http://127.0.0.1:8000/documents/upload" \
  -H "X-API-Key: secret_api_key_123" \
  -F "file=@exam_2026.pdf"

# Then run the steps in order using the returned doc_id
curl -X POST "http://127.0.0.1:8000/documents/<doc_id>/extract"   -H "X-API-Key: secret_api_key_123"
curl -X POST "http://127.0.0.1:8000/documents/<doc_id>/classify"  -H "X-API-Key: secret_api_key_123"
curl -X POST "http://127.0.0.1:8000/documents/<doc_id>/summarize" -H "X-API-Key: secret_api_key_123"
curl -X POST "http://127.0.0.1:8000/documents/<doc_id>/store" \
  -H "X-API-Key: secret_api_key_123" -H "Content-Type: application/json" \
  -d '{"approved": true}'
```

### Minimum Libraries (original plan)
```text
fastapi
uvicorn
python-multipart
pydantic
python-dotenv
pymupdf
httpx
```
> The full, version-pinned list is in `requirements.txt` (see Section 5).

---

## 12. n8n Integration

The workflow file **`Document pipeline (FastAPI v2).json`** connects the steps in n8n:

1. **Trigger** (manual) → **Config**: sets `api_base`, `api_key`, and `file_path`.
2. **Read PDF** reads the file from disk, then **Is PDF?** checks the extension.
3. **Upload → Extract → Classify**: HTTP calls to the backend.
4. **Needs review?**: if `requires_human_review = true`, a form is sent through **Wait for human approval**, then:
   - **Approve** calls `/approve` and continues to summarization.
   - **Rejected** ends the flow without summarizing or storing.
5. **Summarize → Store → Report → Final result**.
6. Any error goes to **Processing failed**.

> ⚠️ The JSON file currently stores `api_base` and `api_key` as plain text values, and uses `host.docker.internal:8000` because n8n runs inside Docker. See Section 13.

---

## 13. Security & Privacy

> 🚨 **Important warning before uploading the project to GitHub (especially if the repository will be public):**

1. **The `app/storage/` folder contains real documents** (exams, certificates, personal and administrative files). It must not be pushed to a public repository.
2. **The `automation.db` file** contains real data and local paths (such as `C:\Users\...`). It must be excluded.
3. **The `.env` file** must never be uploaded; it holds the secret keys.
4. **The default `API_KEY`** `secret_api_key_123` is hard-coded in `config.py` and in the n8n file. Move it to `.env` and change it.
5. **The `env/` and `__pycache__/` folders** must not be uploaded.

**Suggested `.gitignore`:**
```gitignore
# Environments and temporary files
env/
venv/
__pycache__/
*.pyc
.env

# Sensitive data
app/storage/
app/database/*.db
*.db

# Internal documents
SHARED_VARIABLES.md
```

If these files were already committed to Git, adding them to `.gitignore` is not enough. They must be removed from the Git history as well before the repository is made public.

---

## 14. Known Issues & Suggested Improvements

| # | Issue | Impact | Suggestion |
|:--|:------|:-------|:-----------|
| 1 | `requirements.txt` is saved in **UTF-16** encoding | Some tools may fail to read it | Convert it to UTF-8 |
| 2 | `.gitignore` only contains `/SHARED_VARIABLES.md` | Sensitive data and temporary files could be uploaded | Use the list in Section 13 |
| 3 | API key hard-coded in code and in n8n | Security weakness | Move it to `.env` and change it |
| 4 | No duplicate-file check | The same document may be stored more than once | Check `sha256_hash` before saving |
| 5 | PostgreSQL implementation exists in code, but the presentation describes it as future work | Documentation mismatch | Update the presentation or this document |
| 6 | Status values in `SHARED_VARIABLES.md` omit `awaiting_review` and `rejected`, which the code uses | Contract and implementation mismatch | Update the dictionary |
| 7 | Two versions of `SHARED_VARIABLES.md` exist (one in the zip, one uploaded separately with a different size) | Possible conflicts | Keep one approved version |
| 8 | `final_path` in the database is absolute and tied to a Windows machine | Will not work on another machine | Store relative paths |
| 9 | Review state is probably kept in memory by `review_service` | Lost when the server restarts | Move it to the database |
| 10 | SQLite is the default and there are no migrations | Harder to evolve the schema later | Add Alembic when needed |
| 11 | No automated tests | Risk when making changes | Add `pytest` tests for the endpoints |
| 12 | `schemas/` folder is in the plan but missing from the current code | Mismatch between plan and implementation | Create it or remove it from the plan |
| 13 | Actual error format is inside `detail`, while the plan puts it at the root | Can confuse clients | Standardize the format in the contract |
| 14 | Storage settings from the plan (`INBOX_DIR`, `PROCESSED_DIR`, `MAX_FILE_SIZE_MB`) are constants, not `.env` values | Cannot change them without editing code | Move them to `.env` if needed |

### Roadmap (from the presentation)
- **Now:** classification and summarization of text-based PDFs, archiving, 70% confidence threshold, SQLite, `X-API-Key` authentication.
- **Soon:** OCR for scanned documents, duplicate prevention, Markdown reports and n8n notifications, a Streamlit human-approval interface.
- **Later:** semantic search with RAG + FAISS, PostgreSQL and a larger model, user roles, and an AI agent with tool calling.

---

## 15. Reference Files

| File | Content | Location |
|:-----|:--------|:---------|
| `SHARED_VARIABLES.md` | Variables dictionary, fields, allowed values, unified record structure | Project root |
| `Document pipeline (FastAPI v2).json` | Complete n8n workflow from upload to report | Standalone file |
| `Project Overview Presentation.pdf` | Project presentation (idea, methodology, tools, plan) | Standalone file |

### The Seven Approved Categories (`category`)

| Value | Description |
|:------|:------------|
| `educational_material` | Educational materials and course content |
| `exams` | Exams and tests |
| `research_paper` | Scientific papers and research |
| `report` | Reports |
| `legal_document` | Legal and guideline documents |
| `administration` | Administrative correspondence |
| `other` | Other miscellaneous documents |

---

## 16. Update Log

> **Instructions for all team members:** whenever you make a significant change to the code, add a new row to this table with today's date, your name, and a brief description of what you changed.

| Date | Member | Update Description |
|:-----|:-------|:-------------------|
| 2026-10-19 | Teammate 1 (Backend) | Initial project setup: full FastAPI structure with 5 protected endpoints |
| 2026-12-10 | — | Full README rewrite: added table of contents, detailed file map, service explanations, processing pipeline, error codes, and security section |
| | | |
| | | |

---

*Last updated: December 2026*
