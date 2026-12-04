"""Deploy to Cloud Foundry. Everything is configured in the env file; secrets never go on the CLI.

Run with: uv run deploy [--env-file .env.prod] [--dry-run] [--smoke]
"""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode

import httpx
from dotenv import dotenv_values

from app.config import Settings

ROOT = Path(__file__).resolve().parent.parent
# Every Settings field is pushed to CF, so a new setting deploys without touching this script.
APP_FIELDS = tuple(name.upper() for name in Settings.model_fields)
REQUIRED_FIELDS = tuple(name.upper() for name, field in Settings.model_fields.items() if field.is_required())


class ConfigurationError(ValueError):
    """A safe-to-display configuration error that never contains credential values."""


def run(*args, capture=True):
    # CF_TRACE can dump request bodies (including credentials) even on failures.
    env = dict(os.environ, CF_TRACE="false")
    result = subprocess.run(args, cwd=ROOT, env=env, text=True, capture_output=capture)
    if result.returncode:
        # Captured output may contain secrets. Do not echo it.
        raise RuntimeError(f"{args[0]} {args[1]} failed (exit {result.returncode}).")
    return result.stdout if capture else ""


def cf_json(path, method="GET", body=None):
    args = ["cf", "curl", path, "-X", method]
    if body is not None:
        args.extend(["-d", "@" + str(body)])
    result = json.loads(run(*args))
    if result.get("errors"):
        codes = ", ".join(str(error.get("code", "unknown")) for error in result["errors"])
        raise RuntimeError(f"CF API request failed ({codes}); response suppressed for safety.")
    return result


def is_placeholder(value):
    return not value or any(marker in value.lower() for marker in ("replace-", "your-", "your_"))


def default_domain(api_url):
    return api_url.split("://", 1)[1].rstrip("/").replace("api.cf.", "cfapps.", 1)


def read_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise ConfigurationError(f"{path.name} not found. Run `python3 scripts/init.py` first.")
    # dotenv is data, not shell code: keep $ and ${...} in secrets literally.
    return {k: v for k, v in dotenv_values(path, interpolate=False).items() if v is not None}


def deploy_config(local: dict[str, str]) -> dict[str, str]:
    """CF_* deploy settings from the env file, validated."""
    app = local.get("CF_APP_NAME", "")
    if is_placeholder(app) or not re.fullmatch(r"[A-Za-z0-9_-]+", app):
        raise ConfigurationError("Set CF_APP_NAME (letters, digits, '_' and '-' only).")
    host = app.lower().replace("_", "-")
    if len(host) > 63 or host.startswith("-") or host.endswith("-"):
        raise ConfigurationError("CF_APP_NAME must produce a valid DNS hostname of at most 63 characters.")
    return {
        "app": app,
        "host": host,
        "memory": local.get("CF_MEMORY") or "512M",
        "disk": local.get("CF_DISK") or "1G",
        "domain": local.get("CF_DOMAIN") or None,
        "org": local.get("CF_ORG") or None,
        "space": local.get("CF_SPACE") or None,
    }


def deployment_env(local: dict[str, str]) -> dict[str, str | None]:
    """The CF app's environment: exactly the env file's app settings. Unset ones are removed remotely (None)."""
    missing = [name for name in REQUIRED_FIELDS if is_placeholder(local.get(name))]
    if missing:
        raise ConfigurationError("Set real values before deploying: " + ", ".join(missing))
    if len(local["API_KEY"]) < 16:
        raise ConfigurationError("API_KEY must be at least 16 characters.")
    values: dict[str, str | None] = {name: local.get(name) or None for name in APP_FIELDS}
    values["PYTHONUNBUFFERED"] = "1"
    return values


def package(destination: Path, config: dict, route: str) -> Path:
    app_dir = destination / "app-bits"
    app_dir.mkdir()

    # shortcut: a denylist cannot recognize novel secret names; keep private data out of app/.
    def excluded(directory, names):
        return {
            name
            for name in names
            if name.startswith(".")
            or name == "__pycache__"
            or name.lower().startswith(("private", "secret", "credential"))
            or Path(name).suffix.lower() in {".pyc", ".db", ".pem", ".key", ".p12", ".pfx"}
            or (Path(directory) / name).is_symlink()
        }

    shutil.copytree(ROOT / "app", app_dir / "app", ignore=excluded)
    requirements = run("uv", "export", "--locked", "--no-dev", "--no-emit-project", "--no-header")
    (app_dir / "requirements.txt").write_text(requirements)
    # The buildpack ships only the newest patch release of each minor version.
    (app_dir / "runtime.txt").write_text("python-3.14.x\n")
    # JSON is valid YAML. Keeping the manifest outside app-bits avoids uploading it.
    manifest = {
        "applications": [
            {
                "name": config["app"],
                "path": str(app_dir),
                "buildpacks": ["python_buildpack"],
                "stack": "cflinuxfs5",
                "memory": config["memory"],
                "disk_quota": config["disk"],
                # SQLite lives on the container's disk: one instance, data lost on restart/restage.
                "instances": 1,
                "command": "exec python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT",
                "health-check-type": "http",
                "health-check-http-endpoint": "/health",
                "routes": [{"route": route}],
            }
        ],
    }
    manifest_path = destination / "manifest.yml"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return manifest_path


def verify(url: str, api_key: str, smoke: bool = False):
    with httpx.Client(base_url=url, timeout=120, follow_redirects=False) as client:
        if client.get("/health").status_code != 200:
            raise RuntimeError("Public health check failed.")
        if client.get("/api/items").status_code != 401:
            raise RuntimeError("Unauthenticated API requests must be rejected with 401.")
        if client.get("/ui/items").status_code != 401:
            raise RuntimeError("Unauthenticated UI requests must be rejected with 401.")
        headers = {"X-API-Key": api_key}
        if client.get("/api/items", headers=headers).status_code != 200:
            raise RuntimeError("API key check failed.")
        if smoke:
            item = client.post("/api/items", headers=headers, json={"title": "Smoke test", "body": "Hello."}).json()
            try:
                response = client.post(f"/api/items/{item['id']}/summarize", headers=headers)
                if response.status_code != 200 or not response.json().get("summary"):
                    raise RuntimeError(f"LLM smoke check failed: HTTP {response.status_code}.")
            finally:
                client.delete(f"/api/items/{item['id']}", headers=headers)
            print("LLM smoke check passed (one small billable request).")
    print("Health, API-key and UI-login checks passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env-file", default=".env", help="Env file with app and CF_* settings (default: .env)")
    parser.add_argument("--dry-run", action="store_true", help="Build and check the package locally; no CF calls")
    parser.add_argument("--smoke", action="store_true", help="Make one small billable LLM call after deploying")
    args = parser.parse_args()

    local = read_env_file(ROOT / args.env_file)
    config = deploy_config(local)
    env = deployment_env(local)
    for executable in ("uv", "cf"):
        if not shutil.which(executable) and not (args.dry_run and executable == "cf"):
            parser.error(f"{executable} must be installed and on PATH.")
    if args.dry_run:
        with tempfile.TemporaryDirectory(prefix="cf-deploy-") as directory:
            package(Path(directory), config, f"{config['host']}.example.invalid")
            print("Package and configuration validated; no CF resources changed.")
        return

    if config["org"] or config["space"]:
        target = ["cf", "target"]
        target += ["-o", config["org"]] if config["org"] else []
        target += ["-s", config["space"]] if config["space"] else []
        run(*target, capture=False)
    else:
        run("cf", "target", capture=False)
    # Read only target metadata; the CLI stays responsible for authentication.
    config_home = Path(os.environ.get("CF_HOME", Path.home()))
    cf_config = json.loads((config_home / ".cf" / "config.json").read_text())
    space = cf_config.get("SpaceFields", {}).get("GUID")
    if not space:
        raise RuntimeError("Select a CF org and space (cf target, or CF_ORG/CF_SPACE) before deploying.")
    domain = config["domain"] or default_domain(cf_config["Target"])
    domains = cf_json("/v3/domains?" + urlencode({"names": domain}))["resources"]
    if not any(not item["internal"] and "http" in item["supported_protocols"] for item in domains):
        raise RuntimeError("No matching public CF domain; set CF_DOMAIN.")
    route = f"{config['host']}.{domain}"
    apps = cf_json("/v3/apps?" + urlencode({"names": config["app"], "space_guids": space}))["resources"]
    guid = apps[0]["guid"] if apps else None
    # Build first: a packaging error must not change a running app's settings.
    with tempfile.TemporaryDirectory(prefix="cf-deploy-") as directory:
        work = Path(directory)
        manifest = package(work, config, route)
        if not guid:
            body = work / "create.json"
            body.write_text(json.dumps({"name": config["app"], "relationships": {"space": {"data": {"guid": space}}}}))
            guid = cf_json("/v3/apps", "POST", body)["guid"]
        # Secrets go through the CF API in a 0600 temp file, never on the command line or in the manifest.
        body = work / "environment.json"
        body.touch(mode=0o600)
        body.write_text(json.dumps({"var": env}))
        try:
            cf_json(f"/v3/apps/{guid}/environment_variables", "PATCH", body)
        finally:
            body.unlink(missing_ok=True)
        print(f"Deploying {config['app']} to https://{route}", flush=True)
        run("cf", "push", config["app"], "-f", str(manifest), capture=False)
    verify(f"https://{route}", env["API_KEY"], args.smoke)
    print(f"UI: https://{route}/  Swagger: https://{route}/docs")


def cli():
    # Unwind TemporaryDirectory on SIGTERM; SIGKILL cannot be trapped.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Deployment interrupted; temporary files cleaned up.")
    except (RuntimeError, ValueError, OSError, httpx.HTTPError) as exc:
        # Our own errors contain no credentials; network/OS errors can contain URLs.
        message = str(exc) if isinstance(exc, (RuntimeError, ConfigurationError)) else type(exc).__name__
        sys.exit(f"Deployment failed: {message}")


if __name__ == "__main__":
    cli()
