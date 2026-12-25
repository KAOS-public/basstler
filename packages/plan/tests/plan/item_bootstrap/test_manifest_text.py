"""
Tests for setting an item's fields where the item nests keys of the same names.
"""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from basstler.plan.item_bootstrap.exceptions import ItemInBracketsError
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


@pytest.mark.parametrize(
    "written_items", ["items: []", "items: [ ]", "items:", "items: null"]
)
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
    assert extended.endswith("\n# Nothing follows the items.\n")


@pytest.mark.parametrize("empty_id", ["id:", "id: null", 'id: ""'])
def test_an_item_with_an_empty_id_is_found_by_its_branch(empty_id: str):
    """
    An id left empty names nothing, as an id that is not there does.
    """
    manifest_text = (
        TextFile(path=DatasetLocation.PLAN_ITEM_OPENINGS)
        .read()
        .replace(
            "branch: work/on-its-branch",
            f"{empty_id}\n    branch: work/on-its-branch",
        )
    )
    manifest = ManifestText.from_text(manifest_text=manifest_text)

    start, _ = manifest.locate_item_block(
        plan_identifier="plan-of-item-openings", item_identifier="work/on-its-branch"
    )

    assert manifest.lines[start] == '  - title: "It is named by its branch"'


# %% comments below a value


@pytest.mark.parametrize(
    ("manifest_key", "value"),
    [
        (ManifestKey.TITLE, "Another title"),
        (ManifestKey.DEPENDS_ON, []),
        (ManifestKey.DEPENDS_ON, ["another-item", 'A "quoted" entry']),
        (ManifestKey.STATUS, "in progress"),
        (ManifestKey.NOTES, "Another note.\n"),
    ],
    ids=["title", "no-dependencies", "dependencies", "status", "notes"],
)
def test_a_comment_below_a_value_stays_when_the_value_is_set(
    manifest_key: ManifestKey, value: Any
):
    """
    A comment indented deeper than its field is neither lost nor read as part of the new
    value.
    """
    manifest_text = TextFile(path=DatasetLocation.PLAN_ITEM_COMMENTS).read()
    commented_item, another_item = items_of(manifest_text=manifest_text)

    patched = ManifestText.from_text(manifest_text=manifest_text).set_item_fields(
        plan_identifier="plan-of-commented-items",
        item_identifier="commented-item",
        values_by_key={manifest_key: value},
    )

    assert items_of(manifest_text=patched) == [
        {**commented_item, manifest_key.key: value},
        another_item,
    ]
    assert [
        comment for comment in comments_of(manifest_text=patched) if "below" in comment
    ] == [
        " below the title",
        " below the dependencies",
        " below the status",
        " below the notes",
    ]


def items_of(*, manifest_text: str) -> list[dict[str, Any]]:
    """:return: The content of every item of the manifest, in order."""
    return yaml.safe_load(manifest_text)[ManifestKey.ITEMS.key]


def test_text_opening_as_a_comment_goes_with_the_note_it_is_part_of():
    """
    A line of a note that opens as a comment does is the note's text, so a new note
    replaces it.
    """
    manifest_text = TextFile(path=DatasetLocation.PLAN_ITEM_COMMENTS).read()

    patched = ManifestText.from_text(manifest_text=manifest_text).set_item_fields(
        plan_identifier="plan-of-commented-items",
        item_identifier="another-item",
        values_by_key={ManifestKey.NOTES: "Another note.\n"},
    )

    assert " the first command" not in comments_of(manifest_text=patched)


def test_the_comments_of_a_manifest_leave_out_text_opening_as_one():
    """
    Neither ``# and yet part of the title"`` nor ``# the first command`` in a note is
    one.
    """
    manifest_text = TextFile(path=DatasetLocation.PLAN_ITEM_COMMENTS).read()

    assert ManifestText.from_text(manifest_text=manifest_text).comments == (
        "# below the title",
        "# below the dependencies",
        "# below the status",
        "# below the notes",
    )


def test_a_comment_is_found_in_every_place_it_can_stand():
    """
    Text of a value is no comment, wherever its number sign stands.
    """
    manifest_text = TextFile(path=DatasetLocation.PLAN_COMMENT_PLACES).read()

    assert ManifestText.from_text(manifest_text=manifest_text).comments == (
        "# after a directive",
        "# above the document",
        "# after the document's start",
        "# after a number",
        "# after a quoted value",
        "# after a value holding a number sign",
        "# after a folding sign",
        "# below a block value",
        "# after a block sign with its indentation",
        "# after a key",
        "# after a dash",
        "# between two entries",
        "# inside braces",
        "# after braces",
        "# inside brackets",
        "# after an entry in brackets",
        "# on a line of its own in brackets",
        "# after an anchor",
        "# after a tag",
        "# after a value over two lines",
        "# after a sign with nothing below it",
        "# after the document's end",
        "# at the end of the file",
    )


# %% items written in brackets


def in_brackets(*, manifest_text: str) -> str:
    """:return: The manifest, with its list of items in brackets too."""
    return manifest_text.replace("items:\n  - {", "items:\n  [{") + "  ]\n"


@pytest.mark.parametrize("list_is_in_brackets", [False, True])
def test_setting_a_field_of_an_item_in_braces_is_refused(list_is_in_brackets: bool):
    """
    The item is there, so it is not reported as unknown.
    """
    manifest_text = TextFile(path=DatasetLocation.PLAN_ITEMS_IN_BRACKETS).read()
    if list_is_in_brackets:
        manifest_text = in_brackets(manifest_text=manifest_text)

    with pytest.raises(ItemInBracketsError) as refusal:
        ManifestText.from_text(manifest_text=manifest_text).set_item_fields(
            plan_identifier="plan-of-items-in-brackets",
            item_identifier="braced-item",
            values_by_key={ManifestKey.STATUS: "in progress"},
        )

    assert "braced-item" in manifest_text.split("\n")[refusal.value.line_number - 1]


def test_adding_an_item_to_items_in_brackets_is_refused():
    """
    The new item cannot stand among them, and would land in the section after them.
    """
    manifest_text = in_brackets(
        manifest_text=TextFile(path=DatasetLocation.PLAN_ITEMS_IN_BRACKETS).read()
    )

    with pytest.raises(ItemInBracketsError):
        ManifestText.from_text(manifest_text=manifest_text).add_item(block=ITEM_BLOCK)


def test_an_item_is_added_below_one_in_braces():
    """
    Only the one item stands in braces, so another is added below it.
    """
    manifest_text = TextFile(path=DatasetLocation.PLAN_ITEMS_IN_BRACKETS).read()

    extended = ManifestText.from_text(manifest_text=manifest_text).add_item(
        block=ITEM_BLOCK
    )

    assert items_of(manifest_text=extended) == [
        *items_of(manifest_text=manifest_text),
        {ManifestKey.IDENTIFIER.key: "first-item"},
    ]


# %% items that are no list


@pytest.mark.parametrize(
    "written_items", ["items:\n  first-item: null", "items: first-item"]
)
def test_adding_an_item_to_items_that_are_no_list_is_refused(written_items: str):
    """
    The new item does not take the place of what stands there.
    """
    manifest_text = (
        TextFile(path=DatasetLocation.PLAN_WITHOUT_ITEMS)
        .read()
        .replace("items: []", written_items)
    )

    with pytest.raises(ItemInBracketsError):
        ManifestText.from_text(manifest_text=manifest_text).add_item(block=ITEM_BLOCK)


# %% keys the plan schema does not name


def test_a_field_is_added_beside_a_note_nested_in_an_unknown_key():
    """
    A ``notes:`` nested in a key the schema does not name is not where the item's own
    fields end, nor is a comment on the item's first line where they stand.
    """
    manifest_text = TextFile(path=DatasetLocation.PLAN_WITH_UNKNOWN_KEY).read()
    (item,) = items_of(manifest_text=manifest_text)

    patched = ManifestText.from_text(manifest_text=manifest_text).set_item_fields(
        plan_identifier="plan-with-an-unknown-key",
        item_identifier="extended-item",
        values_by_key={ManifestKey.SESSION: "https://claude.ai/code/session"},
    )

    assert items_of(manifest_text=patched) == [
        {**item, ManifestKey.SESSION.key: "https://claude.ai/code/session"}
    ]
