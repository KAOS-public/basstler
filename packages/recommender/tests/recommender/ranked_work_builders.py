"""
Builders for the plans, pull requests and issues the ranking tests draw tasks from.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from basstler.github.account import GitHubAccount
from basstler.github.issue import AuthoredIssue
from basstler.github.pull_request_state import (
    LiveState,
    PullRequestRecord,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import RestPullRequestState
from basstler.plan.dependencies import DependencyResolver, PlanDirectory
from basstler.plan.structure import Item, Plan
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.task_source import RepositoryWork
from basstler.text_file import TextFile
from basstler_testing.constants.paths import (
    PriorityPolicyFile,
    RecordedRankedWorkAnswer,
)
from basstler_testing.manifest_builders import minimal_plan

REPOSITORY = Repository(owner="owner", name="repo")
"""
The repository whose notes hold the plans under test, which their pull requests are on.
"""

OWNER = GitHubAccount.from_json(
    data=json.loads(
        TextFile(path=RecordedRankedWorkAnswer.AUTHENTICATED_ACCOUNT.value).read()
    )
)
"""
The account the work under test is ranked for.
"""

PULL_REQUEST_NUMBER = 12
"""
The number of the pull request an item under test has.
"""

# %% the policy


def ranking_policy() -> PriorityPolicy:
    """
    :return: The dataset's policy with slots for every task source.
    """
    return PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.RANKING.value).read()
    )


# %% plans


def resolved_plan(
    *items: dict[str, Any],
    plan_directory: PlanDirectory | None = None,
    **overrides: Any,
) -> DependencyResolver:
    """
    :param items: The plan's items, as a manifest writes them.
    :param plan_directory: The plans a ``<plan-id>/<item-id>`` entry resolves against.
    :param overrides: Top-level manifest keys to replace.
    :return: The plan with its dependencies resolved.
    """
    plan = Plan.from_mapping(data=minimal_plan(items=list(items), **overrides))
    return DependencyResolver(plan=plan, plan_directory=plan_directory)


def open_pull_request_on(item: Item, **record_fields: Any) -> PullRequestRecord:
    """
    Give one item an open pull request, as a build that read GitHub fills it in.

    :param item: The item to fill in, which names :data:`PULL_REQUEST_NUMBER`.
    :param record_fields: The fields of the pull request's record besides its state.
    :return: The pull request's record.
    """
    record = PullRequestRecord(state=RestPullRequestState.OPEN, **record_fields)
    item.live_state = LiveState.OPEN_DRAFT if record.draft else LiveState.OPEN_READY
    item.pull_request_record = record
    item.pull_request_reference = PullRequestReference(
        repository=REPOSITORY, number=item.pull_request_number
    )
    return record


def repository_work(
    *plans: DependencyResolver, issues: tuple[AuthoredIssue, ...] = ()
) -> RepositoryWork:
    """
    :param plans: The plans of :data:`REPOSITORY`.
    :param issues: Its open issues.
    :return: Its work, ranked for :data:`OWNER`.
    """
    return RepositoryWork(
        repository=REPOSITORY, plans=plans, open_issues=issues, owner=OWNER
    )


# %% issues


@dataclass(frozen=True, kw_only=True)
class RecordedIssues:
    """
    The dataset's open issues, by who they are assigned to.
    """

    unassigned: AuthoredIssue
    """
    Someone else's report, assigned to nobody.
    """

    assigned_to_another: AuthoredIssue
    """
    Someone else's report, assigned to an account other than the owner's.
    """

    opened_by_owner: AuthoredIssue
    """
    The owner's own issue, assigned to nobody.
    """

    assigned_to_owner: AuthoredIssue
    """
    Someone else's report, assigned to the owner.
    """

    @classmethod
    def read(cls) -> RecordedIssues:
        """
        :return: The dataset's issues, its pull request left out.
        """
        recorded = json.loads(
            TextFile(path=RecordedRankedWorkAnswer.OPEN_ISSUES.value).read()
        )
        unassigned, assigned_to_another, opened_by_owner, assigned_to_owner = (
            AuthoredIssue.from_json(data=issue) for issue in recorded[:4]
        )
        return cls(
            unassigned=unassigned,
            assigned_to_another=assigned_to_another,
            opened_by_owner=opened_by_owner,
            assigned_to_owner=assigned_to_owner,
        )
