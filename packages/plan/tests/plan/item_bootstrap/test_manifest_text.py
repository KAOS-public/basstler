"""
Tests for setting an item's fields where the item nests keys of the same names.
"""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.vocabulary import BlockScalarStyle
from basstler.plan.model import ManifestKey, PlanItem, PlanManifest
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% fields an item lacks, but what it depends on outside its plan has


@pytest.fixture
def manifest_text() -> str:
    """:return: A plan whose one item has no notes and no branch of its own."""
    return TextFile(path=DatasetLocation.PLAN_WITH_EXTERNAL_DEPENDENCIES).read()


def only_item(*, manifest_text: str) -> PlanItem:
    """:return: The one item the manifest reads as."""
    (item,) = PlanManifest(content=yaml.safe_load(manifest_text)).items
    return item


@pytest.mark.parametrize(
    ("manifest_key", "value"),
    [(ManifestKey.NOTES, "Our own note.\n"), (ManifestKey.BRANCH, "receiver/work")],
    ids=["notes", "branch"],
)
def test_setting_a_field_keeps_the_one_an_external_dependency_has(
    manifest_text: str, manifest_key: ManifestKey, value: Any
):
    """
    Setting a field the item lacks adds it, and leaves its external dependency's alone.
    """
    item = only_item(manifest_text=manifest_text)

    patched = ManifestText.from_text(manifest_text=manifest_text).set_item_fields(
        plan_identifier="received-plan",
        item_identifier=item.identifier,
        values_by_key={manifest_key: value},
    )

    assert only_item(manifest_text=patched).content == {
        **item.content,
        manifest_key.key: value,
    }


def test_an_item_without_notes_is_not_given_the_style_of_an_external_dependency_s(
    manifest_text: str,
):
    """
    An external dependency's notes are written ``|``; the item's own would be ``>``.
    """
    assert (
        ManifestText.from_text(manifest_text=manifest_text).block_scalar_style(
            plan_identifier="received-plan",
            item_identifier=only_item(manifest_text=manifest_text).identifier,
            manifest_key=ManifestKey.NOTES,
        )
        is BlockScalarStyle.FOLDED
    )


# %% prose that reads like a field


def test_setting_a_field_keeps_prose_that_reads_like_it(manifest_text: str):
    """
    A line of the item's notes opening with a key's name is prose, not the field.
    """
    identifier = only_item(manifest_text=manifest_text).identifier
    noted = ManifestText.from_text(manifest_text=manifest_text).set_item_fields(
        plan_identifier="received-plan",
        item_identifier=identifier,
        values_by_key={ManifestKey.NOTES: "First.\n\nsession: ask the sender."},
    )

    patched = ManifestText.from_text(manifest_text=noted).set_item_fields(
        plan_identifier="received-plan",
        item_identifier=identifier,
        values_by_key={ManifestKey.SESSION: "https://claude.ai/code/session"},
    )

    assert (
        only_item(manifest_text=patched).content[ManifestKey.NOTES.key]
        == only_item(manifest_text=noted).content[ManifestKey.NOTES.key]
    )


# %% a plan without items


ITEM_BLOCK = ManifestKey.IDENTIFIER.render(value="first-item", opening_the_item=True)
"""
A rendered block of one item, which holds its id alone.
"""


@pytest.mark.parametrize("written_items", ["items: []", "items: [ ]", "items:"])
def test_the_first_item_is_added_in_place_of_no_items(written_items: str):
    """
    The plan reads as before with that one item, whatever section follows its items, and
    keeps the comment beside them.
    """
    manifest_text = (
        TextFile(path=DatasetLocation.PLAN_WITHOUT_ITEMS)
        .read()
        .replace("items: []", written_items)
    )

    extended = ManifestText.from_text(manifest_text=manifest_text).add_item(
        block=ITEM_BLOCK
    )

    assert yaml.safe_load(extended) == {
        **yaml.safe_load(manifest_text),
        ManifestKey.ITEMS.key: yaml.safe_load(ITEM_BLOCK),
    }
    assert "  # the first item comes next\n" in extended


# %% the ways an item can open


@pytest.mark.parametrize(
    "item_identifier",
    [
        "quoted",
        "commented",
        "titled-first",
        "noted-first",
        "work/on-its-branch",
        "beneath-its-dash",
        "far-from-its-dash",
    ],
)
def test_an_item_is_edited_however_it_opens(item_identifier: str):
    """
    Fields the item has and one it may lack are set on it alone, and every comment
    stays.
    """
    manifest_text = TextFile(path=DatasetLocation.PLAN_ITEM_OPENINGS).read()
    values_by_key = {
        ManifestKey.TITLE: "Another title",
        ManifestKey.STATUS: "in progress",
        ManifestKey.NOTES: "Another note.\n",
    }
    changed_content = {key.key: value for key, value in values_by_key.items()}

    patched = ManifestText.from_text(manifest_text=manifest_text).set_item_fields(
        plan_identifier="plan-of-item-openings",
        item_identifier=item_identifier,
        values_by_key=values_by_key,
    )

    assert [
        item.content for item in PlanManifest(content=yaml.safe_load(patched)).items
    ] == [
        {**item.content, **changed_content}
        if item.identifier == item_identifier
        else item.content
        for item in PlanManifest(content=yaml.safe_load(manifest_text)).items
    ]
    assert comments_of(manifest_text=patched) == comments_of(
        manifest_text=manifest_text
    )


def comments_of(*, manifest_text: str) -> list[str]:
    """:return: Every comment of the manifest, in order."""
    return [line.partition("#")[2] for line in manifest_text.split("\n") if "#" in line]


def test_an_item_is_added_after_the_last_one_however_that_opens():
    """
    The comment after the items stays after them.
    """
    manifest_text = TextFile(path=DatasetLocation.PLAN_ITEM_OPENINGS).read()

    extended = ManifestText.from_text(manifest_text=manifest_text).add_item(
        block=ITEM_BLOCK
    )

    assert yaml.safe_load(extended)[ManifestKey.ITEMS.key] == [
        *yaml.safe_load(manifest_text)[ManifestKey.ITEMS.key],
        {ManifestKey.IDENTIFIER.key: "first-item"},
    ]
