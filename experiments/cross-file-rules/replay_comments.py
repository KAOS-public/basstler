"""
Runs a rule at the commits where a reviewer asked by hand for what it finds, and at the
last commit of the same pull request.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path, PurePosixPath

from cyclopts import App

from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import Hit
from basstler.cross_file_rules.rules import CROSS_FILE_RULES
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

app = App(help="Replay a rule where a reviewer asked for it by hand.")
"""
The command line.
"""


@dataclass(frozen=True)
class ReviewRequest:
    """
    A place where a reviewer asked for the change a rule asks for.
    """

    rule: str
    """
    The rule's name.
    """

    pull_request: int
    """
    The number of the pull request commented on.
    """

    commit: str
    """
    The commit commented on.
    """

    path: str
    """
    The file commented on.
    """

    first_line: int
    """
    The first line commented on.
    """

    last_line: int
    """
    The last line commented on.
    """


@cache
def code_at(checkout: Path, commit: str) -> RepositoryCode:
    """
    :param checkout: A clone.
    :param commit: A commit, fetched first.
    :return: Its code.
    """
    git = GitCommandRunner(checkout)
    git.run("fetch", "--quiet", "--depth=1", "origin", commit)
    return RepositoryCode.at_revision(
        checkout, git.run("rev-parse", "FETCH_HEAD").strip()
    )


@cache
def hits_at(checkout: Path, commit: str, rule: str) -> tuple[Hit, ...]:
    """
    :param checkout: A clone.
    :param commit: A commit.
    :param rule: The name of a rule.
    :return: What the rule reports there.
    """
    return tuple(CROSS_FILE_RULES[rule].hits(code_at(checkout, commit)))


def names_reported(checkout: Path, request: ReviewRequest) -> set[str]:
    """
    :param checkout: A clone.
    :param request: A place asked about: lines, or a whole class when the comment is on
        its header.
    :return: The last two names (class and member) of each place reported there.
    """
    code = code_at(checkout, request.commit)
    file = PurePosixPath(request.path)
    first, last = request.first_line, request.last_line
    for one in code.classes:
        lines = code.lines(one) if one.file == file else ()
        header = [
            one.lines.first + number
            for number, line in enumerate(lines)
            if line.startswith(f"class {one.name}")
        ]
        if request.last_line in header[:1]:
            first, last = one.lines.first, one.lines.last
    return {
        ".".join(place.name.split(".")[-2:])
        for hit in hits_at(checkout, request.commit, request.rule)
        for place in hit.places
        if place.file == file
        and place.lines.first <= last
        and place.lines.last >= first
    }


@app.default
def replay(checkout: Path, requests: Path, outcomes: Path) -> None:
    """
    Write for every request whether the rule reports the place at the commit commented
    on, and whether it is silent about it at the pull request's last commit.

    :param checkout: A clone of the repository.
    :param requests: The places asked about, as JSON.
    :param outcomes: Where the outcome of each is written, without its place.
    """
    lines = []
    for fields in json.loads(TextFile(requests).read()):
        request = ReviewRequest(**fields)
        before = names_reported(checkout, request)
        head = f"refs/pull/{request.pull_request}/head"
        after = {
            ".".join(place.name.split(".")[-2:])
            for hit in hits_at(checkout, head, request.rule)
            for place in hit.places
        }
        outcome = {
            "rule": request.rule,
            "pull_request": request.pull_request,
            "commit": request.commit,
            "fires": bool(before),
            "silent_after": bool(before) and not before & after,
        }
        print(outcome, request.path, request.last_line, before)
        lines.append(json.dumps(outcome) + "\n")
    TextFile(outcomes).write("".join(lines))


if __name__ == "__main__":
    app()
