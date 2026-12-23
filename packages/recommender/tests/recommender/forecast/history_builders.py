"""
Builders for the plans and pull requests the forecast tests play through.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from basstler.github.repository import Repository
from basstler.plan.structure import Plan
from basstler.recommender.forecast.pace import WorkHistory
from basstler.recommender.forecast.plan_history import PlanHistory, SavedManifest
from basstler.recommender.forecast.pull_request_history import (
    PullRequestHistory,
    PullRequestLifetime,
)
from basstler_testing.manifest_builders import minimal_plan

REPOSITORY = Repository(owner="owner", name="repo")
"""
The repository whose work is forecast.
"""

FIRST_DAY = date(2026, 1, 5)
"""
The day the plans under test are first saved.
"""

FORECAST_DAY = FIRST_DAY + timedelta(days=30)
"""
The day the tests forecast from.
"""

DEFAULT_BRANCH_NAME = "main"
"""
The branch a pull request under test merges into unless it is stacked.
"""


def noon_of(day: date) -> datetime:
    """
    :param day: A day.
    :return: Its noon, in UTC.
    """
    return datetime.combine(day, time(12), tzinfo=UTC)


def pull_request_answer(
    number: int,
    *,
    opened_on: date,
    merged_on: date | None = None,
    closed_on: date | None = None,
    base_branch_name: str = DEFAULT_BRANCH_NAME,
    **details: Any,
) -> dict[str, Any]:
    """
    :param number: The pull request's number; its branch is named after it.
    :param opened_on: The day it was opened.
    :param merged_on: The day it merged, if it did.
    :param closed_on: The day it was closed without merging, if it was.
    :param base_branch_name: The branch it merges into.
    :param details: What only a read of it alone answers.
    :return: It, as GitHub answers it.
    """
    ended_on = merged_on or closed_on
    return {
        "number": number,
        "title": f"Pull request {number}",
        "head": {"ref": f"branch-{number}"},
        "base": {"ref": base_branch_name},
        "created_at": noon_of(opened_on).isoformat(),
        "merged_at": noon_of(merged_on).isoformat() if merged_on else None,
        "closed_at": noon_of(ended_on).isoformat() if ended_on else None,
        **details,
    }


def pull_request(number: int, **answer: Any) -> PullRequestLifetime:
    """
    :param number: The pull request's number.
    :param answer: As :func:`pull_request_answer` takes it.
    :return: The pull request.
    """
    return PullRequestLifetime.from_json(data=pull_request_answer(number, **answer))


def saved_plan(
    *items: dict[str, Any], saved_on: date = FIRST_DAY, **overrides: Any
) -> SavedManifest:
    """
    :param items: The plan's items, as a manifest writes them.
    :param saved_on: The day it was saved.
    :param overrides: Top-level manifest keys to replace.
    :return: The version of its manifest saved that day.
    """
    plan = Plan.from_mapping(data=minimal_plan(items=list(items), **overrides))
    return SavedManifest(saved_at=noon_of(saved_on), path=plan.id, plan=plan)


def daily_merges(*, first_number: int = 1000) -> list[PullRequestLifetime]:
    """
    :param first_number: The number of the first of them.
    :return: A pull request no plan names for each day before :data:`FORECAST_DAY`,
        opened and merged on it.
    """
    return [
        pull_request(
            first_number + offset,
            opened_on=FIRST_DAY + timedelta(days=offset),
            merged_on=FIRST_DAY + timedelta(days=offset),
        )
        for offset in range((FORECAST_DAY - FIRST_DAY).days)
    ]


def work_history(
    *manifests: SavedManifest,
    pull_requests: list[PullRequestLifetime],
    last_day: date = FORECAST_DAY,
) -> WorkHistory:
    """
    :param manifests: The versions of the plans, oldest first.
    :param pull_requests: The repository's pull requests.
    :param last_day: The latest day whose first moment is known.
    :return: The history of both.
    """
    return WorkHistory(
        plan_history=PlanHistory(
            repository=REPOSITORY, manifests=manifests, last_day=last_day
        ),
        pull_requests=PullRequestHistory(pull_requests=tuple(pull_requests)),
    )
