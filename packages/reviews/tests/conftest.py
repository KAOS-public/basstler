"""
The shared fixtures this distribution's tests use.
"""

from __future__ import annotations

import pytest

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fixtures import (
    package_environment_of_the_suite,
    python3_directory,
)
from basstler_testing.review_fixtures import (
    paginated_client,
)
from .upstream_reviews.test_action import FORK, Fork, git

# %% the fixtures pytest finds here

__all__ = [
    "package_environment_of_the_suite",
    "paginated_client",
    "python3_directory",
]


@pytest.fixture
def fork(tmp_path, monkeypatch) -> Fork:
    """:return: A clone of an empty fork with one commit on its default branch."""
    for variable, value in {
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }.items():
        monkeypatch.setenv(variable, value)
    remote = tmp_path / FORK.owner / f"{FORK.name}.git"
    remote.parent.mkdir()
    git(
        tmp_path,
        GitSubcommand.INITIALIZE,
        GitOption.QUIET,
        GitOption.BARE,
        GitOption.INITIAL_BRANCH.join_value(value="main"),
        str(remote),
    )
    clone = tmp_path / "clone"
    git(tmp_path, RemoteSubcommand.CLONE, GitOption.QUIET, remote.as_uri(), str(clone))
    (clone / "project.txt").write_text("project\n", encoding="utf-8")
    git(clone, GitSubcommand.ADD, "project.txt")
    git(clone, GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "Project")
    git(
        clone,
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{SymbolicReference.HEAD}:main",
    )
    return Fork(clone=clone, remote=remote)
