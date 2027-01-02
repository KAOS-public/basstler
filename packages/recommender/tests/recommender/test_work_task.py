"""
Tests for :mod:`basstler.recommender.work_task`: the name each task's work keeps.
"""

from __future__ import annotations

import pytest

from basstler.github.repository import IssueReference, PullRequestReference
from basstler.github.states import CombinedCheckState
from basstler.plan.dependencies import DependencyReference, ItemReference
from basstler.plan.model import ItemStatus
from basstler.recommender.task_source import (
    PullRequestStageSource,
    StartableItemSource,
)
from basstler.recommender.work_task import IssueTask, StartableItemTask

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    PULL_REQUEST_NUMBER,
    REPOSITORY,
    RecordedIssues,
    open_pull_request_on,
    repository_work,
    resolved_plan,
)

# %% the name of the work


def test_a_plan_item_is_named_as_another_repository_s_plan_names_it():
    """
    A plan elsewhere can depend on the item under that name.
    """
    plan = resolved_plan(manifest_item("cache-lookup")).plan
    [item] = plan.items
    task = StartableItemTask(repository=REPOSITORY, plan=plan, item=item)

    assert DependencyReference.from_text(text=task.work_name) == ItemReference(
        item_identifier=item.identifier, plan_id=plan.id, notes_repository=REPOSITORY
    )


def test_an_issue_is_named_as_github_names_it():
    """
    By its repository and number.
    """
    issue = RecordedIssues.read().unassigned
    task = IssueTask(repository=REPOSITORY, issue=issue)

    assert (
        task.work_name
        == IssueReference(repository=REPOSITORY, number=issue.number).short_reference
    )


# %% its pull request


@pytest.mark.parametrize(
    "status", [status for status in ItemStatus if status is not ItemStatus.DEFERRED]
)
@pytest.mark.parametrize("draft", [True, False])
def test_every_task_of_an_item_with_an_open_pull_request_names_it(
    status: ItemStatus, draft: bool
):
    """
    Whatever the plan says of the item and whichever stage the pull request is at; a
    deferred item gives no task.
    """
    plan = resolved_plan(
        manifest_item("a", status=status, pull_request_number=PULL_REQUEST_NUMBER)
    )
    open_pull_request_on(
        plan.plan.items[0],
        draft=draft,
        check_state=CombinedCheckState.SUCCESS,
        unresolved_review_thread_count=0,
        requested_reviewers=[],
        merges_into_default_branch=True,
    )
    work = repository_work(plan)
    tasks = [
        task
        for source in (StartableItemSource(), PullRequestStageSource())
        for task in source.tasks_in(work=work)
    ]

    assert [task.pull_request_url for task in tasks] == [
        PullRequestReference(repository=REPOSITORY, number=PULL_REQUEST_NUMBER).url
    ]


def test_a_task_without_an_open_pull_request_names_none():
    """
    An item yet to start, and an issue.
    """
    plan = resolved_plan(manifest_item("a"))
    [startable] = StartableItemSource().tasks_in(work=repository_work(plan))
    issue = IssueTask(repository=REPOSITORY, issue=RecordedIssues.read().unassigned)

    assert startable.pull_request_url is None
    assert issue.pull_request_url is None
