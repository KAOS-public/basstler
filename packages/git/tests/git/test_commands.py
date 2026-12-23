"""
Tests for running git in a checkout.
"""

from __future__ import annotations

import random
import sys
import time
from datetime import timedelta
from pathlib import Path, PurePosixPath

import pytest

from basstler.git.commands import (
    GitCommandFailed,
    GitCommandResult,
    GitCommandRunner,
    GitCommandTimedOut,
)
from basstler.git.command_options import GitOption
from basstler.git.commit import GitCommit
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.lost_git_object import lose_file
from basstler_testing.silent_server import silent_server
from basstler_testing.slow_remote import SlowTransport, SlowUploadPack

# %% non-ASCII file contents


def test_file_round_trips_non_ascii_text(tmp_path: Path) -> None:
    """
    Text committed as a file reads back unchanged, characters beyond ASCII included.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    text = TextFile(path=DatasetLocation.NON_ASCII_TEXT).read().rstrip("\n")

    commit = git.commit_files(
        parent=None, files={"notes.txt": text}, message="Add notes"
    )

    assert git.file_at(commit=commit, path="notes.txt") == text


# %% a file that cannot be read


def test_a_file_the_commit_lacks_is_told_from_one_that_cannot_be_read(
    tmp_path: Path,
) -> None:
    """
    Only the first is no file; a lost object and an unknown commit are errors.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    notes = PurePosixPath("notes.txt")
    commit = git.commit_files(
        parent=None, files={notes.as_posix(): "a note"}, message="Add notes"
    )

    assert git.read_file_at(commit=commit, path=notes) == "a note"
    assert git.read_file_at(commit=commit, path="missing.txt") is None

    lose_file(git=git, commit=commit, path=notes)

    with pytest.raises(GitCommandFailed):
        git.read_file_at(commit=commit, path=notes)
    with pytest.raises(GitCommandFailed):
        git.read_file_at(commit="no-such-commit", path=notes)


def test_a_file_is_found_from_a_subdirectory_of_the_checkout(tmp_path: Path) -> None:
    """
    A path is from the commit's root, wherever git runs.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    commit = git.commit_files(
        parent=None,
        files={"notes.txt": "a note", "subdirectory/other.txt": "another"},
        message="Add notes",
    )
    subdirectory = tmp_path / "subdirectory"
    subdirectory.mkdir()
    from_subdirectory = GitCommandRunner(working_directory=subdirectory)

    assert from_subdirectory.read_file_at(commit=commit, path="notes.txt") == "a note"
    assert from_subdirectory.paths_at(commit=commit) == git.paths_at(commit=commit)


# %% merging two commits


def test_a_merge_commit_names_the_two_commits_it_merges(tmp_path: Path) -> None:
    """
    The merge commit records both merged commits, in order, as its parents.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    start = git.commit_files(parent=None, files={"start.txt": "start"}, message="Start")
    first = GitCommit(
        object_hash=git.commit_files(
            parent=start, files={"first.txt": "first"}, message="First"
        )
    )
    second = GitCommit(
        object_hash=git.commit_files(
            parent=start, files={"second.txt": "second"}, message="Second"
        )
    )

    merge = git.merge_commit(first=first, second=second, message="Merge")

    assert (merge.first_parent, merge.second_parent) == (first, second)
    assert git.run("rev-list", "--parents", "--max-count=1", merge.object_hash) == (
        f"{merge.object_hash} {first.object_hash} {second.object_hash}"
    )


# %% a network command that gets no answer in time


def test_a_network_command_that_hangs_ends_at_the_timeout(tmp_path: Path) -> None:
    """
    A network command that hangs ends at the timeout.
    """
    git = GitCommandRunner(
        working_directory=tmp_path, network_timeout=timedelta(seconds=0.5)
    )
    git.run("init", "--quiet")

    with silent_server() as port:
        result = git.attempt("ls-remote", f"git://127.0.0.1:{port}/repository")

    assert result.timed_out
    with pytest.raises(GitCommandTimedOut):
        result.raise_if_failed()


def test_a_fetch_behind_a_configuration_option_ends_at_the_timeout(
    tmp_path: Path,
) -> None:
    """
    A fetch behind a configuration option ends at the timeout.
    """
    git = GitCommandRunner(
        working_directory=tmp_path, network_timeout=timedelta(seconds=0.5)
    )
    git.run("init", "--quiet")

    with silent_server() as port:
        result = git.attempt(
            GitOption.CONFIGURATION,
            "fetch.negotiationAlgorithm=noop",
            "fetch",
            f"git://127.0.0.1:{port}/repository",
        )

    assert result.timed_out


def test_a_local_command_is_not_given_the_network_timeout(tmp_path: Path) -> None:
    """
    A local command is not given the network timeout.
    """
    git = GitCommandRunner(working_directory=tmp_path, network_timeout=timedelta(0))

    assert git.attempt("init", "--quiet").succeeded


@pytest.mark.parametrize("scheme", ["git", "http"])
def test_a_remote_that_never_answers_ends_at_the_timeout_over_each_protocol(
    tmp_path: Path, scheme: str
) -> None:
    """
    A remote that never answers ends at the timeout over each protocol.
    """
    git = GitCommandRunner(
        working_directory=tmp_path, network_timeout=timedelta(seconds=0.5)
    )
    git.run("init", "--quiet")

    with silent_server() as port:
        result = git.attempt("fetch", f"{scheme}://127.0.0.1:{port}/repository")

    assert result.timed_out


def test_a_runner_has_no_network_limit_unless_told_otherwise(tmp_path: Path) -> None:
    """
    A runner has no network limit unless told otherwise.
    """
    assert GitCommandRunner(working_directory=tmp_path).network_timeout is None


def test_a_runner_built_with_the_network_timeout_has_it(tmp_path: Path) -> None:
    """
    A runner built with the network timeout has it.
    """
    assert (
        GitCommandRunner.build_with_network_timeout(
            working_directory=tmp_path
        ).network_timeout
        == NETWORK_TIMEOUT
    )


# %% a slow remote


@pytest.fixture
def slow_repository(tmp_path: Path) -> Path:
    """
    :return: A repository whose one commit takes a slow remote longer to send than the
        limit of :func:`impatient_reader`.
    """
    repository = tmp_path / "remote"
    repository.mkdir()
    git = GitCommandRunner(working_directory=repository)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    incompressible = random.Random(0).randbytes(500_000).hex()
    commit = git.commit_files(
        parent=None, files={"notes.txt": incompressible}, message="Add notes"
    )
    git.run("update-ref", "refs/heads/notes", commit)
    return repository


@pytest.fixture
def impatient_reader(tmp_path: Path) -> GitCommandRunner:
    """
    :return: An empty clone whose runner waits two seconds for a remote.
    """
    clone = tmp_path / "clone"
    clone.mkdir()
    git = GitCommandRunner(
        working_directory=clone, network_timeout=timedelta(seconds=2)
    )
    git.run("init", "--quiet")
    return git


@pytest.mark.parametrize("transport", SlowTransport)
def test_a_remote_that_keeps_sending_is_waited_for_beyond_the_timeout(
    transport: SlowTransport, slow_repository: Path, impatient_reader: GitCommandRunner
) -> None:
    """
    The fetch takes longer than the timeout, and its output is git's own.
    """
    upload_pack = SlowUploadPack(
        repository=slow_repository, bytes_before_silence=sys.maxsize
    )

    with transport.serve(upload_pack=upload_pack, reader=impatient_reader) as address:
        started = time.monotonic()
        result = impatient_reader.fetch_branch(
            location=address, branch="notes", tracking_remote="slow"
        )
        elapsed = timedelta(seconds=time.monotonic() - started)

    assert result == GitCommandResult(
        arguments=result.arguments, exit_status=0, output="", error_output=""
    )
    assert elapsed > impatient_reader.network_timeout


@pytest.mark.parametrize("transport", SlowTransport)
@pytest.mark.parametrize("bytes_before_silence", [0, 100_000])
def test_a_remote_that_falls_silent_is_stopped(
    transport: SlowTransport,
    bytes_before_silence: int,
    slow_repository: Path,
    impatient_reader: GitCommandRunner,
) -> None:
    """
    Whether it never answered or stopped in the middle of its answer.
    """
    upload_pack = SlowUploadPack(
        repository=slow_repository, bytes_before_silence=bytes_before_silence
    )

    with transport.serve(upload_pack=upload_pack, reader=impatient_reader) as address:
        result = impatient_reader.fetch_branch(
            location=address, branch="notes", tracking_remote="slow"
        )

    assert result.timed_out
    assert result.error_output == "no answer within 2 s"
