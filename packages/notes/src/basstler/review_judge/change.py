"""
The change of a pull request at one commit, as a judge reads it.
"""

from __future__ import annotations

import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.client import GitHubReader
from basstler.github.repository import PullRequestReference
from basstler.github.rest_models import RestPullRequestSummary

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

    difference: str
    """
    The unified diff from where the pull request branched off to :attr:`commit`.
    """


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
        self.git.fetch(self.remote, judged.object_hash, summary.base.commit)
        branched_off_at = self.git.run(
            "merge-base", summary.base.commit, judged.object_hash
        )
        return PullRequestChange(
            pull_request,
            summary.title,
            judged,
            self.git.run(
                "diff",
                GitOption.NO_COLOR,
                GitOption.NO_EXTERNAL_DIFF,
                GitOption.FIND_RENAMES,
                branched_off_at,
                judged.object_hash,
            ),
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
