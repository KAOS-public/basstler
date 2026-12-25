"""
The ``basstler own-tests`` command.
"""

from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter

from basstler.git.commands import GitCommandRunner
from basstler.own_tests.comparison import OwnTestComparison
from basstler.own_tests.page import OwnTestsPage
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which prints the command's answer.
"""

own_tests_app = App(
    name="own-tests",
    help="Show what a pull request's own tests say of the code before and after it.",
)
"""
The command.
"""


@dataclass(frozen=True, kw_only=True)
class ChangeEnds:
    """
    The two commits of a change and what it is called.

    .. note:: Taken from the experiment ``claims-from-runs`` at ``439f33d5f``.
    """

    title: str
    """
    What it is called.
    """

    base: str
    """
    The commit before the change.
    """

    head: str
    """
    The commit after it.
    """

    @classmethod
    def of_pull_request(
        cls, *, git: GitCommandRunner, number: int, remote: str
    ) -> ChangeEnds:
        """
        :param remote: The remote the pull request is on.
        :return: Its merge commit and that commit's first parent once merged, otherwise
            its head and where it left the default branch.
        """
        git.run("fetch", "--quiet", remote, "HEAD")
        landed = git.commit_at(reference="FETCH_HEAD")
        title = f"Pull request #{number}"
        merges = git.run(
            "log",
            "--merges",
            "--format=%H",
            "--fixed-strings",
            f"--grep=Merge pull request #{number} from",
            landed,
        ).split()
        if merges:
            base = git.commit_at(reference=f"{merges[0]}^1")
            return cls(title=title, base=base, head=merges[0])
        git.run("fetch", "--quiet", remote, f"refs/pull/{number}/head")
        head = git.commit_at(reference="FETCH_HEAD")
        base = git.merge_base(first=landed, second=head)
        return cls(title=title, base=base, head=head)


@own_tests_app.default
def show_own_tests(
    *change: Annotated[
        str, Parameter(help="A pull request's number, or a base and a head commit.")
    ],
    output: Path = Path("own-tests"),
    values: bool = False,
    seconds: float = 240,
    remote: str = "origin",
) -> None:
    """
    Run the tests a change adds or edits on the code before and after it, and write what
    came back differently as a page and as JSON.

    .. warning:: This runs the change's code: use a machine without secrets.

    :param change: A pull request's number, or a base and a head commit.
    :param output: Where to write, without the suffix.
    :param values: Whether to compare what the changed functions give back too.
    :param seconds: How long the tests may run, installing aside.
    :param remote: The remote a pull request is on.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    ends = (
        ChangeEnds.of_pull_request(git=git, number=int(change[0]), remote=remote)
        if len(change) == 1
        else ChangeEnds(
            title=f"{change[0]} to {change[1]}",
            base=git.commit_at(reference=change[0]),
            head=git.commit_at(reference=change[1]),
        )
    )
    with tempfile.TemporaryDirectory(prefix="basstler-own-tests-") as directory:
        page = OwnTestsPage(
            result=OwnTestComparison(
                git=git,
                title=ends.title,
                base=ends.base,
                head=ends.head,
                records_values=values,
                seconds=seconds,
                report=logger.info,
            ).result(directory=Path(directory))
        )
        TextFile(path=output.with_suffix(".html")).write(text=page.html())
        TextFile(path=output.with_suffix(".json")).write(
            text=json.dumps(page.document(), indent=1, ensure_ascii=False) + "\n"
        )
    counts = Counter(test.label for test in page.tests)
    for label, count in counts.items():
        logger.info(f"{count:4} {label}")


def main() -> None:
    """
    Run the command.
    """
    own_tests_app(sys.argv[1:])


if __name__ == "__main__":
    main()
