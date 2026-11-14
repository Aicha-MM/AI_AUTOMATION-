from fastapi import Security, HTTPException, status
from fastapi.security import APIKeyHeader
from app.config import API_KEY, API_KEY_NAME


api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)  #create key reader

async def verify_api_key(api_key: str = Security(api_key_header)): #funct verfication
   # check of key coming from header
    if not api_key or api_key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "Invalid or missing API Key",
                "code": "AUTH_FAILED"
            }
        )
    return api_key