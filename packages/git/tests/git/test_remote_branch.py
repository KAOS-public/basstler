"""
Tests for reading and writing any named branch of a remote without a checkout.
"""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import pytest

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.json_model import JSONSerializable, ValidatedJSONModel

from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.constants.stack import RemoteName

# %% helpers


def branch_on_fork(checkout: ForkCheckout, name: str) -> RemoteBranch:
    """
    :return: The branch called *name* on the checkout's fork remote.
    """
    return RemoteBranch(
        repository=Remote(
            git=GitCommandRunner(working_directory=checkout.project_root),
            location=RemoteName.ORIGIN,
        ),
        name=name,
    )


def file_on_remote(checkout: ForkCheckout, branch: str, path: str) -> str:
    """
    :return: The file's text on the fork's bare repository, stripped.
    """
    return subprocess.run(
        ["git", "show", f"{branch}:{path}"],
        cwd=checkout.fork_path,
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout.strip()


class CountedApples(ValidatedJSONModel):
    """
    A model written out as the JSON object of its fields.
    """

    apples: int
    """
    How many apples there are.
    """


@dataclass(frozen=True, kw_only=True)
class CountedPears(JSONSerializable):
    """
    A value that writes its own JSON object.
    """

    pears: int
    """
    How many pears there are.
    """

    def to_json(self) -> dict[str, Any]:
        return {"pears": self.pears}


# %% writing and reading a named branch


def test_a_missing_branch_does_not_exist_and_has_no_tip(fork_checkout):
    """
    A missing branch does not exist and has no tip.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")

    assert not branch.exists()
    assert branch.fetch() is None


def test_a_reachable_branch_is_fetched_to_its_tip(fork_checkout):
    """
    A reachable branch is fetched to its tip.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"a/file.txt": "content"}, message="Write a file")

    assert branch.fetch_if_reachable() == branch.fetch()


def test_a_missing_branch_is_not_fetched_without_a_warning(fork_checkout, caplog):
    """
    A missing branch is not fetched without a warning.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")

    assert branch.fetch_if_reachable() is None
    assert caplog.records == []


def test_a_missing_branch_of_a_reachable_remote_has_no_tip_to_read(fork_checkout):
    """
    The remote answered, so nothing is raised.
    """
    assert branch_on_fork(fork_checkout, "notes/someone").read_tip() is None


@pytest.mark.parametrize("published", ["someone/topic", "a/longer/way/to/topic"])
def test_a_branch_whose_name_ends_in_the_missing_one_s_is_another(
    fork_checkout, published
):
    """
    The remote has only the longer name, so the shorter one is a missing branch.
    """
    branch_on_fork(fork_checkout, published).write(
        files={"a/file.txt": "content"}, message="Write a file"
    )
    missing = branch_on_fork(fork_checkout, "topic")

    assert not missing.exists()
    assert missing.fetch() is None
    assert missing.read_tip() is None


def test_the_tip_of_a_branch_is_read(fork_checkout):
    """
    A branch that is there reads as a fetch of it does.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"a/file.txt": "content"}, message="Write a file")

    assert branch.read_tip() == branch.fetch()


def test_a_remote_that_cannot_be_read_is_no_missing_branch(fork_checkout, tmp_path):
    """
    Whether the branch is there stays unknown, which a caller must be able to say.
    """
    gone = Remote(
        git=GitCommandRunner(working_directory=fork_checkout.project_root),
        location=str(tmp_path / "gone"),
    )

    with pytest.raises(GitCommandFailed):
        RemoteBranch(repository=gone, name="notes/someone").read_tip()


def test_a_fetch_that_fails_is_raised(fork_checkout):
    """
    A fetch that fails is raised.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"a/file.txt": "content"}, message="Write a file")
    fork_checkout.lock_reference(reference=branch.local_reference)

    with pytest.raises(GitCommandFailed):
        branch.fetch()


def test_a_fetch_that_fails_is_warned_about_where_the_branch_is_only_wanted_if_reachable(
    fork_checkout, caplog
):
    """
    A fetch that fails is warned about where the branch is only wanted if reachable.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"a/file.txt": "content"}, message="Write a file")
    fork_checkout.lock_reference(reference=branch.local_reference)

    assert branch.fetch_if_reachable() is None
    assert [record.levelno for record in caplog.records] == [logging.WARNING]
    assert branch.name in caplog.records[0].getMessage()


def test_writing_creates_the_named_branch_with_the_given_file(fork_checkout):
    """
    Writing creates the named branch with the given file.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")

    branch.write(files={"a/file.txt": "content"}, message="Write a file")

    assert branch.exists()
    assert file_on_remote(fork_checkout, "notes/someone", "a/file.txt") == "content"


def test_a_branch_is_deleted_only_at_the_tip_it_was_read_at(fork_checkout):
    """
    A branch that moved since it was read is another writer's.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"a/file.txt": "content"}, message="Write a file")
    read = GitCommit(object_hash=branch.fetch())
    branch.write(files={"a/file.txt": "changed"}, message="Change the file")
    moved = GitCommit(object_hash=branch.fetch())

    assert not branch.delete(tip=read).succeeded
    assert branch.read_tip() == moved.object_hash
    assert branch.delete(tip=moved).succeeded
    assert branch.read_tip() is None


def test_a_json_object_is_written_as_its_json_text(fork_checkout):
    """
    A json object is written as its json text.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")

    branch.write(files={"counted.json": {"apples": 3}}, message="Write a JSON object")

    assert json.loads(
        file_on_remote(fork_checkout, "notes/someone", "counted.json")
    ) == {"apples": 3}


def test_a_value_convertible_to_json_is_written_as_its_json_text(fork_checkout):
    """
    A value convertible to json is written as its json text.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")

    branch.write(files={"counted.json": CountedPears(pears=2)}, message="Write a value")

    assert (
        json.loads(file_on_remote(fork_checkout, "notes/someone", "counted.json"))
        == CountedPears(pears=2).to_json()
    )


def test_a_model_is_written_as_its_json_text(fork_checkout):
    """
    A model is written as its json text.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")

    branch.write(
        files={"counted.json": CountedApples(apples=3)}, message="Write a value"
    )

    assert (
        json.loads(file_on_remote(fork_checkout, "notes/someone", "counted.json"))
        == CountedApples(apples=3).to_json()
    )


def test_a_branch_created_on_a_commit_holds_a_model_as_its_json_text(fork_checkout):
    """
    A branch created on a commit holds a model as its json text.
    """
    parent = branch_on_fork(fork_checkout, "notes/parent")
    parent.write(files={"first.txt": "one"}, message="First")
    branch = branch_on_fork(fork_checkout, "notes/someone")

    branch.create(
        parent=parent.fetch(),
        files={"counted.json": CountedApples(apples=3)},
        message="Create",
    )

    assert (
        json.loads(file_on_remote(fork_checkout, "notes/someone", "counted.json"))
        == CountedApples(apples=3).to_json()
    )


def test_a_branch_created_on_a_commit_leaves_out_the_files_it_removes(fork_checkout):
    """
    A branch created on a commit leaves out the files it removes.
    """
    parent = branch_on_fork(fork_checkout, "notes/parent")
    parent.write(files={"kept.txt": "kept", "removed.txt": "removed"}, message="First")
    branch = branch_on_fork(fork_checkout, "notes/someone")

    branch.create(
        parent=parent.fetch(),
        files={},
        message="Remove",
        removed_paths=("removed.txt",),
    )

    tip = branch.fetch()
    assert branch.repository.git.file_at(commit=tip, path="removed.txt") is None
    assert branch.repository.git.file_at(commit=tip, path="kept.txt") == "kept"


def test_writing_keeps_the_files_already_on_the_branch(fork_checkout):
    """
    Writing keeps the files already on the branch.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"first.txt": "one"}, message="First")

    branch.write(files={"second.txt": "two"}, message="Second")

    tip = branch.fetch()
    assert branch.repository.git.file_at(commit=tip, path="first.txt") == "one"
    assert branch.repository.git.file_at(commit=tip, path="second.txt") == "two"


def test_a_file_the_branch_lacks_reads_as_none(fork_checkout):
    """
    A file the branch lacks reads as none.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"first.txt": "one"}, message="First")

    assert (
        branch.repository.git.file_at(commit=branch.fetch(), path="missing.txt") is None
    )


def test_a_commit_s_paths_are_every_file_it_holds_in_path_order(fork_checkout):
    """
    A commit s paths are every file it holds in path order.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"top.txt": "top", "plans/a/plan.yaml": "a"}, message="First")

    assert branch.repository.git.paths_at(commit=branch.fetch()) == (
        PurePosixPath("plans/a/plan.yaml"),
        PurePosixPath("top.txt"),
    )


def test_a_commit_s_paths_under_a_directory_leave_out_the_rest(fork_checkout):
    """
    A commit s paths under a directory leave out the rest.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"top.txt": "top", "plans/a/plan.yaml": "a"}, message="First")

    assert branch.repository.git.paths_at(Path("plans"), commit=branch.fetch()) == (
        PurePosixPath("plans/a/plan.yaml"),
    )


def test_a_commit_s_paths_name_a_file_beyond_ascii_as_it_is_named(fork_checkout):
    """
    A path git would quote in a listing for people is given unquoted.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"docs/größe.md": "text"}, message="First")

    assert branch.repository.git.paths_at(commit=branch.fetch()) == (
        PurePosixPath("docs/größe.md"),
    )


def test_listing_the_paths_of_a_missing_commit_fails(fork_checkout):
    """
    Listing the paths of a missing commit fails.
    """
    git = GitCommandRunner(working_directory=fork_checkout.project_root)

    with pytest.raises(GitCommandFailed):
        git.paths_at(commit="no-such-commit")


def test_two_branches_of_one_remote_are_kept_apart(fork_checkout):
    """
    Two branches of one remote are kept apart.
    """
    first = branch_on_fork(fork_checkout, "first")
    second = branch_on_fork(fork_checkout, "second")
    first.write(files={"file.txt": "first"}, message="First")
    second.write(files={"file.txt": "second"}, message="Second")

    assert (
        first.repository.git.file_at(commit=first.fetch(), path="file.txt") == "first"
    )
    assert (
        second.repository.git.file_at(commit=second.fetch(), path="file.txt")
        == "second"
    )


def test_only_the_fetches_of_the_given_branches_are_removed(fork_checkout):
    """
    A clone keeps every other reference, and a branch it never fetched is no mistake.
    """
    kept, left = (branch_on_fork(fork_checkout, name=name) for name in ("one", "two"))
    git = kept.repository.git
    for branch in (kept, left):
        branch.write(files={"file.txt": "text"}, message="Write")
        branch.fetch()
    references = ("for-each-ref", GitOption.REFERENCE_NAME_FORMAT)
    before = set(git.run(*references).splitlines())

    RemoteBranch.remove_local_references(git=git, branch_names={left.name, "three"})

    assert before - set(git.run(*references).splitlines()) == {left.local_reference}


def test_the_branch_s_url_is_its_remote_s_url(fork_checkout):
    """
    A branch named by its remote's name reads the URL that name stands for.
    """
    branch = branch_on_fork(fork_checkout, "first")

    assert branch.repository.url == fork_checkout.fork_path.as_uri()


def test_the_latest_file_is_read_from_the_remote_s_current_tip(fork_checkout):
    """
    The latest file is read from the remote s current tip.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(files={"file.txt": "first"}, message="First")
    branch.write(files={"file.txt": "second"}, message="Second")

    assert branch.read_latest(path="file.txt") == "second"


def test_a_missing_branch_reads_no_latest_file(fork_checkout):
    """
    A missing branch reads no latest file.
    """
    assert (
        branch_on_fork(fork_checkout, "notes/someone").read_latest(path="file.txt")
        is None
    )


def test_every_latest_file_of_a_name_under_a_directory_is_read_in_path_order(
    fork_checkout,
):
    """
    Files of that name at any depth under the directory are read; others are not.
    """
    branch = branch_on_fork(fork_checkout, "notes/someone")
    branch.write(
        files={
            "plans/b/plan.yaml": "b",
            "plans/a/plan.yaml": "a",
            "plans/a/roadmap.md": "roadmap",
            "other/plan.yaml": "other",
        },
        message="Write plans",
    )

    assert branch.read_every_latest(directory="plans", file_name="plan.yaml") == [
        "a",
        "b",
    ]


def test_a_missing_branch_reads_no_files_under_a_directory(fork_checkout):
    """
    A branch the remote lacks has nothing under any directory.
    """
    assert (
        branch_on_fork(fork_checkout, "notes/someone").read_every_latest(
            directory="plans", file_name="plan.yaml"
        )
        == []
    )
