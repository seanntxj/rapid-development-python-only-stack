# rapid-development-python-only-stack

A minimal base for rapid prototypes: **FastAPI first**, a thin Jinja2 UI that calls the app's own API, SQLite through SQLAlchemy, an OpenAI-compatible LLM client, and a one-command Cloud Foundry deploy.

```text
Browser ── /ui/* (Basic auth from .env) ──┐
                                          ├── FastAPI handlers ── SQLite (SQLAlchemy)
Scripts ── /api/* (X-API-Key from .env) ──┘                  └── AsyncOpenAI → any OpenAI-compatible endpoint
```

## 1. Set up

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```bash
python3 scripts/init.py     # names the project, asks for the UI login, writes .env with a generated API_KEY
uv sync                     # installs Python 3.14.8 (from .python-version) and dependencies
```

`scripts/init.py` uses only the standard library. It asks for the project name, display name, UI username and password (typed hidden, entered twice), LLM endpoint, key and model, and the Cloud Foundry app name. It never overwrites an existing `.env` unless you pass `--force`.

If you prefer to set up by hand: copy `.env.example` to `.env` and replace every `replace-...` value. The app refuses to start while a required variable is missing.

## 2. Configure (`.env`)

| Variable | Required | Meaning |
| --- | --- | --- |
| `APP_NAME` | no | Display name in page titles and Swagger |
| `API_KEY` | yes | Master key for `/api/*`, sent as `X-API-Key`. At least 16 characters |
| `UI_USERNAME`, `UI_PASSWORD` | yes | Browser login for `/ui/*`. The password must be at least 8 characters |
| `OPENAI_BASE_URL` | no | Any OpenAI-compatible endpoint. Default `https://api.openai.com/v1` |
| `OPENAI_API_KEY` | yes | Key for that endpoint |
| `OPENAI_MODEL` | yes | Model name passed to `chat.completions` |
| `LLM_TIMEOUT_SECONDS` | no | Default `60` |
| `MAX_REQUEST_MB` | no | Request body limit. Default `10` |
| `DATABASE_URL` | no | SQLAlchemy URL. Default `app.db` in the project root |
| `CF_APP_NAME` | for deploy | Cloud Foundry app name. Also used as the route host |
| `CF_MEMORY`, `CF_DISK` | no | Default `512M` and `1G` |
| `CF_DOMAIN`, `CF_ORG`, `CF_SPACE` | no | Defaults come from the current `cf target` |

Generate a new secret with `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`.

## 3. Run locally

```bash
uv run uvicorn app.main:app --reload
```

- UI: <http://127.0.0.1:8000/> (log in with `UI_USERNAME` / `UI_PASSWORD`)
- Swagger: <http://127.0.0.1:8000/docs>. Click **Authorize** and enter `API_KEY`.
- Health: <http://127.0.0.1:8000/health> (public)

```bash
export API_KEY=...   # from .env
curl -H "X-API-Key: $API_KEY" -H 'Content-Type: application/json' \
  -d '{"title": "Note", "body": "Some long text"}' http://127.0.0.1:8000/api/items
curl -X POST -H "X-API-Key: $API_KEY" http://127.0.0.1:8000/api/items/1/summarize
```

## 4. Test and lint

```bash
uv run python -m unittest
uv run ruff check && uv run ruff format --check
```

Tests use a temporary SQLite database and a mocked LLM, so they make no network calls and need no `.env`.

## 5. Deploy to Cloud Foundry

Log in with `cf login` first. All deploy settings come from the env file, not from command-line flags.

```bash
uv run deploy --dry-run                   # build and validate the package; no CF changes
uv run deploy                             # deploy using .env
uv run deploy --env-file .env.prod        # deploy another target (a different CF_APP_NAME, keys, ...)
uv run deploy --smoke                     # also make one small, billable LLM call after deploying
```

The script:

- Rejects placeholder or missing values.
- Pushes every app setting from the env file to the CF app through the CF API. `CF_*` values are used only by the deploy script. Settings you leave out of the env file are removed from the app.
- Pushes `app/` only, never your `.env`.
- Checks afterwards that `/health` works and that `/api` and `/ui` reject requests without credentials.

**SQLite on CF is temporary.** The database file is lost on every restart, restage or scale, and the app runs as a single instance. Point `DATABASE_URL` at a bound database when data must survive. That also needs a driver dependency, such as `psycopg`.

## 6. Add a feature

Copy `app/items/` to `app/<feature>/` (`models.py`, `schemas.py`, `api.py`) and add its router to `FEATURE_ROUTERS` in `app/main.py`. It is then served under `/api` (API key) and `/ui/api` (UI login) automatically. If it needs a page, add a template in `app/ui/templates/` and a route in `app/ui/pages.py`. Update `docs/` in the same change (see `AGENTS.md`).

## 7. Agent design skills

`.agents/skills/` ships pinned design skills, and `.claude/skills` links to the same folder. OpenCode, Codex, GitHub Copilot, Cursor, Claude Code, Gemini CLI and Antigravity all pick them up from one of those two paths. `AGENTS.md` requires agents to load them before any UI change, so the UI does not end up looking AI-generated. Agents without skill support are told to read the `SKILL.md` files directly.

| Skill | Source | License |
| --- | --- | --- |
| `unslop` | [heydamir/unslop](https://github.com/heydamir/unslop), by Damir Sokolovsky ([@heydamir](https://x.com/heydamir)) | CC BY 4.0 |
| `design-taste-frontend` | [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) | MIT |
| `emil-design-eng`, `animate`, `review-animations`, `break-ui`, `fix-layout-shift`, `mobile-native`, `learn-taste`, `ask-emil` | [emilkowalski/skills](https://github.com/emilkowalski/skills) | MIT |

Each skill folder keeps its upstream `LICENSE`. The commits are pinned in `.agents/skills.lock.json`:

```bash
python3 scripts/skills.py            # re-download the pinned commits
python3 scripts/skills.py --update   # move the pins to each repo's latest main; review the diff before committing
```

To add or drop a skill, edit the lock file and run the script. The browser checks in `design-taste-frontend` need Node 22+ and Chrome; the other skills are instructions only. On Windows, enable symlinks (Developer Mode and `git config core.symlinks true`) before cloning if you use Claude Code.
