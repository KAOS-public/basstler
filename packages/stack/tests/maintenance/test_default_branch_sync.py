"""
Catching the fork's default branch up with the upstream at session start.

Run against a scratch clone whose fork and upstream are local bare repositories named the
way GitHub names them, so the stacked-PR configuration resolves them exactly as it resolves
the real ones - no network access involved.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from basstler.bash import LocatedProgram
from basstler.directory_tree import DirectoryTree
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteSubcommand,
    WorktreeAction,
)
from basstler.github.client import GitHubAttemptReader
from basstler.github.repository import Repository
from basstler.maintenance.default_branch_sync import (
    BaseOutcome,
    BaseSource,
    CheckedOutBranchMove,
    DefaultBranchReport,
    DefaultBranchSync,
    ReferenceMove,
)
from basstler.maintenance.fast_forward import FastForwardOutcome
from basstler.github.repository_visibility import ReaderWithoutCredential
from basstler.shell_configuration import FetchedBranchReference
from basstler.stack.settings import Configuration
from basstler.text_file import TextFile

from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.github.visibility_client import (
    ForkedRepository,
    visibility_client,
)
from basstler_testing.maintenance.forked_scratch_repository import (
    DEFAULT_BRANCH,
    FORK_REMOTE,
    FORK_REPOSITORY,
    SESSION_BRANCH,
    SHARED_FILE,
    UPSTREAM_REMOTE,
    UPSTREAM_REPOSITORY,
    ForkedScratchRepository,
)


def sync(
    forked: ForkedScratchRepository, github: GitHubAttemptReader | None = None
) -> DefaultBranchReport:
    """
    :param forked: The clone to catch up.
    :param github: What says which repositories are private, by default one that says
        the upstream is public.
    :return: What the pass reported.
    """
    return DefaultBranchSync.catch_up_checkout(
        project_root=forked.repository.project_root,
        github=github or visibility_client(public=[UPSTREAM_REPOSITORY]),
    )


# %% catching up


def test_fast_forwards_a_stale_base_and_the_fork_behind_it(
    forked: ForkedScratchRepository,
):
    """
    Fast forwards a stale base and the fork behind it.
    """
    upstream_tip = forked.advance_upstream(commit_count=3)

    report = sync(forked)

    assert report.outcome is BaseOutcome.FAST_FORWARDED
    assert report.commits_behind == 3
    assert forked.local_default_branch_tip() == upstream_tip
    assert report.fork_fast_forward is FastForwardOutcome.PUSHED
    assert forked.fork_default_branch_tip() == upstream_tip


def test_never_moves_the_checked_out_branch_but_says_how_far_behind_it_is(
    forked: ForkedScratchRepository,
):
    """
    Never moves the checked out branch but says how far behind it is.
    """
    work_tip = forked.commit_at(revision=UnresolvedRevision.head)
    forked.advance_upstream(commit_count=2)

    report = sync(forked)

    assert forked.commit_at(revision=UnresolvedRevision.head) == work_tip
    assert report.checked_out_branch_behind == 2
    assert str(report.checked_out_branch_behind) in report.render().splitlines()[-1]


def test_fast_forwards_a_session_branch_with_no_commits_of_its_own(
    forked: ForkedScratchRepository,
):
    """
    Fast forwards a session branch with no commits of its own.
    """
    upstream_tip = forked.advance_upstream(commit_count=2)
    forked.start_a_session_branch()

    report = sync(forked)

    assert (
        forked.commit_at(
            revision=UnresolvedRevision(
                expression=f"{ReferenceNamespace.BRANCHES}/{SESSION_BRANCH}"
            )
        )
        == upstream_tip
    )
    assert report.checked_out_branch == SESSION_BRANCH
    assert report.checked_out_branch_fast_forwarded == 2
    assert report.checked_out_branch_behind == 0


def test_drops_a_tracking_ref_the_fork_has_no_branch_for_when_fast_forwarding(
    forked: ForkedScratchRepository,
):
    """
    A tracking ref left at the old tip would count the fast-forwarded commits as
    unpushed work, though the session made none.
    """
    forked.advance_upstream(commit_count=2)
    forked.start_a_session_branch()
    forked.track_the_session_branch_without_publishing_it()

    report = sync(forked)

    assert report.checked_out_branch_fast_forwarded == 2
    assert (
        forked.repository.git.commit_or_none(
            revision=UnresolvedRevision(
                expression=forked.session_branch_tracking_reference
            )
        )
        is None
    )
    assert report.dropped_tracking_reference == forked.session_branch_tracking_reference


def test_keeps_the_tracking_ref_of_a_session_branch_the_fork_has(
    forked: ForkedScratchRepository,
):
    """
    A tracking ref the fork backs is the real state of a published branch, so it stays.
    """
    forked.advance_upstream(commit_count=2)
    forked.start_a_session_branch()
    forked.publish_the_session_branch()
    published_tip = forked.commit_at(
        revision=UnresolvedRevision(expression=forked.session_branch_tracking_reference)
    )

    report = sync(forked)

    assert report.checked_out_branch_fast_forwarded == 2
    assert (
        forked.commit_at(
            revision=UnresolvedRevision(
                expression=forked.session_branch_tracking_reference
            )
        )
        == published_tip
    )
    assert report.dropped_tracking_reference == ""


def test_keeps_the_tracking_ref_of_a_session_branch_with_commits_of_its_own(
    forked: ForkedScratchRepository,
):
    """
    The ref is the only one naming unpushed work besides the branch itself, so it stays.
    """
    forked.advance_upstream(commit_count=1)
    forked.start_a_session_branch()
    work = forked.commit_on_the_session_branch()
    forked.track_the_session_branch_without_publishing_it()

    report = sync(forked)

    assert (
        forked.commit_at(
            revision=UnresolvedRevision(
                expression=forked.session_branch_tracking_reference
            )
        )
        == work
    )
    assert report.dropped_tracking_reference == ""


def test_never_drops_a_tracking_ref_naming_commits_the_base_does_not_have(
    forked: ForkedScratchRepository,
):
    """
    The guard holds on its own, whatever the caller checked before.
    """
    forked.start_a_session_branch()
    work = forked.commit_on_the_session_branch()
    forked.track_the_session_branch_without_publishing_it()
    synchronizer = DefaultBranchSync(
        source=BaseSource.from_configuration(configuration=Configuration.load()),
        git=forked.repository.git,
        github=visibility_client(public=[UPSTREAM_REPOSITORY]),
    )

    dropped = synchronizer.drop_stale_tracking_reference(
        branch=SESSION_BRANCH,
        previous_tip=work,
        base_tip=forked.local_default_branch_tip(),
    )

    assert dropped == ""
    assert (
        forked.commit_at(
            revision=UnresolvedRevision(
                expression=forked.session_branch_tracking_reference
            )
        )
        == work
    )


def test_leaves_a_session_branch_alone_when_its_uncommitted_changes_are_in_the_way(
    forked: ForkedScratchRepository,
):
    """
    Leaves a session branch alone when its uncommitted changes are in the way.
    """
    forked.advance_upstream(commit_count=1)
    forked.start_a_session_branch()
    starting_point = forked.commit_at(revision=UnresolvedRevision.head)
    forked.repository.write(relative_path=SHARED_FILE, content="an uncommitted edit\n")

    report = sync(forked)

    assert forked.commit_at(revision=UnresolvedRevision.head) == starting_point
    assert report.checked_out_branch_fast_forwarded == 0
    assert report.checked_out_branch_behind == 1


def test_uncommitted_changes_on_a_session_branch_stay_where_git_stashes_for_a_merge(
    forked: ForkedScratchRepository,
):
    """
    Put back on the new files, stashed changes would leave conflict markers.
    """
    forked.advance_upstream(commit_count=1)
    forked.start_a_session_branch()
    forked.repository.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.MERGE_STASHES, "true"
    )
    edited = TextFile(path=forked.repository.project_root / SHARED_FILE)
    edited.write(text="an uncommitted edit\n")

    report = sync(forked)

    assert report.checked_out_branch_fast_forwarded == 0
    assert report.checked_out_branch_behind == 1
    assert edited.read() == "an uncommitted edit\n"


def test_a_file_a_session_branch_ignores_is_not_overwritten_once_the_upstream_tracks_it(
    forked: ForkedScratchRepository,
):
    """
    Git overwrites an ignored file by default, and no commit holds its content.
    """
    repository = forked.repository
    forked.start_a_session_branch()
    starting_point = forked.commit_at(revision=UnresolvedRevision.head)
    repository.write(relative_path="settings.txt", content="the upstream's\n")
    repository.commit_everything(message="track the settings")
    repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        forked.upstream.url,
        f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/{DEFAULT_BRANCH}",
    )
    repository.run_git(
        GitSubcommand.RESET, GitOption.QUIET, GitOption.HARD, str(starting_point)
    )
    repository.write(relative_path=".git/info/exclude", content="settings.txt\n")
    ignored = TextFile(path=repository.project_root / "settings.txt")
    ignored.write(text="only here\n")

    report = sync(forked)

    assert ignored.read() == "only here\n"
    assert forked.commit_at(revision=UnresolvedRevision.head) == starting_point
    assert report.checked_out_branch_fast_forwarded == 0
    assert report.checked_out_branch_behind == 1
    assert "settings.txt" in report.follow_up_rows[-1]


def test_a_refused_move_of_the_base_names_the_file_in_the_way(
    forked: ForkedScratchRepository, tmp_path: Path
):
    """
    The person has to know which file to move before moving the base by hand.
    """
    forked.advance_upstream(commit_count=1)
    other_worktree = tmp_path / "other worktree"
    forked.repository.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        other_worktree.as_posix(),
        DEFAULT_BRANCH,
    )
    TextFile(path=other_worktree / SHARED_FILE).write(text="an uncommitted edit\n")

    report = sync(forked)

    assert report.outcome is BaseOutcome.LOCAL_UPDATE_REFUSED
    assert SHARED_FILE in report.outcome_line


@dataclass(frozen=True, kw_only=True)
class IgnoredFileInTheWay:
    """
    A base behind an upstream that tracks a file the base's own worktree ignores.
    """

    worktree: Path
    """
    The worktree the base is checked out in, which is not the session's.
    """

    ignored: TextFile
    """
    The ignored file.
    """

    text: str
    """
    What only that file holds.
    """


@pytest.fixture
def ignored_file_in_the_way(
    forked: ForkedScratchRepository, tmp_path: Path
) -> IgnoredFileInTheWay:
    """
    :return: The base of *forked*, checked out in a worktree of its own.
    """
    repository = forked.repository
    starting_point = forked.local_default_branch_tip()
    forked.check_out_default_branch()
    repository.write(relative_path="local settings.txt", content="the upstream's\n")
    repository.commit_everything(message="track the settings")
    forked.publish_default_branch_to(destination=forked.upstream.url)
    repository.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, ScratchBranch.WORK)
    forked.set_local_default_branch_to(commit=starting_point)
    worktree = tmp_path / "other worktree"
    repository.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        worktree.as_posix(),
        DEFAULT_BRANCH,
    )
    ignored_names = repository.run_git(
        GitSubcommand.REVISION_PARSE, GitOption.GIT_PATH, "info/exclude"
    )
    repository.write(
        relative_path=ignored_names.stdout.strip(), content="local settings.txt\n"
    )
    ignored = TextFile(path=worktree / "local settings.txt")
    ignored.write(text="only here\n")
    return IgnoredFileInTheWay(worktree=worktree, ignored=ignored, text="only here\n")


def test_a_refusal_names_the_worktree_and_quotes_each_file_in_the_way(
    forked: ForkedScratchRepository, ignored_file_in_the_way: IgnoredFileInTheWay
):
    """
    The files are in another directory than the session's, and a name may hold a space.
    """
    line = sync(forked).outcome_line

    assert f"'{ignored_file_in_the_way.worktree.as_posix()}'" in line
    assert f"'{ignored_file_in_the_way.ignored.path.name}'" in line


@pytest.mark.parametrize("obstacle", ["index.lock", SymbolicReference.MERGE_HEAD])
def test_the_command_of_a_refusal_writes_over_no_ignored_file(
    obstacle: str,
    forked: ForkedScratchRepository,
    ignored_file_in_the_way: IgnoredFileInTheWay,
):
    """
    Git names only the first thing in its way, so the ignored file shows up later.
    """
    git = GitCommandRunner(working_directory=ignored_file_in_the_way.worktree)
    in_the_way = TextFile(
        path=Path(
            git.run(GitSubcommand.REVISION_PARSE, GitOption.ABSOLUTE_GIT_DIRECTORY)
        )
        / obstacle
    )
    in_the_way.write(text=f"{forked.local_default_branch_tip()}\n")
    report = sync(forked)
    in_the_way.path.unlink()

    program, *arguments = shlex.split(report.refused_move.command_line)
    refused = forked.repository.run_git_allowing_failure(*arguments)

    assert (program, refused.returncode != 0) == (LocatedProgram.GIT, True)
    assert ignored_file_in_the_way.ignored.read() == ignored_file_in_the_way.text
    assert report.refused_move.command_line in report.outcome_line


def test_the_command_of_a_refusal_moves_the_base_once_nothing_is_in_the_way(
    forked: ForkedScratchRepository, ignored_file_in_the_way: IgnoredFileInTheWay
):
    """
    It moves the base where it is checked out, run from the session's own directory.
    """
    report = sync(forked)
    ignored_file_in_the_way.ignored.path.unlink()

    _, *arguments = shlex.split(report.refused_move.command_line)
    forked.repository.run_git(*arguments)

    assert sync(forked).outcome is BaseOutcome.CURRENT


@pytest.fixture
def refused_move(tmp_path: Path) -> CheckedOutBranchMove:
    """
    :return: A move git refused over two lists of files, one over the limit by one.
    """
    return CheckedOutBranchMove(
        worktree=tmp_path,
        command=GitCommandResult(
            arguments=(GitSubcommand.MERGE, "a-commit"),
            exit_status=1,
            output="",
            error_output="error: edited:\n\tone\n\ttwo\n\tthree\n"
            "Commit them.\nerror: untracked:\n\tfour\n\tfive\nAborting",
        ),
        listed_file_limit=2,
    )


def test_a_refusal_names_the_first_files_of_each_list_and_counts_the_rest(
    refused_move: CheckedOutBranchMove,
):
    """
    A list of hundreds of files would hide the command after it.
    """
    assert refused_move.refusal == (
        f"git said in '{refused_move.worktree.as_posix()}': error: edited: 'one' "
        "'two' and 1 more Commit them. error: untracked: 'four' 'five' Aborting - "
        f"{refused_move.way_past_the_refusal}"
    )


def test_a_refusal_over_files_says_to_move_them_away(
    refused_move: CheckedOutBranchMove,
):
    """
    An ignored file in the way may be the only copy, so it is not to be deleted.
    """
    assert refused_move.way_past_the_refusal == (
        "move any files in the way away first, then run: "
        f"{refused_move.command_line} (a plain 'git merge' would write over a file "
        "git ignores)"
    )


def test_reports_a_base_that_already_matches(forked: ForkedScratchRepository):
    """
    Reports a base that already matches.
    """
    report = sync(forked)

    assert report.outcome is BaseOutcome.CURRENT
    assert report.fork_fast_forward is FastForwardOutcome.ALREADY_CURRENT
    assert report.follow_up_rows == ()


def test_catches_the_fork_up_even_when_this_clone_already_is(
    forked: ForkedScratchRepository,
):
    """
    An earlier session moved its clone but its push was refused: every later clone of
    the fork still starts stale unless the fork is judged on its own evidence.
    """
    upstream_tip = forked.advance_upstream(commit_count=1)
    forked.set_local_default_branch_to(commit=upstream_tip)

    report = sync(forked)

    assert report.outcome is BaseOutcome.CURRENT
    assert report.fork_fast_forward is FastForwardOutcome.PUSHED
    assert forked.fork_default_branch_tip() == upstream_tip


def test_creates_the_base_in_a_clone_that_has_none(forked: ForkedScratchRepository):
    """
    Creates the base in a clone that has none.
    """
    upstream_tip = forked.advance_upstream(commit_count=1)
    forked.delete_local_default_branch()

    report = sync(forked)

    assert report.outcome is BaseOutcome.CURRENT
    assert forked.local_default_branch_tip() == upstream_tip


def test_fast_forwards_a_base_that_is_checked_out(forked: ForkedScratchRepository):
    """
    Fast forwards a base that is checked out.
    """
    upstream_tip = forked.advance_upstream(commit_count=1)
    forked.check_out_default_branch()

    report = sync(forked)

    assert report.outcome is BaseOutcome.FAST_FORWARDED
    assert forked.commit_at(revision=UnresolvedRevision.head) == upstream_tip


def test_reaches_the_upstream_through_its_remote_when_the_clone_has_one(
    forked: ForkedScratchRepository,
):
    """
    Reaches the upstream through its remote when the clone has one.
    """
    upstream_tip = forked.advance_upstream(commit_count=1)
    forked.reach_the_upstream_only_through_its_remote()

    report = sync(forked)

    assert report.outcome is BaseOutcome.FAST_FORWARDED
    assert (
        forked.commit_at(
            revision=UnresolvedRevision(
                expression=f"{UPSTREAM_REMOTE}/{DEFAULT_BRANCH}"
            )
        )
        == upstream_tip
    )


def test_leaves_the_personal_notes_reference_where_the_notes_fetch_put_it(
    forked: ForkedScratchRepository,
):
    """
    session-start.sh reads the personal-notes branch through
    :attr:`FetchedBranchReference.PERSONAL_NOTES`, so a fetch of the upstream must not
    take it over.
    """
    forked.advance_upstream(commit_count=1)

    report = sync(forked)

    assert report.outcome is BaseOutcome.FAST_FORWARDED
    assert forked.commit_at(
        revision=UnresolvedRevision(expression=FetchedBranchReference.PERSONAL_NOTES)
    ) == forked.commit_at(
        revision=UnresolvedRevision(
            expression=f"{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}"
        )
    )


# %% a refused move of a base checked out nowhere


@pytest.fixture
def refused_reference_move(forked: ForkedScratchRepository) -> ReferenceMove:
    """
    :return: The move of *forked*'s base onto an upstream one commit ahead, refused over
        a lock that is gone again.
    """
    forked.advance_upstream(commit_count=1)
    git = forked.repository.git
    lock = TextFile(
        path=Path(
            git.run(GitSubcommand.REVISION_PARSE, GitOption.ABSOLUTE_GIT_DIRECTORY)
        )
        / f"{ReferenceNamespace.BRANCHES}/{DEFAULT_BRANCH}.lock"
    )
    lock.write(text="")
    report = sync(forked)
    lock.path.unlink()
    assert report.outcome is BaseOutcome.LOCAL_UPDATE_REFUSED
    return report.refused_move


def run_by_hand(*, move: ReferenceMove, forked: ForkedScratchRepository) -> int:
    """
    :param move: A refused move.
    :param forked: The clone whose directory its command is typed in.
    :return: The status the command exits with.
    """
    _, *arguments = shlex.split(move.command_line)
    return forked.repository.run_git_allowing_failure(*arguments).returncode


def test_a_refused_move_of_a_reference_says_nothing_about_files(
    refused_reference_move: ReferenceMove,
):
    """
    No worktree has the base, so there is no file a merge could write over.
    """
    assert refused_reference_move.way_past_the_refusal == (
        f"once that is solved, run: {refused_reference_move.command_line}"
    )


def test_the_command_of_a_refused_reference_move_moves_the_base(
    forked: ForkedScratchRepository, refused_reference_move: ReferenceMove
):
    """
    A hook that checks what is pushed to a remote has no say in it.
    """
    forked.repository.write(
        relative_path=".git/hooks/pre-push", content="#!/bin/sh\nexit 1\n"
    )
    (forked.repository.project_root / ".git/hooks/pre-push").chmod(0o755)

    status = run_by_hand(move=refused_reference_move, forked=forked)

    assert status == 0
    assert forked.local_default_branch_tip() == refused_reference_move.tip


def test_the_command_of_a_refused_reference_move_leaves_a_base_checked_out_since(
    forked: ForkedScratchRepository,
    refused_reference_move: ReferenceMove,
    tmp_path: Path,
):
    """
    Moving it without its files would leave the upstream's change staged in reverse.
    """
    starting_point = forked.local_default_branch_tip()
    worktree = tmp_path / "other worktree"
    forked.repository.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        worktree.as_posix(),
        DEFAULT_BRANCH,
    )

    status = run_by_hand(move=refused_reference_move, forked=forked)

    assert status != 0
    assert forked.local_default_branch_tip() == starting_point
    assert (
        GitCommandRunner(working_directory=worktree).run(
            GitSubcommand.STATUS, GitOption.SHORT
        )
        == ""
    )


def test_the_command_of_a_refused_reference_move_writes_over_no_ignored_file(
    forked: ForkedScratchRepository, ignored_file_in_the_way: IgnoredFileInTheWay
):
    """
    A person may have set git to move a branch checked out since with its files, which
    writes over a file git ignores.
    """
    upstream_reference = (
        f"{ReferenceNamespace.REMOTE_BRANCHES}/{UPSTREAM_REMOTE}/{DEFAULT_BRANCH}"
    )
    forked.repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.RECEIVE_CHECKED_OUT_BRANCH,
        "updateInstead",
    )
    move = ReferenceMove(
        worktree=forked.repository.project_root,
        command=sync(forked).refused_move.command,
        reference=UnresolvedRevision(
            expression=f"{ReferenceNamespace.BRANCHES}/{DEFAULT_BRANCH}"
        ),
        tip=forked.commit_at(
            revision=UnresolvedRevision(expression=upstream_reference)
        ),
    )

    status = run_by_hand(move=move, forked=forked)

    assert status != 0
    assert ignored_file_in_the_way.ignored.read() == ignored_file_in_the_way.text


def test_the_command_of_a_refused_reference_move_never_drops_a_commit(
    forked: ForkedScratchRepository, refused_reference_move: ReferenceMove
):
    """
    The base may have gained a commit of its own before the command is run.
    """
    local_commit = forked.advance_local_default_branch()

    status = run_by_hand(move=refused_reference_move, forked=forked)

    assert status != 0
    assert forked.local_default_branch_tip() == local_commit


@pytest.mark.parametrize("had_a_base", [True, False])
def test_a_base_moved_since_it_was_read_is_left_alone(
    had_a_base: bool, forked: ForkedScratchRepository
):
    """
    Another session may commit on the base while this one catches it up.
    """
    read_tip = forked.local_default_branch_tip() if had_a_base else None
    upstream_tip = forked.advance_upstream(commit_count=1)
    local_commit = forked.advance_local_default_branch()
    synchronizer = DefaultBranchSync(
        source=BaseSource.from_configuration(configuration=Configuration.load()),
        git=forked.repository.git,
        github=visibility_client(public=[UPSTREAM_REPOSITORY]),
    )

    moved = synchronizer.move_local_base(local_tip=read_tip, upstream_tip=upstream_tip)

    assert not moved.command.succeeded
    assert forked.local_default_branch_tip() == local_commit


# %% refusing, never forcing


def test_a_base_checked_out_in_another_worktree_moves_with_its_files(
    forked: ForkedScratchRepository, tmp_path: Path
):
    """
    The other worktree has nothing to commit afterwards, so a commit made there cannot
    take the caught-up commits back.
    """
    upstream_tip = forked.advance_upstream(commit_count=2)
    other_worktree = tmp_path / "other worktree"
    forked.repository.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        str(other_worktree),
        DEFAULT_BRANCH,
    )

    report = sync(forked)

    other = GitCommandRunner(working_directory=other_worktree)
    assert report.outcome is BaseOutcome.FAST_FORWARDED
    assert forked.local_default_branch_tip() == upstream_tip
    assert other.run(GitSubcommand.STATUS, GitOption.PORCELAIN) == ""


def test_a_base_with_uncommitted_changes_in_another_worktree_is_left_alone(
    forked: ForkedScratchRepository, tmp_path: Path
):
    """
    The uncommitted changes and the base both stay as they were.
    """
    forked.advance_upstream(commit_count=1)
    starting_point = forked.local_default_branch_tip()
    other_worktree = tmp_path / "other worktree"
    forked.repository.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        str(other_worktree),
        DEFAULT_BRANCH,
    )
    edited = TextFile(path=other_worktree / SHARED_FILE)
    edited.write(text="an uncommitted edit\n")

    report = sync(forked)

    assert report.outcome is BaseOutcome.LOCAL_UPDATE_REFUSED
    assert forked.local_default_branch_tip() == starting_point
    assert edited.read() == "an uncommitted edit\n"


def test_uncommitted_changes_in_another_worktree_stay_where_git_stashes_for_a_merge(
    forked: ForkedScratchRepository, tmp_path: Path
):
    """
    Put back on the new files, stashed changes would leave conflict markers.
    """
    forked.advance_upstream(commit_count=1)
    starting_point = forked.local_default_branch_tip()
    forked.repository.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.MERGE_STASHES, "true"
    )
    other_worktree = tmp_path / "other worktree"
    forked.repository.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        str(other_worktree),
        DEFAULT_BRANCH,
    )
    edited = TextFile(path=other_worktree / SHARED_FILE)
    edited.write(text="an uncommitted edit\n")

    report = sync(forked)

    assert report.outcome is BaseOutcome.LOCAL_UPDATE_REFUSED
    assert forked.local_default_branch_tip() == starting_point
    assert edited.read() == "an uncommitted edit\n"


def test_a_base_checked_out_in_a_deleted_worktree_is_caught_up(
    forked: ForkedScratchRepository, tmp_path: Path
):
    """
    Git still lists a worktree whose directory was deleted by hand.
    """
    upstream_tip = forked.advance_upstream(commit_count=1)
    other_worktree = tmp_path / "other worktree"
    forked.repository.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        str(other_worktree),
        DEFAULT_BRANCH,
    )
    DirectoryTree(root=other_worktree).remove()

    report = sync(forked)

    assert report.outcome is BaseOutcome.FAST_FORWARDED
    assert forked.local_default_branch_tip() == upstream_tip


def test_an_ignored_file_the_upstream_starts_tracking_is_not_overwritten(
    forked: ForkedScratchRepository, tmp_path: Path
):
    """
    Git overwrites an ignored file by default, and no commit holds its content.
    """
    repository = forked.repository
    starting_point = forked.local_default_branch_tip()
    forked.check_out_default_branch()
    repository.write(relative_path="settings.txt", content="the upstream's\n")
    repository.commit_everything(message="track the settings")
    forked.publish_default_branch_to(destination=forked.upstream.url)
    repository.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, ScratchBranch.WORK)
    forked.set_local_default_branch_to(commit=starting_point)
    other_worktree = tmp_path / "other worktree"
    repository.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        str(other_worktree),
        DEFAULT_BRANCH,
    )
    ignored_names = repository.run_git(
        GitSubcommand.REVISION_PARSE, GitOption.GIT_PATH, "info/exclude"
    )
    repository.write(
        relative_path=ignored_names.stdout.strip(), content="settings.txt\n"
    )
    ignored = TextFile(path=other_worktree / "settings.txt")
    ignored.write(text="only here\n")

    report = sync(forked)

    assert report.outcome is BaseOutcome.LOCAL_UPDATE_REFUSED
    assert forked.local_default_branch_tip() == starting_point
    assert ignored.read() == "only here\n"


def test_leaves_a_base_with_commits_of_its_own_alone(forked: ForkedScratchRepository):
    """
    Leaves a base with commits of its own alone.
    """
    fork_tip = forked.fork_default_branch_tip()
    forked.advance_upstream(commit_count=1)
    local_tip = forked.advance_local_default_branch()

    report = sync(forked)

    assert report.outcome is BaseOutcome.DIVERGED
    assert forked.local_default_branch_tip() == local_tip
    assert forked.fork_default_branch_tip() == fork_tip


def test_leaves_a_checked_out_base_with_uncommitted_changes_alone(
    forked: ForkedScratchRepository,
):
    """
    Leaves a checked out base with uncommitted changes alone.
    """
    forked.advance_upstream(commit_count=1)
    starting_point = forked.local_default_branch_tip()
    forked.check_out_default_branch()
    forked.repository.write(relative_path=SHARED_FILE, content="an uncommitted edit\n")

    report = sync(forked)

    assert report.outcome is BaseOutcome.LOCAL_UPDATE_REFUSED
    assert forked.local_default_branch_tip() == starting_point


def test_reports_a_refused_push_to_the_fork(forked: ForkedScratchRepository):
    """
    Reports a refused push to the fork.
    """
    fork_tip = forked.fork_default_branch_tip()
    upstream_tip = forked.advance_upstream(commit_count=1)
    forked.refuse_pushes_to_the_fork()

    report = sync(forked)

    assert report.outcome is BaseOutcome.FAST_FORWARDED
    assert forked.local_default_branch_tip() == upstream_tip
    assert report.fork_fast_forward is FastForwardOutcome.PUSH_REFUSED
    assert forked.fork_default_branch_tip() == fork_tip


def test_leaves_a_fork_with_commits_of_its_own_alone(
    forked: ForkedScratchRepository,
):
    """
    Leaves a fork with commits of its own alone.
    """
    starting_point = forked.local_default_branch_tip()
    fork_tip = forked.advance_local_default_branch()
    forked.publish_default_branch_to(destination=FORK_REMOTE)
    forked.set_local_default_branch_to(commit=starting_point)
    upstream_tip = forked.advance_upstream(commit_count=1)

    report = sync(forked)

    assert forked.local_default_branch_tip() == upstream_tip
    assert report.fork_fast_forward is FastForwardOutcome.REFUSED_NOT_FAST_FORWARD
    assert forked.fork_default_branch_tip() == fork_tip


def test_reports_an_unreachable_upstream(forked: ForkedScratchRepository):
    """
    Reports an unreachable upstream.
    """
    starting_point = forked.local_default_branch_tip()
    forked.make_the_upstream_unreachable()

    report = sync(forked)

    assert report.outcome is BaseOutcome.UPSTREAM_UNREACHABLE
    assert forked.local_default_branch_tip() == starting_point


def test_follows_its_own_remote_when_no_upstream_is_named(
    forked: ForkedScratchRepository,
):
    """
    A project that is not a fork still goes stale against the repository it was cloned
    from, and its own remote is all there is to catch up with.
    """
    fork_tip = forked.advance_fork(commit_count=2)
    forked.start_a_session_branch()
    forked.forget_the_stack_configuration()

    report = sync(forked)

    assert report.outcome is BaseOutcome.FAST_FORWARDED
    assert report.upstream == forked.fork.repository.full_name
    assert report.fork_fast_forward is None
    assert forked.local_default_branch_tip() == fork_tip
    assert forked.commit_at(revision=UnresolvedRevision.head) == fork_tip


def test_reports_a_clone_with_nothing_to_catch_up_with(
    forked: ForkedScratchRepository,
):
    """
    Reports a clone with nothing to catch up with.
    """
    forked.forget_the_stack_configuration()
    forked.forget_the_fork_remote()

    report = sync(forked)

    assert report.outcome is BaseOutcome.NOT_SYNCED
    assert report.reason in report.render()
    assert report.reason != ""


# %% never publishing the base more widely than the upstream


def a_private_upstream_with(fork: PathAnsweringClient) -> PathAnsweringClient:
    """
    :param fork: A client that answers for the fork only.
    :return: The client with the upstream answered as private beside the fork.
    """
    return PathAnsweringClient(
        answers={
            **fork.answers,
            **visibility_client(private=[UPSTREAM_REPOSITORY]).answers,
        }
    )


def test_refuses_to_publish_a_private_upstream_base_to_a_public_fork(
    forked: ForkedScratchRepository,
):
    """
    Refuses to publish a private upstream base to a public fork.
    """
    fork_tip = forked.fork_default_branch_tip()
    upstream_tip = forked.advance_upstream(commit_count=1)

    report = sync(
        forked, a_private_upstream_with(visibility_client(public=[FORK_REPOSITORY]))
    )

    assert report.fork_fast_forward is FastForwardOutcome.REFUSED_WIDER_VISIBILITY
    assert forked.fork_default_branch_tip() == fork_tip
    assert forked.local_default_branch_tip() == upstream_tip


def test_refuses_to_publish_a_private_upstream_base_to_a_fork_it_cannot_read(
    forked: ForkedScratchRepository,
):
    """
    Refuses to publish a private upstream base to a fork it cannot read.
    """
    fork_tip = forked.fork_default_branch_tip()
    forked.advance_upstream(commit_count=1)

    report = sync(forked, a_private_upstream_with(visibility_client()))

    assert report.fork_fast_forward is FastForwardOutcome.REFUSED_WIDER_VISIBILITY
    assert forked.fork_default_branch_tip() == fork_tip


def test_publishes_a_private_upstream_base_to_a_private_fork(
    forked: ForkedScratchRepository,
):
    """
    Publishes a private upstream base to a private fork.
    """
    upstream_tip = forked.advance_upstream(commit_count=1)

    report = sync(
        forked, a_private_upstream_with(visibility_client(private=[FORK_REPOSITORY]))
    )

    assert report.fork_fast_forward is FastForwardOutcome.PUSHED
    assert forked.fork_default_branch_tip() == upstream_tip


def test_publishes_a_public_upstream_base_to_a_fork_whatever_it_is(
    forked: ForkedScratchRepository,
):
    """
    Publishes a public upstream base to a fork whatever it is.
    """
    upstream_tip = forked.advance_upstream(commit_count=1)

    report = sync(forked, visibility_client(public=[UPSTREAM_REPOSITORY]))

    assert report.fork_fast_forward is FastForwardOutcome.PUSHED
    assert forked.fork_default_branch_tip() == upstream_tip


def test_publishes_to_a_fork_that_reports_its_upstream_public(
    forked: ForkedScratchRepository,
):
    """
    Publishes to a fork that reports its upstream public.
    """
    upstream_tip = forked.advance_upstream(commit_count=1)
    fork = ForkedRepository(parent=UPSTREAM_REPOSITORY, parent_is_private=False)

    report = sync(forked, visibility_client(forks={FORK_REPOSITORY: fork}))

    assert report.fork_fast_forward is FastForwardOutcome.PUSHED
    assert forked.fork_default_branch_tip() == upstream_tip


def test_refuses_to_publish_to_a_fork_of_another_repository(
    forked: ForkedScratchRepository,
):
    """
    Refuses to publish to a fork of another repository.
    """
    fork_tip = forked.fork_default_branch_tip()
    forked.advance_upstream(commit_count=1)
    fork = ForkedRepository(
        parent=Repository(owner="another-owner", name="a-project"),
        parent_is_private=False,
    )

    report = sync(forked, visibility_client(forks={FORK_REPOSITORY: fork}))

    assert report.fork_fast_forward is FastForwardOutcome.REFUSED_WIDER_VISIBILITY
    assert forked.fork_default_branch_tip() == fork_tip


def test_catches_the_base_up_but_not_the_fork_when_no_token_is_available(
    forked: ForkedScratchRepository,
):
    """
    Catches the base up but not the fork when no token is available.
    """
    fork_tip = forked.fork_default_branch_tip()
    upstream_tip = forked.advance_upstream(commit_count=1)

    report = sync(forked, ReaderWithoutCredential())

    assert report.outcome is BaseOutcome.FAST_FORWARDED
    assert forked.local_default_branch_tip() == upstream_tip
    assert report.fork_fast_forward is FastForwardOutcome.REFUSED_WIDER_VISIBILITY
    assert forked.fork_default_branch_tip() == fork_tip


# %% a remote whose URL holds a credential


def test_the_report_names_every_remote_without_its_credential():
    """
    Whether a remote's URL stopped the pass or is where the base was pushed, the report
    keeps its address and leaves the token out.
    """
    token = "a-token-of-no-known-shape"
    address = "example.com/owner/project"
    remote = f"https://user:{token}@{address}"
    stopped = DefaultBranchReport(
        outcome=BaseOutcome.NOT_SYNCED, reason=f"cannot read {remote}"
    ).render()
    pushed = DefaultBranchReport(
        outcome=BaseOutcome.FAST_FORWARDED,
        upstream=remote,
        fork_remote=remote,
        fork_fast_forward=FastForwardOutcome.PUSHED,
    ).render()

    assert (stopped.count(address), pushed.count(address)) == (1, 2)
    assert token not in stopped + pushed


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
def test_the_base_moves_in_the_worktree_that_has_it_checked_out(
    forked: ForkedScratchRepository, start: GitStart
):
    """
    And not in another one git started the command in.
    """
    upstream_tip = forked.advance_upstream(commit_count=2)
    forked.check_out_default_branch()
    project_root = forked.repository.project_root
    worktree = add_linked_worktree(checkout=project_root, branch="linked")
    (worktree / "a-new-file").touch()
    linked = replace(forked.repository, project_root=worktree)
    linked.commit_everything(message="work of its own")
    before = CheckoutState.read(checkout=worktree)
    held = CheckoutState.read(checkout=project_root)

    with start.start_this_process(checkout=worktree):
        report = DefaultBranchSync.catch_up_checkout(
            project_root=worktree,
            github=visibility_client(public=[UPSTREAM_REPOSITORY]),
        )

    assert report.outcome is BaseOutcome.FAST_FORWARDED
    after = CheckoutState.read(checkout=project_root)
    assert (after.branch, after.commit, after.changes) == (
        held.branch,
        upstream_tip,
        held.changes,
    )
    assert CheckoutState.read(checkout=worktree) == before
