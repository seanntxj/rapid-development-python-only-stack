"""Browser UI: Jinja pages + /ui/api mounts of the API handlers, behind Basic auth from .env."""

from app.ui.pages import router
from app.ui.security import UIPrivacyMiddleware, ui_api_router

__all__ = ["router", "ui_api_router", "UIPrivacyMiddleware"]
