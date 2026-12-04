"""UI login (HTTP Basic, UI_USERNAME/UI_PASSWORD) and same-origin checks for UI API calls."""

import secrets
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from starlette.datastructures import MutableHeaders

from app.config import AppSettings

basic = HTTPBasic(auto_error=False)


class UIPrivacyMiddleware:
    """Never let browsers or proxies cache UI responses, including errors."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not (scope["path"] == "/ui" or scope["path"].startswith("/ui/")):
            return await self.app(scope, receive, send)

        async def private_send(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "private, no-store"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        await self.app(scope, receive, private_send)


async def authenticate_ui(settings: AppSettings, credentials: HTTPBasicCredentials | None = Depends(basic)):
    username = credentials.username.encode() if credentials else b""
    password = credentials.password.encode() if credentials else b""
    valid_username = secrets.compare_digest(username, settings.ui_username.encode())
    valid_password = secrets.compare_digest(password, settings.ui_password.get_secret_value().encode())
    if not (valid_username and valid_password):
        raise HTTPException(401, "Invalid credentials.", headers={"WWW-Authenticate": 'Basic realm="UI"'})


async def protect_submission(request: Request):
    """CSRF guard: a custom header cross-site pages cannot send, plus an Origin check."""
    if request.headers.get("x-ui-request") != "1":
        raise HTTPException(403, "UI request header required.")
    fetch_site = request.headers.get("sec-fetch-site", "").lower()
    if fetch_site == "cross-site":
        raise HTTPException(403, "Cross-site requests are not allowed.")
    origin = request.headers.get("origin")
    if origin is not None and fetch_site != "same-origin":
        try:
            parsed = urlsplit(origin)
            # CF terminates TLS before the app, so compare host only and allow the http/https hop.
            valid = parsed.scheme in {"http", "https"} and parsed.netloc.lower() == request.url.netloc.lower()
        except ValueError:
            valid = False
        if not valid:
            raise HTTPException(403, "Origin does not match this application.")


def protected_router(prefix: str = "/ui", **kwargs) -> APIRouter:
    return APIRouter(prefix=prefix, dependencies=[Depends(authenticate_ui)], include_in_schema=False, **kwargs)


ui_api_router = APIRouter(
    prefix="/ui/api",
    dependencies=[Depends(authenticate_ui), Depends(protect_submission)],
    include_in_schema=False,
)
