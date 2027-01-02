"""
Tests for what a session writes each upstream summary from, and the command that prints
it, against a real scratch fork.
"""

from __future__ import annotations

from basstler.github.pull_request_ends import PullRequestText
import argparse
import json
from dataclasses import asdict
from enum import StrEnum
from pathlib import PurePosixPath

import pytest

from basstler.git.commit_range import FileChange
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.tooling_labels import GitHubLabel
from basstler.maintenance.commands import (
    PreparationKey,
    PrepareCommand,
    RunReportCommand,
)
from basstler.maintenance.promotion import PromotionSummaries, PromotionSummary
from basstler.maintenance.promotion_context import (
    ChangeSize,
    PromotionContextReader,
)
from basstler.old_and_new import OldAndNew
from basstler.stack.promotion_link import PromotionLink

from basstler_testing.constants.stack import RemoteName, StackBranch
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout
from basstler_testing.github.pull_request_samples import (
    PromotionSampleText,
    StackPullRequestNumber,
)
from basstler_testing.maintenance.fork import (
    a_board_entry,
    a_parent_and_child,
    a_stack,
    the_board,
)
from .large_board import OutputBudget
from .recorded_fork import AlreadyResolvedPass, RecordingPullRequests

# %% vocabulary


class PromotionContextKey(StrEnum):
    """
    The keys of one :attr:`PreparationKey.TO_SUMMARIZE` entry the tests read back from
    the prepared document.
    """

    PULL_REQUEST_NUMBER = "pull_request_number"
    """
    The fork pull request the entry's summary is keyed by.
    """

    BRANCH = "branch"
    """
    The branch to be promoted.
    """


# %% building a reader


def a_context_reader(
    fork_checkout: ForkCheckout, fork: RecordingPullRequests, board=None
) -> PromotionContextReader:
    """
    :param fork_checkout: The checkout the stack is built in.
    :param fork: The fork to read titles and descriptions from.
    :param board: The board entries, the two-branch board when none is given.
    :return: The reader over that stack.
    """
    stack = a_stack(fork_checkout, board or the_board())
    return PromotionContextReader(stack=stack, git=fork_checkout.git, fork=fork)


# %% one branch's context


def test_a_branch_awaiting_its_link_is_described_from_its_pull_request_and_commits(
    fork_checkout: ForkCheckout,
):
    """A branch awaiting its link is described from its pull request and commits."""
    a_parent_and_child(fork_checkout)
    second = fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-second-file", content="more\n"
    )
    fork = RecordingPullRequests(
        titles={StackPullRequestNumber.PARENT: PromotionSampleText.TITLE},
        descriptions={StackPullRequestNumber.PARENT: PromotionSampleText.SUMMARY},
    )
    reader = a_context_reader(fork_checkout, fork)

    (context,) = reader.read()

    subjects = fork_checkout.run_git(
        GitSubcommand.LOG,
        GitOption.REVERSE,
        GitOption.SUBJECT_FORMAT,
        f"{RemoteName.UPSTREAM}/main..{second}",
    ).splitlines()
    assert context.pull_request_number == StackPullRequestNumber.PARENT
    assert context.title == PromotionSampleText.TITLE
    assert context.description == PromotionSampleText.SUMMARY
    assert context.commit_subjects == tuple(subjects)
    assert context.compared_with == str(
        reader.stack.configuration.upstream_base_reference
    )
    assert context.change_size == ChangeSize.from_file_changes(
        changes=[
            FileChange(
                paths=OldAndNew.from_unchanged(
                    side=PurePosixPath(ForkCheckout.own_file(branch=StackBranch.PARENT))
                ),
                insertions=1,
                deletions=0,
            ),
            FileChange(
                paths=OldAndNew.from_unchanged(side=PurePosixPath("a-second-file")),
                insertions=1,
                deletions=0,
            ),
        ],
        file_limit=reader.file_limit,
    )


def test_the_commits_are_listed_without_their_signatures(
    fork_checkout: ForkCheckout, signed_commits_shown: None
):
    """
    Each commit gives its subject alone where git is set to show signatures too.
    """
    a_parent_and_child(fork_checkout)
    second = fork_checkout.commit_on(
        branch=StackBranch.PARENT, name="a-second-file", content="more\n"
    )

    (context,) = a_context_reader(fork_checkout, RecordingPullRequests()).read()

    subjects = fork_checkout.run_git(
        GitSubcommand.LOG,
        GitOption.NO_SHOW_SIGNATURE,
        GitOption.REVERSE,
        GitOption.SUBJECT_FORMAT,
        f"{RemoteName.UPSTREAM}/main..{second}",
    ).splitlines()
    assert context.commit_subjects == tuple(subjects)


def test_a_branch_whose_link_a_pass_recorded_is_not_described_again(
    fork_checkout: ForkCheckout,
):
    """
    The link label is what makes a branch's summary written once: a later pass finds it
    and leaves the branch out.
    """
    a_parent_and_child(fork_checkout)
    board = the_board()
    board[0].labels.append(GitHubLabel.PROMOTION_LINK_SENT)

    assert a_context_reader(fork_checkout, RecordingPullRequests(), board).read() == []


def test_a_large_change_is_described_within_its_budget(fork_checkout: ForkCheckout):
    """A large change is described within its budget."""
    a_parent_and_child(fork_checkout)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.PARENT)
    commits = 40
    for commit in range(commits):
        for number in range(8):
            path = fork_checkout.project_root / f"module_{commit:02d}_{number}.py"
            path.write_text("a line\n" * (commit + 1), encoding="utf-8")
        fork_checkout.run_git(GitSubcommand.ADD, ".")
        fork_checkout.run_git(
            GitSubcommand.COMMIT,
            GitOption.QUIET,
            GitOption.MESSAGE,
            f"change number {commit}",
        )
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{StackBranch.PARENT}:{StackBranch.PARENT}",
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    fork = RecordingPullRequests(
        descriptions={
            StackPullRequestNumber.PARENT: f"{PromotionSampleText.DETAIL} " * 2000
        }
    )
    reader = a_context_reader(fork_checkout, fork)

    (context,) = reader.read()

    assert (
        len(json.dumps(asdict(context), default=str).encode())
        <= OutputBudget.PROMOTION_CONTEXT
    )
    assert len(context.change_size.largest_files) == reader.file_limit
    assert context.commits_not_listed == commits + 1 - reader.commit_limit
    assert context.description.endswith(reader.truncation_marker)


# %% the command


def a_prepared_pass(
    fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
) -> tuple[AlreadyResolvedPass, dict]:
    """
    :param fork_checkout: The checkout holding the two-branch stack.
    :param capsys: What the command prints is read through.
    :return: The pass, and the document ``prepare`` printed for it.
    """
    maintenance = AlreadyResolvedPass.over(fork_checkout, the_board())
    PrepareCommand().run(
        maintenance=maintenance, arguments=argparse.Namespace(stacked_on=None)
    )
    return maintenance, json.loads(capsys.readouterr().out)


def test_prepare_lists_the_reparents_and_every_summary_to_write(
    fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
):
    """Prepare lists the reparents and every summary to write."""
    a_parent_and_child(fork_checkout)

    maintenance, document = a_prepared_pass(fork_checkout, capsys)

    stack = maintenance.fresh_stack()
    assert document[PreparationKey.REPARENTS] == [
        asdict(reparent) for reparent in stack.reparents()
    ]
    assert [
        context[PromotionContextKey.PULL_REQUEST_NUMBER]
        for context in document[PreparationKey.TO_SUMMARIZE]
    ] == [branch.pull_request_number for branch in stack.awaiting_promotion_link()]


def test_a_summary_written_for_every_listed_pull_request_is_what_each_opens_with(
    fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
):
    """A summary written for every listed pull request is what each opens with."""
    a_parent_and_child(fork_checkout)
    maintenance, document = a_prepared_pass(fork_checkout, capsys)
    summaries = PromotionSummaries(
        by_pull_request_number={
            context[PromotionContextKey.PULL_REQUEST_NUMBER]: PromotionSummary(
                points=(PromotionSampleText.SUMMARY,),
                title=f"{PromotionSampleText.TITLE} {context[PromotionContextKey.PULL_REQUEST_NUMBER]}",
            )
            for context in document[PreparationKey.TO_SUMMARIZE]
        }
    )

    report = RunReportCommand().perform(
        maintenance=maintenance, print_json=True, summaries=summaries
    )

    configuration = maintenance.configuration
    assert {
        promotion.pull_request_number: promotion.url for promotion in report.promoted
    } == {
        number: PromotionLink.build(
            configuration=configuration,
            branch=next(
                context[PromotionContextKey.BRANCH]
                for context in document[PreparationKey.TO_SUMMARIZE]
                if context[PromotionContextKey.PULL_REQUEST_NUMBER] == number
            ),
            text=PullRequestText(
                title=summary.title,
                body=summary.upstream_description(
                    fork_pull_request_url=configuration.fork_repository.pull_request_url(
                        number=number
                    )
                ),
            ),
        ).url
        for number, summary in summaries.by_pull_request_number.items()
    }


# %% a pass scoped to one branch's stack


def a_stack_beside_another_branch(fork_checkout: ForkCheckout) -> AlreadyResolvedPass:
    """
    :param fork_checkout: The checkout to build the branches in.
    :return: A pass over the two-branch stack and a ready branch cut from the base beside
        it.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.branch_from(name=StackBranch.OFF_THE_CHAIN, start_point=UPSTREAM_BASE)
    board = the_board() + [
        a_board_entry(
            StackPullRequestNumber.OFF_THE_CHAIN,
            StackBranch.OFF_THE_CHAIN,
            UPSTREAM_BASE,
        )
    ]
    return AlreadyResolvedPass.over(fork_checkout, board)


def test_prepare_scoped_to_a_branch_lists_only_its_own_stack_s_summaries(
    fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
):
    """Prepare scoped to a branch lists only its own stack s summaries."""
    maintenance = a_stack_beside_another_branch(fork_checkout)

    PrepareCommand().run(
        maintenance=maintenance,
        arguments=argparse.Namespace(stacked_on=StackBranch.CHILD),
    )

    document = json.loads(capsys.readouterr().out)
    scoped = maintenance.fresh_stack().scoped_to(branch_name=StackBranch.CHILD)
    assert [
        context[PromotionContextKey.PULL_REQUEST_NUMBER]
        for context in document[PreparationKey.TO_SUMMARIZE]
    ] == [branch.pull_request_number for branch in scoped.awaiting_promotion_link()]


def test_a_pass_scoped_to_a_branch_promotes_nothing_off_its_stack(
    fork_checkout: ForkCheckout,
):
    """A pass scoped to a branch promotes nothing off its stack."""
    maintenance = a_stack_beside_another_branch(fork_checkout)

    report = RunReportCommand().perform(
        maintenance=maintenance,
        print_json=True,
        summaries=PromotionSummaries(by_pull_request_number={}),
        stacked_on=StackBranch.CHILD,
    )

    assert StackPullRequestNumber.OFF_THE_CHAIN not in [
        promotion.pull_request_number for promotion in report.promoted
    ]
