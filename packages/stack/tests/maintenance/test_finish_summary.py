"""
Tests for the finish summary a whole pass prints: what it lists, and in what order.
"""

from __future__ import annotations

from dataclasses import replace
import argparse
import json
import shlex
from pathlib import Path

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.bash import LocatedProgram
from basstler.git.commit import GitCommit
from basstler.git_subcommand import GitSubcommand
from basstler.github.branch_pull_request import BranchPullRequest
from basstler.github.states import CombinedCheckState
from basstler.github.tooling_labels import GitHubLabel
from basstler.maintenance.commands import RunReportCommand
from basstler.maintenance.exceptions import MarkdownLinkTargetError
from basstler.maintenance.fast_forward import FastForwardOutcome, FastForwardReport
from basstler.maintenance.finish_summary import (
    FinishSummary,
    FinishSummaryHeading,
    MarkdownLink,
    PassCount,
)
from basstler.maintenance.promotion import Promotion, PromotionSummaries
from basstler.maintenance.report import MaintenanceReport
from basstler.maintenance.restack_steps import BranchOutcome, RestackOutcome
from basstler.maintenance.upstream_pull_request_synchronization import (
    UpstreamPullRequestSynchronizationAction,
    UpstreamPullRequestSynchronizationChange,
)
from basstler.pull_request_stack.restack import UnmovedLocalCopy
from basstler.stack.checkout import ForkRefresh
from basstler.stack.model import (
    PullRequest,
    Reparent,
    SkippedPullRequest,
    SkipReason,
    Stack,
)
from basstler.git_option import GitOption
from basstler.git.commands import IntegrationStrategy

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import StackBranch
from basstler_testing.github.pull_request_samples import (
    A_SESSION_LINK,
    PromotionSampleText,
    PullRequestHeadRepository,
    StackPullRequestNumber,
)
from basstler_testing.fork_checkout import UPSTREAM_BASE, ForkCheckout
from basstler_testing.maintenance.fork import (
    a_board_entry,
    a_parent_and_child,
    an_export,
    make_configuration,
    the_board,
)
from basstler_testing.github.listed_repository import an_api_record
from .large_board import LargeBoard, OutputBudget
from .recorded_fork import AlreadyResolvedPass

# %% the stack a summary is written about


def a_titled_stack(
    child_labels: list[str] | None = None,
    child_upstream_pull_request: int | None = None,
) -> Stack:
    """
    :param child_labels: The labels the child's pull request carries.
    :param child_upstream_pull_request: The open upstream pull request opened from the
        child.
    :return: The two-branch stack, with a title on the parent and a session link on the
        child, and nothing landed.
    """
    return Stack.build(
        configuration=make_configuration(),
        pull_requests=[
            replace(
                a_board_entry(
                    StackPullRequestNumber.PARENT, StackBranch.PARENT, UPSTREAM_BASE
                ),
                title=PromotionSampleText.TITLE,
            ),
            replace(
                a_board_entry(
                    StackPullRequestNumber.CHILD, StackBranch.CHILD, StackBranch.PARENT
                ),
                labels=child_labels or [],
                session=A_SESSION_LINK,
                upstream_pull_request=child_upstream_pull_request,
            ),
        ],
        is_merged=lambda branch: False,
        is_contained_by=lambda candidate, container: False,
    )


def an_outcome(
    branch: str, outcome: RestackOutcome, **details: object
) -> BranchOutcome:
    """
    :param branch: The branch the outcome is about.
    :param outcome: What became of it.
    :param details: Any further :class:`BranchOutcome` fields.
    :return: The outcome, integrating the branch's parent by merge.
    """
    return BranchOutcome(
        branch=branch,
        parent=UPSTREAM_BASE,
        strategy=IntegrationStrategy.MERGE,
        outcome=outcome,
        **details,
    )


def a_promotion(body_was_truncated: bool = False) -> Promotion:
    """
    :param body_was_truncated: Whether the prefilled description had to be shortened.
    :return: The parent's promotion, built this pass.
    """
    return Promotion(
        branch=StackBranch.PARENT,
        pull_request_number=StackPullRequestNumber.PARENT,
        url=PromotionSampleText.SECOND_LINK,
        body_was_truncated=body_was_truncated,
    )


def section_of(markdown: str, heading: FinishSummaryHeading) -> list[str]:
    """
    :param markdown: The whole summary.
    :param heading: The section to read.
    :return: The section's lines below its heading, empty when it is absent.
    """
    lines = markdown.splitlines()
    marker = FinishSummary.heading_line(heading=heading)
    if marker not in lines:
        return []
    start = lines.index(marker) + 1
    following = [
        index
        for index, line in enumerate(lines[start:], start)
        if line.startswith(FinishSummary.heading_line(heading=""))
    ]
    end = following[0] if following else len(lines)
    return [line for line in lines[start:end] if line]


# %% pending upstream links


def test_a_link_built_this_pass_names_its_number_title_and_branch():
    """
    A link built this pass names its number title and branch.
    """
    stack = a_titled_stack()
    summary = FinishSummary(
        report=MaintenanceReport(promoted=(a_promotion(),)), stack=stack
    )

    (entry,) = section_of(summary.to_markdown(), FinishSummaryHeading.PENDING_LINKS)

    fork = stack.configuration.fork_repository
    assert entry == (
        f"- [#{StackPullRequestNumber.PARENT}]"
        f"({fork.pull_request_url(number=StackPullRequestNumber.PARENT)}) "
        f"{PromotionSampleText.TITLE} - `{StackBranch.PARENT}`"
    )


def test_a_link_sent_by_an_earlier_pass_and_not_yet_acted_on_is_listed_again():
    """
    A link sent by an earlier pass and not yet acted on is listed again.
    """
    stack = a_titled_stack(child_labels=[GitHubLabel.PROMOTION_LINK_SENT])
    summary = FinishSummary(report=MaintenanceReport(), stack=stack)

    (entry,) = section_of(summary.to_markdown(), FinishSummaryHeading.PENDING_LINKS)

    assert entry.endswith(f"`{StackBranch.CHILD}`")


def test_no_create_link_is_printed_since_each_description_carries_its_own():
    """
    A create-link prefills a whole description into its URL, so a handful of them is
    most of a summary; the link stays under the description's own Promote heading.
    """
    stack = a_titled_stack(child_labels=[GitHubLabel.PROMOTION_LINK_SENT])
    report = MaintenanceReport(promoted=(a_promotion(body_was_truncated=True),))

    markdown = FinishSummary(report=report, stack=stack).to_markdown()

    assert PromotionSampleText.SECOND_LINK not in markdown
    assert PromotionSampleText.FIRST_LINK not in markdown


def test_a_link_sent_by_an_earlier_pass_is_listed_without_reading_its_description():
    """
    A description is free text: a heading of its own that starts like the promotion
    heading, a sentence or a code fence after it must never become a link target, and a
    link built again without its summary would differ from the one recorded.
    """
    export = an_export(
        [
            an_api_record(
                number=StackPullRequestNumber.CHILD,
                head=StackBranch.CHILD,
                labels=[GitHubLabel.PROMOTION_LINK_SENT],
                body=DatasetLocation.DESCRIPTION_WITH_PROMOTION_PROSE.read_text(
                    encoding="utf-8"
                ),
                title=PromotionSampleText.TITLE,
            )
        ]
    )
    stack = Stack.build(
        configuration=make_configuration(),
        pull_requests=list(export.pull_requests),
        is_merged=lambda branch: False,
        is_contained_by=lambda candidate, container: False,
    )

    summary = FinishSummary(report=MaintenanceReport(), stack=stack)

    (entry,) = section_of(summary.to_markdown(), FinishSummaryHeading.PENDING_LINKS)

    (branch,) = stack.branches
    assert entry == summary.branch_line(branch=branch)


def test_a_link_sent_earlier_that_is_now_in_review_is_not_pending():
    """
    A link sent earlier that is now in review is not pending.
    """
    stack = a_titled_stack(
        child_labels=[GitHubLabel.PROMOTION_LINK_SENT],
        child_upstream_pull_request=StackPullRequestNumber.UPSTREAM,
    )
    summary = FinishSummary(report=MaintenanceReport(), stack=stack)

    assert section_of(summary.to_markdown(), FinishSummaryHeading.PENDING_LINKS) == []


def test_the_pending_links_come_before_everything_else():
    """
    The pending links come before everything else.
    """
    stack = a_titled_stack()
    report = MaintenanceReport(
        restacked=(an_outcome(StackBranch.CHILD, RestackOutcome.PUSHED),),
        promoted=(a_promotion(),),
    )

    markdown = FinishSummary(report=report, stack=stack).to_markdown()

    headings = [
        line
        for line in markdown.splitlines()
        if line.startswith(FinishSummary.heading_line(heading=""))
    ]
    assert headings[0] == FinishSummary.heading_line(
        heading=FinishSummaryHeading.PENDING_LINKS
    )


# %% markdown links


def test_a_link_target_that_is_neither_a_url_nor_an_anchor_is_refused():
    """
    A link target that is neither a url nor an anchor is refused.
    """
    with pytest.raises(MarkdownLinkTargetError):
        MarkdownLink(
            label="create upstream pull request",
            target=f"``{PromotionSampleText.FIRST_LINK}",
        )


@pytest.mark.parametrize(
    "target", [PromotionSampleText.FIRST_LINK, "#reported-to-their-owners"]
)
def test_a_url_or_an_anchor_is_a_link_target(target: str):
    """
    A url or an anchor is a link target.
    """
    assert str(MarkdownLink(label="label", target=target)) == f"[label]({target})"


# %% what the pass reported, withheld and skipped


def test_a_reported_branch_names_its_files_the_session_addressed_and_the_comment():
    """
    A reported branch names its files the session addressed and the comment.
    """
    comment = f"{PromotionSampleText.COMMENT_LINK_PREFIX}1"
    report = MaintenanceReport(
        restacked=(
            an_outcome(
                StackBranch.CHILD,
                RestackOutcome.CONFLICT,
                conflicting_paths=("a.py", "b.py"),
                reported_at=comment,
            ),
        )
    )

    (entry,) = section_of(
        FinishSummary(report=report, stack=a_titled_stack()).to_markdown(),
        FinishSummaryHeading.REPORTED,
    )

    assert "`a.py`, `b.py`" in entry
    assert A_SESSION_LINK in entry
    assert entry.endswith(f"[comment]({comment})")


def test_a_local_copy_left_as_it_was_is_named_with_why_and_the_command():
    """
    The branch is published, so nothing else tells its owner the copy here is behind.
    """
    copy = UnmovedLocalCopy(
        reason="it is checked out in 'a-worktree'",
        moving_command=(
            GitSubcommand.REBASE,
            GitOption.ONTO,
            "new",
            "old",
            StackBranch.CHILD,
        ),
    )
    report = MaintenanceReport(
        restacked=(
            an_outcome(StackBranch.PARENT, RestackOutcome.PUSHED),
            an_outcome(
                StackBranch.CHILD, RestackOutcome.PUSHED, unmoved_local_copy=copy
            ),
        )
    )

    entries = section_of(
        FinishSummary(report=report, stack=a_titled_stack()).to_markdown(),
        FinishSummaryHeading.UNMOVED_LOCAL_COPIES,
    )

    assert entries == [f"- `{StackBranch.CHILD}`: {copy.explanation}"]
    assert shlex.join([LocatedProgram.GIT, *copy.moving_command]) in copy.explanation


def test_each_upstream_review_refresh_names_its_pull_request():
    """
    Each upstream review refresh names its pull request.
    """
    report = MaintenanceReport(
        upstream_review_refreshes=(
            BranchPullRequest(
                branch=StackBranch.CHILD,
                pull_request_number=StackPullRequestNumber.CHILD,
            ),
        )
    )
    summary = FinishSummary(report=report, stack=a_titled_stack())

    section = section_of(
        summary.to_markdown(), FinishSummaryHeading.UPSTREAM_REVIEW_REFRESHES
    )

    _, child = summary.stack.branches
    assert section == [summary.branch_line(branch=child)]


def test_each_upstream_pull_request_synchronization_change_names_its_pull_request_and_what_was_done():
    """
    Each upstream pull request synchronization change names its pull request and what
    was done.
    """
    report = MaintenanceReport(
        upstream_pull_request_synchronization_changes=(
            UpstreamPullRequestSynchronizationChange(
                branch=StackBranch.PARENT,
                pull_request_number=StackPullRequestNumber.PARENT,
                action=UpstreamPullRequestSynchronizationAction.LABEL_ADDED,
            ),
            UpstreamPullRequestSynchronizationChange(
                branch=StackBranch.CHILD,
                pull_request_number=StackPullRequestNumber.CHILD,
                action=UpstreamPullRequestSynchronizationAction.LABEL_REMOVED,
            ),
        )
    )
    summary = FinishSummary(report=report, stack=a_titled_stack())

    section = section_of(
        summary.to_markdown(),
        FinishSummaryHeading.UPSTREAM_PULL_REQUEST_SYNCHRONIZATION,
    )

    parent, child = summary.stack.branches
    assert section == [
        f"{summary.branch_line(branch=parent)}: {UpstreamPullRequestSynchronizationAction.LABEL_ADDED}",
        f"{summary.branch_line(branch=child)}: {UpstreamPullRequestSynchronizationAction.LABEL_REMOVED}",
    ]


def test_a_branch_whose_checks_failed_is_listed_as_withheld_from_promotion():
    """
    A branch whose checks failed is listed as withheld from promotion.
    """
    stack = Stack.build(
        configuration=make_configuration(),
        pull_requests=[
            replace(
                a_board_entry(
                    StackPullRequestNumber.PARENT, StackBranch.PARENT, UPSTREAM_BASE
                ),
                check_state=CombinedCheckState.FAILURE,
            )
        ],
        is_merged=lambda branch: False,
        is_contained_by=lambda candidate, container: False,
    )
    summary = FinishSummary(report=MaintenanceReport(), stack=stack)

    section = section_of(summary.to_markdown(), FinishSummaryHeading.FAILING_CHECKS)

    assert section == [
        f"{summary.branch_line(branch=stack.branches[0])}: {CombinedCheckState.FAILURE}"
    ]


def test_every_withheld_branch_shares_one_line():
    """
    Every withheld branch shares one line.
    """
    report = MaintenanceReport(
        restacked=(
            an_outcome(StackBranch.PARENT, RestackOutcome.WITHHELD),
            an_outcome(StackBranch.CHILD, RestackOutcome.WITHHELD),
        )
    )

    section = section_of(
        FinishSummary(report=report, stack=a_titled_stack()).to_markdown(),
        FinishSummaryHeading.WITHHELD,
    )

    assert section == [f"`{StackBranch.PARENT}`, `{StackBranch.CHILD}`"]


def test_restacked_branches_are_counted_rather_than_listed():
    """
    Restacked branches are counted rather than listed.
    """
    report = MaintenanceReport(
        restacked=(
            an_outcome(StackBranch.PARENT, RestackOutcome.UP_TO_DATE),
            an_outcome(
                StackBranch.CHILD,
                RestackOutcome.PUSHED,
                pushed_commit=GitCommit(object_hash="abc"),
            ),
        )
    )

    section = section_of(
        FinishSummary(report=report, stack=a_titled_stack()).to_markdown(),
        FinishSummaryHeading.RESTACKED,
    )

    assert section == ["1 pushed, 1 already up to date"]


def test_a_reparent_still_to_make_names_both_bases():
    """
    A reparent still to make names both bases.
    """
    stack = a_titled_stack()
    reparent = Reparent(
        branch=StackBranch.CHILD,
        pull_request_number=StackPullRequestNumber.CHILD,
        current_base=StackBranch.PARENT,
        target_base=UPSTREAM_BASE,
    )

    (entry,) = section_of(
        FinishSummary(
            report=MaintenanceReport(reparents=(reparent,)), stack=stack
        ).to_markdown(),
        FinishSummaryHeading.REPARENTS,
    )

    assert entry.endswith(f"`{StackBranch.PARENT}` -> `{UPSTREAM_BASE}`")


def test_a_skipped_pull_request_names_its_reason_and_where_its_head_lives():
    """
    A skipped pull request names its reason and where its head lives.
    """
    other_fork = PullRequestHeadRepository.ANOTHER_CONTRIBUTORS_FORK.value.full_name
    skipped = SkippedPullRequest(
        pull_request=PullRequest(
            number=StackPullRequestNumber.ON_ANOTHER_FORK,
            branch_names=BaseAndHead(
                base=StackBranch.PARENT, head=StackBranch.ON_ANOTHER_FORK
            ),
            draft=False,
            head_repository=other_fork,
        ),
        reason=SkipReason.HEAD_ON_ANOTHER_FORK,
    )

    (entry,) = section_of(
        FinishSummary(
            report=MaintenanceReport(skipped=(skipped,)), stack=a_titled_stack()
        ).to_markdown(),
        FinishSummaryHeading.SKIPPED,
    )

    assert SkipReason.HEAD_ON_ANOTHER_FORK in entry
    assert other_fork in entry


def test_the_summary_names_the_branches_the_fork_does_not_have():
    """
    The summary names the branches the fork does not have.
    """
    report = MaintenanceReport(
        fork_refresh=ForkRefresh(missing_branches=(StackBranch.LONG_LIVED_BASE,))
    )

    (entry,) = section_of(
        FinishSummary(report=report, stack=a_titled_stack()).to_markdown(),
        FinishSummaryHeading.NOT_ON_THE_FORK,
    )

    assert entry == f"`{StackBranch.LONG_LIVED_BASE}`"


def test_a_refused_fast_forward_is_explained():
    """
    A refused fast forward is explained.
    """
    explanation = "the fork's base has commits the upstream does not"
    report = MaintenanceReport(
        fast_forward=FastForwardReport(
            outcome=FastForwardOutcome.REFUSED_NOT_FAST_FORWARD,
            upstream_reference="upstream/main",
            fork_reference="origin/main",
            commit=GitCommit(object_hash="a-commit"),
            explanation=explanation,
        )
    )

    section = section_of(
        FinishSummary(report=report, stack=a_titled_stack()).to_markdown(),
        FinishSummaryHeading.FORK_BASE,
    )

    assert FastForwardOutcome.REFUSED_NOT_FAST_FORWARD in section[0]
    assert section[1] == explanation


def test_a_branch_whose_integration_failed_is_listed_with_why():
    """
    A branch whose integration failed is listed with why.
    """
    explanation = "fatal: refusing to merge unrelated histories"
    report = MaintenanceReport(
        restacked=(
            an_outcome(
                StackBranch.CHILD,
                RestackOutcome.INTEGRATION_FAILED,
                explanation=explanation,
            ),
        )
    )

    (entry,) = section_of(
        FinishSummary(report=report, stack=a_titled_stack()).to_markdown(),
        FinishSummaryHeading.UNPUBLISHED,
    )

    assert RestackOutcome.INTEGRATION_FAILED in entry
    assert explanation in entry


def test_a_pass_that_did_nothing_still_says_its_status():
    """
    A pass that did nothing still says its status.
    """
    report = MaintenanceReport()

    markdown = FinishSummary(report=report, stack=a_titled_stack()).to_markdown()

    assert markdown.splitlines()[0].endswith(report.exit_code.name_for_a_caller)


# %% how much a pass prints


@pytest.mark.parametrize(
    "board", [LargeBoard(), LargeBoard().doubled(), LargeBoard().doubled().doubled()]
)
def test_a_large_pass_prints_a_summary_within_its_budget(board: LargeBoard):
    """
    A large pass prints a summary within its budget.
    """
    stack = board.stack()

    markdown = FinishSummary(
        report=board.report(stack=stack), stack=stack
    ).to_markdown()

    assert len(markdown.encode()) <= OutputBudget.FINISH_SUMMARY


def test_a_section_lists_its_first_entries_and_counts_the_rest():
    """
    A section lists its first entries and counts the rest.
    """
    board = LargeBoard()
    stack = board.stack()
    summary = FinishSummary(report=board.report(stack=stack), stack=stack)

    section = section_of(summary.to_markdown(), FinishSummaryHeading.REPARENTS)

    assert section[:-1] == summary.reparents()[: summary.entries_per_section]
    assert section[-1] == (
        f"- and {board.reparents - summary.entries_per_section} more"
    )


def test_a_conflict_names_its_first_files_and_counts_the_rest():
    """
    A conflict names its first files and counts the rest.
    """
    paths = ("a.py", "b.py", "c.py", "d.py")
    outcome = an_outcome(
        StackBranch.CHILD,
        RestackOutcome.CONFLICT,
        conflicting_paths=paths,
        reported_at=f"{PromotionSampleText.COMMENT_LINK_PREFIX}1",
    )
    summary = FinishSummary(
        report=MaintenanceReport(restacked=(outcome,)),
        stack=a_titled_stack(),
        paths_per_branch=2,
    )

    assert (
        summary.outcome_detail(outcome=outcome)
        == "conflicts in `a.py`, `b.py` and 2 more"
    )


def test_the_status_is_followed_by_what_the_pass_counted():
    """
    The status is followed by what the pass counted.
    """
    report = MaintenanceReport(
        restacked=(an_outcome(StackBranch.CHILD, RestackOutcome.PUSHED),),
        promoted=(a_promotion(),),
    )
    summary = FinishSummary(report=report, stack=a_titled_stack())

    assert summary.to_markdown().splitlines()[1] == summary.counts()
    assert summary.counts() == (f"1 {PassCount.PUSHED}, 1 {PassCount.LINKS_RECORDED}")


def test_the_summary_names_the_file_holding_the_whole_report(tmp_path: Path):
    """
    The summary names the file holding the whole report.
    """
    full_report = tmp_path / "report.json"

    markdown = FinishSummary(
        report=MaintenanceReport(), stack=a_titled_stack(), full_report=full_report
    ).to_markdown()

    assert markdown.splitlines()[-1] == f"Full report: `{full_report}`"


# %% the command


def test_a_whole_pass_prints_the_finish_summary(
    fork_checkout: ForkCheckout, capsys: pytest.CaptureFixture[str]
):
    """
    A whole pass prints the finish summary.
    """
    a_parent_and_child(fork_checkout)
    maintenance = AlreadyResolvedPass.over(fork_checkout, the_board())

    RunReportCommand().run(
        maintenance=maintenance,
        arguments=argparse.Namespace(json=False, summaries=None, stacked_on=None),
    )

    printed = capsys.readouterr().out.splitlines()
    assert FinishSummary.heading_line(heading=FinishSummaryHeading.RESTACKED) in printed


def test_a_whole_pass_writes_the_whole_report_to_its_file(
    fork_checkout: ForkCheckout,
):
    """
    A whole pass writes the whole report to its file.
    """
    a_parent_and_child(fork_checkout)
    maintenance = AlreadyResolvedPass.over(fork_checkout, the_board())

    report = RunReportCommand().perform(
        maintenance=maintenance, print_json=False, summaries=PromotionSummaries()
    )

    assert json.loads(
        maintenance.full_report.read_text(encoding="utf-8")
    ) == json.loads(report.to_json_text())
