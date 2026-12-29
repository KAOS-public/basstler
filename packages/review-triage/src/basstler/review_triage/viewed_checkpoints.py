"""
The head commits the files of a pull request were last seen viewed at, kept in the clone
the triage runs in.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Annotated

from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.repository import PullRequestReference
from basstler.github.review_models import Author
from basstler.github.wire_form import CommitObjectHash
from basstler.json_model import ValidatedJSONModel
from basstler.locations import FileSuffix
from basstler.review_triage.locations import ReviewTriageStateLocation
from basstler.text_file import TextFile

# %% the file


class ViewedCheckpointFile(ValidatedJSONModel):
    """
    The head commit each account was last seen to have viewed each file of one pull
    request at.
    """

    commits_by_login: dict[
        str, dict[PurePosixPath, Annotated[GitCommit, CommitObjectHash()]]
    ] = field(default_factory=dict)
    """
    The head commit by each file's path, by the login of the account.
    """


# %% reading and recording


@dataclass(frozen=True, kw_only=True)
class ViewedCheckpoints:
    """
    The heads one pull request's files were last seen viewed at, for each account.
    """

    path: Path
    """
    The file keeping them.
    """

    @classmethod
    def from_clone(
        cls, *, git: GitCommandRunner, pull_request: PullRequestReference
    ) -> ViewedCheckpoints:
        """
        :param git: The clone the triage runs in.
        :param pull_request: The pull request.
        :return: The checkpoints the clone keeps of it, shared by its worktrees.
        """
        directory = git.repository_state_path(
            location=ReviewTriageStateLocation.VIEWED_CHECKPOINTS
        )
        repository = pull_request.repository
        file_name = f"{pull_request.number}{FileSuffix.JSON}"
        return cls(path=directory / repository.owner / repository.name / file_name)

    def read_file(self) -> ViewedCheckpointFile:
        """
        :return: What is recorded, nothing before the first record.
        """
        if not self.path.is_file():
            return ViewedCheckpointFile()
        return ViewedCheckpointFile.from_json(
            data=json.loads(TextFile(path=self.path).read())
        )

    def viewed_commits(self, *, viewer: Author) -> Mapping[PurePosixPath, GitCommit]:
        """
        :param viewer: An account.
        :return: The head commit the account was last seen to have viewed each file at,
            by the file's path.
        """
        return self.read_file().commits_by_login.get(viewer.login, {})

    def record(
        self, *, viewer: Author, head_commit: GitCommit, paths: frozenset[PurePosixPath]
    ) -> None:
        """
        :param viewer: An account.
        :param head_commit: The pull request's head commit.
        :param paths: The files the account has viewed at it.
        """
        if not paths:
            return
        recorded = self.read_file().commits_by_login
        viewed_commits = {
            **recorded.get(viewer.login, {}),
            **dict.fromkeys(paths, head_commit),
        }
        updated = ViewedCheckpointFile(
            commits_by_login={**recorded, viewer.login: viewed_commits}
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=self.path).write(text=json.dumps(updated.to_json(), indent=2))
