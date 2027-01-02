"""
Tests for plan/check_dependency_readiness.py: classifying one item's dependencies as
ready or not-ready to build on, via the plan site's own live-state rule.
"""

from __future__ import annotations

from datetime import date
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest

from basstler.github.pull_request_state import (
    LivePullRequests,
    LiveState,
    PullRequestRecord,
)
from basstler.github.repository import Repository
from basstler.github.states import RestPullRequestState
from basstler.plan.check_dependency_readiness import (
    DependencyReadiness,
    ReadinessField,
)
from basstler.plan.dependencies import PlanDirectory
from basstler.plan.item_bootstrap.exceptions import UnknownItemError
from basstler.plan.model import ItemStatus, ManifestKey
from basstler.plan.structure import Item, Plan, Track, Wave
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fixture_plans import (
    PLAN_UNDER_TEST_ID,
    PLAN_UNDER_TEST_REPOSITORY,
    FixturePlanId,
    ForeignItemId,
    fixture_item,
    fixture_pull_request_number,
    fixture_repository,
    foreign_reference,
)
from basstler_testing.github.pull_request_api import refusal
from basstler_testing.plan.other_repository_notes import (
    NotesRepository,
    item_in_other_repository,
    plans_reading_other_repositories,
    publish_fixture_plans,
)


def make_plan(items: list[Item]) -> Plan:
    """
    Build one :class:`Plan` for a test, with a single wave/track and *items*
    - the shared entry point every test in this file builds a plan through.

    :param items: The plan's items.
    """
    return Plan(
        id=PLAN_UNDER_TEST_ID,
        title="Test Plan",
        description="desc",
        default_repository="owner/repo",
        waves=[Wave(id="wave-1", name="Wave One")],
        tracks=[Track(id="track-1", name="Track One", wave="wave-1")],
        items=items,
    )


def item(
    identifier: str,
    status: ItemStatus,
    pull_request_number: int | None = None,
    depends_on: list[str] | None = None,
) -> Item:
    """
    Build one :class:`Item` for a test, filling in the boilerplate
    (``title``/``branch``/``id`` all equal to *identifier*, a fixed ``track``) every
    item in this file would otherwise repeat.
    """
    return Item(
        title=identifier,
        branch=identifier,
        track="track-1",
        status=status,
        id=identifier,
        pull_request_number=pull_request_number,
        depends_on=depends_on or [],
    )


def reported(
    identifier: str,
    title: str | None,
    live_state: LiveState | None,
    is_ready: bool,
) -> dict[str, Any]:
    """
    The entry the readiness serializes to for one dependency with these values.
    """
    return {
        ReadinessField.IDENTIFIER: identifier,
        ReadinessField.TITLE: title,
        ReadinessField.LIVE_STATE: live_state,
        ReadinessField.IS_READY: is_ready,
    }


def test_raises_for_an_unknown_item():
    """
    Raises for an unknown item.
    """
    plan = make_plan([item("a", ItemStatus.NOT_STARTED)])
    with pytest.raises(UnknownItemError, match="ghost"):
        DependencyReadiness.from_item(
            plan=plan, item_identifier="ghost", live_pull_requests=LivePullRequests()
        )


def test_empty_list_for_an_item_with_no_dependencies():
    """
    Empty list for an item with no dependencies.
    """
    plan = make_plan([item("a", ItemStatus.NOT_STARTED)])
    assert (
        DependencyReadiness.from_item(
            plan=plan, item_identifier="a", live_pull_requests=LivePullRequests()
        )
        == []
    )


def test_done_dependency_is_ready():
    """
    Done dependency is ready.
    """
    plan = make_plan(
        [
            item("a", ItemStatus.DONE),
            item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
        ]
    )
    results = DependencyReadiness.from_item(
        plan=plan, item_identifier="b", live_pull_requests=LivePullRequests()
    )
    assert [readiness.to_json() for readiness in results] == [
        reported(
            identifier="a",
            title="a",
            live_state=LiveState.NO_PULL_REQUEST,
            is_ready=True,
        )
    ]


def test_open_ready_dependency_is_ready():
    """
    Open ready dependency is ready.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
        }
    }
    plan = make_plan(
        [
            item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
            item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
        ]
    )
    results = DependencyReadiness.from_item(
        plan=plan,
        item_identifier="b",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository=pull_requests_by_repository
        ),
    )
    assert [readiness.to_json() for readiness in results] == [
        reported(
            identifier="a",
            title="a",
            live_state=LiveState.OPEN_READY,
            is_ready=True,
        )
    ]


def test_dependency_on_a_repository_not_read_is_reported_unreadable_and_not_ready():
    """
    Dependency on a repository not read is reported unreadable and not ready.
    """
    plan = make_plan(
        [
            item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
            item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
        ]
    )
    repository = Repository.parse(text=plan.default_repository)
    results = DependencyReadiness.from_item(
        plan=plan,
        item_identifier="b",
        live_pull_requests=LivePullRequests(
            read_failures={repository: refusal(repository, HTTPStatus.NOT_FOUND)}
        ),
    )
    assert [readiness.to_json() for readiness in results] == [
        reported(
            identifier="a",
            title="a",
            live_state=LiveState.REPOSITORY_UNREADABLE,
            is_ready=False,
        )
    ]


def test_open_draft_dependency_is_not_ready():
    """
    Open draft dependency is not ready.
    """
    pull_requests_by_repository = {
        PLAN_UNDER_TEST_REPOSITORY: {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)
        }
    }
    plan = make_plan(
        [
            item("a", ItemStatus.IN_PROGRESS, pull_request_number=1),
            item("b", ItemStatus.NOT_STARTED, depends_on=["a"]),
        ]
    )
    results = DependencyReadiness.from_item(
        plan=plan,
        item_identifier="b",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository=pull_requests_by_repository
        ),
    )
    assert [readiness.to_json() for readiness in results] == [
        reported(
            identifier="a",
            title="a",
            live_state=LiveState.OPEN_DRAFT,
            is_ready=False,
        )
    ]


def test_unresolvable_dependency_identifier_is_reported_not_ready():
    """
    Unresolvable dependency identifier is reported not ready.
    """
    plan = make_plan([item("b", ItemStatus.NOT_STARTED, depends_on=["ghost"])])
    results = DependencyReadiness.from_item(
        plan=plan, item_identifier="b", live_pull_requests=LivePullRequests()
    )
    assert [readiness.to_json() for readiness in results] == [
        reported(identifier="ghost", title=None, live_state=None, is_ready=False)
    ]


def test_multiple_dependencies_reported_in_order():
    """
    Multiple dependencies reported in order.
    """
    plan = make_plan(
        [
            item("a", ItemStatus.DONE),
            item("b", ItemStatus.NOT_STARTED),
            item("c", ItemStatus.NOT_STARTED, depends_on=["b", "a"]),
        ]
    )
    results = DependencyReadiness.from_item(
        plan=plan, item_identifier="c", live_pull_requests=LivePullRequests()
    )
    assert [readiness.dependency.reference.text for readiness in results] == ["b", "a"]
    assert [
        readiness.dependency.is_ready_to_unblock_dependents() for readiness in results
    ] == [False, True]


# %% cross-plan references


def test_foreign_dependency_is_read_against_its_own_plans_repository():
    """
    Foreign dependency is read against its own plans repository.
    """
    # The foreign pull request number exists only under other-plan's own
    # repository, so reading it against this plan's would report not_found
    # rather than open_ready.
    reference = foreign_reference(ForeignItemId.READY)
    plan = make_plan([item("b", ItemStatus.NOT_STARTED, depends_on=[reference])])
    results = DependencyReadiness.from_item(
        plan=plan,
        item_identifier="b",
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository={
                Repository.parse(text=fixture_repository(FixturePlanId.OTHER)): {
                    fixture_pull_request_number(
                        FixturePlanId.OTHER, ForeignItemId.READY
                    ): PullRequestRecord(state=RestPullRequestState.OPEN, draft=False)
                }
            }
        ),
        plan_directory=PlanDirectory(directory=DatasetLocation.PLANS),
    )
    assert [readiness.to_json() for readiness in results] == [
        reported(
            identifier=reference,
            title=fixture_item(FixturePlanId.OTHER, ForeignItemId.READY)[
                ManifestKey.TITLE.key
            ],
            live_state=LiveState.OPEN_READY,
            is_ready=True,
        )
    ]


def test_foreign_dependency_is_not_ready_without_a_plans_directory():
    """
    Foreign dependency is not ready without a plans directory.
    """
    # Nothing can resolve it, and an unresolvable dependency is never ready.
    reference = foreign_reference(ForeignItemId.READY)
    plan = make_plan([item("b", ItemStatus.NOT_STARTED, depends_on=[reference])])
    results = DependencyReadiness.from_item(
        plan=plan, item_identifier="b", live_pull_requests=LivePullRequests()
    )
    assert [readiness.to_json() for readiness in results] == [
        reported(identifier=reference, title=None, live_state=None, is_ready=False)
    ]


# %% dependencies in another repository's notes


def test_a_dependency_in_notes_that_cannot_be_read_is_not_ready(tmp_path: Path):
    """
    An unverified dependency is reported unreadable and not ready.
    """
    reference = item_in_other_repository(
        ForeignItemId.DONE, notes_repository=NotesRepository.UNREADABLE
    )
    plan = make_plan([item("a", ItemStatus.NOT_STARTED, depends_on=[reference.text])])
    readiness = DependencyReadiness.from_item(
        plan=plan,
        item_identifier="a",
        live_pull_requests=LivePullRequests(),
        plan_directory=plans_reading_other_repositories(
            tmp_path / "remotes", tmp_path / "scratch"
        ),
    )
    assert [entry.to_json() for entry in readiness] == [
        reported(reference.text, None, LiveState.REPOSITORY_UNREADABLE, False)
    ]


def test_a_landed_dependency_in_another_repositorys_notes_is_ready(tmp_path: Path):
    """
    A done item of another repository's notes is ready to build on.
    """
    publish_fixture_plans(tmp_path / "remotes")
    reference = item_in_other_repository(ForeignItemId.DONE)
    plan = make_plan([item("a", ItemStatus.NOT_STARTED, depends_on=[reference.text])])
    readiness = DependencyReadiness.from_item(
        plan=plan,
        item_identifier="a",
        live_pull_requests=LivePullRequests(),
        plan_directory=plans_reading_other_repositories(
            tmp_path / "remotes", tmp_path / "scratch"
        ),
    )
    assert [entry.to_json() for entry in readiness] == [
        reported(
            reference.text,
            fixture_item(FixturePlanId.OTHER, ForeignItemId.DONE)[
                ManifestKey.TITLE.key
            ],
            LiveState.NO_PULL_REQUEST,
            True,
        )
    ]


# %% ids YAML reads as no text


@pytest.mark.parametrize("written", [5, 1.5, True, date(2027, 1, 2)])
def test_an_item_with_an_unquoted_id_is_found_by_its_text(written: Any):
    """
    A command names an item by text.
    """
    plan = make_plan([item(written, ItemStatus.NOT_STARTED)])

    assert (
        DependencyReadiness.from_item(
            plan=plan,
            item_identifier=str(written),
            live_pull_requests=LivePullRequests(),
        )
        == []
    )
