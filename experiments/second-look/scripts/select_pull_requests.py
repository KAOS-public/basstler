"""Finds pull requests that fit the protocol and puts them in a seeded order.

Usage: select_pull_requests.py ARCHIVE_DIRECTORY CLONES WORK_FILE OWN_COMMENTS

``ARCHIVE_DIRECTORY`` holds ``comments.jsonl`` and ``opened.jsonl``, the answers to ``archive.sql``; ``OWN_COMMENTS`` the
comments of this repository. ``WORK_FILE`` receives texts of other people and stays outside the repository.
"""

from __future__ import annotations

import ast
import json
import random
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# %% settings, fixed in the protocol
SEED = 20261224
"""The seed of the order."""

OWN = "KAOS-public/basstler"
"""This repository."""

AFTER_TRAINING = "2026-11-01"
"""The first day that lies after the month the model names as the end of its knowledge."""

WINDOW_START = "2026-09-01"
"""No earlier pull request is taken."""

ADDED_PYTHON_LINES = range(30, 701)
"""How many Python lines the pull request adds."""

MOST_FILES = 20
"""The most files a pull request changes."""


# %% git
def git(clone: Path, *arguments: str) -> str | None:
    """:return: What a git command prints, or nothing when it fails."""
    done = subprocess.run(
        ["timeout", "200", "git", "-C", str(clone), *arguments],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    return done.stdout if done.returncode == 0 else None


def pull_request_number(subject: str) -> int | None:
    """:return: The pull request a merge on the main branch names, or nothing."""
    if subject.startswith("Merge pull request #"):
        return int(subject.split("#")[1].split(" ")[0])
    _, bracket, rest = subject.rstrip().rpartition("(#")
    digits = rest.removesuffix(")")
    return int(digits) if bracket and digits.isdigit() else None


def merges_of(clone: Path) -> dict[int, str]:
    """:return: The commit on the main branch that brought in each pull request."""
    log = git(clone, "log", "--first-parent", "--format=%H %s") or ""
    found = {}
    for line in log.splitlines():
        commit, _, subject = line.partition(" ")
        number = pull_request_number(subject)
        if number is not None:
            found.setdefault(number, commit)
    return found


# %% new code
def names_of(source: str) -> set[str] | None:
    """:return: The qualified names of the functions and classes of a module, or nothing when it does not parse."""
    parsed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import ast,sys; ast.parse(sys.stdin.buffer.read())",
        ],
        input=source.encode(),
        capture_output=True,
    )
    if parsed.returncode:
        return None
    names: set[str] = set()

    def visit(node: ast.AST, prefix: str) -> None:
        """Adds the names inside a node."""
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                names.add(prefix + child.name)
                visit(child, f"{prefix}{child.name}.")
            else:
                visit(child, prefix)

    visit(ast.parse(source), "")
    return names


# %% comments
def is_automatic(login: str) -> bool:
    """:return: Whether an account belongs to a program."""
    lowered = login.lower()
    return lowered.endswith(("[bot]", "bot")) or "copilot" in lowered


def first_of_threads(comments: list[dict]) -> list[list[dict]]:
    """:return: The comments grouped by thread, each in the order written."""
    threads: dict[tuple, list[dict]] = defaultdict(list)
    for comment in comments:
        key = comment.get("thread") or (
            comment["path"],
            comment["original_commit_id"],
            comment["diff_hunk"],
        )
        threads[key].append(comment)
    return list(threads.values())


def commented_text(diff_hunk: str) -> str | None:
    """:return: The line a comment hangs on, or nothing when that line was removed."""
    last = diff_hunk.split("\n")[-1]
    return None if last.startswith("-") else last[1:]


# %% one pull request
def examine(
    repository: str,
    number: int,
    comments: list[dict],
    author: str | None,
    clone: Path,
    merge: str | None,
    counts: Counter,
) -> dict | None:
    """:return: The pull request at its first review comment, or nothing when it does not fit."""
    counts["with a review comment"] += 1
    if merge is None:
        return None
    counts["merged"] += 1
    comments = sorted(comments, key=lambda one: int(one["comment_id"]))
    start = comments[0]["original_commit_id"]
    wanted = []
    for thread in first_of_threads(comments):
        first = thread[0]
        text = commented_text(first["diff_hunk"])
        by_author = repository != OWN and first["actor_login"] == author
        if (
            is_automatic(first["actor_login"])
            or by_author
            or not first["path"].endswith(".py")
            or not text
            or not text.strip()
        ):
            continue
        wanted.append((thread, text))
    if len(wanted) < 2:
        return None
    counts["at least 2 first comments by people on Python files"] += 1
    if git(clone, "cat-file", "-e", start) is None:
        git(
            clone,
            "fetch",
            "-q",
            "--filter=blob:none",
            "--shallow-since=2026-05-01",
            "origin",
            start,
        )
    base = git(clone, "merge-base", start, f"{merge}^1")
    if base is None:
        counts["start commit or its base is gone"] += 1
        return None
    base = base.strip()
    dates = (git(clone, "log", "--format=%aI", f"{base}..{start}") or "").split()
    if not dates or min(dates) < WINDOW_START:
        return None
    counts["opened in the window"] += 1
    listed = [
        line.split("\t")
        for line in (git(clone, "diff", "--numstat", base, start) or "").splitlines()
    ]
    added = sum(
        int(plus) for plus, _, path in listed if path.endswith(".py") and plus != "-"
    )
    if added not in ADDED_PYTHON_LINES or len(listed) > MOST_FILES:
        return None
    counts["size fits"] += 1
    new = []
    for _, _, path in listed:
        if not path.endswith(".py"):
            continue
        now = names_of(git(clone, "show", f"{start}:{path}") or "")
        before = names_of(git(clone, "show", f"{base}:{path}") or "")
        if now is not None and before is not None:
            new += [f"{path}::{name}" for name in sorted(now - before)]
    if not new:
        return None
    counts["with new functions or classes"] += 1
    targets = []
    for thread, text in wanted:
        first = thread[0]
        at_start = git(clone, "show", f"{start}:{first['path']}")
        if at_start is None or text.strip() not in at_start:
            continue
        targets.append(
            {
                "comment_id": int(first["comment_id"]),
                "path": first["path"],
                "commit": first["original_commit_id"],
                "body": first["body"],
                "replies": [reply["body"] for reply in thread[1:]],
                "diff_hunk": first["diff_hunk"],
                "line_text": text,
            }
        )
    if len(targets) < 2:
        return None
    counts["at least 2 of them on code that is there at the start"] += 1
    return {
        "repository": repository,
        "number": number,
        "start": start,
        "base": base,
        "merge": merge,
        "first_commit": min(dates),
        "after_training": min(dates) >= AFTER_TRAINING,
        "first_comment": comments[0]["created_at"],
        "title": git(clone, "log", "-1", "--format=%s", merge).strip()
        if not git(clone, "log", "-1", "--format=%s", merge).startswith("Merge pull")
        else git(clone, "log", "-1", "--format=%b", merge).strip().split("\n")[0],
        "messages": git(
            clone, "log", "--reverse", "--no-merges", "--format=%B", f"{base}..{start}"
        ),
        "added_python": added,
        "files": len(listed),
        "new": new,
        "comments": targets,
    }


# %% command
def main() -> None:
    """Writes every pull request that fits, in the seeded order, those after the training first."""
    archive, clones, work_file, own_comments = map(Path, sys.argv[1:5])
    grouped: dict[str, dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for line in (archive / "comments.jsonl").read_text(encoding="utf-8").splitlines():
        comment = json.loads(line)
        grouped[comment["repo_name"]][comment["number"]].append(comment)
    for comment in json.loads(own_comments.read_text(encoding="utf-8")):
        number = int(comment["html_url"].split("/pull/")[1].split("#")[0])
        thread = comment.get("in_reply_to_id") or comment["id"]
        grouped[OWN][number].append(
            comment
            | {
                "comment_id": comment["id"],
                "actor_login": comment["user"]["login"],
                "thread": str(thread),
            }
        )
    authors = {}
    for line in (archive / "opened.jsonl").read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        authors[event["repo_name"], event["number"]] = event["actor_login"]

    def one_project(repository: str) -> tuple[str, list[dict], Counter]:
        """:return: The fitting pull requests of a project and how many fell out where."""
        clone, counts = clones / repository.replace("/", "_"), Counter()
        merges = merges_of(clone)
        fitting = []
        for number, comments in sorted(grouped[repository].items()):
            found = examine(repository, number, comments, authors.get((repository, number)), clone, merges.get(number), counts)  # fmt: skip
            if found:
                fitting.append(found)
        print(repository, dict(counts), flush=True)
        return repository, fitting, counts

    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(one_project, sorted(grouped)))
    order = [one for _, fitting, _ in results for one in fitting]
    random.Random(SEED).shuffle(order)
    order.sort(key=lambda one: not one["after_training"])
    work_file.write_text(
        json.dumps(
            {
                "funnel": {name: counts for name, _, counts in results},
                "order": order,
            }
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
