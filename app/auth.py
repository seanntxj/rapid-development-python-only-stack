"""Master API-key auth for /api/*. The UI has its own Basic auth in `app/ui/security.py`."""

import secrets

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader

from app.config import AppSettings

api_key_header = APIKeyHeader(name="X-API-Key", description="API_KEY from .env.", auto_error=False)


async def authenticate(settings: AppSettings, key: str | None = Depends(api_key_header)):
    expected = settings.api_key.get_secret_value()
    if key is None or not secrets.compare_digest(key.encode(), expected.encode()):
        raise HTTPException(401, "Invalid API key.")


protected = [Depends(authenticate)]
