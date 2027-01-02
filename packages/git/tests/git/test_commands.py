"""
Tests for running git in a checkout.
"""

from __future__ import annotations

import os
import pickle
import random
import signal
import subprocess
import sys
import time
from dataclasses import replace
from datetime import datetime, timedelta, UTC
from pathlib import Path, PurePosixPath

import pytest

from basstler.bash import LocatedProgram
from basstler.git.commands import (
    GitFileMode,
    GitCommandFailed,
    GitCommandResult,
    GitCommandRunner,
    GitCommandTimedOut,
    TimedOutStatus,
)
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.environment import EnvironmentFlag
from basstler.git.commit import GitCommit
from basstler.git.commit_tree import CommitTree
from basstler.git.environment import GitBasstlerVariable, GitVariable
from basstler.git.revision import UnresolvedRevision
from basstler.git_reference import ReferenceNamespace, SymbolicReference
from basstler.git_subcommand import (
    BisectAction,
    GitLogicalVariable,
    GitSubcommand,
    RemoteSubcommand,
    WorktreeAction,
)
from basstler.locations import RepositoryStateLocation
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.text_file import UTF_8, TextFile

import basstler_testing.interrupted_process
import basstler_testing.leaving_process
from basstler_testing.checkout_state import CheckoutState
from basstler_testing.constants.stack import RemoteName
from basstler_testing.started_by_git import GitStart, add_linked_worktree
from basstler_testing.constants.environment import (
    LingeringRemoteStubVariable,
    ScrubbedEnvironmentPrefix,
    SearchPathVariable,
    TemporaryDirectoryVariable,
)
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.executable_stubs import (
    NEEDS_SCRIPT_AS_EXECUTABLE,
    ExecutableStubDirectory,
)
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.lost_git_object import lose_file
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.silent_server import silent_server
from basstler_testing.interruption import InterruptedCommand
from basstler_testing.slow_remote import SlowTransport, SlowUploadPack
from basstler_testing.waiting import wait_until

# %% non-ASCII file contents


def test_file_round_trips_non_ascii_text(tmp_path: Path) -> None:
    """
    Text committed as a file reads back unchanged, characters beyond ASCII included.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    text = TextFile(path=DatasetLocation.NON_ASCII_TEXT).read().rstrip("\n")

    commit = git.commit_files(
        parent=None, files={"notes.txt": text}, message="Add notes"
    )

    assert git.file_at(revision=commit, path="notes.txt") == text


# %% committing files


def committing_repository(tmp_path: Path) -> GitCommandRunner:
    """
    :param tmp_path: An empty directory.
    :return: A repository there with an author configured.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    return git


def test_a_copied_file_keeps_its_bytes_and_mode(tmp_path: Path) -> None:
    """
    A file copied from another commit keeps its content and its executable mode.
    """
    git = committing_repository(tmp_path)
    (tmp_path / "empty.py").write_bytes(b"")
    (tmp_path / "run.sh").write_bytes(b"echo")
    git.run(GitSubcommand.ADD, "empty.py", "run.sh")
    git.run(GitSubcommand.UPDATE_INDEX, GitOption.MAKE_EXECUTABLE, "run.sh")
    git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "Add")
    source = git.commit_at(revision=UnresolvedRevision.head)

    copied = git.commit_files(
        parent=None,
        files={},
        message="Copy",
        copied_files=dict.fromkeys(
            (PurePosixPath("empty.py"), PurePosixPath("run.sh")), source
        ),
    )

    assert git.tree_of(revision=copied) == git.tree_of(revision=source)


def test_a_dated_commit_is_the_same_whenever_it_is_made(tmp_path: Path) -> None:
    """
    A tree committed at a given date records it as author and committer date.
    """
    git = committing_repository(tmp_path)
    tree = git.tree_of(
        revision=git.commit_files(parent=None, files={"a.txt": "a"}, message="Add")
    )
    date = datetime(2002, 1, 1, tzinfo=UTC)

    commit = git.commit_tree(tree_hash=tree, parents=(), message="Dated", date=date)

    recorded = git.run(
        GitSubcommand.LOG,
        GitOption.FORMAT.join_value(value="%aI %cI"),
        commit.object_hash,
    ).split()
    assert [datetime.fromisoformat(each) for each in recorded] == [date, date]


# %% reading many files at once


def committed_repository(
    tmp_path: Path, files: dict[str, str]
) -> tuple[GitCommandRunner, GitCommit]:
    """
    :param tmp_path: Where the repository is made.
    :param files: The files of its one commit, by path.
    :return: The repository and its commit.
    """
    git = committing_repository(tmp_path)
    return git, git.commit_files(parent=None, files=files, message="Add files")


def test_object_texts_read_as_each_file_alone_would(tmp_path: Path) -> None:
    """
    Every file read together has the text it has when read on its own.
    """
    text = TextFile(path=DatasetLocation.NON_ASCII_TEXT).read()
    git, commit = committed_repository(
        tmp_path,
        {"notes.txt": text, "lines.txt": "first\r\nsecond\n\n", "empty.txt": ""},
    )
    names = tuple(
        f"{commit}:{path}" for path in ("notes.txt", "lines.txt", "empty.txt")
    )

    assert git.object_texts(names=names) == {
        name: git.run(GitSubcommand.SHOW, name) for name in names
    }


def test_an_object_that_is_no_utf_8_is_read_as_git_show_prints_it(
    tmp_path: Path,
) -> None:
    """
    Its other bytes are kept as surrogates.
    """
    git, _ = committed_repository(tmp_path, {"notes.txt": "notes"})
    latin_text = "r\u00e9sum\u00e9".encode("latin-1")
    (tmp_path / "latin.txt").write_bytes(latin_text)
    git.run(GitSubcommand.ADD, "latin.txt")

    [text] = git.object_texts(names=(":latin.txt",)).values()

    assert text == git.run(GitSubcommand.SHOW, ":latin.txt")
    assert text.encode(UTF_8, errors="surrogateescape") == latin_text


def test_a_missing_object_fails_the_read(tmp_path: Path) -> None:
    """
    Naming a file the commit does not have is a failed git command.
    """
    git, commit = committed_repository(tmp_path, {"notes.txt": "notes"})

    with pytest.raises(GitCommandFailed):
        git.object_texts(names=(f"{commit}:notes.txt", f"{commit}:absent.txt"))


def test_existing_object_texts_leave_out_a_missing_object(tmp_path: Path) -> None:
    """
    Naming a file the commit does not have leaves it out, the others read as alone.
    """
    git, commit = committed_repository(
        tmp_path, {"notes.txt": "notes", "lines.txt": "first\nsecond"}
    )
    present = (f"{commit}:notes.txt", f"{commit}:lines.txt")

    texts = git.existing_object_texts(
        names=(present[0], f"{commit}:absent.txt", present[1])
    )

    assert texts == {name: git.run(GitSubcommand.SHOW, name) for name in present}


@pytest.mark.skipif(os.name == "nt", reason="Windows allows no such file name")
def test_a_file_whose_name_holds_a_line_break_is_read(tmp_path: Path) -> None:
    """
    The name is read as one, and the next one answered by its own file.
    """
    git, commit = committed_repository(
        tmp_path, {"two\nlines.txt": "in two lines", "notes.txt": "notes"}
    )

    texts = git.existing_object_texts(
        names=(
            f"{commit}:two\nlines.txt",
            f"{commit}:absent\nlines.txt",
            f"{commit}:notes.txt",
        )
    )

    assert texts == {
        f"{commit}:two\nlines.txt": "in two lines",
        f"{commit}:notes.txt": "notes",
    }


@pytest.mark.skipif(
    sys.platform != "linux", reason="Only Linux keeps any byte in a file name"
)
def test_a_file_whose_name_is_not_utf_8_is_read(tmp_path: Path) -> None:
    """
    Its name is given as Python reads it from the directory.
    """
    git, commit = committed_repository(tmp_path, {"notes\udcff.txt": "notes"})
    name = f"{commit}:notes\udcff.txt"

    assert git.existing_object_texts(names=(name,)) == {name: "notes"}


def test_bytes_git_prints_are_kept_as_they_are(tmp_path: Path) -> None:
    """
    A line's end and a byte that is not UTF-8 among them, which text would change.
    """
    git, _ = committed_repository(tmp_path, {"notes.txt": "notes"})
    content = b"  carriage\r\nreturn\r\xff\n"
    (tmp_path / "bytes.bin").write_bytes(content)
    git.run(GitSubcommand.CONFIGURATION, "core.autocrlf", "false")
    git.run(GitSubcommand.ADD, "bytes.bin")

    assert git.run_for_bytes(GitSubcommand.SHOW, ":bytes.bin") == content


def test_a_failed_command_read_as_bytes_is_an_error(tmp_path: Path) -> None:
    """
    It says what git said.
    """
    git, _ = committed_repository(tmp_path, {"notes.txt": "notes"})

    with pytest.raises(GitCommandFailed) as raised:
        git.run_for_bytes(GitSubcommand.SHOW, ":absent.txt")

    assert (
        raised.value.detail
        == git.attempt(GitSubcommand.SHOW, ":absent.txt").error_output
    )


def test_a_runner_that_read_objects_reads_them_in_another_process_too(
    tmp_path: Path,
) -> None:
    """
    A runner sent to another process leaves the command it reads objects through behind
    and starts one of its own there.
    """
    git, commit = committed_repository(tmp_path, {"notes.txt": "notes"})
    names = (f"{commit}:notes.txt",)
    texts = git.object_texts(names=names)

    sent = pickle.loads(pickle.dumps(git))

    assert sent.object_texts(names=names) == texts
    assert sent.object_stream.process.pid != git.object_stream.process.pid


# %% what a command reads


def test_a_command_reads_the_standard_input_it_is_given(tmp_path: Path) -> None:
    """
    Git reads the text from its stdin as it was given.
    """
    text = TextFile(path=DatasetLocation.NON_ASCII_TEXT).read()
    git, commit = committed_repository(tmp_path, {"notes.txt": text})

    hashed = git.attempt(
        GitSubcommand.HASH_OBJECT,
        GitOption.READ_STANDARD_INPUT,
        standard_input=f"{text}\n",
    )

    assert hashed.output == git.run(GitSubcommand.REVISION_PARSE, f"{commit}:notes.txt")


# %% searching a commit for words


def test_mentioned_words_are_those_a_whole_word_search_finds(tmp_path: Path) -> None:
    """
    Of several words, those found are exactly those each search alone finds: a word only
    part of a longer one, a dotted path and the name of a file included.
    """
    git, commit = committed_repository(
        tmp_path,
        {
            "module.py": "from package.other import Name\nNameSuffix = Other\n",
            "notes.md": "Other and Third",
        },
    )
    tree = CommitTree(git=git, commit=commit)
    words = frozenset(
        {
            "Name",
            "Name2",
            "Suffix",
            "Other",
            "Third",
            "module",
            "package.other",
            "other.Name",
        }
    )

    assert tree.mentioned_words(words=words) == frozenset(
        word for word in words if tree.mentions(word=word)
    )
    assert "module" in tree.mentioned_words(words=words)


# %% whitespace around a file's text


@pytest.mark.parametrize(
    "text", ["  an indented first line", "\na blank first line", "a blank last line\n"]
)
def test_a_file_reads_back_with_the_whitespace_around_its_text(
    tmp_path: Path, text: str
) -> None:
    """
    Only the final newline is left out, the one committing the text adds.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )

    commit = git.commit_files(
        parent=None, files={"notes.txt": text}, message="Add notes"
    )

    assert git.file_at(revision=commit, path="notes.txt") == text
    assert git.read_file_at(revision=commit, path="notes.txt") == text


# %% a committed file's mode


def test_a_rewritten_file_stays_executable(tmp_path: Path) -> None:
    """
    Writing an executable file's text again leaves it one; a new file is none.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    created = git.commit_files(
        parent=None, files={"run it.sh": "first", "notes.txt": "first"}, message="Start"
    )
    git.run(GitSubcommand.RESET, GitOption.QUIET, GitOption.HARD, str(created))
    git.run(GitSubcommand.UPDATE_INDEX, GitOption.MAKE_EXECUTABLE, "run it.sh")
    start = git.commit_tree(
        tree_hash=git.run(GitSubcommand.WRITE_TREE),
        parents=(),
        message="Make it executable",
    )

    commit = git.commit_files(
        parent=start,
        files={"run it.sh": "second", "notes.txt": "second", "new.txt": "new"},
        message="Write all",
    )

    modes = {
        path: git.run(
            GitSubcommand.LIST_TREE, str(commit), GitOption.END_OF_OPTIONS, path
        ).split()[0]
        for path in ("run it.sh", "notes.txt", "new.txt")
    }
    assert modes == {
        "run it.sh": GitFileMode.EXECUTABLE,
        "notes.txt": GitFileMode.REGULAR,
        "new.txt": GitFileMode.REGULAR,
    }


# %% a file that cannot be read


def test_a_file_the_commit_lacks_is_told_from_one_that_cannot_be_read(
    tmp_path: Path,
) -> None:
    """
    Only the first is no file; a lost object and an unknown commit are errors.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    notes = PurePosixPath("notes.txt")
    commit = git.commit_files(
        parent=None, files={notes.as_posix(): "a note"}, message="Add notes"
    )

    assert git.read_file_at(revision=commit, path=notes) == "a note"
    assert git.read_file_at(revision=commit, path="missing.txt") is None

    lose_file(git=git, revision=commit, path=notes)

    with pytest.raises(GitCommandFailed):
        git.read_file_at(revision=commit, path=notes)
    with pytest.raises(GitCommandFailed):
        git.read_file_at(
            revision=UnresolvedRevision(expression="no-such-commit"), path=notes
        )


def test_a_file_is_found_from_a_subdirectory_of_the_checkout(tmp_path: Path) -> None:
    """
    A path is from the commit's root, wherever git runs.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    commit = git.commit_files(
        parent=None,
        files={"notes.txt": "a note", "subdirectory/other.txt": "another"},
        message="Add notes",
    )
    subdirectory = tmp_path / "subdirectory"
    subdirectory.mkdir()
    from_subdirectory = GitCommandRunner(working_directory=subdirectory)

    assert from_subdirectory.read_file_at(revision=commit, path="notes.txt") == "a note"
    assert from_subdirectory.paths_at(revision=commit) == git.paths_at(revision=commit)


# %% a file the repository holds


def test_only_a_file_of_the_repository_itself_is_tracked(tmp_path: Path) -> None:
    """
    A file only lying in the repository is not, nor one of a repository within it, nor
    one whose name read as a pattern matches a file that is.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    inner = GitCommandRunner(working_directory=tmp_path / "inner")
    inner.working_directory.mkdir()
    names = ("added.txt", "lying.txt", "adde[d].txt")
    for directory, name in [
        *((git.working_directory, name) for name in names),
        (inner.working_directory, "added.txt"),
    ]:
        TextFile(path=directory / name).write(text="text")
    for repository in (git, inner):
        repository.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
        repository.run(GitSubcommand.ADD, "added.txt")

    assert [name for name in names if git.tracks(file=tmp_path / name)] == ["added.txt"]
    assert not git.tracks(file=inner.working_directory / "added.txt")
    assert inner.tracks(file=inner.working_directory / "added.txt")


def test_files_holding_every_text_are_found_wherever_the_command_runs(tmp_path):
    """
    Files not added yet are searched too; ignored ones, those holding only one of the
    texts and those of another kind are not.
    """
    git = GitCommandRunner(working_directory=tmp_path / "nested")
    git.working_directory.mkdir()
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET, tmp_path.as_posix())
    texts = {
        "both.py": "first second",
        "nested/both.py": "second\nfirst",
        "one.py": "first",
        "ignored.py": "first second",
        "both.txt": "first second",
        ".gitignore": "ignored.py",
    }
    for name, text in texts.items():
        TextFile(path=tmp_path / name).write(text=text)

    assert set(git.files_holding(texts=("first", "second"), file_pattern="*.py")) == {
        (tmp_path / "both.py").resolve(),
        (tmp_path / "nested/both.py").resolve(),
    }


# %% merging two commits


def test_the_paths_left_conflicted_are_named_as_they_are(tmp_path: Path) -> None:
    """
    A name git would quote in a listing for people is read without the quoting, and one
    starting with a space keeps it.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(
        GitSubcommand.INITIALIZE,
        GitOption.QUIET,
        GitOption.INITIAL_BRANCH.join_value(value="main"),
    )
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    names = (" after a space.txt", "a spaced name.txt", "plain.txt", "überblick.txt")
    first, second = (
        git.commit_files(parent=None, files=dict.fromkeys(names, text), message=text)
        for text in ("first", "second")
    )
    git.run(GitSubcommand.RESET, GitOption.QUIET, GitOption.HARD, str(first))

    merge = git.attempt(
        GitSubcommand.MERGE, GitOption.ALLOW_UNRELATED_HISTORIES, str(second)
    )

    assert not merge.succeeded
    assert git.unmerged_paths() == names


def test_a_merge_commit_names_the_two_commits_it_merges(tmp_path: Path) -> None:
    """
    The merge commit records both merged commits, in order, as its parents.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    start = git.commit_files(parent=None, files={"start.txt": "start"}, message="Start")
    first = git.commit_files(
        parent=start, files={"first.txt": "first"}, message="First"
    )
    second = git.commit_files(
        parent=start, files={"second.txt": "second"}, message="Second"
    )

    merge = git.merge_commit(first=first, second=second, message="Merge")

    assert (merge.first_parent, merge.second_parent) == (first, second)
    assert git.run(
        GitSubcommand.REVISION_LIST,
        GitOption.PARENTS,
        GitOption.ONE_COMMIT,
        merge.object_hash,
    ) == (f"{merge.object_hash} {first.object_hash} {second.object_hash}")


def test_a_merge_commit_needs_no_git_identity(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Two commits merge where nothing tells git who commits, as on a CI runner.
    """
    git = GitCommandRunner(working_directory=scratch_repository.project_root)
    start = git.commit_files(parent=None, files={"start.txt": "start"}, message="Start")
    first, second = (
        git.commit_files(parent=start, files={f"{name}.txt": name}, message=name)
        for name in ("first", "second")
    )
    scratch_repository.clear_local_git_identity()
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_EXPLICIT, "true")
    monkeypatch.setenv(GitVariable.GLOBAL_CONFIGURATION, os.devnull)
    for variable in tuple(os.environ):
        if variable.startswith(
            (
                ScrubbedEnvironmentPrefix.GIT_AUTHOR,
                ScrubbedEnvironmentPrefix.GIT_COMMITTER,
            )
        ):
            monkeypatch.delenv(variable)
    assert not git.attempt(
        GitSubcommand.VARIABLE, GitLogicalVariable.AUTHOR_IDENTITY
    ).succeeded

    merge = git.merge_commit(first=first, second=second, message="Merge")

    assert git.parents_of(revision=merge) == (
        first,
        second,
    )


# %% a common commit a shallow clone may lack


def an_empty_repository(directory: Path) -> GitCommandRunner:
    """
    :param directory: Where to make it.
    :return: The runner in a repository without commits.
    """
    directory.mkdir()
    git = GitCommandRunner(working_directory=directory)
    git.run(
        GitSubcommand.INITIALIZE,
        GitOption.QUIET,
        GitOption.INITIAL_BRANCH.join_value(value="main"),
    )
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    return git


def a_clone_of(
    complete: GitCommandRunner, first: GitCommit, second: GitCommit, *, depth: int
) -> GitCommandRunner:
    """
    :param complete: The repository to clone.
    :param first: The commit one branch of it is put at.
    :param second: The commit another one is put at.
    :param depth: How many commits of each branch the clone holds.
    :return: The runner in the clone, which stands beside the repository.
    """
    for branch, commit in (("main", first), ("other", second)):
        complete.run(
            GitSubcommand.UPDATE_REFERENCE,
            f"{ReferenceNamespace.BRANCHES}/{branch}",
            str(commit),
        )
    shallow = replace(
        complete, working_directory=complete.working_directory.parent / "shallow"
    )
    complete.run(
        RemoteSubcommand.CLONE,
        GitOption.QUIET,
        GitOption.EVERY_REMOTE_BRANCH,
        f"--depth={depth}",
        complete.working_directory.as_uri(),
        shallow.working_directory.as_posix(),
    )
    return shallow


@pytest.mark.parametrize(
    ("depth", "may_miss"),
    [
        pytest.param(1, True, id="cut off after the common commit"),
        pytest.param(2, False, id="cut off at the common commit"),
        pytest.param(3, False, id="nothing cut off"),
    ],
)
def test_a_shallow_clone_may_miss_a_common_commit_only_where_it_is_cut_off_after_it(
    tmp_path: Path, depth: int, may_miss: bool
) -> None:
    """
    A clone holding the last commit two branches share misses none between them.
    """
    complete = an_empty_repository(tmp_path / "complete")
    root = complete.commit_files(parent=None, files={"a.txt": "1"}, message="root")
    shared = complete.commit_files(parent=root, files={"a.txt": "2"}, message="shared")
    first, second = (
        complete.commit_files(parent=shared, files={name: name}, message=name)
        for name in ("first", "second")
    )

    shallow = a_clone_of(complete, first, second, depth=depth)

    assert shallow.may_miss_a_common_commit(first=first, second=second) is may_miss


@pytest.mark.parametrize(
    "date",
    [
        pytest.param("2001-01-01T00:00:00Z", id="cut off beneath the older"),
        pytest.param("2003-01-01T00:00:00Z", id="cut off beneath the newer"),
    ],
)
def test_a_shallow_clone_may_miss_what_two_last_common_commits_share(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, date: str
) -> None:
    """
    Git merges the last commits two branches share too, from what those share, whichever
    of the two the clone is cut off beneath and git names first.
    """
    complete = an_empty_repository(tmp_path / "complete")
    monkeypatch.setenv(GitVariable.COMMITTER_DATE, "2002-01-01T00:00:00Z")
    root = complete.commit_files(parent=None, files={"a.txt": "1"}, message="root")
    before = root
    for text in ("2", "3"):
        before = complete.commit_files(
            parent=before, files={"a.txt": text}, message=text
        )
    whole = complete.commit_files(parent=root, files={"b.txt": "1"}, message="whole")
    monkeypatch.setenv(GitVariable.COMMITTER_DATE, date)
    cut_off = complete.commit_files(
        parent=before, files={"c.txt": "1"}, message="cut off"
    )
    first, second = (
        complete.commit_files(
            parent=whole, files={}, message=name, merged_parents=(cut_off,)
        )
        for name in ("first", "second")
    )

    shallow = a_clone_of(complete, first, second, depth=4)

    assert shallow.may_miss_a_common_commit(first=first, second=second)


def test_a_shallow_clone_misses_nothing_where_only_an_unrelated_branch_is_cut_off(
    tmp_path: Path,
) -> None:
    """
    Two branches without a common commit share none in the whole history either.
    """
    complete = an_empty_repository(tmp_path / "complete")
    first, second, unrelated = (
        complete.commit_files(parent=None, files={name: name}, message=name)
        for name in ("first", "second", "unrelated")
    )
    cut_off = complete.commit_files(parent=unrelated, files={}, message="cut off")
    latest = complete.commit_files(parent=cut_off, files={}, message="latest")
    complete.run(
        GitSubcommand.UPDATE_REFERENCE,
        f"{ReferenceNamespace.BRANCHES}/unrelated",
        str(latest),
    )

    shallow = a_clone_of(complete, first, second, depth=2)

    assert shallow.cut_off_commits(latest) == {cut_off}
    assert not shallow.may_miss_a_common_commit(first=first, second=second)


# %% a git older than some of its options


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_a_repository_s_state_is_kept_in_one_place_with_an_old_git(
    fork_checkout: ForkCheckout, tmp_path: Path
) -> None:
    """
    In the repository's own git directory, from the checkout and from a worktree.
    """
    git = fork_checkout.git
    worktree = tmp_path / "topic"
    git.run(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        "topic",
        worktree.as_posix(),
    )
    location = RepositoryStateLocation.DIRECTORY

    assert [
        replace(git, working_directory=directory).repository_state_path(
            location=location
        )
        for directory in (git.working_directory, worktree)
    ] == [(git.working_directory / ".git" / location).resolve()] * 2


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_the_worktree_holding_a_branch_is_found_with_an_old_git(
    fork_checkout: ForkCheckout, tmp_path: Path
) -> None:
    """
    Taken for no worktree, it would be left out and its branch moved under it.
    """
    worktree = tmp_path / "topic"
    fork_checkout.git.run(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        "topic",
        worktree.as_posix(),
    )

    assert fork_checkout.git.worktree_holding(branch="topic") == worktree.resolve()


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_a_merge_an_old_git_cannot_try_has_no_tree(fork_checkout: ForkCheckout) -> None:
    """
    Git before 2.38 cannot merge without a working tree.
    """
    assert (
        fork_checkout.git.automatic_merge_tree(
            first=UnresolvedRevision.head, second=UnresolvedRevision.head
        )
        is None
    )


def test_the_common_directory_is_the_same_through_a_link(
    fork_checkout: ForkCheckout, tmp_path: Path
) -> None:
    """
    Git names it relative to the checkout as it was reached.
    """
    git = fork_checkout.git
    link = tmp_path / "link"
    link.symlink_to(git.working_directory, target_is_directory=True)

    assert (
        replace(git, working_directory=link).common_directory()
        == (git.working_directory / ".git").resolve()
    )


# %% the worktree a branch is checked out in


@pytest.fixture
def checkout(tmp_path: Path) -> GitCommandRunner:
    """
    :return: Git in a repository with one commit, on its ``main``.
    """
    git = GitCommandRunner(working_directory=tmp_path / "checkout")
    git.working_directory.mkdir()
    git.run(
        GitSubcommand.INITIALIZE,
        GitOption.QUIET,
        GitOption.INITIAL_BRANCH.join_value(value="main"),
    )
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    commit = git.commit_files(parent=None, files={}, message="Start")
    git.run(GitSubcommand.RESET, GitOption.QUIET, GitOption.HARD, str(commit))
    return git


def a_worktree_whose_rebase_conflicts(
    checkout: GitCommandRunner, *, path: Path
) -> GitCommandRunner:
    """
    :param checkout: The repository to add the worktree to.
    :param path: Where to put it.
    :return: Git in a worktree on ``topic``, two commits on ``main`` with
        ``beneath-topic`` at the first, both changing the file ``idle`` changes too.
    """
    commits = [checkout.commit_at(revision=UnresolvedRevision(expression="main"))]
    for content in ("first\n", "second\n"):
        commits.append(
            checkout.commit_files(
                parent=commits[-1], files={"shared": content}, message=content
            )
        )
    idle = checkout.commit_files(
        parent=commits[0], files={"shared": "other\n"}, message="Other"
    )
    checkout.run(GitSubcommand.BRANCH, "idle", str(idle))
    checkout.run(GitSubcommand.BRANCH, "beneath-topic", str(commits[1]))
    checkout.run(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        "topic",
        path.as_posix(),
        str(commits[2]),
    )
    return GitCommandRunner(working_directory=path)


def test_the_worktree_holding_a_branch_is_found_from_any_other(
    checkout: GitCommandRunner, tmp_path: Path
) -> None:
    """
    A branch no worktree has checked out, and one that is not there, are held by none.
    """
    checkout.run(GitSubcommand.BRANCH, "idle")
    other = tmp_path / "a wörktree"
    checkout.run(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        "topic",
        other.as_posix(),
    )
    in_other = GitCommandRunner(working_directory=other)

    assert (
        in_other.worktree_holding(branch="main") == checkout.working_directory.resolve()
    )
    assert checkout.worktree_holding(branch="topic") == other.resolve()
    assert checkout.worktree_holding(branch="idle") is None
    assert checkout.worktree_holding(branch="missing") is None


@pytest.mark.parametrize("locked", [False, True])
@pytest.mark.parametrize("replaced", [False, True])
def test_a_directory_that_is_no_worktree_anymore_holds_no_branch(
    checkout: GitCommandRunner, locked: bool, replaced: bool
) -> None:
    """
    Git still lists a worktree whose link to the repository is gone.

    Commands run there work on the checkout around it, or on the repository put in its
    place.
    """
    inside = checkout.working_directory / "inside"
    checkout.run(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        "topic",
        inside.as_posix(),
    )
    if locked:
        checkout.run(GitSubcommand.WORKTREE, WorktreeAction.LOCK, inside.as_posix())
    (inside / ".git").unlink()
    if replaced:
        GitCommandRunner(working_directory=inside).run(
            GitSubcommand.INITIALIZE, GitOption.QUIET
        )

    assert checkout.worktree_holding(branch="topic") is None


@pytest.mark.parametrize(
    ("branch", "moves"),
    [("idle", True), ("new", True), ("main", False), ("topic", False)],
)
def test_a_branch_moves_only_while_no_worktree_has_it_checked_out(
    checkout: GitCommandRunner, tmp_path: Path, branch: str, moves: bool
) -> None:
    """
    A refused move leaves the branch where it was.
    """
    start = checkout.commit_at(revision=UnresolvedRevision(expression="main"))
    target = checkout.commit_files(parent=start, files={}, message="Go on")
    checkout.run(GitSubcommand.BRANCH, "idle")
    checkout.run(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        "topic",
        (tmp_path / "other").as_posix(),
    )

    moved = checkout.move_branch(branch=branch, commit=target)

    assert moved.succeeded is moves
    assert checkout.commit_at(revision=UnresolvedRevision(expression=branch)) == (
        target if moves else start
    )


@pytest.mark.parametrize(
    ("command", "used"),
    [
        ((GitSubcommand.STATUS,), ("topic",)),
        ((GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH), ()),
        ((GitSubcommand.REBASE, GitOption.REPLAY_AS_MERGES, "idle"), ("topic",)),
        ((GitSubcommand.REBASE, GitOption.APPLY_AS_PATCHES, "idle"), ("topic",)),
        (
            (
                GitSubcommand.BISECT,
                BisectAction.START,
                SymbolicReference.HEAD,
                f"{SymbolicReference.HEAD}~2",
            ),
            ("topic",),
        ),
    ],
    ids=["checked out", "detached", "rebase", "rebase from patches", "bisect"],
)
def test_a_worktree_uses_the_branch_it_works_on(
    checkout: GitCommandRunner,
    tmp_path: Path,
    command: tuple[str, ...],
    used: tuple[str, ...],
) -> None:
    """
    A rebase and a bisection leave it checked out nowhere until they are done.
    """
    other = a_worktree_whose_rebase_conflicts(checkout, path=tmp_path / "other")

    other.attempt(*command)

    assert {
        branch: checkout.worktrees_using(branch=branch)
        for branch in ("main", "topic", "beneath-topic", "idle", "missing")
    } == {
        "main": (checkout.working_directory.resolve(),),
        "topic": (other.working_directory.resolve(),) * len(used),
        "beneath-topic": (),
        "idle": (),
        "missing": (),
    }


def test_a_worktree_uses_the_branches_its_rebase_moves_along(
    checkout: GitCommandRunner, tmp_path: Path
) -> None:
    """
    They move when the rebase is done.
    """
    other = a_worktree_whose_rebase_conflicts(checkout, path=tmp_path / "other")

    if (
        other.attempt(GitSubcommand.REBASE, GitOption.MOVE_BRANCHES, "idle").exit_status
        == 129
    ):
        pytest.skip("this git moves no branch along")

    assert checkout.worktrees_using(branch="beneath-topic") == (
        other.working_directory.resolve(),
    )


@pytest.mark.parametrize("locked", [False, True])
@pytest.mark.parametrize(
    "command",
    [
        (GitSubcommand.STATUS,),
        (GitSubcommand.REBASE, "idle"),
        (
            GitSubcommand.BISECT,
            BisectAction.START,
            SymbolicReference.HEAD,
            f"{SymbolicReference.HEAD}~2",
        ),
    ],
    ids=["checked out", "rebase", "bisect"],
)
def test_a_worktree_out_of_reach_still_uses_its_branch(
    checkout: GitCommandRunner, tmp_path: Path, command: tuple[str, ...], locked: bool
) -> None:
    """
    Its files are there again once its disk is.
    """
    other = a_worktree_whose_rebase_conflicts(checkout, path=tmp_path / "other")
    other.attempt(*command)
    if locked:
        checkout.run(
            GitSubcommand.WORKTREE,
            WorktreeAction.LOCK,
            other.working_directory.as_posix(),
        )
    listed = other.working_directory.resolve()
    other.working_directory.rename(tmp_path / "out of reach")

    assert checkout.worktrees_using(branch="topic") == (listed,)
    assert checkout.worktrees_using(branch="idle") == ()


@pytest.mark.parametrize("separator", ["\u0085", "\u2028"])
def test_a_worktree_uses_a_branch_whose_name_holds_a_line_separator(
    checkout: GitCommandRunner, tmp_path: Path, separator: str
) -> None:
    """
    Git ends a line of its list with a line feed alone.
    """
    branch = f"to{separator}pic"
    other = tmp_path / f"ot{separator}her"
    checkout.run(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        branch,
        other.as_posix(),
    )

    assert checkout.worktrees_using(branch=branch) == (other.resolve(),)
    assert checkout.worktree_holding(branch=branch) == other.resolve()


def test_a_reference_has_been_at_its_former_commits_but_not_beneath_them(
    checkout: GitCommandRunner,
) -> None:
    """
    A commit made on a former one was never the reference's.
    """
    start = checkout.commit_at(revision=UnresolvedRevision(expression="main"))
    former = checkout.commit_files(parent=start, files={}, message="Former")
    current = checkout.commit_files(parent=start, files={}, message="Current")
    on_former = checkout.commit_files(parent=former, files={}, message="On former")
    for commit in (former, current):
        checkout.run(
            GitSubcommand.UPDATE_REFERENCE,
            f"{ReferenceNamespace.REMOTE_BRANCHES}/origin/topic",
            str(commit),
        )

    assert {
        commit: checkout.has_been_at(
            reference=UnresolvedRevision(expression="origin/topic"), commit=commit
        )
        for commit in (former, current, on_former)
    } == {former: True, current: True, on_former: False}


# %% a network command that gets no answer in time


def test_a_network_command_that_hangs_ends_at_the_timeout(tmp_path: Path) -> None:
    """
    A network command that hangs ends at the timeout.
    """
    git = GitCommandRunner(
        working_directory=tmp_path, silence_limit=timedelta(seconds=0.5)
    )
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)

    with silent_server() as port:
        result = git.attempt(
            RemoteSubcommand.LIST_REMOTE, f"git://127.0.0.1:{port}/repository"
        )

    assert result.timed_out
    with pytest.raises(GitCommandTimedOut):
        result.raise_if_failed()


def test_a_command_stopped_at_the_timeout_does_not_blame_the_credential() -> None:
    """
    A remote that refused it would have answered.
    """
    timed_out = GitCommandTimedOut(
        status=TimedOutStatus.TIMED_OUT,
        detail="no answer within 10 s",
        arguments=(RemoteSubcommand.FETCH, RemoteName.ORIGIN),
    )

    correction = timed_out.suggest_correction()

    assert "credential" not in correction
    assert "`git fetch origin`" in correction


def test_a_fetch_behind_a_configuration_option_ends_at_the_timeout(
    tmp_path: Path,
) -> None:
    """
    A fetch behind a configuration option ends at the timeout.
    """
    git = GitCommandRunner(
        working_directory=tmp_path, silence_limit=timedelta(seconds=0.5)
    )
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)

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
    git = GitCommandRunner(working_directory=tmp_path, silence_limit=timedelta(0))

    assert git.attempt(GitSubcommand.INITIALIZE, GitOption.QUIET).succeeded


@pytest.mark.parametrize("scheme", [LocatedProgram.GIT, "http"])
def test_a_remote_that_never_answers_ends_at_the_timeout_over_each_protocol(
    tmp_path: Path, scheme: str
) -> None:
    """
    A remote that never answers ends at the timeout over each protocol.
    """
    git = GitCommandRunner(
        working_directory=tmp_path, silence_limit=timedelta(seconds=0.5)
    )
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)

    with silent_server() as port:
        result = git.attempt(
            RemoteSubcommand.FETCH, f"{scheme}://127.0.0.1:{port}/repository"
        )

    assert result.timed_out


def test_a_command_ends_with_git_though_a_process_git_started_goes_on(
    tmp_path: Path,
) -> None:
    """
    What git answered counts, not that the process still holds git's output open.
    """
    git = GitCommandRunner(
        working_directory=tmp_path, silence_limit=timedelta(seconds=5)
    )
    stub_directory = ExecutableStubDirectory.create(parent=tmp_path)
    stub_directory.install(executable_name="git-remote-lingering")
    process_ended = tmp_path / "ended"

    result = git.attempt(
        RemoteSubcommand.LIST_REMOTE,
        "lingering::host.invalid",
        environment={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_directory.ahead_of_inherited_path(),
            LingeringRemoteStubVariable.PROCESS_ENDED: process_ended.as_posix(),
        },
    )

    assert not result.timed_out
    assert not result.succeeded
    assert not process_ended.exists()


def test_a_runner_has_no_network_limit_unless_told_otherwise(tmp_path: Path) -> None:
    """
    A runner has no network limit unless told otherwise.
    """
    assert GitCommandRunner(working_directory=tmp_path).silence_limit is None


def test_a_runner_built_with_the_network_timeout_has_it(tmp_path: Path) -> None:
    """
    A runner built with the network timeout has it.
    """
    assert (
        GitCommandRunner.build_with_network_timeout(
            working_directory=tmp_path
        ).silence_limit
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
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    incompressible = random.Random(0).randbytes(800_000).hex()
    commit = git.commit_files(
        parent=None, files={"notes.txt": incompressible}, message="Add notes"
    )
    git.run(
        GitSubcommand.UPDATE_REFERENCE,
        f"{ReferenceNamespace.BRANCHES}/notes",
        str(commit),
    )
    return repository


@pytest.fixture
def impatient_reader(tmp_path: Path) -> GitCommandRunner:
    """
    :return: An empty clone whose runner waits for a remote as long as a slow machine
        takes to start the interpreter standing in for it, and no longer.
    """
    clone = tmp_path / "clone"
    clone.mkdir()
    git = GitCommandRunner(working_directory=clone, silence_limit=timedelta(seconds=4))
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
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
    assert elapsed > impatient_reader.silence_limit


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
    assert result.error_output == "no answer within 4 s"


def test_a_slow_remote_is_waited_for_where_the_caller_switches_git_s_notes_off(
    slow_repository: Path, impatient_reader: GitCommandRunner
) -> None:
    """
    The variables the traffic is watched through win over the caller's own.
    """
    upload_pack = SlowUploadPack(
        repository=slow_repository, bytes_before_silence=sys.maxsize
    )

    with SlowTransport.LOCAL.serve(
        upload_pack=upload_pack, reader=impatient_reader
    ) as address:
        result = impatient_reader.attempt(
            RemoteSubcommand.FETCH,
            address,
            "notes",
            environment={
                GitVariable.TRACE_PACKETS: "0",
                GitVariable.TRACE_PACKFILE: "0",
            },
        )

    assert result.succeeded


def test_a_remote_that_keeps_listing_its_references_is_waited_for(
    slow_repository: Path, impatient_reader: GitCommandRunner
) -> None:
    """
    A list of references is no pack, so only the packets show that it is coming.
    """
    commit = GitCommandRunner(working_directory=slow_repository).commit_at(
        revision=UnresolvedRevision(expression="notes")
    )
    names = [
        f"{ReferenceNamespace.BRANCHES}/branch-{number:05}" for number in range(14_000)
    ]
    TextFile(path=slow_repository / ".git" / "packed-refs").write(
        text="".join(f"{commit} {name}\n" for name in names)
    )
    upload_pack = SlowUploadPack(
        repository=slow_repository, bytes_before_silence=sys.maxsize
    )

    with SlowTransport.LOCAL.serve(
        upload_pack=upload_pack, reader=impatient_reader
    ) as address:
        started = time.monotonic()
        result = impatient_reader.attempt(
            RemoteSubcommand.LIST_REMOTE,
            address,
            f"{ReferenceNamespace.BRANCHES}/branch-*",
        )
        elapsed = timedelta(seconds=time.monotonic() - started)

    assert result.output.splitlines() == [f"{commit}\t{name}" for name in names]
    assert elapsed > impatient_reader.silence_limit


# %% a limit on the whole command


def test_a_remote_that_keeps_sending_is_stopped_at_the_total_limit(
    slow_repository: Path, impatient_reader: GitCommandRunner
) -> None:
    """
    However much the remote sends until then.
    """
    upload_pack = SlowUploadPack(
        repository=slow_repository, bytes_before_silence=sys.maxsize
    )
    hurried_reader = replace(impatient_reader, network_time_limit=timedelta(seconds=1))

    with SlowTransport.LOCAL.serve(
        upload_pack=upload_pack, reader=hurried_reader
    ) as address:
        result = hurried_reader.fetch_branch(
            location=address, branch="notes", tracking_remote="slow"
        )

    assert result.timed_out
    assert result.error_output == "not finished within 1 s"


def test_a_total_limit_alone_stops_a_command(tmp_path: Path) -> None:
    """
    Without a limit on the silence, a remote that never answers is waited for as long.
    """
    git = GitCommandRunner(
        working_directory=tmp_path, network_time_limit=timedelta(seconds=0.5)
    )
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)

    with silent_server() as port:
        result = git.attempt(
            RemoteSubcommand.LIST_REMOTE, f"git://127.0.0.1:{port}/repository"
        )

    assert result.timed_out
    assert result.error_output == "not finished within 0.5 s"


@pytest.mark.parametrize(
    ("session_waits", "total_limit"), [(True, NETWORK_TIMEOUT), (False, None)]
)
def test_a_network_command_has_a_total_limit_only_while_a_session_waits_for_it(
    session_waits: bool,
    total_limit: timedelta | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Elsewhere only a silent remote stops it.
    """
    monkeypatch.delenv(GitBasstlerVariable.SESSION_WAITS, raising=False)
    if session_waits:
        monkeypatch.setenv(GitBasstlerVariable.SESSION_WAITS, EnvironmentFlag.TRUE)

    git = GitCommandRunner.build_with_network_timeout(working_directory=tmp_path)

    assert git.network_time_limit == total_limit


# %% a process that ends before the command it watches


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows keeps the file for the next command"
)
def test_a_process_that_ends_in_the_middle_of_a_fetch_leaves_no_file_behind(
    slow_repository: Path, impatient_reader: GitCommandRunner, tmp_path: Path
) -> None:
    """
    What git notes holds the repository's contents, and git itself finishes the fetch.
    """
    temporary_directory = tmp_path / "temporary"
    temporary_directory.mkdir()
    upload_pack = SlowUploadPack(
        repository=slow_repository, bytes_before_silence=sys.maxsize
    )

    with SlowTransport.LOCAL.serve(
        upload_pack=upload_pack, reader=impatient_reader
    ) as address:
        leaving = subprocess.run(
            [
                sys.executable,
                basstler_testing.leaving_process.__file__,
                impatient_reader.working_directory.as_posix(),
                address,
                "2",
            ],
            env={
                **os.environ,
                TemporaryDirectoryVariable.TEMPORARY_DIRECTORY: temporary_directory.as_posix(),
            },
        )
        wait_until(
            lambda: (
                impatient_reader.commit_or_none(
                    revision=UnresolvedRevision(
                        expression=f"{ReferenceNamespace.REMOTE_BRANCHES}/slow/notes"
                    )
                )
                is not None
            )
        )

    assert leaving.returncode == 1
    assert list(temporary_directory.iterdir()) == []


# %% a process that is interrupted while the command it watches runs


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no process group to interrupt"
)
def test_a_fetch_stops_when_the_process_waiting_for_it_is_interrupted(
    slow_repository: Path, impatient_reader: GitCommandRunner, tmp_path: Path
) -> None:
    """
    Git runs in a session of its own, which Ctrl-C in the terminal does not reach.
    """
    temporary_directory = tmp_path / "temporary"
    temporary_directory.mkdir()
    # Git otherwise unpacks so few objects one by one, without a pack.
    impatient_reader.run(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.FETCH_UNPACK_LIMIT, "1"
    )
    git_directory = impatient_reader.working_directory / ".git"
    upload_pack = SlowUploadPack(
        repository=slow_repository, bytes_before_silence=sys.maxsize
    )

    with SlowTransport.LOCAL.serve(
        upload_pack=upload_pack, reader=impatient_reader
    ) as address:
        interrupted = InterruptedCommand.run(
            [
                sys.executable,
                basstler_testing.interrupted_process.__file__,
                impatient_reader.working_directory.as_posix(),
                address,
            ],
            directory=tmp_path,
            environment={
                **os.environ,
                TemporaryDirectoryVariable.TEMPORARY_DIRECTORY: temporary_directory.as_posix(),
            },
            is_underway=lambda: any(git_directory.glob("objects/pack/tmp_pack_*")),
        )

    assert interrupted.exit_status == -signal.SIGINT
    assert (
        impatient_reader.commit_or_none(
            revision=UnresolvedRevision(
                expression=f"{ReferenceNamespace.REMOTE_BRANCHES}/slow/notes"
            )
        )
        is None
    )
    assert list(temporary_directory.iterdir()) == []
    assert list(git_directory.rglob("*.lock")) == []


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
def test_a_new_repository_is_made_in_the_directory_the_runner_works_in(
    fork_checkout: ForkCheckout, tmp_path: Path, start: GitStart
) -> None:
    """
    Whatever git's environment names.
    """
    checkout = add_linked_worktree(checkout=fork_checkout.project_root, branch="linked")
    before = CheckoutState.read(checkout=checkout)
    another = GitCommandRunner(working_directory=tmp_path / "another")
    another.working_directory.mkdir()

    with start.start_this_process(checkout=checkout):
        another.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
        directory = another.common_directory()

    assert directory == (another.working_directory / ".git").resolve()
    assert CheckoutState.read(checkout=checkout) == before


def test_a_runner_in_the_directory_git_started_reads_the_index_git_names(
    fork_checkout: ForkCheckout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    A commit of named files has an index of its own, which its hooks are to check.
    """
    index = tmp_path / "index-of-the-commit"
    (fork_checkout.project_root / "staged-file").touch()
    monkeypatch.chdir(fork_checkout.project_root)
    monkeypatch.setenv(GitVariable.INDEX_FILE, index.as_posix())

    fork_checkout.git.run(GitSubcommand.ADD, "staged-file")

    assert fork_checkout.git.run(GitSubcommand.LIST_FILES) == "staged-file"
