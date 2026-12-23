"""
A repository with open pull requests, held in a bare one standing in for GitHub's.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import (
    ScratchRepository,
    initialize_bare_repository,
)

BASE_BRANCH = "main"
"""
The branch the pull requests are opened on.
"""


class ExampleChange(StrEnum):
    """
    The changes the example pull requests make, each named as its dataset directory.
    """

    RENAMES_GREETING = "rename-greeting"
    """
    Renames a function and its one caller.
    """

    CALLS_BY_OLD_NAME = "call-by-old-name"
    """
    Adds a caller by the old name, so it merges with the rename and fails with it.
    """

    ADDS_NOTES = "harmless-notes"
    ADDS_LICENCE = "harmless-licence"
    ADDS_COLOURS = "harmless-colours"

    REWORDS_GREETING = "other-greeting"
    """
    Rewords the renamed function, so git finds a conflict with the rename.
    """

    BREAKS_MAIN = "broken-main"
    """
    Fails on its own.
    """


@dataclass(frozen=True, kw_only=True)
class ExampleHub:
    """
    A clone and the bare repository it is a clone of, which holds each pull request's
    head as GitHub does.
    """

    checkout: ScratchRepository
    """
    The clone landing runs in.
    """

    path: Path
    """
    The bare repository.
    """

    @property
    def git(self) -> GitCommandRunner:
        """
        Git in the bare repository.
        """
        return GitCommandRunner(working_directory=self.path)

    def commit(self, *, change: str, parent: str | None) -> str:
        """
        :param change: The dataset directory whose files the commit writes.
        :return: The commit writing them on *parent*.
        """
        files = {
            path.name: TextFile(path=path).read().removesuffix("\n")
            for path in (DatasetLocation.LANDING / change).glob("*.py")
        }
        return self.checkout.git.commit_files(
            parent=parent, files=files, message=change
        )

    def publish(self, *, commit: str, reference: str) -> None:
        """
        Put *reference* of the bare repository at *commit*.
        """
        self.checkout.run_git(
            "push", "--quiet", "--force", str(self.path), f"{commit}:{reference}"
        )

    def head_of_main(self) -> str:
        """
        :return: The commit the bare repository's base branch is at.
        """
        return self.git.commit_at(reference=f"refs/heads/{BASE_BRANCH}")

    def move_main(self, *, change: ExampleChange) -> str:
        """
        :return: The commit of *change* the base branch now is at.
        """
        commit = self.commit(change=change, parent=self.head_of_main())
        self.publish(commit=commit, reference=f"refs/heads/{BASE_BRANCH}")
        return commit

    def open_pull_request(self, *, number: int, change: ExampleChange) -> GitCommit:
        """
        :return: The head of the pull request now open for *change*.
        """
        commit = self.commit(change=change, parent=self.head_of_main())
        self.publish(commit=commit, reference=f"refs/pull/{number}/head")
        return GitCommit(object_hash=commit)


@pytest.fixture
def example_hub(tmp_path: Path) -> ExampleHub:
    """
    :return: The example project, with no pull request open.
    """
    checkout = ScratchRepository.create(parent_directory=tmp_path)
    hub = ExampleHub(
        checkout=checkout, path=initialize_bare_repository(tmp_path / "hub.git")
    )
    hub.publish(
        commit=hub.commit(change=BASE_BRANCH, parent=None),
        reference=f"refs/heads/{BASE_BRANCH}",
    )
    checkout.run_git("remote", "add", "origin", str(hub.path))
    return hub
