"""
Tests for :mod:`basstler.recommender.work_task`: the name each task's work keeps.
"""

from __future__ import annotations

from basstler.github.repository import IssueReference
from basstler.plan.dependencies import DependencyReference, ItemReference
from basstler.recommender.work_task import IssueTask, StartableItemTask

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import REPOSITORY, RecordedIssues, resolved_plan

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
