"""
Tests for the repository of a checkout itself.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git.branch import Branch
from basstler.git.commands import GitCommandRunner
from basstler.git.local_repository import LocalRepository

# %% the default branch


@pytest.fixture
def repository(tmp_path: Path) -> LocalRepository:
    """
    :return: A repository with one commit on a branch named ``work``.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet", "--initial-branch=work")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    git.run("commit", "--quiet", "--allow-empty", "--message=initial commit")
    return LocalRepository(git=git)


def test_the_default_branch_is_the_one_origin_checks_out(repository: LocalRepository):
    """
    It wins over a branch that merely has a usual name.
    """
    repository.git.run("branch", "main")
    repository.git.run("update-ref", "refs/remotes/origin/team/develop", "HEAD")
    repository.git.run(
        "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/team/develop"
    )

    assert repository.default_branch == Branch(
        repository=repository, name="team/develop"
    )


@pytest.mark.parametrize(
    "reference", ["refs/heads/master", "refs/remotes/origin/master"]
)
def test_without_origin_s_word_it_is_the_usual_name_that_exists(
    repository: LocalRepository, reference: str
):
    """
    Whether it exists here or on origin.
    """
    repository.git.run("update-ref", reference, "HEAD")

    assert repository.default_branch.name == "master"


def test_with_no_branch_of_a_usual_name_it_is_the_first_of_them(
    repository: LocalRepository,
):
    """
    A clone that knows neither still has an answer.
    """
    assert repository.default_branch.name == "main"
