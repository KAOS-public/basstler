"""
Tests for what changed in a plan between two of its versions.
"""

from __future__ import annotations

from basstler.old_and_new import OldAndNew
from basstler.plan.change import PartChange, PartChangeKind, PlanChange
from basstler.plan.merge import ItemPart, RoadmapPart
from basstler.plan.model import ItemStatus, ManifestKey

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan.concurrent_edits import (
    FIRST_ITEM,
    read_version,
    add_new_item,
    set_item_fields,
    set_roadmap,
    without_item,
)

# %% which parts changed, and how


def test_an_unchanged_plan_has_no_part_changes():
    """
    An unchanged plan has no part changes.
    """
    assert (
        PlanChange.between(
            versions=OldAndNew(old=read_version(), new=read_version())
        ).parts
        == ()
    )


def test_an_edited_item_names_the_fields_that_changed():
    """
    An edited item names the fields that changed.
    """
    edited = set_item_fields(
        read_version(),
        FIRST_ITEM,
        {ManifestKey.STATUS: ItemStatus.BLOCKED, ManifestKey.NOTES: "New notes."},
    )

    change = PlanChange.between(versions=OldAndNew(old=read_version(), new=edited))

    assert change.parts == (
        PartChange(
            part=ItemPart(item_identifier=FIRST_ITEM),
            kind=PartChangeKind.CHANGED,
            changed_fields=(ManifestKey.STATUS.key, ManifestKey.NOTES.key),
        ),
    )


def test_an_added_item_is_added_without_fields():
    """
    An added item is added without fields.
    """
    added = add_new_item(read_version())
    (new_item,) = set(added.items_by_identifier) - set(
        read_version().items_by_identifier
    )

    change = PlanChange.between(versions=OldAndNew(old=read_version(), new=added))

    assert change.parts == (
        PartChange(part=ItemPart(item_identifier=new_item), kind=PartChangeKind.ADDED),
    )


def test_a_removed_item_is_removed():
    """
    A removed item is removed.
    """
    change = PlanChange.between(
        versions=OldAndNew(
            old=read_version(), new=without_item(read_version(), FIRST_ITEM)
        )
    )

    assert change.parts == (
        PartChange(
            part=ItemPart(item_identifier=FIRST_ITEM), kind=PartChangeKind.REMOVED
        ),
    )


def test_a_rewritten_roadmap_is_changed():
    """
    A rewritten roadmap is changed.
    """
    rewritten = set_roadmap(read_version(), DatasetLocation.ROADMAP_WITH_SESSION_RULE)

    change = PlanChange.between(versions=OldAndNew(old=read_version(), new=rewritten))

    assert change.parts == (
        PartChange(part=RoadmapPart(), kind=PartChangeKind.CHANGED),
    )


# %% the change as a post lists it


def test_each_part_change_is_one_line_naming_its_kind_part_and_fields():
    """
    Each part change is one line naming its kind part and fields.
    """
    part_change = PartChange(
        part=ItemPart(item_identifier=FIRST_ITEM),
        kind=PartChangeKind.CHANGED,
        changed_fields=(ManifestKey.STATUS.key, ManifestKey.NOTES.key),
    )

    assert part_change.markdown == (
        f"- {PartChangeKind.CHANGED} {ItemPart(item_identifier=FIRST_ITEM).description}: "
        f"`{ManifestKey.STATUS.key}`, `{ManifestKey.NOTES.key}`"
    )


def test_a_plan_change_lists_one_line_per_part():
    """
    A plan change lists one line per part.
    """
    removed = PartChange(
        part=ItemPart(item_identifier=FIRST_ITEM), kind=PartChangeKind.REMOVED
    )
    roadmap = PartChange(part=RoadmapPart(), kind=PartChangeKind.CHANGED)

    assert PlanChange(parts=(removed, roadmap)).markdown == (
        f"{removed.markdown}\n{roadmap.markdown}"
    )
