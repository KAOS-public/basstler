"""
The ``basstler behaviour-diff`` command.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

from cyclopts import App

from basstler.behaviour_diff.behaviour import BehaviourDiff
from basstler.behaviour_diff.behaviour_page import BehaviourPage
from basstler.exit_codes import ExitCode
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.github.client import GitHubRestClient
from basstler.github.pull_request_changes import PullRequestChangesReader
from basstler.github.repository import Repository
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% exit statuses


class BehaviourDiffExitCode(ExitCode):
    """
    What the exit status of ``basstler behaviour-diff`` means.
    """

    SUCCESS = 0
    """
    The page and the document are written, whether or not a function does something else.
    """


# %% what is compared


@dataclass(frozen=True, kw_only=True)
class ChangeName:
    """
    The words a user names a change with.
    """

    first: str
    """
    A pull request's number, or the commit before the change.
    """

    second: str | None = None
    """
    The commit after the change, ``None`` with a pull request.
    """

    @property
    def title(self) -> str:
        """
        The change as a page's title.
        """
        if self.second is None:
            return f"Behaviour diff of #{self.first}"
        return f"Behaviour diff of {self.first[:12]} to {self.second[:12]}"

    def commits(self, git: GitCommandRunner) -> CommitRange:
        """
        :param git: The checkout the commits are looked up in.
        :return: The commits before and after the change. For a merged pull request these
            are the merge commit's first parent and the merge commit, for an open one its
            merge base and its head.
        """
        if self.second is not None:
            return CommitRange(
                git=git,
                base_commit=git.commit_at(reference=self.first),
                head_commit=git.commit_at(reference=self.second),
            )
        merge = git.run(
            "log",
            GitOption.FIRST_PARENT,
            "--max-count=1",
            "--format=%H",
            f"--grep=^Merge pull request #{self.first} ",
            "origin/HEAD" if git.commit_or_none(reference="origin/HEAD") else "HEAD",
        ).strip()
        if merge:
            return CommitRange(
                git=git,
                base_commit=git.commit_at(reference=f"{merge}^1"),
                head_commit=merge,
            )
        return (
            PullRequestChangesReader(git=git, github=GitHubRestClient())
            .read(
                repository=Repository.from_name_or_remote(name=None, git=git),
                number=int(self.first),
            )
            .commits
        )


# %% the command

behaviour_diff_app = App(
    name="behaviour-diff",
    help="Show what the functions a change touches do differently, from real calls.",
)
"""
The ``behaviour-diff`` command.
"""


@behaviour_diff_app.default
def behaviour_diff(
    change: str,
    head: str | None = None,
    *,
    output: Path = Path("behaviour-diff"),
    processes: int = 4,
    include_unchanged: bool = False,
) -> BehaviourDiffExitCode:
    """
    Run the same calls of each changed function before and after a change, and write a page
    and a JSON document showing what came out differently.

    .. warning:: This runs the code of both commits and their tests on this machine, without
        your credentials and with an empty home directory, but with your rights.

    :param change: A pull request's number, or the commit before the change.
    :param head: The commit after the change, when *change* is no pull request.
    :param output: Where the page and the document go, named with ``.html`` and ``.json``.
    :param processes: How many processes run at once.
    :param include_unchanged: Also run the functions that were only moved or reformatted.
    :return: :attr:`BehaviourDiffExitCode.SUCCESS`; a failure raises instead.
    """
    name = ChangeName(first=change, second=head)
    work = Path(tempfile.mkdtemp(prefix="behaviour-diff-"))
    report = BehaviourDiff(
        change=name.commits(GitCommandRunner(working_directory=Path.cwd())),
        work=work,
        processes=processes,
        runs_unchanged=include_unchanged,
    ).report()
    page = BehaviourPage(title=name.title, report=report)
    html, document = output.with_suffix(".html"), output.with_suffix(".json")
    TextFile(path=html).write(text=page.render())
    TextFile(path=document).write(text=json.dumps(page.document(), indent=1))
    logger.info(f"Wrote {html.as_posix()} and {document.as_posix()}")
    return BehaviourDiffExitCode.SUCCESS
