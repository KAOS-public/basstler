"""
Tests for the report a pass leaves behind - including the pull requests it skipped -
and the exit status every command derives from it.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
from dataclasses import asdict, replace

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.exceptions import UnresolvableReferenceError
from basstler.exit_codes import StackExitCode
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_option import GitOption
from basstler.git_reference import ReferenceNamespace
from basstler.git_subcommand import GitSubcommand, RemoteAction
from basstler.github.repository import Repository
from basstler.stack.locations import StackStateLocation
from basstler.maintenance.board import BoardExport
from basstler.maintenance.commands import (
    BoardCommand,
    RestackCommand,
    RunReportCommand,
)
from basstler.maintenance.fast_forward import (
    FastForwardOutcome,
    FastForwardReport,
    fast_forward,
)
from basstler.maintenance.promotion import PromotionSummaries
from basstler.maintenance.report import MaintenanceReport, MaintenanceReportKey
from basstler.maintenance.restack_procedure import restack
from basstler.maintenance.restack_steps import (
    BranchOutcome,
    RestackOutcome,
)
from basstler.pull_request_stack.restack import UnmovedLocalCopy
from basstler.stack.checkout import ForkRefresh
from basstler.stack.model import PullRequest, SkippedPullRequest, SkipReason, Stack
from basstler.git.commands import GitCommandRunner, IntegrationStrategy
from basstler.stack.settings import Configuration

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName, StackBranch
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout
from basstler_testing.github.pull_request_samples import (
    PullRequestHeadRepository,
    StackPullRequestNumber,
)
from basstler_testing.maintenance.fork import (
    a_parent_and_child,
    a_stack,
    an_export,
    client_seeing_a_public_upstream,
    make_configuration,
    the_board,
)
from basstler_testing.github.listed_repository import an_api_record
from .recorded_fork import (
    AlreadyResolvedPass,
    RecordingPullRequests,
    run_maintenance,
)

# %% the report


def test_the_report_serialises_every_command_s_outcome(fork_checkout: ForkCheckout):
    """
    The report serialises every command s outcome.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    stack = a_stack(fork_checkout, the_board())

    report = MaintenanceReport.from_pass(
        stack=stack,
        fast_forward_report=fast_forward(
            make_configuration(), fork_checkout.git, client_seeing_a_public_upstream()
        ),
        restacked=restack(stack, fork_checkout.git, RecordingPullRequests()),
    )
    document = json.loads(report.to_json_text())

    assert document["fast_forward"]["outcome"] == FastForwardOutcome.ALREADY_CURRENT
    assert {entry["branch"] for entry in document["restacked"]} == {
        StackBranch.PARENT,
        StackBranch.CHILD,
    }
    assert document["promotable"] == [StackBranch.PARENT]
    assert document["landed"] == []
    assert document["reparents"] == []


def test_the_report_names_a_pushed_commit_by_its_hash(fork_checkout: ForkCheckout):
    """
    A scheduled run reads the commit as git prints it.
    """
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    stack = a_stack(fork_checkout, the_board())
    report = MaintenanceReport.from_pass(
        stack=stack,
        fast_forward_report=fast_forward(
            make_configuration(), fork_checkout.git, client_seeing_a_public_upstream()
        ),
        restacked=restack(stack, fork_checkout.git, RecordingPullRequests()),
    )

    pushed = {
        entry["branch"]: entry["pushed_commit"]
        for entry in json.loads(report.to_json_text())["restacked"]
    }

    assert pushed[StackBranch.CHILD] == str(
        fork_checkout.commit_on_the_fork(branch=StackBranch.CHILD)
    )


def test_a_refused_push_is_printed_with_the_address_git_named_alone(
    fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
):
    """
    The summary shows what the fork answered, whatever address the answer names.
    """
    token = "a-token-of-no-known-shape"
    a_parent_and_child(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="the parent moved\n",
    )
    shutil.copy(
        DatasetLocation.MESSAGE_REFUSING_HOOK,
        fork_checkout.fork_path / "hooks" / "pre-receive",
    )
    GitCommandRunner(working_directory=fork_checkout.fork_path).run(
        GitSubcommand.CONFIGURATION,
        "refusal.message",
        f"refused by 'https://{token}@github.com'",
    )
    stack = a_stack(fork_checkout, the_board())

    MaintenanceReport.from_pass(
        stack=stack,
        fast_forward_report=None,
        restacked=restack(stack, fork_checkout.git, RecordingPullRequests()),
    ).print_summary()

    printed = capsys.readouterr()
    assert "@github.com'" in printed.out
    assert token not in printed.out + printed.err


def test_a_whole_pass_leaves_no_board_behind(fork_checkout: ForkCheckout):
    """
    A pass that has finished with the board it was given removes it, so the next pass
    exports a fresh one.
    """
    a_parent_and_child(fork_checkout)
    maintenance = AlreadyResolvedPass.over(fork_checkout, the_board())
    maintenance.board.write_text("{}", encoding="utf-8")

    RunReportCommand().run(
        maintenance=maintenance,
        arguments=argparse.Namespace(json=True, summaries=None, stacked_on=None),
    )

    assert not maintenance.board.exists()


# %% pull requests whose head is not on the fork


def a_board_with_a_head_outside_the_fork(
    head_repository: Repository | None,
    base: str = StackBranch.PARENT,
) -> list[PullRequest]:
    """
    :param head_repository: Where the extra pull request's head lives, ``None`` once
        deleted.
    :param base: The fork branch the extra pull request is based on.
    :return: The two-branch board plus a ready pull request whose head the fork remote
        has no copy of, read through the export as a pass reads it.
    """
    record = an_api_record(
        number=StackPullRequestNumber.ON_ANOTHER_FORK,
        head=StackBranch.ON_ANOTHER_FORK,
        base=base,
        head_repository=head_repository,
    )
    return [*the_board(), *an_export([record]).pull_requests]


def test_loading_the_stack_still_refreshes_the_fork_s_own_branches(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    One fetch names every head, and git refuses the whole fetch over a single branch the
    fork remote does not have, which would leave every other branch stale.
    """
    a_parent_and_child(fork_checkout)
    stale = fork_checkout.published_commit(
        remote=RemoteName.ORIGIN, branch=StackBranch.PARENT
    )
    moved = fork_checkout.commit_on(
        branch=StackBranch.PARENT,
        name=fork_checkout.own_file(branch=StackBranch.PARENT),
        content="moved\n",
    )
    fork_checkout.run_git(
        GitSubcommand.UPDATE_REFERENCE,
        f"{ReferenceNamespace.REMOTE_BRANCHES}/{RemoteName.ORIGIN}/{StackBranch.PARENT}",
        str(stale),
    )
    board = BoardExport(
        pull_requests=tuple(
            a_board_with_a_head_outside_the_fork(
                PullRequestHeadRepository.ANOTHER_CONTRIBUTORS_FORK.value
            )
        )
    ).write(path=fork_checkout.project_root / StackStateLocation.BOARD.name)
    monkeypatch.setattr(Configuration, "load", make_configuration)
    monkeypatch.chdir(fork_checkout.project_root)

    Stack.load(board=board)

    assert (
        fork_checkout.published_commit(
            remote=RemoteName.ORIGIN, branch=StackBranch.PARENT
        )
        == moved
    )


def test_a_pass_over_a_head_on_another_fork_finishes_rather_than_failing_on_git(
    fork_checkout: ForkCheckout,
):
    """
    Observed exiting with ``git-command-failed`` against a fork carrying a pull request
    from another contributor's fork: the restack asked git for the parents of
    ``origin/<head>``, a reference the fork remote never has.
    """
    a_parent_and_child(fork_checkout)
    maintenance = AlreadyResolvedPass.over(
        fork_checkout,
        a_board_with_a_head_outside_the_fork(
            PullRequestHeadRepository.ANOTHER_CONTRIBUTORS_FORK.value
        ),
    )

    status = RunReportCommand().run(
        maintenance=maintenance,
        arguments=argparse.Namespace(json=True, summaries=None, stacked_on=None),
    )

    assert status == StackExitCode.SUCCESS


# %% bases no open pull request has as its head


def test_loading_the_stack_fetches_a_base_no_open_pull_request_has_as_its_head(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    Observed exiting with ``git-command-failed`` against a fork whose pull request was
    based on a long-lived branch: the restack asked git about ``origin/<base>``, which no
    fetch had brought in.
    """
    published = fork_checkout.branch_from(
        name=StackBranch.LONG_LIVED_BASE, start_point=UPSTREAM_BASE
    )
    fork_checkout.branch_from(
        name=StackBranch.PARENT, start_point=StackBranch.LONG_LIVED_BASE
    )
    fork_checkout.run_git(
        GitSubcommand.UPDATE_REFERENCE,
        GitOption.DELETE_REFERENCE,
        f"{ReferenceNamespace.REMOTE_BRANCHES}/{RemoteName.ORIGIN}/{StackBranch.LONG_LIVED_BASE}",
    )
    board = BoardExport(
        pull_requests=(
            PullRequest(
                number=StackPullRequestNumber.PARENT,
                branch_names=BaseAndHead(
                    base=StackBranch.LONG_LIVED_BASE, head=StackBranch.PARENT
                ),
                draft=False,
                head_repository=PullRequestHeadRepository.FORK.value.full_name,
            ),
        )
    ).write(path=fork_checkout.project_root / StackStateLocation.BOARD.name)
    monkeypatch.setattr(Configuration, "load", make_configuration)
    monkeypatch.chdir(fork_checkout.project_root)

    Stack.load(board=board)

    assert (
        fork_checkout.published_commit(
            remote=RemoteName.ORIGIN, branch=StackBranch.LONG_LIVED_BASE
        )
        == published
    )


def test_loading_the_stack_names_a_base_the_fork_does_not_have(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    Loading the stack names a base the fork does not have.
    """
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    board = BoardExport(
        pull_requests=(
            PullRequest(
                number=StackPullRequestNumber.PARENT,
                branch_names=BaseAndHead(
                    base=StackBranch.LONG_LIVED_BASE, head=StackBranch.PARENT
                ),
                draft=False,
                head_repository=PullRequestHeadRepository.FORK.value.full_name,
            ),
        )
    ).write(path=fork_checkout.project_root / StackStateLocation.BOARD.name)
    monkeypatch.setattr(Configuration, "load", make_configuration)
    monkeypatch.chdir(fork_checkout.project_root)

    stack = Stack.load(board=board)

    assert stack.fork_refresh == ForkRefresh(
        missing_branches=(StackBranch.LONG_LIVED_BASE,)
    )


def test_the_report_carries_the_branches_the_fork_does_not_have():
    """
    The report carries the branches the fork does not have.
    """
    stack = Stack.build(
        configuration=make_configuration(),
        pull_requests=[],
        is_merged=lambda branch: False,
        is_contained_by=lambda candidate, container: False,
        fork_refresh=ForkRefresh(missing_branches=(StackBranch.LONG_LIVED_BASE,)),
    )

    report = MaintenanceReport.from_pass(
        stack=stack, fast_forward_report=None, restacked=[]
    )

    assert report.fork_refresh == stack.fork_refresh


def test_the_summary_warns_about_each_branch_the_fork_does_not_have(
    caplog: pytest.LogCaptureFixture,
):
    """
    The summary warns about each branch the fork does not have.
    """
    report = MaintenanceReport(
        fork_refresh=ForkRefresh(missing_branches=(StackBranch.LONG_LIVED_BASE,))
    )

    report.print_summary()

    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING
    ]
    assert [StackBranch.LONG_LIVED_BASE in message for message in warnings] == [True]


def test_comparing_against_a_reference_git_cannot_resolve_names_that_reference(
    fork_checkout: ForkCheckout,
):
    """
    Comparing against a reference git cannot resolve names that reference.
    """
    fork_checkout.branch_from(name=StackBranch.PARENT, start_point=UPSTREAM_BASE)
    missing = f"{RemoteName.ORIGIN}/{StackBranch.LONG_LIVED_BASE}"

    with pytest.raises(UnresolvableReferenceError) as raised:
        fork_checkout.git.adds_only_merges(
            UnresolvedRevision(expression=missing),
            candidate=UnresolvedRevision(
                expression=f"{RemoteName.ORIGIN}/{StackBranch.PARENT}"
            ),
        )

    assert raised.value.reference == missing
    assert raised.value.exit_code == StackExitCode.GIT_COMMAND_FAILED


@pytest.mark.parametrize(
    ("head_repository", "reason"),
    [
        (
            PullRequestHeadRepository.ANOTHER_CONTRIBUTORS_FORK.value,
            SkipReason.HEAD_ON_ANOTHER_FORK,
        ),
        (None, SkipReason.HEAD_REPOSITORY_DELETED),
    ],
)
def test_a_head_outside_the_fork_is_reported_as_skipped_with_its_reason(
    fork_checkout: ForkCheckout, head_repository: Repository | None, reason: SkipReason
):
    """
    A head outside the fork is reported as skipped with its reason.
    """
    a_parent_and_child(fork_checkout)
    board = a_board_with_a_head_outside_the_fork(head_repository)
    maintenance = AlreadyResolvedPass.over(fork_checkout, board)

    report = RunReportCommand().perform(
        maintenance=maintenance, print_json=True, summaries=PromotionSummaries()
    )
    document = json.loads(report.to_json_text())

    assert document["skipped"] == [
        asdict(SkippedPullRequest(pull_request=board[-1], reason=reason))
    ]
    assert StackBranch.ON_ANOTHER_FORK not in {
        entry["branch"] for entry in document["restacked"]
    }


@pytest.mark.parametrize(
    "head_repository",
    [PullRequestHeadRepository.ANOTHER_CONTRIBUTORS_FORK.value, None],
)
def test_a_head_outside_the_fork_is_never_promoted_labelled_or_commented_on(
    fork_checkout: ForkCheckout, head_repository: Repository | None
):
    """
    Based on the upstream base and out of draft, it would be promoted if it were on the
    fork, so nothing but its head's repository keeps the pass from writing to it.
    """
    a_parent_and_child(fork_checkout)
    maintenance = AlreadyResolvedPass.over(
        fork_checkout,
        a_board_with_a_head_outside_the_fork(head_repository, base=UPSTREAM_BASE),
    )

    report = RunReportCommand().perform(
        maintenance=maintenance, print_json=True, summaries=PromotionSummaries()
    )

    fork = maintenance.recorded_fork
    written_to = {
        write.pull_request_number
        for write in [*fork.label_writes, *fork.comments, *fork.description_writes]
    }
    assert StackPullRequestNumber.ON_ANOTHER_FORK not in written_to
    assert StackBranch.ON_ANOTHER_FORK not in report.promotable


def test_a_head_outside_the_fork_is_summarised_as_skipped_with_its_reason(
    fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
):
    """
    A head outside the fork is summarised as skipped with its reason.
    """
    a_parent_and_child(fork_checkout)
    maintenance = AlreadyResolvedPass.over(
        fork_checkout,
        a_board_with_a_head_outside_the_fork(
            PullRequestHeadRepository.ANOTHER_CONTRIBUTORS_FORK.value
        ),
    )

    RunReportCommand().perform(
        maintenance=maintenance, print_json=False, summaries=PromotionSummaries()
    )

    summary = capsys.readouterr().out.splitlines()
    assert any(
        StackBranch.ON_ANOTHER_FORK in line and SkipReason.HEAD_ON_ANOTHER_FORK in line
        for line in summary
    )


# %% the exit status every command derives from what it left behind


def a_report(
    fast_forward_outcome: FastForwardOutcome = FastForwardOutcome.ALREADY_CURRENT,
    restack_outcome: RestackOutcome = RestackOutcome.PUSHED,
) -> MaintenanceReport:
    """
    :param fast_forward_outcome: What became of the fork's base branch.
    :param restack_outcome: What became of the one branch in the pass.
    :return: A report carrying exactly those two outcomes.
    """
    return MaintenanceReport(
        fast_forward=FastForwardReport(
            outcome=fast_forward_outcome,
            upstream_reference="upstream/main",
            fork_reference="origin/main",
            commit=GitCommit(object_hash="a-commit"),
        ),
        restacked=(
            BranchOutcome(
                branch="a-branch",
                parent="main",
                strategy=IntegrationStrategy.MERGE,
                outcome=restack_outcome,
            ),
        ),
        promoted=(),
        promotion_labels_cleared=(),
        reparents=(),
        landed=(),
        promotable=(),
    )


def test_a_pass_that_published_everything_is_a_success():
    """
    A pass that published everything is a success.
    """
    assert a_report().exit_code == StackExitCode.SUCCESS
    assert (
        a_report(restack_outcome=RestackOutcome.UP_TO_DATE).exit_code
        == StackExitCode.SUCCESS
    )


def test_a_refused_fast_forward_is_never_reported_as_a_clean_pass():
    """
    Observed exiting zero against the live fork: the fork's base was left behind the
    upstream and the run said nothing was wrong, which is the one thing a status is for.
    """
    refused = a_report(fast_forward_outcome=FastForwardOutcome.REFUSED_NOT_FAST_FORWARD)

    assert refused.exit_code == StackExitCode.NOT_FAST_FORWARD


@pytest.mark.parametrize(
    "left_behind",
    [
        RestackOutcome.CONFLICT,
        RestackOutcome.WITHHELD,
        RestackOutcome.PUSH_REJECTED,
        RestackOutcome.INTEGRATION_FAILED,
        RestackOutcome.PARENT_GONE,
    ],
)
def test_a_branch_left_unpublished_is_never_reported_as_a_clean_pass(
    left_behind: RestackOutcome,
):
    """
    Also observed against the live fork: a conflict exited zero, so a caller acting on
    the status alone would have read the pass as having nothing outstanding.
    """
    assert (
        a_report(restack_outcome=left_behind).exit_code
        == StackExitCode.BRANCH_NEEDS_ATTENTION
    )


def test_a_printed_restack_tells_of_a_local_copy_it_left(
    capsys: pytest.CaptureFixture[str],
):
    """
    The line of a published branch shows its commit, so the copy gets a line of its own.
    """
    report = a_report()
    (pushed,) = report.restacked
    copy = UnmovedLocalCopy(
        reason="a reason", moving_command=(GitSubcommand.REBASE, pushed.branch)
    )

    replace(
        report, restacked=(replace(pushed, unmoved_local_copy=copy),)
    ).print_restack()

    lines = capsys.readouterr().out.splitlines()
    assert [line for line in lines if line.endswith(copy.explanation)] == lines[1:]
    assert len(lines) == 2


def test_every_status_names_itself_distinctly():
    """
    The name is derived from the member rather than written beside it, so a status
    cannot end up with a name that belongs to a different one.
    """
    named = {code: code.name_for_a_caller for code in StackExitCode}

    assert named[StackExitCode.BRANCH_NEEDS_ATTENTION] == "branch-needs-attention"
    assert named[StackExitCode.SUCCESS] == "success"
    assert len(set(named.values())) == len(StackExitCode)


def test_the_report_carries_what_its_status_means(fork_checkout: ForkCheckout):
    """
    A scheduled run reads this document rather than the process status, so the meaning
    has to be in it - mapping an integer back to a meaning is a step it should not have.
    """
    document = json.loads(
        a_report(restack_outcome=RestackOutcome.CONFLICT).to_json_text()
    )

    assert (
        document[MaintenanceReportKey.STATUS]
        == StackExitCode.BRANCH_NEEDS_ATTENTION.name_for_a_caller
    )
    assert (
        document[MaintenanceReportKey.EXIT_CODE] == StackExitCode.BRANCH_NEEDS_ATTENTION
    )


def test_a_non_zero_status_says_what_it_means_on_the_way_out(
    fork_checkout: ForkCheckout,
):
    """
    A caller reading a bare number has to look it up; the executor already knows.
    """
    fork_checkout.run_git(
        GitSubcommand.REMOTE, RemoteAction.REMOVE, RemoteName.UPSTREAM
    )

    result = run_maintenance(fork_checkout, RestackCommand())

    assert result.returncode == StackExitCode.CREDENTIAL_UNAVAILABLE
    assert StackExitCode.CREDENTIAL_UNAVAILABLE.name_for_a_caller in result.stderr


def test_a_clean_run_says_nothing_about_its_status(fork_checkout: ForkCheckout):
    """
    Success is the absence of news; announcing it would make every run noisy.
    """
    result = run_maintenance(fork_checkout, BoardCommand(), "--help")

    assert result.returncode == StackExitCode.SUCCESS
    assert "success" not in result.stderr


def test_a_refused_move_keeps_its_own_status():
    """
    Distinct from a branch needing attention: the branch is fine and the move was wrong.
    """
    assert (
        a_report(restack_outcome=RestackOutcome.REFUSED).exit_code
        == StackExitCode.MOVE_REFUSED
    )
