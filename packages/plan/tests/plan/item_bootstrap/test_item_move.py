"""
Tests for :mod:`basstler.plan.item_bootstrap.move`: the plans of a notes checkout after
an item moved between two of them.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from basstler.locations import ProjectLocation
from basstler.github.repository import PullRequestReference
from basstler.plan.dependencies import ItemReference, PlanReference
from basstler.plan.exceptions import (
    DuplicateItemId,
    PlanValidationError,
    UnknownTrack,
)
from basstler.plan.handover import PlanHandover
from basstler.plan.item_bootstrap.exceptions import (
    MovedItemLandedError,
    PlanHandedOverError,
    PlanLeftWithoutItemsError,
    UnknownItemError,
    UnknownPlanError,
)
from basstler.plan.item_bootstrap.move import ItemMove
from basstler.plan.merge import PlanVersion
from basstler.plan.model import (
    HandoverRecord,
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)

from basstler_testing.plan.concurrent_edits import (
    PLAN_IDENTIFIER,
    PLAN_REPOSITORY,
    read_version,
)
from basstler_testing.plan.handover import HandedOverPlan
from basstler_testing.recorded_pull_requests import MERGED, RecordedPullRequestSource

# %% the notes checkout and the move


@pytest.fixture
def notes_checkout(tmp_path: Path, dataset_handover: PlanHandover) -> Path:
    """
    :return: A notes checkout holding three plans of one repository: the two handed-over
        ones, whose items stand flush with their key, and one whose items are indented.
    """
    write_plan(tmp_path, read_version())
    for plan in dataset_handover.plans:
        write_plan(
            tmp_path,
            replace(
                plan,
                manifest=PlanManifest(
                    content={
                        **plan.manifest.content,
                        ManifestKey.DEFAULT_REPOSITORY.key: PLAN_REPOSITORY.full_name,
                    }
                ),
            ).version,
        )
    return tmp_path


@pytest.fixture
def move() -> ItemMove:
    """
    :return: The move of an item two plans depend on into the plan that depends on
        neither.
    """
    return ItemMove(
        plan_identifier=HandedOverPlan.UPSTREAM,
        item_identifier="base-layer",
        destination_plan_identifier=PLAN_IDENTIFIER,
        track="a-track",
        origin_url=PLAN_REPOSITORY.clone_url,
        notes_repository=PLAN_REPOSITORY,
        pull_request_source=RecordedPullRequestSource(),
    )


def plan_directory(notes_checkout: Path, plan_identifier: str) -> Path:
    """
    :return: Where the checkout holds that plan.
    """
    return notes_checkout / ProjectLocation.PLANS / plan_identifier


def write_plan(notes_checkout: Path, version: PlanVersion) -> None:
    """
    Write a plan into the checkout.
    """
    version.write(
        directory=plan_directory(
            notes_checkout, version.manifest_content[ManifestKey.IDENTIFIER.key]
        )
    )


def manifest_of(notes_checkout: Path, plan_identifier: str) -> PlanManifest:
    """
    :return: The plan's manifest as the checkout holds it.
    """
    return PlanManifest.from_file(
        path=plan_directory(notes_checkout, plan_identifier) / PlanDocument.MANIFEST
    )


def replace_items(
    notes_checkout: Path, plan_identifier: str, items: list[PlanItem]
) -> None:
    """
    Make *items* the only ones of a plan in the checkout.
    """
    manifest = manifest_of(notes_checkout, plan_identifier)
    PlanManifest(
        content={
            **manifest.content,
            ManifestKey.ITEMS.key: [item.content for item in items],
        }
    ).write(
        path=plan_directory(notes_checkout, plan_identifier) / PlanDocument.MANIFEST
    )


def item_depending_on(item: PlanItem, *entries: str) -> PlanItem:
    """
    :return: *item* depending on *entries* and nothing else.
    """
    return PlanItem(content={**item.content, ManifestKey.DEPENDS_ON.key: list(entries)})


# %% what the move changes


def test_an_item_joins_a_plan_indenting_its_items_differently(
    notes_checkout: Path, move: ItemMove
):
    """
    The item is read back as it was but for its track, beside the items already there.
    """
    former_items = manifest_of(notes_checkout, PLAN_IDENTIFIER).items
    moved = manifest_of(notes_checkout, HandedOverPlan.UPSTREAM).item_named(
        identifier=move.item_identifier
    )

    move.apply(root=notes_checkout)

    assert manifest_of(notes_checkout, PLAN_IDENTIFIER).items == [
        *former_items,
        PlanItem(content={**moved.content, ManifestKey.TRACK.key: move.track}),
    ]


def test_an_item_of_a_third_plan_names_the_moved_item_in_its_new_plan(
    notes_checkout: Path, move: ItemMove
):
    """
    A plan the item neither leaves nor joins names it where it is now.
    """
    move.apply(root=notes_checkout)

    [dependent] = manifest_of(notes_checkout, HandedOverPlan.DOWNSTREAM).items
    assert dependent.dependencies == [
        ItemReference(
            item_identifier=move.item_identifier, plan_id=PLAN_IDENTIFIER
        ).text
    ]


def test_a_moved_item_still_names_what_it_depends_on(
    notes_checkout: Path, move: ItemMove
):
    """
    The item names an item of the plan it left with that plan, and one of the plan it
    joined by its bare id.
    """
    [base_layer, top_layer] = manifest_of(notes_checkout, HandedOverPlan.UPSTREAM).items
    joined_item = manifest_of(notes_checkout, PLAN_IDENTIFIER).items[0]
    replace_items(
        notes_checkout,
        HandedOverPlan.UPSTREAM,
        [
            base_layer,
            item_depending_on(
                top_layer,
                base_layer.identifier,
                ItemReference(
                    item_identifier=joined_item.identifier, plan_id=PLAN_IDENTIFIER
                ).text,
            ),
        ],
    )

    replace(move, item_identifier=top_layer.identifier).apply(root=notes_checkout)

    moved = manifest_of(notes_checkout, PLAN_IDENTIFIER).item_named(
        identifier=top_layer.identifier
    )
    assert moved.dependencies == [
        ItemReference(
            item_identifier=base_layer.identifier, plan_id=HandedOverPlan.UPSTREAM
        ).text,
        joined_item.identifier,
    ]


def test_a_reference_naming_the_notes_own_repository_follows_the_moved_item(
    notes_checkout: Path, move: ItemMove
):
    """
    An entry may name the repository of the notes it is written in, which are these.
    """
    [dependent] = manifest_of(notes_checkout, HandedOverPlan.DOWNSTREAM).items
    reference = ItemReference(
        item_identifier=move.item_identifier,
        plan_id=move.plan_identifier,
        notes_repository=PLAN_REPOSITORY,
    )
    replace_items(
        notes_checkout,
        HandedOverPlan.DOWNSTREAM,
        [item_depending_on(dependent, reference.text)],
    )

    move.apply(root=notes_checkout)

    [dependent] = manifest_of(notes_checkout, HandedOverPlan.DOWNSTREAM).items
    assert dependent.dependencies == [
        ItemReference(
            item_identifier=move.item_identifier, plan_id=PLAN_IDENTIFIER
        ).text
    ]


# %% the moves it refuses


@pytest.mark.parametrize(
    "destination", [PLAN_IDENTIFIER, HandedOverPlan.DOWNSTREAM.value]
)
def test_moving_the_last_item_out_of_a_plan_is_refused(
    notes_checkout: Path, move: ItemMove, destination: str
):
    """
    A plan without items is removed, with its roadmap, which a move never asked for; the
    refusal says so also where an item depends on that whole plan.
    """
    [base_layer, _] = manifest_of(notes_checkout, HandedOverPlan.UPSTREAM).items
    replace_items(notes_checkout, HandedOverPlan.UPSTREAM, [base_layer])
    [dependent] = manifest_of(notes_checkout, HandedOverPlan.DOWNSTREAM).items
    replace_items(
        notes_checkout,
        HandedOverPlan.DOWNSTREAM,
        [
            item_depending_on(
                dependent,
                PlanReference(plan_id=HandedOverPlan.UPSTREAM).text,
                *dependent.dependencies,
            )
        ],
    )
    [track] = {
        item.content[ManifestKey.TRACK.key]
        for item in manifest_of(notes_checkout, destination).items
    }

    with pytest.raises(PlanLeftWithoutItemsError) as refusal:
        replace(move, destination_plan_identifier=destination, track=track).apply(
            root=notes_checkout
        )

    assert refusal.value.plan_identifier == move.plan_identifier


def test_leaving_a_plan_only_finished_items_is_refused(
    notes_checkout: Path, move: ItemMove
):
    """
    The save a move makes drops the finished items, so the plan would be removed too.
    """
    [base_layer, top_layer] = manifest_of(notes_checkout, HandedOverPlan.UPSTREAM).items
    finished = PlanItem(
        content={**top_layer.content, ManifestKey.STATUS.key: ItemStatus.DONE.value}
    )
    replace_items(notes_checkout, HandedOverPlan.UPSTREAM, [base_layer, finished])

    with pytest.raises(PlanLeftWithoutItemsError):
        move.apply(root=notes_checkout)


def test_an_item_whose_pull_request_merged_is_refused(
    notes_checkout: Path, move: ItemMove
):
    """
    The save a move makes drops it, so it would be in neither plan.
    """
    upstream = manifest_of(notes_checkout, HandedOverPlan.UPSTREAM)
    moved = upstream.item_named(identifier=move.item_identifier)
    pull_request = PullRequestReference(
        repository=upstream.repository_of(item=moved), number=moved.pull_request_number
    )

    with pytest.raises(MovedItemLandedError) as refusal:
        replace(
            move,
            pull_request_source=RecordedPullRequestSource(
                records={pull_request: MERGED}
            ),
        ).apply(root=notes_checkout)

    assert refusal.value.item_identifier == move.item_identifier


@pytest.mark.parametrize(
    "handed_over_plan", [HandedOverPlan.UPSTREAM, HandedOverPlan.DOWNSTREAM]
)
def test_a_move_out_of_or_into_a_handed_over_plan_is_refused(
    notes_checkout: Path, move: ItemMove, handed_over_plan: HandedOverPlan
):
    """
    Its receiver works on its items, in notes the move does not reach.
    """
    record = HandoverRecord(receiver_login="receiver")
    manifest = manifest_of(notes_checkout, handed_over_plan)
    PlanManifest(
        content={
            **manifest.content,
            ManifestKey.HANDED_OVER.key: record.manifest_entry,
        }
    ).write(
        path=plan_directory(notes_checkout, handed_over_plan) / PlanDocument.MANIFEST
    )

    with pytest.raises(PlanHandedOverError) as refusal:
        replace(
            move, destination_plan_identifier=HandedOverPlan.DOWNSTREAM, track="track-1"
        ).apply(root=notes_checkout)

    assert refusal.value.plan_identifier == handed_over_plan
    assert refusal.value.record == record


def test_a_track_the_joined_plan_lacks_is_refused(notes_checkout: Path, move: ItemMove):
    """
    The item is not put on a track its new plan does not declare.
    """
    with pytest.raises(PlanValidationError) as refusal:
        replace(move, track="another-track").apply(root=notes_checkout)

    assert [type(problem) for problem in refusal.value.problems] == [UnknownTrack]


def test_an_item_the_joined_plan_already_has_is_refused(
    notes_checkout: Path, move: ItemMove
):
    """
    An item never replaces another of the same id.
    """
    with pytest.raises(PlanValidationError) as refusal:
        replace(move, destination_plan_identifier=move.plan_identifier).apply(
            root=notes_checkout
        )

    assert refusal.value.problems == [
        DuplicateItemId(duplicate_identifiers=[move.item_identifier])
    ]


@pytest.mark.parametrize(
    "plan_field", ["plan_identifier", "destination_plan_identifier"]
)
def test_an_unknown_plan_is_refused(
    notes_checkout: Path, move: ItemMove, plan_field: str
):
    """
    Neither the plan to leave nor the plan to join may be missing.
    """
    with pytest.raises(UnknownPlanError):
        replace(move, **{plan_field: "no-such-plan"}).apply(root=notes_checkout)


def test_an_unknown_item_is_refused(notes_checkout: Path, move: ItemMove):
    """
    Only an item of the plan to leave can be moved.
    """
    with pytest.raises(UnknownItemError):
        replace(move, item_identifier="no-such-item").apply(root=notes_checkout)
