"""
Tests for the overview of every open branch's checks that the ``checks`` command prints.
"""

from __future__ import annotations

from dataclasses import replace
import argparse

import pytest

from basstler.github.states import CombinedCheckState
from basstler.maintenance.check_overview import CheckOverview
from basstler.maintenance.commands import ChecksCommand

from basstler_testing.constants.stack import StackBranch
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout
from basstler_testing.github.pull_request_samples import StackPullRequestNumber
from basstler_testing.maintenance.fork import a_board_entry, a_parent_and_child
from .large_board import LargeBoard, OutputBudget
from .recorded_fork import AlreadyResolvedPass


def test_every_verdict_is_counted_and_every_one_but_success_named():
    """
    Every verdict is counted and every one but success named.
    """
    board = LargeBoard()
    overview = CheckOverview(stack=board.stack())

    lines = overview.to_lines()

    assert lines[0] == (
        f"checks on {len(overview.open_branches())} open branches: "
        f"{len(overview.branches_in(state=CombinedCheckState.SUCCESS))} {CombinedCheckState.SUCCESS}, "
        f"{board.failing_checks} {CombinedCheckState.FAILURE}, "
        f"{board.pushed} {CombinedCheckState.PENDING}"
    )
    assert lines[1:] == [
        f"{CombinedCheckState.FAILURE}: {overview.named(state=CombinedCheckState.FAILURE)}",
        f"{CombinedCheckState.PENDING}: {overview.named(state=CombinedCheckState.PENDING)}",
    ]


def test_a_verdict_names_its_first_branches_and_counts_the_rest():
    """
    A verdict names its first branches and counts the rest.
    """
    board = LargeBoard()
    overview = CheckOverview(stack=board.stack())

    named = overview.named(state=CombinedCheckState.FAILURE)

    first = overview.branches_in(state=CombinedCheckState.FAILURE)[0]
    assert named.startswith(f"#{first.pull_request_number} `{first.name}`")
    assert named.endswith(
        f" and {board.failing_checks - overview.entries_per_state} more"
    )


@pytest.mark.parametrize("board", [LargeBoard(), LargeBoard().doubled().doubled()])
def test_the_overview_of_a_large_board_stays_within_the_summary_budget(
    board: LargeBoard,
):
    """
    The overview of a large board stays within the summary budget.
    """
    text = "\n".join(CheckOverview(stack=board.stack()).to_lines())

    assert len(text.encode()) <= OutputBudget.FINISH_SUMMARY


def test_the_command_names_a_branch_nothing_has_reported_checks_on(
    fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
):
    """
    The command names a branch nothing has reported checks on.
    """
    a_parent_and_child(fork_checkout)
    maintenance = AlreadyResolvedPass.over(
        fork_checkout,
        [
            replace(
                a_board_entry(
                    StackPullRequestNumber.PARENT, StackBranch.PARENT, UPSTREAM_BASE
                ),
                check_state=CombinedCheckState.SUCCESS,
            ),
            a_board_entry(
                StackPullRequestNumber.CHILD, StackBranch.CHILD, StackBranch.PARENT
            ),
        ],
    )

    ChecksCommand().run(maintenance=maintenance, arguments=argparse.Namespace())

    printed = capsys.readouterr().out.splitlines()
    assert printed[-1] == (
        f"{CombinedCheckState.NOT_REPORTED}: "
        f"#{StackPullRequestNumber.CHILD} `{StackBranch.CHILD}`"
    )
