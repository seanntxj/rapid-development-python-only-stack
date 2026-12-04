# Technical reference

## Stack

Python 3.14 (pinned to 3.14.8 locally in `.python-version`; CF gets `python-3.14.x`), uv, FastAPI, Uvicorn, Jinja2, SQLAlchemy 2, pydantic-settings, openai. Dev tools: httpx, python-dotenv, ruff. Tests use the standard library's `unittest`.

## Configuration

`app/config.py` defines `Settings`, read from the environment and `.env`. `get_settings()` is cached, and handlers receive it through the `AppSettings` dependency. Variables: `APP_NAME`, `API_KEY` (at least 16 characters), `UI_USERNAME`, `UI_PASSWORD` (at least 8 characters), `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `LLM_TIMEOUT_SECONDS`, `MAX_REQUEST_MB`, `DATABASE_URL`. Only `scripts/deploy.py` reads the deploy variables: `CF_APP_NAME`, `CF_MEMORY`, `CF_DISK`, `CF_DOMAIN`, `CF_ORG`, `CF_SPACE`.

Settings are validated at startup (lifespan), not at import, so tests and the deploy script can import the app without a `.env`.

## Auth

| Surface | Mechanism |
|---|---|
| `/api/*` | `X-API-Key` header compared to `API_KEY` in constant time (`app/auth.py`). Applied to the `/api` router, so it covers every feature router |
| `/ui/*` pages and assets | HTTP Basic auth against `UI_USERNAME` / `UI_PASSWORD` (`app/ui/security.py`) |
| `/ui/api/*` | Basic auth, plus `X-UI-Request: 1`, plus rejecting `Sec-Fetch-Site: cross-site` and a mismatched `Origin` (CSRF guard) |
| `/health`, `/docs`, `/openapi.json` | Public |

The browser never receives `API_KEY` or `OPENAI_API_KEY`. Browsers cache Basic credentials; there is no logout.

## Middleware and error handling

- `BodyLimitMiddleware` returns 413 when a body exceeds `MAX_REQUEST_MB`.
- `UIPrivacyMiddleware` adds `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff` to every `/ui*` response.
- The 422 handler returns `loc`, `msg` and `type` only, never the submitted input.
- LLM errors become HTTP 502 without the upstream body.

## Data model

SQLite at `DATABASE_URL` (default `app.db` in the project root). `Base.metadata.create_all` runs at startup and only creates missing tables. Schema changes to existing tables need Alembic, which is not included yet.

| Table | Columns |
|---|---|
| `items` | `id`, `title` (255), `body`, `summary` (nullable), `created_on` (UTC) |

## API

All routes require `X-API-Key`. The same handlers are also served under `/ui/api` for the browser.

| Method | Path | Description |
|---|---|---|
| GET | `/api/items` | List items, newest first |
| POST | `/api/items` | Create an item from `{title, body}`. Returns 201 |
| GET | `/api/items/{id}` | Get one item, or 404 |
| DELETE | `/api/items/{id}` | Delete an item. Returns 204 |
| POST | `/api/items/{id}/summarize` | One `chat.completions` call with `OPENAI_MODEL`. Saves and returns the item with its `summary` |
| GET | `/health` | Liveness check (public) |

## UI

| Route | Template / JS | Notes |
|---|---|---|
| `/` | — | Redirects to `/ui/items` |
| `/ui/items` | `items.html`, `items.js` | Server-renders the list by calling `list_items`. JS creates, summarizes and deletes through `/ui/api/items` and then reloads the page |
| `/ui/assets/{name}` | `app/ui/static/` | Only `.css` and `.js` files |

## LLM

`AsyncOpenAI` is created once in the lifespan from `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `LLM_TIMEOUT_SECONDS`, with `max_retries=0`. Handlers get it through the `LLM` dependency. Any OpenAI-compatible endpoint works.

## Tests

`uv run python -m unittest`. `tests/helpers.py` `AppCase` patches the environment, uses a temporary SQLite database, and replaces `app.state.llm` with a client backed by `httpx.MockTransport` (set `self.llm_reply` and `self.llm_status`, and inspect `self.llm_requests`).

| File | Covers |
|---|---|
| `test_api.py` | Key enforcement on every `/api` route, CRUD, summarize, LLM failure, 422 privacy, body limit |
| `test_ui.py` | UI login, escaping, no-store headers, CSRF checks, assets, OpenAPI hiding |
| `test_deploy.py` | Env derived from `Settings`, placeholder rejection, `CF_*` validation, package contents |
| `test_init.py` | `scripts/init.py` writes a `.env` that `Settings` accepts, renames the project, refuses to overwrite |
| `test_skills.py` | Every skill in `.agents/skills.lock.json` is pinned to a full commit and present with `SKILL.md` and `LICENSE`; `.claude/skills` resolves to `.agents/skills` |

## Scripts

- `python3 scripts/init.py [--force]`: asks for the project name, updates `pyproject.toml`, writes `.env` (mode 0600) from `.env.example` with a generated `API_KEY` and the UI username and password you type (hidden, confirmed, at least 8 characters), then runs `uv lock` if uv is installed.
- `uv run deploy [--env-file FILE] [--dry-run] [--smoke]`, in order:
  - Validates `CF_APP_NAME` and every required setting.
  - Runs `cf target`, using `CF_ORG`/`CF_SPACE` if set.
  - Packages `app/` with `requirements.txt` (from `uv export`) and `runtime.txt`.
  - Creates the app if it doesn't exist.
  - PATCHes the app's environment variables through `cf curl`: every `Settings` field, with unset fields set to null so they are removed.
  - Runs `cf push` with a generated manifest: `python_buildpack`, `cflinuxfs5`, 1 instance, uvicorn on `$PORT`, HTTP health check on `/health`.
  - Verifies `/health`, the 401 responses for `/api` and `/ui`, and the API key.
- `python3 scripts/skills.py [--update]` (stdlib only): for each repo in `.agents/skills.lock.json`, downloads the pinned commit's tarball from GitHub and replaces `.agents/skills/<id>/` with the listed subfolder plus the repo's root `LICENSE`. It fails if a folder has no `SKILL.md`. `--update` first moves every pin to the repo's latest `main`. It only touches the skill IDs in the lock file.

## Agent skills

`.agents/skills/` is committed, and `.claude/skills` is a committed symlink to it, so the skills are found on clone by:

| Tool | Reads `AGENTS.md` | Finds the skills through |
|---|---|---|
| OpenCode | yes | `.agents/skills`, plus `"skills": ["./.agents/skills"]` in `opencode.json`, which beats personal global copies with the same ID |
| Codex, Gemini CLI, Antigravity | Codex yes; Gemini reads `GEMINI.md` by default | `.agents/skills` |
| GitHub Copilot, Cursor | yes | `.agents/skills` and `.claude/skills` (the same files twice) |
| Claude Code | yes, when there is no `CLAUDE.md` | `.claude/skills` (symlink) |

Agents without skill support follow rule 3's fallback and read `.agents/skills/<id>/SKILL.md` directly. On Windows, git checks the symlink out as a plain file unless symlinks are enabled (Developer Mode and `core.symlinks=true`), which only affects Claude Code.

Rule 3 in `AGENTS.md` makes the skills mandatory for UI work and sets their order. `design-taste-frontend` targets public marketing pages; on app screens agents use only its copy rules and "Never" list. Its scripts need Node 22+ and Chrome. Its Claude Code `Stop` hook runs `scripts/gate.mjs`, which exits at once unless a taste-skill build was armed with `start.mjs`. The deploy package contains `app/` only, so skills never reach CF.

## Deployment notes

- SQLite on CF is temporary: the database is lost on restart, restage or scale, and the app must stay at 1 instance. Use a bound database via `DATABASE_URL` to keep data.
- An absolute local `DATABASE_URL` would also be pushed to CF. Leave it unset or use a URL that is valid on CF.
