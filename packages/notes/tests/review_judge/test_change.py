"""
Tests for review_judge/change.py: a pull request's change as it was at one commit.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.repository import PullRequestReference
from basstler.review_judge.change import ChangeReader, PullRequestChange

from basstler.text_file import TextFile

from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.scratch_repository import ScratchRepository

from .samples import pull_request


@pytest.fixture
def reviewed_commit(scratch_repository: ScratchRepository) -> GitCommit:
    """
    :return: The first of a pull request's two commits, the project's ``main`` having
        moved on since the pull request branched off.
    """
    scratch_repository.write("kept.py", "KEPT = 1\n")
    scratch_repository.commit_everything("base")
    scratch_repository.run_git("checkout", "--quiet", "-b", "change")
    scratch_repository.write("added.py", "SIZE = 1\n")
    scratch_repository.commit_everything("reviewed")
    reviewed = GitCommit(scratch_repository.git.commit_at("HEAD"))
    scratch_repository.write("added.py", "SIZE = 2\n")
    scratch_repository.commit_everything("answers the review")
    scratch_repository.run_git("checkout", "--quiet", "-")
    scratch_repository.write("kept.py", "KEPT = 2\n")
    scratch_repository.commit_everything("main moved on")
    scratch_repository.add_remote("origin", str(scratch_repository.project_root))
    return reviewed


@pytest.fixture
def reader(
    scratch_repository: ScratchRepository, reviewed_commit: GitCommit
) -> ChangeReader:
    """
    :return: A reader of the pull request's change.
    """
    reference: PullRequestReference = pull_request()
    repository = {"full_name": reference.repository.full_name}
    git = scratch_repository.git
    github = RecordedGitHubClient(
        responses={
            reference.repository.pull_request_path(reference.number): {
                "number": reference.number,
                "html_url": reference.url,
                "title": "Add a size",
                "body": "The owner said to name the unit.",
                "state": "open",
                "merged_at": None,
                "head": {
                    "ref": "change",
                    "sha": git.commit_at("change"),
                    "repo": repository,
                },
                "base": {
                    "ref": "main",
                    "sha": git.commit_at("HEAD"),
                    "repo": repository,
                },
            }
        }
    )
    return ChangeReader(git, github)


def test_the_latest_commit_is_read_when_none_is_named(reader, scratch_repository):
    """
    A judge asked about a pull request reads it as it is now.
    """
    change = reader.read(pull_request())

    assert change.title == "Add a size"
    assert change.commit.object_hash == scratch_repository.git.commit_at("change")
    [difference] = change.file_differences
    assert "+SIZE = 2" in difference.splitlines()


def test_a_named_commit_is_read_without_what_came_after(reader, reviewed_commit):
    """
    Neither the commits answering the review nor what main gained show in the change.
    """
    change = reader.read(pull_request(), reviewed_commit)

    [difference] = change.file_differences
    assert [
        line
        for line in difference.splitlines()
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    ] == ["+SIZE = 1"]


def test_a_shallow_clone_gets_the_history_the_change_starts_from(
    reader, scratch_repository, tmp_path
):
    """
    A cloud session's clone is shallow, where two commits may share no known ancestor.
    """
    shallow = tmp_path / "shallow"
    scratch_repository.run_git(
        "clone",
        "--quiet",
        "--depth=1",
        scratch_repository.project_root.as_uri(),
        shallow,
    )

    change = replace(reader, git=GitCommandRunner(shallow)).read(pull_request())

    assert change == reader.read(pull_request())


def test_a_change_is_split_into_parts_of_whole_files():
    """
    No file is cut, and nothing of the change is lost or read twice.
    """
    change = PullRequestChange(
        pull_request(), "", GitCommit("0" * 40), ("aaa", "bb", "ccccccc", "d")
    )

    assert change.parts(6) == ("aaa\nbb", "ccccccc", "d")


def test_the_outline_shows_the_files_and_what_they_define():
    """
    Enough to see the design of a change too long to read at once.
    """
    change = PullRequestChange(
        pull_request(),
        "Add a pipe",
        GitCommit("0" * 40),
        ("diff --git a/pipe.py b/pipe.py\n+class Pipe:\n+    size = 1\n-class Old:",),
    )
    outline = change.outline(1000)
    assert "a/pipe.py" in outline
    assert "class Pipe:" in outline
    assert "size = 1" not in outline
    assert "class Old:" not in outline


def test_the_files_of_a_commit_come_without_history(reader, reviewed_commit):
    """
    Nothing in the directory leads to a later commit.
    """
    with reader.files_at(reviewed_commit) as files:
        assert {path.name for path in files.iterdir()} == {"kept.py", "added.py"}
        assert TextFile(files / "added.py").read() == "SIZE = 1\n"
