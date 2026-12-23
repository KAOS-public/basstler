"""Draws review comments on new code and gathers what is needed to judge them.

Usage: draw_comments.py COMMENTS AUTHORS CLONES WORK_FILE DRAWN_FILE PER_PROJECT

``WORK_FILE`` holds the texts and stays outside the repository; ``DRAWN_FILE`` holds only links and places.
"""

from __future__ import annotations

import ast
import json
import random
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path

from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    RegularExpression,
    Separator,
)
from basstler.text_file import TextFile

# %% settings of the draw
SEED = 20261223
"""The seed of every draw, fixed in the protocol."""

LIMIT_PER_PULL_REQUEST = 2
"""The most comments taken from one pull request."""

FETCH_ATTEMPTS = 3
"""How often a commit is asked for; the server sometimes stops answering."""


class Found(StrEnum):
    """What a pattern reads."""

    SQUASHED = "squashed"
    """The pull request at the end of a subject."""

    MERGED = "merged"
    """The pull request GitHub names in the subject of a merge."""

    FIRST_LINE = "first_line"
    """The first line of a hunk in the new file."""

    DEFINED_NAME = "defined_name"
    """The name of a function or class."""


NUMBER = CharacterClass.DIGIT.one_or_more()
"""A number."""

BLANKS = Separator.WHITESPACE.one_or_more()
"""One or more blanks."""

MERGE_SUBJECT = RegularExpression.either(
    RegularExpression.sequence(
        RegularExpression.either("(#", "(GH-"),
        NUMBER.captured_as(group=Found.SQUASHED),
        ")",
        Separator.WHITESPACE.zero_or_more(),
        Anchor.LINE_END,
    ),
    RegularExpression.sequence(
        Anchor.LINE_START,
        "Merge pull request #",
        NUMBER.captured_as(group=Found.MERGED),
        " ",
    ),
).compiled()
"""How the subject of a merge names its pull request."""

HUNK_HEADER = RegularExpression.sequence(
    "@@ -",
    NUMBER,
    RegularExpression.sequence(",", NUMBER).optional(),
    " +",
    NUMBER.captured_as(group=Found.FIRST_LINE),
).compiled()
"""The first line of a hunk."""

DEFINITION = RegularExpression.sequence(
    RegularExpression.either("async def", "def", "class"),
    BLANKS,
    CharacterClass.WORD_CHARACTER.one_or_more().captured_as(group=Found.DEFINED_NAME),
).compiled()
"""The start of a function or class, without its indentation."""

PARSE_COMMAND = "import ast, sys; ast.parse(sys.stdin.buffer.read())"
"""A program that fails when its input is not Python."""


# %% code at a commit
@dataclass(frozen=True)
class Definition:
    """A function or class and the lines it spans."""

    qualified_name: str
    """The name with those of the classes and functions around it."""

    first_line: int
    """Its first line, decorators included, counted from 1."""

    last_line: int
    """Its last line."""


def is_python(source: str) -> bool:
    """:return: Whether a text parses."""
    command = [sys.executable, "-I", "-c", PARSE_COMMAND]
    return (
        subprocess.run(command, input=source.encode(), capture_output=True).returncode
        == 0
    )


def definitions_of(source: str) -> list[Definition]:
    """:return: Every function and class of a module, outer ones first."""
    found: list[Definition] = []

    def visit(node: ast.AST, prefix: str) -> None:
        """Adds the definitions inside a node."""
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                name = f"{prefix}{child.name}"
                first_line = min(
                    [
                        child.lineno,
                        *(decorator.lineno for decorator in child.decorator_list),
                    ]
                )
                found.append(Definition(name, first_line, child.end_lineno))
                visit(child, f"{name}.")
            else:
                visit(child, prefix)

    visit(ast.parse(source), "")
    return found


@dataclass(frozen=True)
class Project:
    """A public project with a clone of its main branch and one of the commits reviewed."""

    repository_name: str
    """Owner and name on GitHub."""

    clones: Path
    """The directory of all clones."""

    @cached_property
    def main_clone(self) -> Path:
        """The clone of the main branch."""
        return self.clones / self.repository_name.replace("/", "_")

    @cached_property
    def reviewed_clone(self) -> Path:
        """The clone that receives the commits the comments were made on."""
        path = Path(f"{self.main_clone}_reviewed")
        if not path.exists():
            subprocess.run(["git", "init", "-q", "--bare", str(path)], check=True)
            address = f"https://github.com/{self.repository_name}"
            subprocess.run(
                ["git", "-C", str(path), "remote", "add", "origin", address], check=True
            )
        return path

    @cached_property
    def merges(self) -> dict[int, str]:
        """The commit on the main branch that brought in each pull request."""
        log = self._git(self.main_clone, "log", "--first-parent", "--format=%H %s")
        merges = {}
        for line in log.splitlines():
            commit, _, subject = line.partition(" ")
            if match := MERGE_SUBJECT.search(subject):
                merges[int(match[Found.SQUASHED] or match[Found.MERGED])] = commit
        return merges

    def merged_file(self, revision: str, path: str) -> str | None:
        """:return: A file of the main branch, or nothing when it does not exist there."""
        return self._git(self.main_clone, "show", f"{revision}:{path}")

    def reviewed_file(self, commit: str, path: str) -> str | None:
        """:return: A file as it stood when the comment was written."""
        fetch = [
            "timeout",
            "60",
            "git",
            "-C",
            str(self.reviewed_clone),
            "fetch",
            "-q",
            "--depth=1",
            "--filter=tree:0",
            "origin",
            commit,
        ]
        for _ in range(FETCH_ATTEMPTS):
            if subprocess.run(fetch, capture_output=True).returncode == 0:
                break
        return self._git(self.reviewed_clone, "show", f"{commit}:{path}")

    def _git(self, clone: Path, *arguments: str) -> str | None:
        """:return: What a git command prints, or nothing when it fails."""
        completed = subprocess.run(
            ["timeout", "90", "git", "-C", str(clone), *arguments],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        return completed.stdout if completed.returncode == 0 else None


# %% comments
def commented_line(diff_hunk: str) -> int | None:
    """:return: The line of the new file a hunk ends at, or nothing when it ends at a removed line."""
    header, *lines = diff_hunk.split("\n")
    start = HUNK_HEADER.match(header)
    if not lines or start is None or lines[-1].startswith("-"):
        return None
    return (
        int(start[Found.FIRST_LINE])
        + sum(not line.startswith(("-", "\\")) for line in lines)
        - 1
    )


def definitions_in(diff_hunk: str) -> list[Definition]:
    """:return: The added definitions around the line a hunk ends at, outer ones first, placed by their indentation."""
    line_number = commented_line(diff_hunk)
    around: list[Definition] = []
    outer_indentation = float("inf")
    for line in reversed(diff_hunk.split("\n")[1:]):
        text = line[1:]
        indentation = len(text) - len(text.lstrip())
        closes_bracket = text.lstrip().startswith((")", "]", "}"))
        if (
            line.startswith(("-", "\\"))
            or not text.strip()
            or closes_bracket
            or indentation >= outer_indentation
        ):
            continue
        outer_indentation = indentation
        match = DEFINITION.match(text.lstrip())
        if match and line.startswith("+"):
            around.insert(
                0, Definition(match[Found.DEFINED_NAME], line_number, line_number)
            )
    return around


def may_be_new(diff_hunk: str) -> bool:
    """:return: Whether the hunk adds a definition above the commented line, so the code is worth fetching."""
    return any(
        line.startswith("+") and DEFINITION.match(line[1:].lstrip())
        for line in diff_hunk.split("\n")[1:]
    )


def is_automatic(login: str) -> bool:
    """:return: Whether an account belongs to a program."""
    return login.endswith("[bot]") or login in {
        "Copilot",
        "copilot-pull-request-reviewer",
    }


def threads_of(events: list[dict]) -> list[list[dict]]:
    """:return: The comments grouped by thread, in the order they were written."""
    threads: dict[tuple, list[dict]] = defaultdict(list)
    for event in sorted(
        {event["comment_id"]: event for event in events}.values(),
        key=lambda event: int(event["comment_id"]),
    ):
        key = (
            event["repo_name"],
            event["number"],
            event["path"],
            event["original_commit_id"],
            event["diff_hunk"],
        )
        threads[key].append(event)
    return list(threads.values())


@dataclass(frozen=True)
class Draw:
    """The draw of one project's comments."""

    project: Project
    """The project."""

    wanted: int
    """How many comments to take."""

    ignore_author: bool
    """Whether comments of the pull request's own author are skipped."""

    def comments(
        self, threads: list[list[dict]], authors: dict[int, str], counts: Counter
    ) -> list[dict]:
        """:return: The drawn comments with their code."""
        threads = sorted(threads, key=lambda thread: int(thread[0]["comment_id"]))
        random.Random(SEED).shuffle(threads)
        taken: list[dict] = []
        per_pull_request: Counter = Counter()
        for thread in threads:
            if len(taken) == self.wanted:
                break
            first = thread[0]
            number = int(first["number"])
            if (
                is_automatic(first["actor_login"])
                or per_pull_request[number] == LIMIT_PER_PULL_REQUEST
            ):
                continue
            author = authors.get(number)
            if self.ignore_author and author in (None, first["actor_login"]):
                continue
            counts["thread of a reviewer"] += 1
            if number not in self.project.merges:
                continue
            counts["on a merged pull request"] += 1
            if (
                not may_be_new(first["diff_hunk"])
                or commented_line(first["diff_hunk"]) is None
            ):
                continue
            comment = self._with_code(thread, author, counts)
            if comment is not None:
                taken.append(comment)
                per_pull_request[number] += 1
        return taken

    def _with_code(
        self, thread: list[dict], author: str | None, counts: Counter
    ) -> dict | None:
        """:return: The comment with its code, or nothing when that code is not new."""
        first = thread[0]
        merge = self.project.merges[int(first["number"])]
        reviewed = self.project.reviewed_file(
            first["original_commit_id"], first["path"]
        )
        base = self.project.merged_file(f"{merge}^", first["path"]) or ""
        merged = self.project.merged_file(merge, first["path"]) or ""
        if reviewed is None:
            return self._from_hunk(thread, author, counts, base, merged)
        if not (is_python(base) and is_python(reviewed)):
            counts["code that does not parse"] += 1
            return None
        before = {definition.qualified_name for definition in definitions_of(base)}
        now = definitions_of(reviewed)
        line = commented_line(first["diff_hunk"])
        around = [
            definition
            for definition in now
            if definition.first_line <= line <= definition.last_line
        ]
        new = [
            definition
            for definition in around
            if definition.qualified_name not in before
        ]
        if not new:
            return None
        counts["on new code"] += 1
        return self._record(thread, author, around[-1], new[0], reviewed, merged)

    def _from_hunk(
        self,
        thread: list[dict],
        author: str | None,
        counts: Counter,
        base: str,
        merged: str,
    ) -> dict | None:
        """:return: The same, read from the hunk because the reviewed commit is gone."""
        counts["commit gone, judged from the hunk"] += 1
        diff_hunk = thread[0]["diff_hunk"]
        around = definitions_in(diff_hunk)
        if not around or around[-1].qualified_name in {
            match[Found.DEFINED_NAME] for match in DEFINITION.finditer(base)
        }:
            return None
        counts["on new code"] += 1
        shown = "\n".join(
            line[1:] for line in diff_hunk.split("\n")[1:] if not line.startswith("-")
        )
        return self._record(thread, author, around[-1], around[0], shown, merged)

    def _record(self, thread: list[dict], author: str | None, innermost: Definition, new: Definition,
                reviewed: str, merged: str) -> dict:  # fmt: skip
        """:return: Everything needed to judge the comment."""
        first = thread[0]
        line = commented_line(first["diff_hunk"])
        return {
            "comment_id": int(first["comment_id"]), "repository": first["repo_name"], "number": int(first["number"]),
            "path": first["path"], "line": line, "definition": innermost.qualified_name, "new": new.qualified_name,
            "reviewed_commit": first["original_commit_id"], "merge": self.project.merges[int(first["number"])], "title": first["title"],
            "body": first["body"],
            "replies": [{"by_author": reply["actor_login"] == author, "body": reply["body"]} for reply in thread[1:]],
            "diff_hunk": first["diff_hunk"], "reviewed": reviewed, "merged": merged,
            "span": [innermost.first_line, innermost.last_line],
        }  # fmt: skip


# %% command
def main() -> None:
    """Draws the comments of every project in the input."""
    comments_file, authors_file, clones, work_file, drawn_file = map(
        Path, sys.argv[1:6]
    )
    wanted = int(sys.argv[6])
    events: dict[str, list[dict]] = defaultdict(list)
    for line in TextFile(path=comments_file).read().splitlines():
        event = json.loads(line)
        events[event["repo_name"]].append(event)
    authors: dict[str, dict[int, str]] = defaultdict(dict)
    for line in TextFile(path=authors_file).read().splitlines():
        event = json.loads(line)
        authors[event["repo_name"]][int(event["number"])] = event["author"]
    drawn, funnel = [], {}
    for repository_name in sorted(events):
        counts: Counter = Counter()
        own_repository = repository_name == "KAOS-public/basstler"
        draw = Draw(
            Project(repository_name, clones), wanted, ignore_author=not own_repository
        )
        taken = draw.comments(
            threads_of(events[repository_name]), authors[repository_name], counts
        )
        drawn += taken
        funnel[repository_name] = dict(counts)
        print(repository_name, len(taken), dict(counts), flush=True)
    TextFile(path=work_file).write(text=json.dumps(drawn))
    public = (
        "comment_id",
        "repository",
        "number",
        "path",
        "line",
        "definition",
        "new",
        "reviewed_commit",
        "merge",
    )
    links = [{key: comment[key] for key in public} for comment in drawn]
    TextFile(path=drawn_file).write(
        text=json.dumps({"funnel": funnel, "drawn": links}, indent=1)
    )


if __name__ == "__main__":
    main()
