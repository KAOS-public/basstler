"""
Tests for :mod:`basstler.plan.item_bootstrap.move`: the plans of a notes checkout after
an item moved between two of them.
"""

from __future__ import annotations

import shutil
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
    ItemSharesValueError,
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
from basstler.plan.size_limits import DocumentMeasure, DocumentOverLimitError

from basstler_testing.constants.paths import DatasetLocation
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


def hand_over(
    notes_checkout: Path, plan_identifier: str, record: HandoverRecord
) -> None:
    """
    Record in the checkout that a plan was handed over.
    """
    PlanManifest(
        content={
            **manifest_of(notes_checkout, plan_identifier).content,
            ManifestKey.HANDED_OVER.key: record.manifest_entry,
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


# %% the comments of the plans


@pytest.fixture
def commented_checkout(tmp_path: Path) -> Path:
    """
    :return: A notes checkout holding :attr:`DatasetLocation.PLANS_BEFORE_A_MOVE`.
    """
    shutil.copytree(
        DatasetLocation.PLANS_BEFORE_A_MOVE, tmp_path / ProjectLocation.PLANS
    )
    return tmp_path


@pytest.fixture
def commented_move(move: ItemMove) -> ItemMove:
    """
    :return: The move that leaves :attr:`DatasetLocation.PLANS_AFTER_A_MOVE`.
    """
    return replace(
        move,
        plan_identifier="left",
        item_identifier="x",
        destination_plan_identifier="joined",
        track="new-track",
    )


@pytest.mark.parametrize("plan_identifier", ["left", "joined", "third"])
def test_every_comment_stays_with_what_it_is_about(
    commented_checkout: Path, commented_move: ItemMove, plan_identifier: str
):
    """
    The comments above and in the moved item go with it, every other one stays, and only
    the entries naming the moved item, or written in it, are written anew.
    """
    commented_move.apply(root=commented_checkout)

    assert (
        PlanVersion.from_directory(
            directory=plan_directory(commented_checkout, plan_identifier)
        ).manifest_text
        == PlanVersion.from_directory(
            directory=DatasetLocation.PLANS_AFTER_A_MOVE / plan_identifier
        ).manifest_text
    )


def test_an_item_sharing_a_value_with_another_is_refused(
    commented_checkout: Path, commented_move: ItemMove
):
    """
    A value written once and named elsewhere in the manifest cannot follow the item.
    """
    left = plan_directory(commented_checkout, commented_move.plan_identifier)
    version = PlanVersion.from_directory(directory=left)
    replace(
        version,
        manifest_text=version.manifest_text.replace(
            "track: old-track", "track: &shared old-track", 1
        ),
    ).write(directory=left)

    with pytest.raises(ItemSharesValueError) as refusal:
        commented_move.apply(root=commented_checkout)

    assert refusal.value.item_identifier == commented_move.item_identifier


# %% a move that was made already


def test_a_move_made_already_changes_nothing(notes_checkout: Path, move: ItemMove):
    """
    A push can land and its answer be lost, so the move is made again on its own result.
    """
    move.apply(root=notes_checkout)
    moved = {
        plan: manifest_of(notes_checkout, plan)
        for plan in (PLAN_IDENTIFIER, *HandedOverPlan)
    }

    move.apply(root=notes_checkout)

    assert {plan: manifest_of(notes_checkout, plan) for plan in moved} == moved


# %% the rules an unchanged part is not held to


def test_an_item_is_not_held_to_the_rules_of_a_new_one(
    notes_checkout: Path, move: ItemMove
):
    """
    The item was accepted when it was recorded, so what a save asks only of a new or
    edited item does not stop it: its difficulty, its kind and the length of its note.
    """
    [base_layer, top_layer] = manifest_of(notes_checkout, HandedOverPlan.UPSTREAM).items
    accepted_before = PlanItem(
        content={
            key: value
            for key, value in base_layer.content.items()
            if key not in (ManifestKey.DIFFICULTY.key, ManifestKey.KIND.key)
        }
        | {ManifestKey.NOTES.key: "a" * (DocumentMeasure.NOTE_LENGTH.maximum + 1)}
    )
    replace_items(notes_checkout, HandedOverPlan.UPSTREAM, [accepted_before, top_layer])

    move.apply(root=notes_checkout)

    moved = manifest_of(notes_checkout, PLAN_IDENTIFIER).item_named(
        identifier=move.item_identifier
    )
    assert moved.content == {
        **accepted_before.content,
        ManifestKey.TRACK.key: move.track,
    }


def fill_plan(notes_checkout: Path, plan_identifier: str, item_count: int) -> None:
    """
    Fill a plan of the checkout with copies of its last item, up to *item_count*.
    """
    items = manifest_of(notes_checkout, plan_identifier).items
    replace_items(
        notes_checkout,
        plan_identifier,
        [
            *items,
            *(
                PlanItem(
                    content={
                        **items[-1].content,
                        ManifestKey.IDENTIFIER.key: f"filler-{number}",
                        ManifestKey.BRANCH.key: None,
                        ManifestKey.PULL_REQUEST_NUMBER.key: None,
                    }
                )
                for number in range(item_count - len(items))
            ),
        ],
    )


@pytest.mark.parametrize(
    "unjoined_plan", [HandedOverPlan.UPSTREAM, HandedOverPlan.DOWNSTREAM]
)
def test_a_plan_the_item_does_not_join_may_be_over_a_limit(
    notes_checkout: Path, move: ItemMove, unjoined_plan: HandedOverPlan
):
    """
    The move adds nothing to the plan the item leaves nor to a third one.
    """
    fill_plan(
        notes_checkout, unjoined_plan, item_count=DocumentMeasure.ITEM_COUNT.maximum + 2
    )

    move.apply(root=notes_checkout)

    joined_items = manifest_of(notes_checkout, PLAN_IDENTIFIER).items
    assert joined_items[-1].identifier == move.item_identifier


# %% what the user is told to look after


def test_a_focus_the_item_took_from_its_plan_is_named(
    notes_checkout: Path, move: ItemMove, capsys: pytest.CaptureFixture[str]
):
    """
    An item that names no focus serves its plan's, which is another one after the move.
    """
    manifest = manifest_of(notes_checkout, HandedOverPlan.UPSTREAM)
    focus = "the-left-focus"
    PlanManifest(content={**manifest.content, ManifestKey.FOCUS.key: [focus]}).write(
        path=plan_directory(notes_checkout, HandedOverPlan.UPSTREAM)
        / PlanDocument.MANIFEST
    )

    move.apply(root=notes_checkout)

    assert focus in capsys.readouterr().err


def test_a_changed_plan_that_was_handed_over_is_named(
    notes_checkout: Path, move: ItemMove, capsys: pytest.CaptureFixture[str]
):
    """
    The receiver's own copy of a third plan still names the item where it was.
    """
    record = HandoverRecord(receiver_login="receiver")
    hand_over(notes_checkout, HandedOverPlan.DOWNSTREAM, record)

    move.apply(root=notes_checkout)

    warnings = capsys.readouterr().err
    assert HandedOverPlan.DOWNSTREAM in warnings
    assert record.receiver_login in warnings


# %% the moves it refuses


def test_the_refusal_of_a_full_plan_names_the_plan(
    notes_checkout: Path, move: ItemMove
):
    """
    A move changes several plans, so the refusal says which one is full.
    """
    fill_plan(
        notes_checkout, PLAN_IDENTIFIER, item_count=DocumentMeasure.ITEM_COUNT.maximum
    )

    with pytest.raises(DocumentOverLimitError) as refusal:
        move.apply(root=notes_checkout)

    assert refusal.value.plan_identifier == PLAN_IDENTIFIER
    assert PLAN_IDENTIFIER in str(refusal.value)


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
    hand_over(notes_checkout, handed_over_plan, record)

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
        DuplicateItemId(
            duplicate_identifiers=[move.item_identifier],
            plan_identifier=move.plan_identifier,
        )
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
