"""
Writes, for each merged pull request, the Python files the review triage calls
mechanical and the kinds of change it saw: ``python
experiments/triage-import-changes/measure_pull_requests.py <clone> <output>``.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubReader
from basstler.github.pull_request_changes import PullRequestChangesReader
from basstler.github.repository import Repository
from basstler.review_triage.triage import PullRequestTriager
from basstler.text_file import TextFile

PULL_REQUESTS = Path(__file__).parent / "pull-requests.tsv"
"""
The number, base commit and head commit of each pull request, as GitHub gives them.
"""


@dataclass(frozen=True, kw_only=True)
class ListedPullRequest(GitHubReader):
    """
    Answers with one listed pull request, without its description: none of the 139
    declares a rename there.
    """

    number: int
    """
    Its number.
    """

    base: str
    """
    The commit its base branch pointed at.
    """

    head: str
    """
    Its last commit.
    """

    def get(self, *, path: str) -> Any:
        return {
            "number": self.number,
            "node_id": "",
            "body": "",
            "base": {"ref": "base", "sha": self.base},
            "head": {"ref": "head", "sha": self.head},
        }

    def get_pages(self, *, path: str) -> list[Any]:
        return [self.get(path=path)]


def main(clone: str, output: str, listed: str = str(PULL_REQUESTS)) -> None:
    """
    :param clone: A clone of basstler holding every commit listed.
    :param output: The JSON file to write.
    :param listed: Another list like :data:`PULL_REQUESTS`, such as one of commits.
    """
    git = GitCommandRunner(working_directory=Path(clone))
    found = {}
    for line in TextFile(path=Path(listed)).read().splitlines():
        number, base, head = line.split("\t")
        github = ListedPullRequest(number=int(number), base=base, head=head)
        changes = PullRequestChangesReader(git=git, github=github).read(
            repository=Repository(owner="KAOS-public", name="basstler"),
            number=int(number),
        )
        outcome = PullRequestTriager().triage(changes=changes)
        python = [f for f in outcome.files if f.change.path.suffix in (".py", ".pyi")]
        mechanical = {
            file.change.path.as_posix(): sorted(file.kinds)
            for file in outcome.mechanical_files
            if file in python
        }
        found[number] = {"python_files": len(python), "mechanical": mechanical}
        print(number, len(python), len(mechanical), flush=True)
    TextFile(path=Path(output)).write(text=json.dumps(found, indent=1) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
