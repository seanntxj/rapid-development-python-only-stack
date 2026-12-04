"""First-time setup: name the project and create .env with generated secrets.

Standard library only, so it runs before `uv sync`:  python3 scripts/init.py [--force]
"""

import argparse
import getpass
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


def ask(prompt: str, default: str = "", secret: bool = False) -> str:
    label = f"{prompt} [{default}]: " if default and not secret else f"{prompt}: "
    while True:
        value = (getpass.getpass(label) if secret else input(label)).strip() or default
        if value:
            return value
        print("  A value is required.")


def ask_password() -> str:
    while True:
        password = ask("UI login password (hidden, min 8 characters)", secret=True)
        if len(password) < 8:
            print("  Use at least 8 characters.")
        elif password != ask("Repeat UI login password", secret=True):
            print("  Passwords do not match.")
        else:
            return password


def render_env(example: str, values: dict[str, str]) -> str:
    """Fill KEY=value lines of .env.example; keep comments, order and every other default."""

    def fill(match: re.Match) -> str:
        key = match.group(1)
        return f"{key}={values[key]}" if key in values else match.group(0)

    return re.sub(r"^#? ?([A-Z][A-Z0-9_]*)=.*$", fill, example, flags=re.MULTILINE)


def rename_project(pyproject: str, name: str) -> str:
    return re.sub(r'^name = ".*"$', f'name = "{name}"', pyproject, count=1, flags=re.MULTILINE)


def collect(root: Path) -> tuple[str, dict[str, str]]:
    project = ask("Project name (pyproject.toml)", root.name)
    while not NAME.fullmatch(project):
        print("  Use letters, digits, '-' and '_' only, starting with a letter or digit.")
        project = ask("Project name (pyproject.toml)", root.name)
    values = {
        "APP_NAME": ask("Display name (page titles, Swagger)", project.replace("-", " ").replace("_", " ").title()),
        "API_KEY": secrets.token_urlsafe(32),
        "UI_USERNAME": ask("UI login username", "admin"),
        "UI_PASSWORD": ask_password(),
        "OPENAI_BASE_URL": ask("OpenAI-compatible base URL", "https://api.openai.com/v1"),
        "OPENAI_API_KEY": ask("OpenAI API key (hidden)", secret=True),
        "OPENAI_MODEL": ask("Model", "gpt-4.1-mini"),
        "CF_APP_NAME": ask("Cloud Foundry app name", project.lower()),
    }
    return project, values


def main(argv=None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="Overwrite an existing .env")
    args = parser.parse_args(argv)
    env_path = root / ".env"
    if env_path.exists() and not args.force:
        print(".env already exists; nothing changed. Re-run with --force to overwrite it.")
        return 1

    project, values = collect(root)
    pyproject = root / "pyproject.toml"
    pyproject.write_text(rename_project(pyproject.read_text(), project))
    env_path.touch(mode=0o600)
    env_path.write_text(render_env((root / ".env.example").read_text(), values))
    print(f"\nWrote .env (API_KEY generated; see .env) and named the project {project!r}.")
    if shutil.which("uv"):
        subprocess.run(["uv", "lock"], cwd=root, check=False)
    print("\nNext steps:")
    print("  uv sync")
    print("  uv run uvicorn app.main:app --reload       # http://127.0.0.1:8000")
    print("  uv run python -m unittest                  # tests")
    print("  uv run deploy --dry-run                    # check the CF package")
    return 0


if __name__ == "__main__":
    sys.exit(main())
