# Overview

Start here, whether you are a person or an AI agent. For implementation details, read [technical-reference.md](technical-reference.md).

## What it is

A minimal FastAPI base for rapid prototypes. It ships one example feature, **items**: a title and some text that you can create, list, view and delete, plus one LLM call that summarizes an item. Copy that feature to build real ones.

```
Browser UI (/ui, Basic auth)      REST API (/api, X-API-Key)
            \                      /
             FastAPI app (app/main.py)
              |-- SQLite (app.db) via SQLAlchemy
              `-- AsyncOpenAI client -> any OpenAI-compatible endpoint
```

## Principles

- **FastAPI first.** Handlers in `app/<feature>/api.py` do all the work. The UI is "dumb": Jinja pages render data, and a small JS file calls `/ui/api/*`, which runs the same handlers.
- **Protected by default.** Feature routers are registered once in `FEATURE_ROUTERS`. Each is mounted under `/api` (master `API_KEY`) and `/ui/api` (UI login with CSRF checks). Only `/health` and the API docs are public.
- **Configured in `.env`.** All settings, including deploy targets, come from pydantic-settings or the env file. `scripts/init.py` creates `.env`.

## Repo map

| Path | Purpose |
|---|---|
| `app/main.py` | App factory: lifespan (DB engine, `create_all`, LLM client), middleware, router wiring, `/health` |
| `app/config.py` | `Settings` (pydantic-settings) and the `AppSettings` dependency |
| `app/auth.py` | `X-API-Key` check (`protected`) |
| `app/db.py` | SQLAlchemy `Base` and the `DB` session dependency |
| `app/llm.py` | The `LLM` dependency (shared `AsyncOpenAI`) |
| `app/items/` | Example feature: `models.py`, `schemas.py`, `api.py` |
| `app/ui/security.py` | UI Basic auth, CSRF check, no-store headers, `ui_api_router` |
| `app/ui/pages.py` | Jinja page routes and protected static assets |
| `app/ui/templates/`, `app/ui/static/` | `layout.html`, `items.html`, `app.css`, `items.js` |
| `scripts/init.py` | First-time setup (stdlib only) |
| `scripts/deploy.py` | Cloud Foundry deploy (`uv run deploy`) |
| `scripts/skills.py` | Re-syncs the pinned agent skills (stdlib only) |
| `.agents/skills/`, `.agents/skills.lock.json`, `.claude/skills` (symlink) | Vendored design skills that agents must load for UI work, and their pinned commits |
| `tests/` | unittest suite; `helpers.py` provides `AppCase` |

## Adding a feature

1. Copy `app/items/` to `app/<feature>/` and rename the model, schemas and router prefix.
2. Add the router to `FEATURE_ROUTERS` in `app/main.py`.
3. Optional page: load the design skills first (`AGENTS.md` rule 3). Add a template plus a route in `app/ui/pages.py`. Read data by calling the feature's handler functions, and write through `/ui/api/*` from JS with the `X-UI-Request: 1` header.
4. Add new settings to `Settings`, `.env.example` and, if they are required, `scripts/init.py`.
5. Add tests using `AppCase`, and update these docs.
