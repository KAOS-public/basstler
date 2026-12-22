"""
The change of a pull request at one commit, as a judge reads it.
"""

from __future__ import annotations

import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.git.commit import GitCommit
from basstler.github.client import GitHubReader
from basstler.github.repository import PullRequestReference
from basstler.github.rest_models import RestPullRequestSummary
from basstler.review_judge.prompts import JudgeTemplate

# %% what an outline shows


class DefinitionKeyword(StrEnum):
    """
    How an added line opens that defines something, in Python or in a Markdown document.
    """

    CLASS = "class "
    FUNCTION = "def "
    COROUTINE = "async def "
    HEADING = "#"


# %% the change


@dataclass(frozen=True)
class PullRequestChange:
    """
    What a pull request changes, up to one of its commits.

    Its description is left out: it can be edited after a review, and would then tell
    the judge what the owner said.
    """

    pull_request: PullRequestReference
    """
    The pull request.
    """

    title: str
    """
    Its title.
    """

    commit: GitCommit
    """
    The commit judged.
    """

    file_differences: tuple[str, ...]
    """
    The unified diff of each changed file, from where the pull request branched off to
    :attr:`commit`.
    """

    def parts(self, character_limit: int) -> tuple[str, ...]:
        """
        >>> change = PullRequestChange(None, "", None, ("aa", "b", "cccc", "d"))
        >>> change.parts(3)
        ('aa\\nb', 'cccc', 'd')

        :param character_limit: How long one part may be; a file longer than that is a
            part of its own.
        :return: The whole diff in parts of whole files, in order.
        """
        parts: list[str] = []
        for difference in self.file_differences:
            if parts and len(parts[-1]) + len(difference) <= character_limit:
                parts[-1] = f"{parts[-1]}\n{difference}"
            else:
                parts.append(difference)
        return tuple(parts)

    def outline(self, character_limit: int) -> str:
        """
        :param character_limit: How long the list of definitions may be.
        :return: The files the change touches, and the classes, functions and headings
            it adds to them.
        """
        return JudgeTemplate.OUTLINE.render(
            change=self,
            files=[
                [
                    difference.partition("\n")[0],
                    *(
                        line.removeprefix("+")
                        for line in difference.splitlines()
                        if line.startswith("+")
                        and line.removeprefix("+")
                        .lstrip()
                        .startswith(tuple(DefinitionKeyword))
                    ),
                ]
                for difference in self.file_differences
            ],
            character_limit=character_limit,
        )


# %% reading it


@dataclass(frozen=True)
class ChangeReader:
    """
    Reads the changes of the pull requests of a clone's repository.
    """

    git: GitCommandRunner
    """
    The clone, which fetches the commits it lacks.
    """

    github: GitHubReader
    """
    Answers what a pull request is at.
    """

    file_character_limit: int = 60_000
    """
    How much is shown of one file's diff; a longer one is mostly generated.
    """

    remote: str = "origin"
    """
    The remote the pull requests' repository is fetched from.
    """

    def read(
        self, pull_request: PullRequestReference, commit: GitCommit | None = None
    ) -> PullRequestChange:
        """
        :param pull_request: The pull request to read.
        :param commit: The commit to read it at, its latest when ``None``.
        :return: Its change up to that commit.
        :raises GitCommandFailed: If the remote no longer holds the commit.
        """
        summary = RestPullRequestSummary.from_json(
            self.github.get(
                pull_request.repository.pull_request_path(pull_request.number)
            )
        )
        judged = commit or GitCommit(summary.head.commit)
        if self.git.is_shallow:
            self.git.run("fetch", GitOption.QUIET, GitOption.FULL_HISTORY, self.remote)
        self.git.fetch(self.remote, judged.object_hash, summary.base.commit)
        branched_off_at = self.git.run(
            "merge-base", summary.base.commit, judged.object_hash
        )
        return PullRequestChange(
            pull_request,
            summary.title,
            judged,
            self._file_differences(branched_off_at, judged.object_hash),
        )

    def _file_differences(self, base: str, head: str) -> tuple[str, ...]:
        """
        :param base: The commit a change starts from.
        :param head: The commit it ends at.
        :return: The unified diff of each file changed between them.
        """
        difference = self.git.run(
            "diff",
            GitOption.NO_COLOR,
            GitOption.NO_EXTERNAL_DIFF,
            GitOption.FIND_RENAMES,
            base,
            head,
        )
        header = GitOutputMarker.FILE_DIFFERENCE_HEADER
        return tuple(
            f"{header}{file_difference}"[: self.file_character_limit].rstrip()
            for file_difference in f"\n{difference}".split(f"\n{header}")[1:]
        )

    @contextmanager
    def files_at(self, commit: GitCommit) -> Iterator[Path]:
        """
        :param commit: A commit the clone holds.
        :return: A directory holding its files and no git history, deleted afterwards.
        """
        with tempfile.TemporaryDirectory(prefix="basstler-judged-") as scratch:
            archive = Path(scratch) / "files.tar"
            files = Path(scratch) / "files"
            self.git.run("archive", GitOption.OUTPUT, str(archive), commit.object_hash)
            with tarfile.open(archive) as opened:
                opened.extractall(files, filter="data")
            yield files
