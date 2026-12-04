"""Jinja pages. Pages only render; all writes go through /ui/api/* (the same handlers as /api/*)."""

from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.db import DB
from app.items.api import list_items
from app.ui.security import protected_router

UI_DIR = Path(__file__).resolve().parent
MEDIA_TYPES = {".css": "text/css", ".js": "text/javascript"}

templates = Jinja2Templates(directory=UI_DIR / "templates")
templates.env.globals["app_name"] = lambda: get_settings().app_name

router = protected_router()


@router.get("/assets/{name}")
async def asset(name: str):
    path = UI_DIR / "static" / name
    if not path.is_file() or path.suffix not in MEDIA_TYPES:
        raise HTTPException(404, "Asset not found.")
    return FileResponse(path, media_type=MEDIA_TYPES[path.suffix])


@router.get("/items")
def items_page(request: Request, db: DB):
    return templates.TemplateResponse(request, "items.html", {"items": list_items(db)})
