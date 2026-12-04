from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from openai import AsyncOpenAI
from sqlalchemy import create_engine

from app.auth import protected
from app.config import get_settings
from app.db import Base
from app.items.api import router as items_router
from app.ui import UIPrivacyMiddleware, ui_api_router
from app.ui import router as ui_router

# Add every feature router here once: it is served under /api (X-API-Key) and /ui/api (UI login).
FEATURE_ROUTERS = [items_router]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.title = settings.app_name  # set here, not at import, so importing the app needs no .env
    engine = create_engine(settings.database_url)
    app.state.engine = engine
    try:
        # shortcut: create_all only adds missing tables; switch to Alembic once columns change.
        Base.metadata.create_all(engine)
        async with AsyncOpenAI(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key.get_secret_value(),
            timeout=settings.llm_timeout_seconds,
            max_retries=0,
        ) as client:
            app.state.llm = client
            yield
    finally:
        engine.dispose()


class BodyLimitMiddleware:
    """Bound streamed request bodies before anything parses them."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        total = 0
        limit = get_settings().max_request_mb * 1024 * 1024

        async def limited_receive():
            nonlocal total
            message = await receive()
            total += len(message.get("body", b""))
            if total > limit:
                raise HTTPException(413, "Request body exceeds the configured size limit.")
            return message

        await self.app(scope, limited_receive, send)


app = FastAPI(
    version="0.1.0",
    description="Click **Authorize** and enter `API_KEY` from `.env`. `/health` needs no key.",
    lifespan=lifespan,
)
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(UIPrivacyMiddleware)

api = APIRouter(prefix="/api", dependencies=protected)
for feature in FEATURE_ROUTERS:
    api.include_router(feature)
    ui_api_router.include_router(feature)
app.include_router(api)
app.include_router(ui_api_router)
app.include_router(ui_router)


@app.exception_handler(RequestValidationError)
async def validation_error(_request, exc: RequestValidationError):
    # FastAPI's default echoes input values back, which can contain private data.
    return JSONResponse(
        status_code=422,
        content={"detail": [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]},
    )


@app.get("/", include_in_schema=False)
async def home():
    return RedirectResponse("/ui/items", status_code=303)


@app.get("/health")
async def health():
    """Liveness only; does not call the LLM."""
    return {"status": "ok"}
