"""Builds the folder a run starts from: two commits, the project before the change and the change at its first review comment.

Usage: prepare_repository.py CASES_FILE FOLDERS [KEY...]
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def git(folder: Path, *arguments: str) -> str:
    """:return: What a git command prints; a failure ends the program."""
    return subprocess.run(
        ["git", "-C", str(folder), *arguments],
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout.strip()


def prepare(case: dict, folder: Path) -> None:
    """Fetches both commits without their history and commits their contents anew."""
    folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    settings = {
        "user.name": "Author",
        "user.email": "author@example.com",
        "commit.gpgsign": "false",
        "gc.auto": "0",
        "filter.lfs.required": "false",
    }
    for name, value in settings.items():
        git(folder, "config", name, value)
    address = f"https://github.com/{case['repository']}"
    git(folder, "fetch", "-q", "--depth=1", address, case["base"])
    before = git(
        folder, "commit-tree", f"{case['base']}^{{tree}}", "-m", "The project before the change",
    )  # fmt: skip
    git(folder, "fetch", "-q", "--depth=1", address, case["start"])
    message = f"{case['title']}\n\n{case['messages']}"
    after = git(
        folder, "commit-tree", f"{case['start']}^{{tree}}", "-p", before, "-m", message
    )
    git(folder, "reset", "-q", "--hard", after)
    for leftover in ("FETCH_HEAD", "ORIG_HEAD", "shallow"):
        (folder / ".git" / leftover).unlink(missing_ok=True)
    git(folder, "reflog", "expire", "--expire=now", "--all")
    git(folder, "-c", "gc.pruneExpire=now", "gc", "-q", "--prune=now")


def main() -> None:
    """Prepares every case that has no folder yet."""
    cases, folders = (
        json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")),
        Path(sys.argv[2]),
    )
    wanted = sys.argv[3:]
    for case in cases:
        folder = folders / case["key"]
        if folder.exists() or (wanted and case["key"] not in wanted):
            continue
        prepare(case, folder)
        print(case["key"], git(folder, "rev-list", "--count", "--all"), flush=True)


if __name__ == "__main__":
    main()
