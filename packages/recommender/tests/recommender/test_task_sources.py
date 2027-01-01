"""
Tests for basstler.recommender.task_source: which tasks each source draws from a
repository's plans and issues, and what it reports as waiting on someone else.
"""

from __future__ import annotations

from dataclasses import replace

from typing import Any

import pytest
import yaml

from basstler.github.account import GitHubAccount
from basstler.github.constants import MergeableState
from basstler.github.pull_request_state import (
    LiveState,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import CombinedCheckState
from basstler.plan.dependencies import PlanDirectory
from basstler.plan.model import HandoverRecord, ItemStatus, ManifestKey, PlanDocument
from basstler.plan.tracking_issue import NewPlanTrackingIssue
from basstler.recommender.task_source import (
    IssueSource,
    PullRequestStageSource,
    StartableItemSource,
)
from basstler.text_file import TextFile
from basstler.recommender.work_task import (
    ChecksFailed,
    ConflictsWithBase,
    DraftToReview,
    IssueTask,
    OwnerStep,
    PullRequestStageTask,
    ReadyButUntested,
    ReadyToMerge,
    ReadyToPromote,
    StartableItemTask,
    ThreadsUnresolved,
    WaitingReason,
    WaitingWork,
)

from basstler_testing.fixture_plans import experiment_plan_questions
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler.plan.dependencies import ItemReference

from .ranked_work_builders import (
    PULL_REQUEST_NUMBER,
    REPOSITORY,
    RecordedIssues,
    open_pull_request_on,
    repository_work,
    resolved_plan,
)

ONLY_MERGING_LEFT = {
    "check_state": CombinedCheckState.SUCCESS,
    "unresolved_review_thread_count": 0,
    "requested_reviewers": [],
    "merges_into_default_branch": True,
}
"""
The record fields of a pull request out of draft that only needs merging.
"""

UPSTREAM_PULL_REQUEST = PullRequestReference(
    repository=Repository(owner="an-upstream-owner", name="a-project"), number=7
)
"""
The upstream pull request a pull request under test is reviewed in.
"""

# %% the stage an open pull request is at


def plan_with_an_open_pull_request(
    status: ItemStatus = ItemStatus.IN_PROGRESS, **record_fields
):
    """
    :param status: The status of the plan's one item.
    :param record_fields: The fields of its open pull request's record.
    :return: The plan, its item holding the pull request.
    """
    plan = resolved_plan(
        manifest_item("a", status=status.value, pull_request_number=PULL_REQUEST_NUMBER)
    )
    open_pull_request_on(plan.plan.items[0], **record_fields)
    return plan


@pytest.mark.parametrize(
    ("record_fields", "stage_class"),
    [
        ({"mergeable_state": MergeableState.DIRTY}, ConflictsWithBase),
        ({"check_state": CombinedCheckState.FAILURE}, ChecksFailed),
        ({"unresolved_review_thread_count": 2}, ThreadsUnresolved),
        ({"draft": True}, DraftToReview),
        ({"draft": True, "check_state": CombinedCheckState.FAILURE}, ChecksFailed),
        (ONLY_MERGING_LEFT, ReadyToMerge),
        (
            {
                **ONLY_MERGING_LEFT,
                "requested_reviewers": [GitHubAccount(login="a-reviewer")],
            },
            None,
        ),
        ({**ONLY_MERGING_LEFT, "requested_reviewers": None}, None),
        ({**ONLY_MERGING_LEFT, "unresolved_review_thread_count": None}, None),
        ({**ONLY_MERGING_LEFT, "check_state": CombinedCheckState.PENDING}, None),
        ({**ONLY_MERGING_LEFT, "merges_into_default_branch": False}, None),
        ({**ONLY_MERGING_LEFT, "merges_into_default_branch": None}, None),
        ({**ONLY_MERGING_LEFT, "is_promotable": True}, ReadyToPromote),
        (
            {"is_promotable": True, "unresolved_review_thread_count": 2},
            ThreadsUnresolved,
        ),
        ({"is_promotable": True, "is_listed_upstream": None}, None),
        ({"is_promotable": True, "check_state": CombinedCheckState.PENDING}, None),
        ({"is_promotable": True, "check_state": CombinedCheckState.EXPECTED}, None),
        (
            {
                **ONLY_MERGING_LEFT,
                "is_promotable": True,
                "requested_reviewers": [GitHubAccount(login="a-reviewer")],
            },
            ReadyToPromote,
        ),
        ({**ONLY_MERGING_LEFT, "is_promotable": True, "check_state": None}, None),
        (
            {**ONLY_MERGING_LEFT, "is_promotable": True, "requested_reviewers": None},
            None,
        ),
        ({}, None),
    ],
)
def test_an_open_pull_request_is_at_the_first_stage_it_needs_its_owner_at(
    record_fields, stage_class
):
    """
    A draft with failed checks is at the checks first.

    A ready pull request is merged only once its checks passed, its threads were read as
    resolved, no reviewer is asked for and it merges into the default branch; otherwise
    it is at no stage.
    """
    plan = plan_with_an_open_pull_request(**record_fields)
    stage = PullRequestStageSource().stage_due_on(item=plan.plan.items[0])
    assert stage is stage_class


# %% startable items


def test_a_not_started_item_with_no_dependencies_is_startable():
    """
    The task names the plan and the item to start.
    """
    plan = resolved_plan(manifest_item("a"))
    assert StartableItemSource().tasks_in(work=repository_work(plan)) == [
        StartableItemTask(
            repository=REPOSITORY, plan=plan.plan, item=plan.plan.items[0]
        )
    ]


@pytest.mark.parametrize(
    ("dependency_state", "startable"),
    [
        (LiveState.NO_PULL_REQUEST, False),
        (LiveState.OPEN_DRAFT, False),
        (LiveState.OPEN_READY, True),
        (LiveState.MERGED, True),
    ],
)
def test_an_item_is_startable_once_its_dependency_is_ready_to_build_on(
    dependency_state, startable
):
    """
    The dependency is in progress throughout; only its pull request's state differs.
    """
    plan = resolved_plan(
        manifest_item("a", status=ItemStatus.IN_PROGRESS.value),
        manifest_item("b", depends_on=["a"]),
    )
    plan.plan.items[0].live_state = dependency_state
    tasks = StartableItemSource().tasks_in(work=repository_work(plan))
    assert [task.item.identifier for task in tasks] == (["b"] if startable else [])


@pytest.mark.parametrize(
    "status",
    [status for status in ItemStatus if status is not ItemStatus.NOT_STARTED],
)
def test_an_item_past_not_started_is_not_startable(status):
    """
    Only a not-started item is started.
    """
    plan = resolved_plan(manifest_item("a", status=status.value))
    assert StartableItemSource().tasks_in(work=repository_work(plan)) == []


def test_a_not_started_item_with_an_open_pull_request_is_not_startable():
    """
    Its pull request is moved on instead.
    """
    plan = resolved_plan(manifest_item("a", pull_request_number=PULL_REQUEST_NUMBER))
    open_pull_request_on(plan.plan.items[0], draft=True)
    assert StartableItemSource().tasks_in(work=repository_work(plan)) == []


def test_a_not_started_item_with_a_recorded_blocker_is_not_startable():
    """
    What it waits for is no plan item, so only its blocker says that it waits.
    """
    plan = resolved_plan(
        manifest_item("a", blockers=["A release of a library that carries the fix."])
    )
    assert StartableItemSource().tasks_in(work=repository_work(plan)) == []


@pytest.mark.parametrize("status", [ItemStatus.NOT_STARTED, ItemStatus.BLOCKED])
def test_an_item_held_only_by_its_blockers_waits_on_them(status: ItemStatus):
    """
    Its blockers are what holds it, so they are reported with it.
    """
    blockers = ["A release of a library.", "An answer from Ann."]
    plan = resolved_plan(manifest_item("a", status=status, blockers=blockers))
    assert StartableItemSource().waiting_work_in(work=repository_work(plan)) == [
        WaitingWork(
            repository=REPOSITORY,
            title=plan.plan.items[0].title,
            page_url=REPOSITORY.url,
            reason=WaitingReason.BLOCKER,
            blockers=tuple(blockers),
        )
    ]


def test_a_blank_blocker_holds_no_item_back():
    """
    A blocker without text names nothing to wait for.
    """
    plan = resolved_plan(manifest_item("a", blockers=["", " "]))
    assert StartableItemSource().tasks_in(work=repository_work(plan)) == [
        StartableItemTask(
            repository=REPOSITORY, plan=plan.plan, item=plan.plan.items[0]
        )
    ]


# %% pull request stages


def stage_source() -> PullRequestStageSource:
    """
    :return: The source with the stages it has by default.
    """
    return PullRequestStageSource()


def test_an_open_pull_request_at_a_stage_is_a_task_for_that_stage():
    """
    A draft is at its author's own review.
    """
    plan = plan_with_an_open_pull_request(draft=True)
    assert stage_source().tasks_in(work=repository_work(plan)) == [
        PullRequestStageTask(
            repository=REPOSITORY,
            plan=plan.plan,
            item=plan.plan.items[0],
            stage=DraftToReview,
        )
    ]


def test_an_open_pull_request_at_a_stage_does_not_wait():
    """
    What the owner has to act on is not shown as waiting too.
    """
    plan = plan_with_an_open_pull_request(draft=True)
    assert stage_source().waiting_work_in(work=repository_work(plan)) == []


@pytest.mark.parametrize(
    ("check_state", "reason"),
    [
        (CombinedCheckState.PENDING, WaitingReason.CHECKS_RUNNING),
        (CombinedCheckState.EXPECTED, WaitingReason.CHECKS_RUNNING),
        (CombinedCheckState.SUCCESS, WaitingReason.REVIEW),
        (CombinedCheckState.NOT_REPORTED, WaitingReason.REVIEW),
        (None, WaitingReason.REVIEW),
    ],
)
def test_a_ready_pull_request_with_nothing_to_fix_waits(check_state, reason):
    """
    Its reviewers were not read, so it is not known to need only merging: it waits on
    its checks while they run, on a review otherwise, and is no task.
    """
    plan = plan_with_an_open_pull_request(check_state=check_state)
    item = plan.plan.items[0]
    work = repository_work(plan)
    assert stage_source().tasks_in(work=work) == []
    assert stage_source().waiting_work_in(work=work) == [
        WaitingWork(
            repository=REPOSITORY,
            title=item.title,
            page_url=item.pull_request_reference.url,
            reason=reason,
        )
    ]


NO_CHECK_TESTED = {
    **ONLY_MERGING_LEFT,
    "check_state": CombinedCheckState.NOT_REPORTED,
}
"""
The record fields of a pull request that only needs merging, had a check tested it.
"""


def test_a_pull_request_no_check_tested_is_its_owners_to_test_and_merge():
    """
    Nobody else is asked for anything, as in a repository without any workflow, so the
    pull request is a task and not waiting; testing it takes effort, unlike merging.
    """
    plan = plan_with_an_open_pull_request(**NO_CHECK_TESTED)
    work = repository_work(plan)

    [task] = stage_source().tasks_in(work=work)

    assert task.stage is ReadyButUntested
    assert not task.takes_no_effort
    assert stage_source().waiting_work_in(work=work) == []


@pytest.mark.parametrize("step", OwnerStep)
def test_a_step_of_the_owner_is_named_in_at_most_three_words(step: OwnerStep):
    """
    A surface without room for a task's reason shows the step alone.
    """
    assert len(step.split()) <= 3


@pytest.mark.parametrize(
    ("record_fields", "step"),
    [
        ({"mergeable_state": MergeableState.DIRTY}, OwnerStep.RESOLVE_CONFLICTS),
        ({"check_state": CombinedCheckState.FAILURE}, OwnerStep.FIX_CHECKS),
        ({"unresolved_review_thread_count": 2}, OwnerStep.ANSWER_REVIEW),
        ({"draft": True}, OwnerStep.REVIEW_DRAFT),
        ({**ONLY_MERGING_LEFT, "is_promotable": True}, OwnerStep.CONTRIBUTE),
        (
            {**ONLY_MERGING_LEFT, "check_state": CombinedCheckState.NOT_REPORTED},
            OwnerStep.TEST_AND_MERGE,
        ),
        (ONLY_MERGING_LEFT, OwnerStep.MERGE),
    ],
)
def test_a_pull_requests_task_names_what_it_needs_of_its_owner(
    record_fields: dict[str, Any], step: OwnerStep
):
    """
    One pull request for each stage.
    """
    plan = plan_with_an_open_pull_request(**record_fields)

    [task] = stage_source().tasks_in(work=repository_work(plan))

    assert task.owner_step is step


def test_a_startable_item_is_to_be_started():
    """
    The item depends on nothing.
    """
    work = repository_work(resolved_plan(manifest_item("a")))

    [task] = StartableItemSource().tasks_in(work=work)

    assert task.owner_step is OwnerStep.START_ITEM


def test_an_untested_pull_request_is_to_be_tested_before_it_is_merged():
    """
    The instruction names the testing ahead of the merging a tested one asks for.
    """
    before_merging, _, _ = ReadyButUntested.owner_action.partition(
        ReadyToMerge.owner_action
    )

    assert "test" in before_merging.split()


@pytest.mark.parametrize(
    ("record_fields", "stage_class"),
    [
        ({"mergeable_state": MergeableState.DIRTY}, ConflictsWithBase),
        ({"unresolved_review_thread_count": 1}, ThreadsUnresolved),
        ({"draft": True}, DraftToReview),
    ],
)
def test_a_pull_request_no_check_tested_is_at_what_it_needs_first(
    record_fields, stage_class
):
    """
    What the owner has to do before testing and merging it is named instead.
    """
    plan = plan_with_an_open_pull_request(**{**NO_CHECK_TESTED, **record_fields})

    assert stage_source().stage_due_on(item=plan.plan.items[0]) is stage_class


@pytest.mark.parametrize(
    ("record_fields", "reason"),
    [
        (
            {"requested_reviewers": [GitHubAccount(login="a-reviewer")]},
            WaitingReason.REVIEW,
        ),
        ({"merges_into_default_branch": False}, WaitingReason.STACKED),
        ({"mergeable_state": MergeableState.BLOCKED}, WaitingReason.REVIEW),
    ],
)
def test_a_pull_request_no_check_tested_still_waits_on_what_holds_it(
    record_fields, reason
):
    """
    A reviewer asked for, the pull request it is stacked on, or a review or check GitHub
    requires comes first.
    """
    plan = plan_with_an_open_pull_request(**{**NO_CHECK_TESTED, **record_fields})
    work = repository_work(plan)

    [waiting] = stage_source().waiting_work_in(work=work)

    assert waiting.reason is reason
    assert stage_source().tasks_in(work=work) == []


@pytest.mark.parametrize(
    "record_fields",
    [
        pytest.param(ONLY_MERGING_LEFT, id="checks passed"),
        pytest.param(NO_CHECK_TESTED, id="no check tested it"),
    ],
)
@pytest.mark.parametrize(
    "upstream_fields",
    [
        pytest.param({"upstream_link": UPSTREAM_PULL_REQUEST.url}, id="linked"),
        pytest.param({"is_listed_upstream": True}, id="listed, not linked yet"),
    ],
)
def test_a_pull_request_under_review_upstream_waits_for_that_review(
    record_fields, upstream_fields
):
    """
    It lands through its upstream pull request, so its owner is not told to merge it,
    whatever its checks say.
    """
    plan = plan_with_an_open_pull_request(**{**record_fields, **upstream_fields})
    work = repository_work(plan)

    [waiting] = stage_source().waiting_work_in(work=work)

    assert waiting.reason is WaitingReason.REVIEW
    assert stage_source().tasks_in(work=work) == []


@pytest.mark.parametrize(
    ("record_fields", "reason"),
    [
        pytest.param(
            ONLY_MERGING_LEFT, WaitingReason.UPSTREAM_UNREAD, id="checks passed"
        ),
        pytest.param(
            NO_CHECK_TESTED, WaitingReason.UPSTREAM_UNREAD, id="no check tested it"
        ),
        pytest.param(
            {
                **ONLY_MERGING_LEFT,
                "requested_reviewers": [GitHubAccount(login="a-reviewer")],
            },
            WaitingReason.REVIEW,
            id="a reviewer is asked",
        ),
        pytest.param(
            {
                **ONLY_MERGING_LEFT,
                "is_promotable": True,
                "requested_reviewers": [GitHubAccount(login="a-reviewer")],
            },
            WaitingReason.REVIEW,
            id="a reviewer is asked for a fork's pull request",
        ),
        pytest.param(
            {**ONLY_MERGING_LEFT, "upstream_link": UPSTREAM_PULL_REQUEST.url},
            WaitingReason.REVIEW,
            id="linked to an upstream pull request",
        ),
    ],
)
def test_a_pull_request_whose_upstream_could_not_be_read_waits(record_fields, reason):
    """
    It may be under review there, so its owner is not told to merge it; a review it is
    known to wait for is named instead.
    """
    plan = plan_with_an_open_pull_request(
        **{**record_fields, "is_listed_upstream": None}
    )
    work = repository_work(plan)

    [waiting] = stage_source().waiting_work_in(work=work)

    assert waiting.reason is reason
    assert stage_source().tasks_in(work=work) == []


def test_a_stacked_pull_request_with_only_merging_left_waits_for_its_base():
    """
    Merging it would land it on the pull request it is stacked on, not on the default
    branch, so it waits for that one to merge.
    """
    plan = plan_with_an_open_pull_request(
        **{**ONLY_MERGING_LEFT, "merges_into_default_branch": False}
    )
    item = plan.plan.items[0]
    work = repository_work(plan)
    assert stage_source().tasks_in(work=work) == []
    assert stage_source().waiting_work_in(work=work) == [
        WaitingWork(
            repository=REPOSITORY,
            title=item.title,
            page_url=item.pull_request_reference.url,
            reason=WaitingReason.STACKED,
        )
    ]


def test_a_stacked_pull_request_asking_for_review_waits_for_the_review():
    """
    A review someone else is asked for is what it waits on first.
    """
    plan = plan_with_an_open_pull_request(
        **{
            **ONLY_MERGING_LEFT,
            "merges_into_default_branch": False,
            "requested_reviewers": [GitHubAccount(login="a-reviewer")],
        }
    )
    [waiting] = stage_source().waiting_work_in(work=repository_work(plan))
    assert waiting.reason is WaitingReason.REVIEW


def test_an_experiments_pull_request_is_no_task_and_waits_for_its_verdict():
    """
    An experiment is never merged, so it needs nothing of its owner however far its pull
    request is.
    """
    plan = resolved_plan(
        manifest_item(
            "a",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
            experiment=experiment_plan_questions(),
        )
    )
    item = plan.plan.items[0]
    open_pull_request_on(item, **ONLY_MERGING_LEFT)
    work = repository_work(plan)
    assert stage_source().tasks_in(work=work) == []
    assert stage_source().waiting_work_in(work=work) == [
        WaitingWork(
            repository=REPOSITORY,
            title=item.title,
            page_url=item.pull_request_reference.url,
            reason=WaitingReason.EXPERIMENT,
        )
    ]


def test_a_deferred_items_open_pull_request_is_neither_a_task_nor_waiting():
    """
    An item set aside is not pursued, whatever its pull request needs.
    """
    plan = plan_with_an_open_pull_request(ItemStatus.DEFERRED, draft=True)
    work = repository_work(plan)
    assert stage_source().tasks_in(work=work) == []
    assert stage_source().waiting_work_in(work=work) == []


# %% a plan handed over to someone else


def handed_over_plan(*items):
    """
    :param items: The plan's items, as a manifest writes them.
    :return: The plan, recorded as handed over to someone else.
    """
    return resolved_plan(
        *items,
        **{
            ManifestKey.HANDED_OVER.key: HandoverRecord(
                receiver_login="receiver"
            ).manifest_entry
        },
    )


def test_a_handed_over_plans_startable_item_is_no_task():
    """
    Someone else continues the plan, so none of its items is the owner's to start.
    """
    work = repository_work(handed_over_plan(manifest_item("a")))
    assert StartableItemSource().tasks_in(work=work) == []


@pytest.mark.parametrize(
    "record_fields",
    [
        pytest.param(ONLY_MERGING_LEFT, id="at a stage"),
        pytest.param(
            {
                **ONLY_MERGING_LEFT,
                "requested_reviewers": [GitHubAccount(login="a-reviewer")],
            },
            id="waiting",
        ),
    ],
)
def test_a_handed_over_plans_pull_request_is_neither_a_task_nor_waiting(
    record_fields,
):
    """
    Its pull requests are the receiver's, at whatever stage.
    """
    plan = handed_over_plan(
        manifest_item(
            "a",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
        )
    )
    open_pull_request_on(plan.plan.items[0], **record_fields)
    work = repository_work(plan)
    assert stage_source().tasks_in(work=work) == []
    assert stage_source().waiting_work_in(work=work) == []


def test_a_kept_plan_still_yields_tasks_beside_a_handed_over_one():
    """
    Only the handed-over plan is left out of the repository's work.
    """
    kept = resolved_plan(manifest_item("a"))
    work = repository_work(kept, handed_over_plan(manifest_item("b")))
    assert StartableItemSource().tasks_in(work=work) == [
        StartableItemTask(
            repository=REPOSITORY, plan=kept.plan, item=kept.plan.items[0]
        )
    ]


# %% work waiting on a plan handed over to someone else

HANDED_OVER_PLAN_ID = "handed-over"
"""
The id of the plan :func:`directory_holding_a_handed_over_plan` writes.
"""

RECEIVER_PULL_REQUEST = HandoverRecord(
    receiver_login="receiver",
    pull_request_url="https://github.com/receiver/repo/pull/31",
)
"""
A plan handed over in a pull request of the receiver's.
"""


def directory_holding_a_handed_over_plan(
    tmp_path, record: HandoverRecord, status: ItemStatus = ItemStatus.NOT_STARTED
) -> PlanDirectory:
    """
    :param record: Whom the plan was handed over to.
    :param status: The status of its one item, ``a``, as its owner last recorded it.
    :return: A directory holding the plan.
    """
    manifest = minimal_plan(
        **{
            ManifestKey.IDENTIFIER.key: HANDED_OVER_PLAN_ID,
            ManifestKey.HANDED_OVER.key: record.manifest_entry,
            ManifestKey.ITEMS.key: [manifest_item("a", status=status.value)],
        }
    )
    manifest_path = tmp_path / HANDED_OVER_PLAN_ID / PlanDocument.MANIFEST
    manifest_path.parent.mkdir()
    TextFile(path=manifest_path).write(text=yaml.safe_dump(manifest))
    return PlanDirectory(directory=tmp_path)


def plan_depending_on_handed_over_work(plan_directory: PlanDirectory):
    """
    :return: A plan whose one item depends on the handed-over plan's item ``a``.
    """
    return resolved_plan(
        manifest_item(
            "b",
            depends_on=[
                ItemReference(item_identifier="a", plan_id=HANDED_OVER_PLAN_ID).text
            ],
        ),
        plan_directory=plan_directory,
    )


@pytest.mark.parametrize(
    ("record", "page_url"),
    [
        pytest.param(
            RECEIVER_PULL_REQUEST,
            RECEIVER_PULL_REQUEST.url,
            id="the handover pull request",
        ),
        pytest.param(
            HandoverRecord(receiver_login="receiver"),
            REPOSITORY.url,
            id="no pull request",
        ),
    ],
)
def test_an_item_depending_on_handed_over_work_waits_on_it(
    tmp_path, record: HandoverRecord, page_url: str
):
    """
    The receiver finishes the work it depends on, so it is reported, never queued.
    """
    plan = plan_depending_on_handed_over_work(
        directory_holding_a_handed_over_plan(tmp_path, record)
    )
    work = repository_work(plan)
    assert StartableItemSource().tasks_in(work=work) == []
    assert StartableItemSource().waiting_work_in(work=work) == [
        WaitingWork(
            repository=REPOSITORY,
            title=plan.plan.items[0].title,
            page_url=page_url,
            reason=WaitingReason.HANDED_OVER,
        )
    ]


def test_an_item_depending_on_handed_over_work_known_done_is_a_task(tmp_path):
    """
    Once the work handed over is recorded done, its dependent is the owner's to start.
    """
    plan = plan_depending_on_handed_over_work(
        directory_holding_a_handed_over_plan(
            tmp_path, RECEIVER_PULL_REQUEST, ItemStatus.DONE
        )
    )
    work = repository_work(plan)
    assert StartableItemSource().tasks_in(work=work) == [
        StartableItemTask(
            repository=REPOSITORY, plan=plan.plan, item=plan.plan.items[0]
        )
    ]
    assert StartableItemSource().waiting_work_in(work=work) == []


def test_an_item_depending_on_deferred_work_waits_on_nobody_else():
    """
    The owner deferred the work it depends on, so nobody else is waited on.
    """
    plan = resolved_plan(
        manifest_item("a", status=ItemStatus.DEFERRED.value),
        manifest_item("b", depends_on=["a"]),
    )
    assert StartableItemSource().waiting_work_in(work=repository_work(plan)) == []


# %% open issues


def issue_work():
    """
    :return: The recorded issues, and the work of a repository holding all of them
        whose one plan is tracked in the owner's own issue.
    """
    issues = RecordedIssues.read()
    plan = resolved_plan(tracking_issue=issues.opened_by_owner.number)
    return issues, repository_work(
        plan,
        issues=(
            issues.unassigned,
            issues.assigned_to_another,
            issues.opened_by_owner,
            issues.assigned_to_owner,
        ),
    )


def test_an_issue_nobody_else_is_assigned_to_is_a_task():
    """
    The unassigned issue and the one assigned to the owner are tasks; the one a plan is
    tracked in and the one assigned to someone else are not.
    """
    issues, work = issue_work()
    assert IssueSource().tasks_in(work=work) == [
        IssueTask(repository=REPOSITORY, issue=issues.unassigned),
        IssueTask(repository=REPOSITORY, issue=issues.assigned_to_owner),
    ]


def test_an_issue_is_to_be_taken():
    """
    Each issue offered as a task asks the same of its owner.
    """
    _, work = issue_work()

    tasks = IssueSource().tasks_in(work=work)

    assert {task.owner_step for task in tasks} == {OwnerStep.TAKE_ISSUE}


def test_the_tracking_issue_of_a_plan_no_longer_kept_is_no_task():
    """
    A plan whose every item landed is removed from the notes while its tracking issue,
    which is no work item, stays open.
    """
    own = RecordedIssues.read().opened_by_owner
    left_open = replace(
        own,
        title=NewPlanTrackingIssue.from_plan(
            repository=REPOSITORY,
            plan_identifier="landed",
            plan_address=REPOSITORY.url,
        ).title,
    )
    assert IssueSource().tasks_in(work=repository_work(issues=(left_open,))) == []


def test_the_owners_own_issue_no_plan_is_tracked_in_is_a_task():
    """
    The repository has no plan, so the owner's own issue tracks none.
    """
    own = RecordedIssues.read().opened_by_owner
    assert IssueSource().tasks_in(work=repository_work(issues=(own,))) == [
        IssueTask(repository=REPOSITORY, issue=own)
    ]


def test_an_issue_assigned_to_someone_else_waits():
    """
    Only the issue assigned to another account is shown as waiting.
    """
    issues, work = issue_work()
    assigned = issues.assigned_to_another
    assert IssueSource().waiting_work_in(work=work) == [
        WaitingWork(
            repository=REPOSITORY,
            title=assigned.title,
            page_url=assigned.url,
            reason=WaitingReason.ASSIGNEE,
        )
    ]
