"""
Tests for :mod:`basstler.plan.dependencies`: parsing a ``depends_on`` entry and
resolving it through a plans directory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from basstler.github.pull_request_state import (
    LivePullRequests,
    LiveState,
    PullRequestRecord,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import RestPullRequestState
from basstler.plan.dependencies import (
    DependencyReference,
    DependencyResolver,
    ItemDependency,
    ItemReference,
    PlanDependency,
    PlanDirectory,
    PlanReference,
    UnresolvedDependency,
    UnverifiedDependency,
)
from basstler.plan.model import ItemStatus, ManifestKey, PlanManifest
from basstler.plan.structure import Plan

from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fixture_plans import (
    PLAN_UNDER_TEST_ID,
    FixturePlanId,
    ForeignItemId,
    fixture_manifest,
    fixture_repository,
    foreign_reference,
    whole_plan_reference,
)
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.plan.deferred_plans import (
    DeferredDependencyPlan,
    DeferringPlanItem,
)
from basstler_testing.plan.other_repository_notes import (
    NotesRepository,
    item_in_other_repository,
    plan_in_other_repository,
    plans_reading_other_repositories,
    publish_fixture_plans,
)
from basstler_testing.plan.first_plan import (
    ELSEWHERE_PULL_REQUEST,
    FIRST_PLAN,
    MERGED_PULL_REQUEST,
    OPEN_PULL_REQUEST,
)

# %% cross-plan references - parsing


def test_dependency_reference_reads_a_bare_item_id():
    """
    Dependency reference reads a bare item id.
    """
    reference = DependencyReference.from_text(text="a")
    assert reference == ItemReference(item_identifier="a")
    assert reference.names_another_plan is False


def test_dependency_reference_reads_a_plan_qualified_id():
    """
    Dependency reference reads a plan qualified id.
    """
    reference = DependencyReference.from_text(
        text=foreign_reference(ForeignItemId.READY)
    )
    assert reference == ItemReference(
        item_identifier=ForeignItemId.READY, plan_id=FixturePlanId.OTHER
    )
    assert reference.names_another_plan is True


def test_dependency_reference_reads_every_item_of_another_plan():
    """
    Dependency reference reads every item of another plan.
    """
    reference = DependencyReference.from_text(text=whole_plan_reference())
    assert reference == PlanReference(plan_id=FixturePlanId.EXPERIMENT)
    assert reference.names_another_plan is True


@pytest.mark.parametrize(
    "reference",
    [
        ItemReference(item_identifier="a"),
        ItemReference(item_identifier=ForeignItemId.READY, plan_id=FixturePlanId.OTHER),
        PlanReference(plan_id=FixturePlanId.EXPERIMENT),
    ],
)
def test_dependency_reference_text_round_trips(reference: DependencyReference):
    """
    Dependency reference text round trips.
    """
    assert DependencyReference.from_text(text=reference.text) == reference


def test_dependency_reference_is_malformed_with_a_second_separator():
    """
    Dependency reference is malformed with a second separator.
    """
    # A third segment would have to mean something - a plan inside a plan - and
    # it means nothing, so it is refused rather than read as part of an id.
    reference = DependencyReference.from_text(
        text=DependencyReference.separator.join(
            [FixturePlanId.OTHER, ManifestKey.WAVE.key, ForeignItemId.READY]
        )
    )
    assert reference.is_well_formed is False


@pytest.mark.parametrize(
    "text",
    [
        f"{DependencyReference.separator}{PlanReference.every_item}",
        f"{DependencyReference.separator}{ForeignItemId.READY}",
        f"{FixturePlanId.OTHER}{DependencyReference.separator}",
    ],
)
def test_dependency_reference_is_malformed_with_an_empty_half(text: str):
    """
    Dependency reference is malformed with an empty half.
    """
    assert DependencyReference.from_text(text=text).is_well_formed is False


# %% cross-plan references - the plans directory


def test_plan_directory_reads_one_plans_manifest_by_id():
    """
    Plan directory reads one plans manifest by id.
    """
    directory = PlanDirectory(directory=DatasetLocation.PLANS)
    plan = directory.plan(plan_id=FixturePlanId.OTHER)
    manifest = fixture_manifest(FixturePlanId.OTHER)
    assert plan.title == manifest[ManifestKey.TITLE.key]
    assert plan.default_repository == fixture_repository(FixturePlanId.OTHER)


def test_plan_directory_reads_no_manifest_nothing_has_named():
    """
    Plan directory reads no manifest nothing has named.
    """
    # One plan's page pulling in every other plan's contents is what the
    # per-plan size budget exists to prevent, so a plan nothing references is
    # never opened.
    directory = PlanDirectory(directory=DatasetLocation.PLANS)
    directory.plan(plan_id=FixturePlanId.OTHER)
    assert set(directory.plans_by_id) == {FixturePlanId.OTHER}


def test_plan_directory_resolves_an_item_by_reference():
    """
    Plan directory resolves an item by reference.
    """
    directory = PlanDirectory(directory=DatasetLocation.PLANS)
    resolved = directory.resolve(
        reference=DependencyReference.from_text(
            text=foreign_reference(ForeignItemId.READY)
        )
    )
    assert resolved.item.identifier == ForeignItemId.READY
    assert resolved.plan.id == FixturePlanId.OTHER
    assert resolved.repository == Repository.parse(
        text=fixture_repository(FixturePlanId.OTHER)
    )


@pytest.mark.parametrize(
    "text",
    [
        foreign_reference(ForeignItemId.READY, FixturePlanId.ABSENT),
        foreign_reference(ForeignItemId.ABSENT),
    ],
)
def test_plan_directory_does_not_resolve_an_unknown_reference(text: str):
    """
    Plan directory does not resolve an unknown reference.
    """
    directory = PlanDirectory(directory=DatasetLocation.PLANS)
    resolved = directory.resolve(reference=DependencyReference.from_text(text=text))
    assert resolved == UnresolvedDependency(
        reference=DependencyReference.from_text(text=text)
    )


def test_plan_directory_resolves_every_item_of_a_plan_by_reference():
    """
    Plan directory resolves every item of a plan by reference.
    """
    directory = PlanDirectory(directory=DatasetLocation.PLANS)
    resolved = directory.resolve(
        reference=PlanReference(plan_id=FixturePlanId.EXPERIMENT)
    )
    assert resolved == PlanDependency(
        reference=PlanReference(plan_id=FixturePlanId.EXPERIMENT),
        plan=directory.plan(plan_id=FixturePlanId.EXPERIMENT),
    )


def test_plan_directory_does_not_resolve_every_item_of_an_unknown_plan():
    """
    Plan directory does not resolve every item of an unknown plan.
    """
    directory = PlanDirectory(directory=DatasetLocation.PLANS)
    reference = PlanReference(plan_id=FixturePlanId.ABSENT)
    assert directory.resolve(reference=reference) == UnresolvedDependency(
        reference=reference
    )


def test_a_plan_dependency_leads_on_to_every_item_of_its_plan():
    """
    Each item of the plan depended on is named with that plan, in manifest order.
    """
    directory = PlanDirectory(directory=DatasetLocation.PLANS)
    resolved = directory.resolve(
        reference=PlanReference(plan_id=FixturePlanId.EXPERIMENT)
    )
    assert resolved.onward_references == [
        ItemReference(item_identifier=item.identifier, plan_id=FixturePlanId.EXPERIMENT)
        for item in PlanManifest(
            content=fixture_manifest(FixturePlanId.EXPERIMENT)
        ).items
    ]


@pytest.mark.parametrize(
    ("text", "names_experiment"),
    [
        (whole_plan_reference(), True),
        (foreign_reference(ForeignItemId.TRIAL_DONE, FixturePlanId.EXPERIMENT), True),
        (
            foreign_reference(
                ForeignItemId.TRIAL_NOT_STARTED, FixturePlanId.EXPERIMENT
            ),
            False,
        ),
        (foreign_reference(ForeignItemId.READY), False),
        (whole_plan_reference(FixturePlanId.OTHER), False),
        (foreign_reference(ForeignItemId.ABSENT), False),
    ],
)
def test_a_dependency_names_an_experiment_only_when_its_target_is_marked_one(
    text: str, names_experiment: bool
):
    """
    A dependency names an experiment only when its target is marked one.
    """
    resolved = PlanDirectory(directory=DatasetLocation.PLANS).resolve(
        reference=DependencyReference.from_text(text=text)
    )
    assert resolved.names_experiment is names_experiment


# %% the pull requests a plan's items name


def test_the_resolver_names_the_pull_request_of_every_item_that_has_one():
    """
    Each resolved item's pull request is named on the repository the item is opened on.
    """
    assert DependencyResolver(plan=FIRST_PLAN).pull_request_references == [
        MERGED_PULL_REQUEST,
        OPEN_PULL_REQUEST,
        ELSEWHERE_PULL_REQUEST,
    ]


def test_the_resolver_names_the_pull_request_of_every_item_of_a_plan_depended_on():
    """
    A whole-plan entry names each of that plan's items' pull requests, on its plan's
    repository.
    """
    other_manifest = PlanManifest(content=fixture_manifest(FixturePlanId.OTHER))
    resolver = DependencyResolver(
        plan=PlanDirectory(directory=DatasetLocation.PLANS).plan(
            plan_id=FixturePlanId.EXPERIMENT
        ),
        plan_directory=PlanDirectory(directory=DatasetLocation.PLANS),
    )
    resolver.resolve(dependency_identifier=whole_plan_reference(FixturePlanId.OTHER))
    assert resolver.pull_request_references == [
        PullRequestReference(
            repository=Repository.parse(text=fixture_repository(FixturePlanId.OTHER)),
            number=item.pull_request_number,
        )
        for item in other_manifest.items
        if item.pull_request_number is not None
    ]


def test_classifying_fills_in_the_pull_request_of_an_item_of_another_plan():
    """
    The item depended on holds its pull request and what GitHub answered for it, as the
    plan's own items do.
    """
    plan_directory = PlanDirectory(directory=DatasetLocation.PLANS)
    resolver = DependencyResolver(
        plan=plan_directory.plan(plan_id=FixturePlanId.EXPERIMENT),
        plan_directory=plan_directory,
    )
    dependency = resolver.resolve(
        dependency_identifier=foreign_reference(ForeignItemId.READY)
    )
    [reference] = dependency.pull_request_references
    record = PullRequestRecord(state=RestPullRequestState.OPEN)
    resolver.classify_live_states(
        live_pull_requests=LivePullRequests(
            pull_requests_by_repository={
                reference.repository: {str(reference.number): record}
            }
        )
    )
    assert dependency.item.pull_request_reference == reference
    assert dependency.item.pull_request_record is record


# %% deferred dependencies


@pytest.mark.parametrize(
    ("item_identifier", "is_deferred"),
    [
        (DeferringPlanItem.PARKED, True),
        (DeferringPlanItem.GROUNDWORK, False),
    ],
)
def test_a_dependency_is_deferred_when_the_item_it_names_is(
    item_identifier: str, is_deferred: bool
):
    """
    A dependency is deferred exactly when the item it resolves to is.
    """
    resolver = DependencyResolver(plan=DeferredDependencyPlan.DEFERRING.plan)

    assert (
        resolver.resolve(dependency_identifier=item_identifier).is_deferred
        is is_deferred
    )


def test_an_unresolved_dependency_is_not_deferred():
    """
    An entry naming no item names no deferred item either.
    """
    assert (
        UnresolvedDependency(
            reference=ItemReference(item_identifier=ForeignItemId.ABSENT)
        ).is_deferred
        is False
    )


# %% a whole plan once an item landed

DEFERRED_ITEM = manifest_item("a", status=ItemStatus.DEFERRED.value)
"""
An item its plan put off.
"""


@pytest.mark.parametrize(
    ("items", "landed_item_count", "is_ready"),
    [
        pytest.param([], 0, False, id="never held an item"),
        pytest.param([], 1, True, id="its one item landed before"),
        pytest.param([DEFERRED_ITEM], 0, False, id="wholly deferred"),
        pytest.param([DEFERRED_ITEM], 1, True, id="deferred after one landed"),
    ],
)
def test_a_plan_without_an_item_left_to_deliver_is_ready_only_after_one_landed(
    items: list[dict[str, Any]], landed_item_count: int, is_ready: bool
):
    """
    No landing of another plan's item changes what such a plan delivered.
    """
    plan = Plan.from_mapping(
        data=minimal_plan(items=items, landed_item_count=landed_item_count)
    )
    dependency = PlanDependency(reference=PlanReference(plan_id=plan.id), plan=plan)
    landed = ItemReference(
        item_identifier=ForeignItemId.NOT_STARTED, plan_id=FixturePlanId.OTHER
    )
    assert dependency.is_ready_once_landed(landed=landed) is is_ready


# %% references into another repository's notes - parsing


def test_dependency_reference_reads_an_item_of_another_repositorys_plan():
    """
    ``<owner>/<name>:<plan-id>/<item-id>`` names one item of another repository's notes.
    """
    reference = item_in_other_repository(ForeignItemId.READY)
    assert DependencyReference.from_text(text=reference.text) == reference
    assert reference.names_another_repository is True


def test_dependency_reference_reads_every_item_of_another_repositorys_plan():
    """
    ``<owner>/<name>:<plan-id>`` names every item of a plan there.
    """
    reference = plan_in_other_repository()
    assert DependencyReference.from_text(text=reference.text) == reference


def test_a_whole_plan_of_another_repository_is_written_without_every_item():
    """
    A whole plan of another repository is written by its id alone.
    """
    reference = plan_in_other_repository()
    assert reference.text == (
        f"{NotesRepository.OTHER}{DependencyReference.repository_separator}"
        f"{FixturePlanId.EXPERIMENT}"
    )


@pytest.mark.parametrize(
    "text",
    [
        f"not-a-repository{DependencyReference.repository_separator}"
        f"{foreign_reference(ForeignItemId.READY)}",
        f"{NotesRepository.OTHER}{DependencyReference.repository_separator}",
        f"{NotesRepository.OTHER}{DependencyReference.repository_separator}"
        f"{FixturePlanId.OTHER}{DependencyReference.separator}",
    ],
)
def test_dependency_reference_into_another_repository_is_malformed(text: str):
    """
    A missing plan or item, or a repository that is no ``owner/name``, is malformed.
    """
    assert DependencyReference.from_text(text=text).is_well_formed is False


def test_a_reference_into_another_repository_keeps_its_plan_in_any_manifest():
    """
    A plan of the same id in another repository is never written as a bare id.
    """
    reference = item_in_other_repository(ForeignItemId.READY)
    assert reference.written_in(plan_id=FixturePlanId.OTHER) == reference


# %% references into another repository's notes - resolving


def test_plan_directory_resolves_an_item_in_another_repositorys_notes(
    tmp_path: Path,
):
    """
    An item of another repository's notes is read live off its notes branch.
    """
    publish_fixture_plans(tmp_path / "remotes")
    directory = plans_reading_other_repositories(
        tmp_path / "remotes", tmp_path / "scratch"
    )
    reference = item_in_other_repository(ForeignItemId.READY)
    resolved = directory.resolve(reference=reference)
    assert resolved == ItemDependency(
        reference=reference,
        item=resolved.plan.items_by_identifier[ForeignItemId.READY],
        plan=resolved.plan,
    )
    assert resolved.plan.id == FixturePlanId.OTHER


def test_a_whole_plan_of_another_repository_leads_on_to_its_items_there(
    tmp_path: Path,
):
    """
    Each item of the plan depended on is named with its plan and its repository.
    """
    publish_fixture_plans(tmp_path / "remotes")
    directory = plans_reading_other_repositories(
        tmp_path / "remotes", tmp_path / "scratch"
    )
    resolved = directory.resolve(reference=plan_in_other_repository())
    assert resolved.onward_references == [
        item_in_other_repository(
            item[ManifestKey.IDENTIFIER.key], FixturePlanId.EXPERIMENT
        )
        for item in fixture_manifest(FixturePlanId.EXPERIMENT)[ManifestKey.ITEMS.key]
    ]


def test_an_item_in_another_repository_depends_on_onward_within_its_notes(
    tmp_path: Path,
):
    """
    Foreign-depending-back's bare ``test-plan/a`` names a plan of the notes it is
    written in, which are the other repository's.
    """
    publish_fixture_plans(tmp_path / "remotes")
    directory = plans_reading_other_repositories(
        tmp_path / "remotes", tmp_path / "scratch"
    )
    resolved = directory.resolve(
        reference=item_in_other_repository(ForeignItemId.DEPENDING_BACK)
    )
    assert resolved.onward_references == [
        item_in_other_repository("a", PLAN_UNDER_TEST_ID)
    ]


def test_notes_that_cannot_be_read_leave_a_dependency_unverified(tmp_path: Path):
    """
    Notes the fetch cannot read leave the dependency unverified, and never ready.
    """
    directory = plans_reading_other_repositories(
        tmp_path / "remotes", tmp_path / "scratch"
    )
    reference = item_in_other_repository(
        ForeignItemId.DONE, notes_repository=NotesRepository.UNREADABLE
    )
    resolved = directory.resolve(reference=reference)
    assert resolved == UnverifiedDependency(reference=reference)
    assert resolved.is_ready_to_unblock_dependents() is False
    assert resolved.live_state is LiveState.REPOSITORY_UNREADABLE


def test_another_repository_is_unverified_where_none_can_be_read():
    """
    Plans that read no other repository leave every reference into one unverified.
    """
    reference = item_in_other_repository(ForeignItemId.DONE)
    assert PlanDirectory(directory=DatasetLocation.PLANS).resolve(
        reference=reference
    ) == UnverifiedDependency(reference=reference)


def test_an_unknown_item_in_readable_notes_is_unresolved(tmp_path: Path):
    """
    An item that readable notes do not hold resolves to nothing.
    """
    publish_fixture_plans(tmp_path / "remotes")
    directory = plans_reading_other_repositories(
        tmp_path / "remotes", tmp_path / "scratch"
    )
    reference = item_in_other_repository(ForeignItemId.ABSENT)
    assert directory.resolve(reference=reference) == UnresolvedDependency(
        reference=reference
    )


def test_a_reference_naming_these_notes_resolves_here(tmp_path: Path):
    """
    A reference naming the directory's own repository is resolved without a fetch.
    """
    directory = plans_reading_other_repositories(
        tmp_path / "remotes", tmp_path / "scratch"
    )
    resolved = directory.resolve(
        reference=item_in_other_repository(
            ForeignItemId.READY, notes_repository=NotesRepository.THIS
        )
    )
    assert resolved.reference == ItemReference(
        item_identifier=ForeignItemId.READY, plan_id=FixturePlanId.OTHER
    )
    assert directory.plans_by_repository == {}


def test_a_reference_naming_these_notes_in_other_case_resolves_here(tmp_path: Path):
    """
    GitHub names a repository regardless of case, so neither does a reference.
    """
    directory = plans_reading_other_repositories(
        tmp_path / "remotes", tmp_path / "scratch"
    )
    resolved = directory.resolve(
        reference=DependencyReference.from_text(
            text=f"{NotesRepository.THIS.upper()}"
            f"{DependencyReference.repository_separator}"
            f"{foreign_reference(ForeignItemId.READY)}"
        )
    )
    assert resolved.plan.id == FixturePlanId.OTHER
    assert directory.plans_by_repository == {}


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
def test_a_temporary_clone_works_in_its_own_repository(
    fork_checkout: ForkCheckout, tmp_path: Path, start: GitStart
):
    """
    Another repository's plans are read whatever git's environment names.
    """
    publish_fixture_plans(tmp_path / "remotes")
    checkout = add_linked_worktree(checkout=fork_checkout.project_root, branch="linked")
    before = CheckoutState.read(checkout=checkout)
    reference = item_in_other_repository(ForeignItemId.READY)

    with start.start_this_process(checkout=checkout):
        resolved = plans_reading_other_repositories(
            tmp_path / "remotes", tmp_path / "scratch"
        ).resolve(reference=reference)

    assert resolved == ItemDependency(
        reference=reference,
        item=resolved.plan.items_by_identifier[ForeignItemId.READY],
        plan=resolved.plan,
    )
    assert CheckoutState.read(checkout=checkout) == before
