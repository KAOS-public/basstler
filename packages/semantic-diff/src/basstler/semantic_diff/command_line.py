"""
The ``basstler semantic-diff`` command.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubRestClient
from basstler.github.pull_request_changes import (
    MergeBaseStart,
    PullRequestChangesReader,
)
from basstler.github.repository import Repository
from basstler.github.rest_models import RestPullRequestSummary
from basstler.semantic_diff.comparison import CommitComparison
from basstler.semantic_diff.document_builder import (
    ChangeDescription,
    DocumentBuilder,
)
from basstler.semantic_diff.page import SemanticDiffPage
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which is also what its command prints through.
"""


class SemanticDiffExitCode(ExitCode):
    """
    What the command's exit status means.
    """

    SUCCESS = 0
    """
    The page and the document are written.
    """


class WrittenFile(StrEnum):
    """
    The files the command writes.
    """

    PAGE = "semantic-diff.html"
    """
    The page.
    """

    DOCUMENT = "semantic-diff.json"
    """
    The document.
    """


# %% what is compared


@dataclass(frozen=True)
class RequestedChange:
    """
    The change a command line names.
    """

    git: GitCommandRunner
    """
    The checkout it is read in.
    """

    base: str
    """
    The commit it starts from.
    """

    head: str
    """
    The commit it ends at.
    """

    description: ChangeDescription
    """
    What it is called.
    """

    @classmethod
    def of_commits(cls, git: GitCommandRunner, base: str, head: str) -> RequestedChange:
        """
        :param git: The checkout.
        :param base: Any name of the commit it starts from.
        :param head: Any name of the commit it ends at.
        :return: The change between them, called after the head's first message line.
        """
        title = git.run("show", "--no-patch", "--format=%s", head).strip()
        return cls(git, base, head, ChangeDescription(title))

    @classmethod
    def of_pull_request(
        cls, git: GitCommandRunner, repository: Repository, number: int
    ) -> RequestedChange:
        """
        :param git: The checkout.
        :param repository: The repository the pull request is opened on.
        :param number: Its number.
        :return: Its whole change, fetched when the checkout lacks it.
        """
        github = GitHubRestClient()
        changes = PullRequestChangesReader(git, github).read(
            repository, number, MergeBaseStart()
        )
        listed = RestPullRequestSummary.from_json(
            github.get(repository.pull_request_path(number))
        )
        return cls(
            git,
            changes.commits.base_commit,
            changes.commits.head_commit,
            ChangeDescription(
                f"#{number} {listed.title}", repository.pull_request_url(number)
            ),
        )


# %% the command

semantic_diff_app = App(
    name="semantic-diff",
    help="Show a change by function and class, with only the lines left to read.",
)
"""
The ``semantic-diff`` command.
"""


@semantic_diff_app.default
def semantic_diff(
    change: str,
    head: str | None = None,
    *,
    output: Path = Path(),
    repository: str | None = None,
) -> SemanticDiffExitCode:
    """
    Compare every Python function, class and value of a change's two ends, and write
    what is not proven the same as a page and as JSON.

    :param change: The number of a pull request, or the commit the change starts from.
    :param head: The commit it ends at, when the first names a commit.
    :param output: The directory the two files are written to.
    :param repository: The pull request's repository as ``owner/name``; the checkout's
        ``origin`` by default.
    :return: :attr:`SemanticDiffExitCode.SUCCESS`; a failure raises instead.
    """
    git = GitCommandRunner(Path.cwd())
    requested = (
        RequestedChange.of_pull_request(
            git, Repository.from_name_or_remote(repository, git), int(change)
        )
        if head is None
        else RequestedChange.of_commits(git, change, head)
    )
    document = DocumentBuilder(
        CommitComparison.between(git, requested.base, requested.head),
        requested.description,
    ).document()
    output.mkdir(parents=True, exist_ok=True)
    page = output / WrittenFile.PAGE
    TextFile(page).write(SemanticDiffPage(document).html())
    TextFile(output / WrittenFile.DOCUMENT).write(
        f"{json.dumps(document.to_json(), indent=1)}\n"
    )
    counts = ", ".join(
        f"{count.lines_left} of {count.git_lines} changed lines of {count.part}"
        for count in document.counts
    )
    logger.info(f"Left to read: {counts}. Page: {page.as_posix()}")
    return SemanticDiffExitCode.SUCCESS
