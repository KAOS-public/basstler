"""
Merging a session's edit of a plan onto the plan as another writer has since left it.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pytest
import yaml

from basstler.plan.exceptions import ConcurrentEditError, PlanRemovedSinceReadError
from basstler.plan.merge import (
    ItemPart,
    ManifestFieldPart,
    PlanMerge,
    PlanVersion,
    RoadmapPart,
)
from basstler.plan.model import ItemStatus, ManifestKey
from basstler.plan.validation import PlanValidator

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan.concurrent_edits import (
    FIRST_ITEM,
    SECOND_ITEM,
    blocked,
    deferred,
    read_version,
    add_new_item,
    set_item_fields,
    set_roadmap,
    version_with_items,
    without_a_name,
    without_item,
)

# %% merging the fixture plan


def merged(session: PlanVersion, latest: PlanVersion) -> PlanVersion:
    """
    :return: *session*'s edits of the fixture plan merged onto *latest*.
    """
    return PlanMerge(read=read_version(), session=session, latest=latest).merged()


def parsed_items(version: PlanVersion) -> dict[str, dict[str, Any]]:
    """
    :return: The version's items by id, as YAML reads them.
    """
    return {
        item[ManifestKey.IDENTIFIER.key]: item
        for item in yaml.safe_load(version.manifest_text)[ManifestKey.ITEMS.key]
    }


# %% edits to different items


def test_an_edit_to_another_item_survives_the_session_s_save():
    """
    An edit to another item survives the session s save.
    """
    session = blocked(read_version(), FIRST_ITEM)
    latest = deferred(read_version(), SECOND_ITEM)

    result = merged(session, latest)

    assert result.manifest_text == blocked(latest, FIRST_ITEM).manifest_text


def test_a_save_onto_an_unchanged_plan_writes_the_session_s_text():
    """
    A save onto an unchanged plan writes the session s text.
    """
    session = blocked(read_version(), FIRST_ITEM)

    assert merged(session, read_version()) == session


def test_an_untouched_session_keeps_what_the_other_writer_saved():
    """
    An untouched session keeps what the other writer saved.
    """
    latest = deferred(read_version(), SECOND_ITEM)

    assert merged(read_version(), latest) == latest


def test_an_item_the_session_added_joins_the_other_writer_s_edit():
    """
    An item the session added joins the other writer s edit.
    """
    session = add_new_item(read_version())
    latest = deferred(read_version(), SECOND_ITEM)

    result = merged(session, latest)

    assert parsed_items(result) == parsed_items(add_new_item(latest))


def test_an_item_the_other_writer_dropped_stays_dropped():
    """
    An item the other writer dropped stays dropped.
    """
    session = blocked(read_version(), FIRST_ITEM)
    latest = without_item(read_version(), SECOND_ITEM)

    result = merged(session, latest)

    assert parsed_items(result) == parsed_items(blocked(latest, FIRST_ITEM))


def test_dropping_every_item_leaves_a_manifest_that_reads_as_no_items():
    """
    Dropping every item leaves a manifest that reads as no items.
    """
    session = read_version()
    for identifier in read_version().items_by_identifier:
        session = without_item(session, identifier)

    result = merged(session, read_version())

    assert yaml.safe_load(result.manifest_text)[ManifestKey.ITEMS.key] == []


# %% sequences written flush with their keys


def flush_version() -> PlanVersion:
    """
    :return: :attr:`DatasetLocation.FLUSH_SEQUENCES_PLAN` as the session read it.
    """
    return PlanVersion(
        manifest_text=DatasetLocation.FLUSH_SEQUENCES_PLAN.read_text(encoding="utf-8"),
        roadmap_text=DatasetLocation.BOOTSTRAP_ROADMAP.read_text(encoding="utf-8"),
    )


def test_dropping_one_flush_item_keeps_the_others():
    """
    Dropping one flush item keeps the others.
    """
    session = without_item(flush_version(), FIRST_ITEM)
    latest = deferred(flush_version(), SECOND_ITEM)

    result = PlanMerge(read=flush_version(), session=session, latest=latest).merged()

    assert parsed_items(result) == parsed_items(without_item(latest, FIRST_ITEM))


def test_a_flush_plan_field_the_session_changed_is_merged_whole():
    """
    A flush plan field the session changed is merged whole.
    """
    session = PlanVersion(
        manifest_text=DatasetLocation.FLUSH_SEQUENCES_PLAN.read_text(
            encoding="utf-8"
        ).replace('name: "A track"', 'name: "A renamed track"'),
        roadmap_text=flush_version().roadmap_text,
    )
    latest = deferred(flush_version(), SECOND_ITEM)

    result = PlanMerge(read=flush_version(), session=session, latest=latest).merged()

    assert (
        yaml.safe_load(result.manifest_text)[ManifestKey.TRACKS.key]
        == yaml.safe_load(session.manifest_text)[ManifestKey.TRACKS.key]
    )


def test_a_plan_field_the_session_changed_joins_an_item_edit():
    """
    A plan field the session changed joins an item edit.
    """
    session = PlanVersion(
        manifest_text=DatasetLocation.BOOTSTRAP_PLAN.read_text(
            encoding="utf-8"
        ).replace("A plan under test", "A plan renamed by the session"),
        roadmap_text=DatasetLocation.BOOTSTRAP_ROADMAP.read_text(encoding="utf-8"),
    )
    latest = deferred(read_version(), SECOND_ITEM)

    result = merged(session, latest)

    assert yaml.safe_load(result.manifest_text) == yaml.safe_load(
        deferred(session, SECOND_ITEM).manifest_text
    )


def test_a_roadmap_edit_joins_an_item_edit():
    """
    A roadmap edit joins an item edit.
    """
    session = set_roadmap(read_version(), DatasetLocation.ROADMAP_WITH_SESSION_RULE)
    latest = deferred(read_version(), SECOND_ITEM)

    assert merged(session, latest) == set_roadmap(
        latest, DatasetLocation.ROADMAP_WITH_SESSION_RULE
    )


# %% a session that indents its lists differently from the saved plan


def rewritten_by_yaml(version: PlanVersion) -> PlanVersion:
    """
    :return: *version* with its manifest as PyYAML writes it, every list flush with its
        key.
    """
    return PlanVersion(
        manifest_text=yaml.safe_dump(
            yaml.safe_load(version.manifest_text), sort_keys=False
        ),
        roadmap_text=version.roadmap_text,
    )


def saved_onto(session: PlanVersion, saved: PlanVersion) -> PlanVersion:
    """
    :return: *session* merged onto *saved*, which nobody changed since it was read.
    """
    return PlanMerge(read=saved, session=session, latest=saved).merged()


def test_a_flush_item_is_added_to_an_indented_plan():
    """
    A flush item is added to an indented plan.
    """
    session = rewritten_by_yaml(add_new_item(read_version()))

    result = saved_onto(session, read_version())

    assert parsed_items(result) == parsed_items(session)


def test_a_flush_edit_of_an_item_joins_an_indented_plan():
    """
    A flush edit of an item joins an indented plan.
    """
    session = rewritten_by_yaml(blocked(read_version(), FIRST_ITEM))

    result = saved_onto(session, read_version())

    assert parsed_items(result) == parsed_items(session)


def test_an_indented_save_follows_a_flush_one():
    """
    An indented save follows a flush one.
    """
    only_item = without_item(read_version(), SECOND_ITEM)
    flush_edit = rewritten_by_yaml(blocked(only_item, FIRST_ITEM))
    saved = saved_onto(flush_edit, only_item)
    indented_edit = add_new_item(blocked(only_item, FIRST_ITEM))

    result = saved_onto(indented_edit, saved)

    assert parsed_items(result) == parsed_items(indented_edit)


def test_an_indented_item_is_added_to_a_flush_plan():
    """
    An indented item is added to a flush plan.
    """
    session = add_new_item(read_version())

    result = saved_onto(session, rewritten_by_yaml(read_version()))

    assert parsed_items(result) == parsed_items(session)


# %% an item sharing its id with a wave and a track


SHARED_IDENTIFIER = "experiment"
"""
The id of the wave, the track and the item in
:attr:`DatasetLocation.SHARED_IDENTIFIER_PLAN`.
"""


def test_an_item_edit_sharing_its_id_with_a_wave_and_a_track_leaves_them_untouched():
    """
    An item edit sharing its id with a wave and a track leaves them untouched.
    """
    read = PlanVersion(
        manifest_text=DatasetLocation.SHARED_IDENTIFIER_PLAN.read_text(
            encoding="utf-8"
        ),
        roadmap_text=read_version().roadmap_text,
    )
    session = set_item_fields(
        read, SHARED_IDENTIFIER, {ManifestKey.STATUS: ItemStatus.BLOCKED}
    )

    result = PlanMerge(read=read, session=session, latest=read).merged()

    assert result.manifest_text == session.manifest_text


# %% an item without an id


def version_with_an_item_without_an_id() -> PlanVersion:
    """
    :return: The fixture plan, whose second item names its branch but no id.
    """
    version = read_version()
    return dataclasses.replace(
        version,
        manifest_text=version.manifest_text.replace(
            f"{ManifestKey.IDENTIFIER.key}: {SECOND_ITEM}\n    ", ""
        ),
    )


def test_a_plan_with_an_item_without_an_id_can_be_saved_again():
    """
    A plan validation accepts takes a session's roadmap edit when it is saved.
    """
    saved = version_with_an_item_without_an_id()
    assert SECOND_ITEM not in saved.manifest_text
    PlanValidator(manifest=saved.manifest_content).validate()  # must not raise
    session = set_roadmap(saved, DatasetLocation.ROADMAP_WITH_SESSION_RULE)

    assert PlanMerge(read=saved, session=session, latest=saved).merged() == session


# %% items with an empty id, or with no name at all


@pytest.mark.parametrize(
    "name",
    [
        {ManifestKey.IDENTIFIER.key: "named-now"},
        {ManifestKey.BRANCH.key: "work/named-now"},
    ],
)
def test_a_saved_item_with_neither_id_nor_branch_can_be_given_one(name: dict[str, str]):
    """
    The item is found in the saved plan though nothing there names it.
    """
    first, second = read_version().items_by_identifier.values()
    saved = version_with_items([first, without_a_name(second)])
    session = version_with_items([first, {**without_a_name(second), **name}])

    result = PlanMerge(read=saved, session=session, latest=saved).merged()

    assert result.manifest_content == session.manifest_content


def test_a_saved_item_with_neither_id_nor_branch_can_be_removed():
    """
    The item is found in the saved plan though nothing there names it.
    """
    first, second = read_version().items_by_identifier.values()
    saved = version_with_items([first, without_a_name(second)])
    session = version_with_items([first])

    result = PlanMerge(read=saved, session=session, latest=saved).merged()

    assert result.manifest_content == session.manifest_content


@pytest.mark.parametrize("edited_position", [0, 1])
def test_an_edit_to_either_of_two_items_with_an_empty_id_is_saved(edited_position: int):
    """
    Each is known by its branch, so an edit of one is not taken for the other's.
    """
    items = [
        {**item, ManifestKey.IDENTIFIER.key: None, ManifestKey.BRANCH.key: identifier}
        for identifier, item in read_version().items_by_identifier.items()
    ]
    saved = version_with_items(items)
    items[edited_position][ManifestKey.STATUS.key] = ItemStatus.BLOCKED.value
    session = version_with_items(items)

    result = PlanMerge(read=saved, session=session, latest=saved).merged()

    assert result.manifest_content == session.manifest_content


# %% comments added since the plan was read


def add_comment(version: PlanVersion, line: str, comment: str) -> PlanVersion:
    """
    :param version: The plan to comment.
    :param line: What the line to comment holds, once in the manifest.
    :param comment: The comment.
    :return: *version* with *comment* at the end of that line.
    """
    assert version.manifest_text.count(line) == 1
    return dataclasses.replace(
        version,
        manifest_text=version.manifest_text.replace(line, f"{line}  {comment}"),
    )


def comments_added(read: PlanVersion, latest: PlanVersion) -> tuple[str, ...]:
    """
    :return: The comments a session that read *read* and changed nothing finds added in
        *latest*.
    """
    return PlanMerge(read=read, session=read, latest=latest).comments_since_read


def test_a_comment_repeating_one_the_plan_holds_is_added():
    """
    The same text a second time is a second comment.
    """
    comment = "# ask first"
    read = add_comment(read_version(), "tracking_issue: 7", comment)

    assert comments_added(
        read, add_comment(read, 'title: "A plan under test"', comment)
    ) == (comment,)


def test_a_moved_comment_is_not_added():
    """
    The latest version holds as many comments of that text as the session read.
    """
    comment = "# ask first"
    read = add_comment(read_version(), "tracking_issue: 7", comment)
    latest = add_comment(read_version(), 'title: "A plan under test"', comment)

    assert comments_added(read, latest) == ()


def test_a_comment_without_text_is_not_added():
    """
    A number sign on its own says nothing a removal could lose.
    """
    read = read_version()

    assert comments_added(read, add_comment(read, "tracking_issue: 7", "#")) == ()


def test_a_byte_order_mark_is_no_comment():
    """
    An editor that writes one before the manifest changed nothing in the plan.
    """
    read = read_version()
    latest = dataclasses.replace(read, manifest_text=f"\ufeff{read.manifest_text}")

    assert comments_added(read, latest) == ()


# %% dependencies that changed since the plan was read


@pytest.mark.parametrize(
    ("read", "latest", "is_edited"),
    [
        (["one"], [], False),
        (["one", "two"], ["two", "one"], False),
        (["one"], ["one", "three"], True),
        (["one"], ["three"], True),
    ],
)
def test_only_an_added_dependency_is_an_edit_of_an_item(
    read: list[str], latest: list[str], is_edited: bool
):
    """
    A save takes dependencies off by itself as they land, and never adds one.
    """
    read_plan, latest_plan = (
        set_item_fields(read_version(), SECOND_ITEM, {ManifestKey.DEPENDS_ON: value})
        for value in (read, latest)
    )

    edits = PlanMerge(
        read=read_plan, session=read_plan, latest=latest_plan
    ).edits_since_read

    assert edits == ((ItemPart(item_identifier=SECOND_ITEM),) if is_edited else ())


# %% items added or dropped since the plan was read


def test_an_item_added_since_the_plan_was_read_is_an_edit():
    """
    Neither the plan as read nor the session's edit of it holds the item.
    """
    read = read_version()
    latest = add_new_item(read)
    (added,) = latest.items_by_identifier.keys() - read.items_by_identifier.keys()

    edits = PlanMerge(read=read, session=read, latest=latest).edits_since_read

    assert edits == (ItemPart(item_identifier=added),)


def test_an_item_the_session_added_itself_is_no_edit():
    """
    The session's own item, saved since it read the plan, is not lost unseen.
    """
    session = add_new_item(read_version())

    edits = PlanMerge(
        read=read_version(), session=session, latest=session
    ).edits_since_read

    assert edits == ()


def test_an_item_dropped_since_the_plan_was_read_is_no_edit():
    """
    A save drops an item by itself once its work lands.
    """
    read = read_version()

    edits = PlanMerge(
        read=read, session=read, latest=without_item(read, SECOND_ITEM)
    ).edits_since_read

    assert edits == ()


# %% edits to the same part


def test_an_item_both_writers_changed_differently_is_refused():
    """
    An item both writers changed differently is refused.
    """
    session = blocked(read_version(), FIRST_ITEM)
    latest = deferred(read_version(), FIRST_ITEM)

    with pytest.raises(ConcurrentEditError) as refusal:
        merged(session, latest)

    assert refusal.value.parts == (ItemPart(item_identifier=FIRST_ITEM),)


def test_an_item_both_writers_changed_alike_is_not_a_conflict():
    """
    An item both writers changed alike is not a conflict.
    """
    session = blocked(read_version(), FIRST_ITEM)

    assert merged(session, blocked(read_version(), FIRST_ITEM)) == blocked(
        read_version(), FIRST_ITEM
    )


def test_an_item_the_session_changed_but_another_writer_dropped_is_refused():
    """
    An item the session changed but another writer dropped is refused.
    """
    session = blocked(read_version(), FIRST_ITEM)
    latest = without_item(read_version(), FIRST_ITEM)

    with pytest.raises(ConcurrentEditError) as refusal:
        merged(session, latest)

    assert refusal.value.parts == (ItemPart(item_identifier=FIRST_ITEM),)


def test_a_plan_field_both_writers_changed_differently_is_refused():
    """
    A plan field both writers changed differently is refused.
    """

    def renamed(title: str) -> PlanVersion:
        """:return: The bootstrap plan, its title changed to *title*."""
        return PlanVersion(
            manifest_text=DatasetLocation.BOOTSTRAP_PLAN.read_text(
                encoding="utf-8"
            ).replace("A plan under test", title),
            roadmap_text=DatasetLocation.BOOTSTRAP_ROADMAP.read_text(encoding="utf-8"),
        )

    with pytest.raises(ConcurrentEditError) as refusal:
        merged(renamed("The session's title"), renamed("Another writer's title"))

    assert refusal.value.parts == (ManifestFieldPart(key=ManifestKey.TITLE.key),)


def test_a_roadmap_both_writers_changed_differently_is_refused():
    """
    A roadmap both writers changed differently is refused.
    """
    session = set_roadmap(read_version(), DatasetLocation.ROADMAP_WITH_SESSION_RULE)
    latest = set_roadmap(read_version(), DatasetLocation.ROADMAP_WITH_CONCURRENT_RULE)

    with pytest.raises(ConcurrentEditError) as refusal:
        merged(session, latest)

    assert refusal.value.parts == (RoadmapPart(),)


# %% a plan that is new, or gone


def test_a_new_plan_is_saved_as_the_session_wrote_it():
    """
    A new plan is saved as the session wrote it.
    """
    session = read_version()

    result = PlanMerge(
        read=PlanVersion.absent(), session=session, latest=PlanVersion.absent()
    ).merged()

    assert result == session


def test_a_plan_removed_since_it_was_read_is_refused():
    """
    A plan removed since it was read is refused.
    """
    with pytest.raises(PlanRemovedSinceReadError):
        PlanMerge(
            read=read_version(),
            session=blocked(read_version(), FIRST_ITEM),
            latest=PlanVersion.absent(),
        ).merged()


# %% the plan's documents on disk


def test_a_version_reads_back_the_documents_it_wrote(tmp_path: Path):
    """
    A version reads back the documents it wrote.
    """
    version = blocked(read_version(), FIRST_ITEM)

    version.write(directory=tmp_path)

    assert PlanVersion.from_directory(directory=tmp_path) == version


def test_a_directory_without_the_plan_reads_as_absent(tmp_path: Path):
    """
    A directory without the plan reads as absent.
    """
    assert PlanVersion.from_directory(directory=tmp_path) == PlanVersion.absent()


# %% the count of landed items, which only the save writes


def set_landed_item_count(version: PlanVersion, count: int) -> PlanVersion:
    """
    :return: *version* recording *count* landed items, as a save writes it.
    """
    return PlanVersion(
        manifest_text=yaml.safe_dump(
            {
                **yaml.safe_load(version.manifest_text),
                ManifestKey.LANDED_ITEM_COUNT.key: count,
            },
            sort_keys=False,
        ),
        roadmap_text=version.roadmap_text,
    )


def test_the_landed_item_count_is_the_latest_writer_s_whatever_the_session_holds():
    """
    The landed item count is the latest writer s whatever the session holds.
    """
    session = set_landed_item_count(blocked(read_version(), FIRST_ITEM), 1)
    latest = set_landed_item_count(read_version(), 2)

    result = merged(session, latest)

    assert (
        yaml.safe_load(result.manifest_text)[ManifestKey.LANDED_ITEM_COUNT.key]
        == yaml.safe_load(latest.manifest_text)[ManifestKey.LANDED_ITEM_COUNT.key]
    )
