# Agent Rules

## 1. Start from the docs, not a full survey

Before you work in this repository, read:
- `docs/overview.md`: what the app does, the repo map, and how to add a feature
- `docs/technical-reference.md`: stack, config, auth, data model, API, UI, tests, deployment

Use these docs as your baseline. Do not survey the whole codebase. Only read the files that your task touches.

## 2. Follow the house structure

- **FastAPI first.** All logic lives in API handlers under `app/<feature>/api.py`. The UI renders pages and calls `/ui/api/*`; it never contains business logic.
- **Protected by default.** Register every feature router in `FEATURE_ROUTERS` in `app/main.py`. Never add routes directly to `app` except public liveness (`/health`).
- **Settings only through `app/config.py`.** Add a field to `Settings` and to `.env.example`. The deploy script pushes every `Settings` field automatically. If the field is required, also add it to `scripts/init.py`.
- **LLM calls only through the `LLM` dependency** (`app/llm.py`). Model names come from settings, never from literals in code.
- **Database sessions only through the `DB` dependency** (`app/db.py`). New models must be imported by their feature's `api.py` so `create_all` sees them.

## 3. Keep the docs current

Any change that alters behavior described in those docs must update them **in the same change**. That includes:
- routes
- models or columns
- env vars
- UI pages or JS modules
- scripts, tests or commands

- Edit only the sections that changed, and keep the existing structure and style.
- If you find the docs are wrong, fix them, even when your task did not cause the error.
- Never put secret values in the docs. List variable names only, and never read `.env` to document them.
- Mention the doc updates in your final summary.

## 4. Verify

Run `uv run python -m unittest` and `uv run ruff check && uv run ruff format --check` before you finish. New routes need a test in `tests/` that uses `tests/helpers.py` (`AppCase`), which provides a temporary database and a mocked LLM.

## 5. Delegate to subagents

Always try to split work across subagents before you do it yourself.

- **Pick the right agent for each piece.** The agent list is not fixed. Check the subagents available in your session and the `agents` block in `opencode.json`, then choose the agent whose description best fits each piece of work. Some examples, not a complete list:
  - `explore`: search code or answer questions about it
  - `build`: implementation, debugging, and multi-step coding tasks
  - `general`: trivial lookups and simple chores
  - `research`: external docs and libraries
- When a new agent is added to `opencode.json`, use it for the work it is described for. You do not need to edit this file.
- Break the task into independent units, such as a backend module, UI, tests or docs. Run units in parallel when they do not touch the same files.
- Give every subagent full context: the goal, the relevant paths from the docs, constraints, and what it should report back. Subagents start with no memory of your conversation.
- Your role is to coordinate. Plan the work, delegate it, review the results, resolve conflicts, run the tests, and make sure the docs are updated (rule 3).
- Do the work yourself only when it is trivial (a one-file edit of a few lines), or when splitting it would cost more than it saves.
