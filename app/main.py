from fastapi import FastAPI, Depends
from app.routers import documents
from app.dependencies import verify_api_key

app = FastAPI(
    title="AI Automation Agent API",
    description="Backend API for powered document processing,analysis,summarization, and workflow automation",
    version="1.0.0"
)

# general status
@app.get("/health", tags=["system Health"])
async def health_check():
    return {"status": "ok"}

# linked router doc +protection
app.include_router(
    documents.router,
    prefix="/documents",
    tags=["Documents"],
    dependencies=[Depends(verify_api_key)]
)