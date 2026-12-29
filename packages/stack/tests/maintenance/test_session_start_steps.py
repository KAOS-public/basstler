"""
Tests for :mod:`basstler.maintenance.session_start_steps`: a session start catching the
default branch up.
"""

from __future__ import annotations

import threading
from time import monotonic

import pytest

from basstler.git_vocabulary.configuration import NamedConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.repository_visibility import ReaderWithoutCredential
from basstler.maintenance.default_branch_sync import (
    FOLLOW_UP_ROW_INDENT,
    DefaultBranchSync,
)
from basstler.maintenance.session_start_steps import DefaultBranchCatchUp
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.playbook import Playbook
from basstler.playbook.session_start import SessionStart, SummaryRow
from basstler.shell_configuration import FetchedBranchReference
from basstler.stack.contribution import StackContribution
from basstler_testing.github.visibility_client import visibility_client
from basstler_testing.maintenance.forked_scratch_repository import (
    UPSTREAM_REPOSITORY,
    ForkedScratchRepository,
)


@pytest.fixture(autouse=True)
def public_upstream(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Answer visibility reads with a public upstream instead of asking GitHub.
    """
    monkeypatch.setattr(
        ReaderWithoutCredential,
        "client_from_environment_or_this",
        lambda: visibility_client(public=[UPSTREAM_REPOSITORY]),
    )


# %% the row


def test_the_row_lists_what_the_catching_up_did(forked: ForkedScratchRepository):
    """
    The base is caught up, and what became of the fork and the checked-out branch is
    listed below the outcome.
    """
    upstream_tip = forked.advance_upstream(commit_count=2)

    report = DefaultBranchCatchUp().run(project_root=forked.repository.project_root)

    assert forked.local_default_branch_tip() == upstream_tip
    assert "2 commit(s)" in report.line
    assert len(report.details) == 2


def test_the_row_says_what_the_catching_up_s_own_report_says(
    forked: ForkedScratchRepository,
):
    """
    A clone with nothing left to catch up with reports the same each time.
    """
    project_root = forked.repository.project_root

    row = DefaultBranchCatchUp().run(project_root=project_root)

    report = DefaultBranchSync.catch_up_checkout(
        project_root=project_root,
        github=visibility_client(public=[UPSTREAM_REPOSITORY]),
    )
    assert (
        "\n".join(
            (row.line, *(f"{FOLLOW_UP_ROW_INDENT}{detail}" for detail in row.details))
        )
        == report.render()
    )


def test_the_catching_up_asks_no_remote_for_the_notes(
    forked: ForkedScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    The session start fetched them just before, so only the base is fetched.
    """
    DefaultBranchCatchUp().run(project_root=forked.repository.project_root)

    assert not [
        call
        for call in git_calls
        if any(FetchedBranchReference.PERSONAL_NOTES in argument for argument in call)
        and call[0] == RemoteSubcommand.FETCH
    ]


# %% a deadline that passes on the way

FILTER_SECONDS = 12
"""
How long git takes to write the file the upstream changed.
"""


def make_every_write_slow(forked: ForkedScratchRepository) -> None:
    """
    Make git write each file of the checkout through a filter that takes
    :data:`FILTER_SECONDS`, as a large download does.

    :param forked: The clone to slow down, its default branch checked out.
    """
    repository = forked.repository
    repository.run_git(
        GitSubcommand.CONFIGURATION,
        NamedConfigurationKey.FILTER_SMUDGE.key(name="slow"),
        f"sleep {FILTER_SECONDS}; cat",
    )
    repository.write(relative_path=".git/info/attributes", content="* filter=slow\n")


def test_a_merge_that_outlasts_the_deadline_is_waited_for(
    forked: ForkedScratchRepository,
):
    """
    Left halfway, it would write over what the user edits once the session starts.
    """
    upstream_tip = forked.advance_upstream(commit_count=1)
    forked.check_out_default_branch()
    make_every_write_slow(forked)
    started = monotonic()

    (row,) = SessionStart(playbook=Playbook(components=(DefaultBranchCatchUp(),))).run(
        project_root=forked.repository.project_root, deadline_seconds=FILTER_SECONDS - 1
    )

    assert monotonic() - started > FILTER_SECONDS
    assert forked.local_default_branch_tip() == upstream_tip
    assert (
        forked.repository.run_git(GitSubcommand.STATUS, GitOption.PORCELAIN).stdout
        == ""
    )
    assert "fast-forwarded 1 commit(s)" in row.line


def test_a_merge_not_begun_by_the_deadline_never_begins(
    forked: ForkedScratchRepository,
):
    """
    The fetch still running then may end, and changes no branch and no file.
    """
    forked.advance_upstream(commit_count=1)
    forked.check_out_default_branch()
    starting_point = forked.local_default_branch_tip()
    threads_before = set(threading.enumerate())

    (row,) = SessionStart(playbook=Playbook(components=(DefaultBranchCatchUp(),))).run(
        project_root=forked.repository.project_root, deadline_seconds=0.01
    )

    # A thread not started yet cannot be joined; the step's thread starting it waits for it.
    for left_behind in set(threading.enumerate()) - threads_before:
        if left_behind.is_alive():
            left_behind.join()
    assert row == SummaryRow.from_lateness(
        summary_label="default branch", deadline_seconds=0.01
    )
    assert forked.local_default_branch_tip() == starting_point
    assert (
        forked.repository.run_git(GitSubcommand.STATUS, GitOption.PORCELAIN).stdout
        == ""
    )


# %% the default playbook


def test_the_catching_up_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own catches the default branch up.
    """
    assert StackContribution in PackageContribution.installed_package_contributions()
    assert DefaultBranchCatchUp() in StackContribution.playbook_components
