"""Sync the pinned agent skills in .opencode/skills.lock.json into .opencode/skills/.

Standard library only:
  python3 scripts/skills.py            # re-download the pinned commits
  python3 scripts/skills.py --update   # move every pin to its repo's latest main, then sync
"""

import argparse
import io
import json
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / ".opencode" / "skills.lock.json"
SKILLS = ROOT / ".opencode" / "skills"


def fetch(url: str, accept: str = "*/*") -> bytes:
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "skills-sync"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def latest_commit(repo: str) -> str:
    return fetch(f"https://api.github.com/repos/{repo}/commits/main", "application/vnd.github.sha").decode().strip()


def extract(archive: bytes, skills: dict[str, str], dest: Path) -> None:
    """Copy each skill's folder, plus the repo's root LICENSE, from a GitHub tarball into dest/<id>/."""
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        files = [m for m in tar.getmembers() if m.isfile()]
        top = files[0].name.split("/", 1)[0]
        for skill_id, subpath in skills.items():
            shutil.rmtree(dest / skill_id, ignore_errors=True)
            prefix = f"{top}/{subpath}/"
            wanted = [m.replace(name=f"{skill_id}/{m.name[len(prefix) :]}") for m in files if m.name.startswith(prefix)]
            licence = [m.replace(name=f"{skill_id}/LICENSE") for m in files if m.name == f"{top}/LICENSE"]
            if not any(m.name == f"{skill_id}/SKILL.md" for m in wanted) or not licence:
                raise SystemExit(f"{subpath} has no SKILL.md or the repo has no LICENSE")
            for member in wanted + licence:
                tar.extract(member, dest, filter="data")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--update", action="store_true", help="Pin every repo to its latest main first")
    args = parser.parse_args(argv)
    lock = json.loads(LOCK.read_text())
    for repo, entry in lock.items():
        if args.update:
            entry["commit"] = latest_commit(repo)
        print(f"{repo}@{entry['commit'][:7]}: {', '.join(entry['skills'])}")
        extract(fetch(f"https://codeload.github.com/{repo}/tar.gz/{entry['commit']}"), entry["skills"], SKILLS)
    LOCK.write_text(json.dumps(lock, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
