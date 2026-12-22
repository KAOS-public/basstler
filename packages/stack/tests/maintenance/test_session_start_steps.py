"""
Tests for :mod:`basstler.maintenance.session_start_steps`: a session start catching the
default branch up.
"""

from __future__ import annotations

import pytest

from basstler.github.repository_visibility import ReaderWithoutCredential
from basstler.maintenance.default_branch_sync import (
    FOLLOW_UP_ROW_INDENT,
    DefaultBranchSync,
)
from basstler.maintenance.session_start_steps import DefaultBranchCatchUp
from basstler.playbook.contribution import PackageContribution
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
    upstream_tip = forked.advance_upstream(2)

    report = DefaultBranchCatchUp().run(forked.repository.project_root)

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

    row = DefaultBranchCatchUp().run(project_root)

    report = DefaultBranchSync.catch_up_checkout(
        project_root, visibility_client(public=[UPSTREAM_REPOSITORY])
    )
    assert "\n".join(
        (row.line, *(f"{FOLLOW_UP_ROW_INDENT}{detail}" for detail in row.details))
    ) == (report.render())


# %% the default playbook


def test_the_catching_up_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own catches the default branch up.
    """
    assert StackContribution in PackageContribution.installed_package_contributions()
    assert DefaultBranchCatchUp() in StackContribution.playbook_components
