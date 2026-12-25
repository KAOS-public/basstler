"""
Tests for setting an item's recorded fields.
"""

from __future__ import annotations

import dataclasses
from pathlib import PurePosixPath

import pytest
import yaml

from basstler.plan.item_bootstrap.documents import PlanDocuments, ProjectCheckout
from basstler.plan.item_bootstrap.exceptions import (
    PlanNotWrittenError,
    PlanSaveRefusedError,
    UnknownItemError,
    UnknownPlanError,
)
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.model import (
    ItemStatus,
    JudgedField,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)
from basstler.plan.work_classification import WorkKind

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.manifest_builders import ANOTHER_SOURCE, ITEM_SOURCE
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.plan.concurrent_edits import (
    FIRST_ITEM,
    blocked,
    deferred,
    read_version,
    set_item_fields,
    without_item,
)
from .bootstrap_scenario import (
    CONFLICT_REASON,
    EXISTING_ITEM,
    LITERALLY_NOTED_ITEM,
    NEW_BRANCH,
    NEW_ITEM,
    PLAN_IDENTIFIER,
    PLAN_MANIFEST,
    PLAN_ROADMAP,
    SECOND_ITEM,
    SESSION_URL,
    entry_wrapping_across,
    item_named,
    published_items,
    published_plan,
    record_request,
    update_request,
)

SHARED_IDENTIFIER = "experiment"
"""
The id of the wave, track and item in :attr:`DatasetLocation.SHARED_IDENTIFIER_PLAN`.
"""

# %% updating an item's recorded fields


def test_writing_a_note_replaces_the_folded_block_rather_than_its_first_line(
    bootstrap_repository: ScratchRepository,
):
    """
    Writing a note replaces the folded block rather than its first line.
    """
    update_request(values_by_key={ManifestKey.NOTES: "What this run found."}).update(
        project_root=bootstrap_repository.project_root
    )

    assert published_items(bootstrap_repository)[EXISTING_ITEM][
        ManifestKey.NOTES.key
    ] == ("What this run found.\n")


# %% marking judgements stale


def stale_judgements_of(repository: ScratchRepository) -> list[str] | None:
    """
    :param repository: The scratch repository whose notes remote to read.
    :return: The judged fields the existing item marks stale, ``None`` when it marks none.
    """
    return published_items(repository)[EXISTING_ITEM].get(
        ManifestKey.STALE_JUDGEMENTS.key
    )


def test_rewriting_a_note_marks_the_difficulty_and_the_kind_stale(
    bootstrap_repository: ScratchRepository,
):
    """
    A rewritten note can change what the item is, so its difficulty and kind await a
    judgement again.
    """
    update_request(values_by_key={ManifestKey.NOTES: "A narrower scope."}).update(
        project_root=bootstrap_repository.project_root
    )

    assert stale_judgements_of(bootstrap_repository) == [
        field.value.key for field in JudgedField
    ]


def test_rewriting_a_note_with_a_difficulty_marks_only_the_kind_stale(
    bootstrap_repository: ScratchRepository,
):
    """
    A difficulty set beside the rewritten note was judged against it.
    """
    update_request(
        values_by_key={
            ManifestKey.NOTES: "A narrower scope.",
            ManifestKey.DIFFICULTY: ItemDifficulty.MECHANICAL.value,
        }
    ).update(project_root=bootstrap_repository.project_root)

    assert stale_judgements_of(bootstrap_repository) == [JudgedField.KIND.value.key]


def test_judging_every_stale_field_again_removes_the_mark(
    bootstrap_repository: ScratchRepository,
):
    """
    Setting the difficulty and then the kind after a rewritten note leaves nothing
    stale.
    """
    update_request(values_by_key={ManifestKey.NOTES: "A narrower scope."}).update(
        project_root=bootstrap_repository.project_root
    )
    update_request(
        values_by_key={ManifestKey.DIFFICULTY: ItemDifficulty.MECHANICAL.value}
    ).update(project_root=bootstrap_repository.project_root)
    update_request(values_by_key={ManifestKey.KIND: WorkKind.MAINTENANCE.value}).update(
        project_root=bootstrap_repository.project_root
    )

    assert stale_judgements_of(bootstrap_repository) is None


def test_appending_to_a_note_marks_nothing_stale(
    bootstrap_repository: ScratchRepository,
):
    """
    An added paragraph details the item without changing what it is.
    """
    update_request(notes_to_append="A detail.\n").update(
        project_root=bootstrap_repository.project_root
    )

    assert stale_judgements_of(bootstrap_repository) is None


def test_appending_to_a_note_keeps_the_recorded_paragraphs_apart(
    bootstrap_repository: ScratchRepository,
):
    """
    The recorded note comes back with one newline between paragraphs where the file a
    caller writes uses a blank line, so appending must restore the blank lines or the
    whole note collapses into a single paragraph.
    """
    update_request(
        values_by_key={ManifestKey.NOTES: "The first.\n\nThe second."}
    ).update(project_root=bootstrap_repository.project_root)

    update_request(notes_to_append="The third.\n").update(
        project_root=bootstrap_repository.project_root
    )

    assert published_items(bootstrap_repository)[EXISTING_ITEM][
        ManifestKey.NOTES.key
    ] == ("The first.\nThe second.\nThe third.\n")


def test_appending_to_a_literal_note_keeps_its_wrapped_lines_within_their_paragraph(
    indentless_plan_repository: ScratchRepository,
):
    """
    A literal block reads a hard-wrapped line back as a newline and a paragraph break as
    a blank line, the opposite of a folded one, so taking every newline for a paragraph
    break splits each wrapped line into a paragraph of its own.
    """
    update_request(
        item_identifier=LITERALLY_NOTED_ITEM, notes_to_append="The third.\n"
    ).update(project_root=indentless_plan_repository.project_root)

    assert published_items(indentless_plan_repository)[LITERALLY_NOTED_ITEM][
        ManifestKey.NOTES.key
    ] == (
        "The first paragraph, which its author wrapped by hand.\n"
        "The second paragraph.\n"
        "The third.\n"
    )


def test_appending_to_an_item_carrying_no_note_records_only_the_addition(
    bootstrap_repository: ScratchRepository,
):
    """
    Appending to an item carrying no note records only the addition.
    """
    update_request(
        item_identifier=SECOND_ITEM, notes_to_append="The only paragraph.\n"
    ).update(project_root=bootstrap_repository.project_root)

    assert (
        published_items(bootstrap_repository)[SECOND_ITEM][ManifestKey.NOTES.key]
        == "The only paragraph.\n"
    )


def test_writing_a_note_leaves_the_other_items_byte_identical(
    bootstrap_repository: ScratchRepository,
):
    """
    Writing a note leaves the other items byte identical.
    """
    update_request(values_by_key={ManifestKey.NOTES: "What this run found."}).update(
        project_root=bootstrap_repository.project_root
    )

    published = published_plan(bootstrap_repository)[PlanDocument.MANIFEST]
    opener = ManifestKey.IDENTIFIER.render(value=SECOND_ITEM, opening_the_item=True)
    assert (
        published[published.index(opener) :]
        == PLAN_MANIFEST[PLAN_MANIFEST.index(opener) :]
    )


def test_writing_blockers_renders_them_as_a_sequence(
    bootstrap_repository: ScratchRepository,
):
    """
    Writing blockers renders them as a sequence.
    """
    blockers = [
        "A short one.",
        "A blocker long enough that it has to fold over more than a single line of "
        "the manifest, which is what the sequence rendering has to get right.",
    ]
    update_request(values_by_key={ManifestKey.BLOCKERS: blockers}).update(
        project_root=bootstrap_repository.project_root
    )

    assert (
        published_items(bootstrap_repository)[EXISTING_ITEM][ManifestKey.BLOCKERS.key]
        == blockers
    )


@pytest.mark.parametrize(
    "unbreakable",
    [
        "claude/workflow-unification-setup-jgvs53",
        "https://example.invalid/a/single/path/segment/long/enough/that/it/cannot/fit/"
        "on/one/body/line/of/the/manifest/at/all",
    ],
    ids=["hyphenated-branch", "url-longer-than-a-line"],
)
def test_a_folded_entry_parses_back_as_the_text_it_was_given(
    bootstrap_repository: ScratchRepository, unbreakable: str
):
    """
    A line break inside a folded scalar comes back as a space, so wrapping is only
    lossless while it happens between words.
    """
    blocker = entry_wrapping_across(unbreakable)

    update_request(values_by_key={ManifestKey.BLOCKERS: [blocker]}).update(
        project_root=bootstrap_repository.project_root
    )

    assert published_items(bootstrap_repository)[EXISTING_ITEM][
        ManifestKey.BLOCKERS.key
    ] == [blocker]


def test_added_sources_read_back_as_the_sources_given(
    bootstrap_repository: ScratchRepository,
):
    """
    Added sources read back as the sources given.
    """
    sources = [ITEM_SOURCE, ANOTHER_SOURCE]

    update_request(sources_to_add=sources).update(
        project_root=bootstrap_repository.project_root
    )

    item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
    assert item.sources == sources


def test_adding_sources_keeps_the_sources_the_item_had(
    bootstrap_repository: ScratchRepository,
):
    """
    Adding sources keeps the sources the item had.
    """
    update_request(sources_to_add=[ITEM_SOURCE]).update(
        project_root=bootstrap_repository.project_root
    )

    update_request(sources_to_add=[ANOTHER_SOURCE]).update(
        project_root=bootstrap_repository.project_root
    )

    item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
    assert item.sources == [ITEM_SOURCE, ANOTHER_SOURCE]


def test_adding_a_source_at_a_recorded_address_replaces_that_source(
    bootstrap_repository: ScratchRepository,
):
    """
    Adding a source at a recorded address replaces that source.
    """
    retitled = dataclasses.replace(ITEM_SOURCE, title="The same page, retitled")
    update_request(sources_to_add=[ITEM_SOURCE, ANOTHER_SOURCE]).update(
        project_root=bootstrap_repository.project_root
    )

    update_request(sources_to_add=[retitled]).update(
        project_root=bootstrap_repository.project_root
    )

    item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
    assert item.sources == [retitled, ANOTHER_SOURCE]


def test_an_update_adding_no_sources_leaves_the_manifest_without_them(
    bootstrap_repository: ScratchRepository,
):
    """
    An update adding no sources leaves the manifest without them.
    """
    update_request(values_by_key={ManifestKey.STATUS: ItemStatus.BLOCKED.value}).update(
        project_root=bootstrap_repository.project_root
    )

    assert (
        ManifestKey.SOURCES.key
        not in published_items(bootstrap_repository)[EXISTING_ITEM]
    )


def test_an_emptied_sequence_is_written_as_a_list_rather_than_as_nothing(
    bootstrap_repository: ScratchRepository,
):
    """
    A bare ``blockers:`` parses as null, not as an empty list.
    """
    update_request(values_by_key={ManifestKey.BLOCKERS: ["Something."]}).update(
        project_root=bootstrap_repository.project_root
    )

    update_request(values_by_key={ManifestKey.BLOCKERS: []}).update(
        project_root=bootstrap_repository.project_root
    )

    assert (
        published_items(bootstrap_repository)[EXISTING_ITEM][ManifestKey.BLOCKERS.key]
        == []
    )


def test_updating_sets_every_plain_field_it_is_given(
    bootstrap_repository: ScratchRepository,
):
    """
    Updating sets every plain field it is given.
    """
    update_request(
        values_by_key={
            ManifestKey.STATUS: ItemStatus.BLOCKED,
            ManifestKey.BRANCH: NEW_BRANCH,
            ManifestKey.PULL_REQUEST_NUMBER: 57,
            ManifestKey.SESSION: SESSION_URL,
        }
    ).update(project_root=bootstrap_repository.project_root)

    item = published_items(bootstrap_repository)[EXISTING_ITEM]
    assert item[ManifestKey.STATUS.key] == ItemStatus.BLOCKED
    assert item[ManifestKey.BRANCH.key] == NEW_BRANCH
    assert PlanItem(content=item).pull_request_number == 57
    assert item[ManifestKey.SESSION.key] == SESSION_URL


def test_updating_leaves_the_roadmap_untouched(bootstrap_repository: ScratchRepository):
    """
    Updating leaves the roadmap untouched.
    """
    update_request(values_by_key={ManifestKey.STATUS: ItemStatus.BLOCKED}).update(
        project_root=bootstrap_repository.project_root
    )

    assert published_plan(bootstrap_repository)[PlanDocument.ROADMAP] == PLAN_ROADMAP


def test_updating_an_unknown_item_is_refused(bootstrap_repository: ScratchRepository):
    """
    Updating an unknown item is refused.
    """
    with pytest.raises(UnknownItemError):
        update_request(
            item_identifier=NEW_ITEM,
            values_by_key={ManifestKey.STATUS: ItemStatus.BLOCKED},
        ).update(project_root=bootstrap_repository.project_root)

    assert published_plan(bootstrap_repository)[PlanDocument.MANIFEST] == PLAN_MANIFEST


def test_a_written_note_reports_how_many_paragraphs_it_became(
    bootstrap_repository: ScratchRepository,
):
    """
    A file's paragraphs are whatever its blank lines say they are, so a caller who meant
    several and wrote none can only find out from the report.
    """
    report = update_request(
        values_by_key={ManifestKey.NOTES: "One.\n\nTwo.\n\nThree."}
    ).update(project_root=bootstrap_repository.project_root)

    assert report.note_paragraphs == 3


def test_an_addition_wrapped_without_blank_lines_counts_as_the_one_paragraph_it_is(
    bootstrap_repository: ScratchRepository,
):
    """
    The fixture item already carries a note, so an addition meant as two paragraphs and
    written as one leaves two, not three.
    """
    report = update_request(
        notes_to_append="Meant as two paragraphs\nbut wrapped without a blank line."
    ).update(project_root=bootstrap_repository.project_root)

    assert report.note_paragraphs == 2


def test_a_write_that_sets_no_note_reports_no_paragraph_count(
    bootstrap_repository: ScratchRepository,
):
    """
    A write that sets no note reports no paragraph count.
    """
    report = update_request(
        values_by_key={ManifestKey.STATUS: ItemStatus.BLOCKED}
    ).update(project_root=bootstrap_repository.project_root)

    assert report.note_paragraphs is None


def test_a_save_the_notes_branch_does_not_carry_is_refused(
    bootstrap_repository: ScratchRepository,
):
    """
    A save the notes branch does not carry is refused.
    """
    documents = PlanDocuments.load(
        plan_identifier=PLAN_IDENTIFIER, project_root=bootstrap_repository.project_root
    )

    with pytest.raises(PlanNotWrittenError) as refusal:
        documents.confirm_written(
            written={
                PlanDocument.MANIFEST: PLAN_MANIFEST,
                PlanDocument.ROADMAP: "a roadmap that was never saved\n",
            },
            project_root=bootstrap_repository.project_root,
        )

    assert refusal.value.documents == (PlanDocument.ROADMAP,)


def test_a_save_keeps_an_edit_another_writer_made_after_the_plan_was_read(
    bootstrap_repository: ScratchRepository,
):
    """
    A save keeps an edit another writer made after the plan was read.
    """
    documents = PlanDocuments.load(
        plan_identifier=PLAN_IDENTIFIER, project_root=bootstrap_repository.project_root
    )
    latest = deferred(read_version(), SECOND_ITEM)
    bootstrap_repository.update_notes_branch_file(
        relative_path=PlanDocument.MANIFEST.path_within_notes_branch(
            plan_identifier=PLAN_IDENTIFIER
        ),
        content=latest.manifest_text,
    )
    session = blocked(read_version(), FIRST_ITEM)

    documents.save(
        manifest_text=session.manifest_text,
        roadmap_text=session.roadmap_text,
        project_root=bootstrap_repository.project_root,
    )

    assert PlanDocuments.load(
        plan_identifier=PLAN_IDENTIFIER, project_root=bootstrap_repository.project_root
    ).version == blocked(latest, FIRST_ITEM)


def test_finishing_an_item_saves_the_plan_without_it(
    bootstrap_repository: ScratchRepository,
):
    """
    Finishing an item saves the plan without it.
    """
    update_request(values_by_key={ManifestKey.STATUS: ItemStatus.DONE.value}).update(
        project_root=bootstrap_repository.project_root
    )

    assert EXISTING_ITEM not in published_items(bootstrap_repository)


def test_finishing_an_item_reports_no_blocker_count(
    bootstrap_repository: ScratchRepository,
):
    """
    The save removes an item that landed, so no saved entry holds blockers to count.
    """
    report = update_request(
        values_by_key={
            ManifestKey.STATUS: ItemStatus.DONE.value,
            ManifestKey.BLOCKERS: [CONFLICT_REASON],
        }
    ).update(project_root=bootstrap_repository.project_root)

    assert EXISTING_ITEM not in published_items(bootstrap_repository)
    assert report.blocker_count is None


def test_finishing_an_item_keeps_an_edit_another_writer_made_to_its_dependent(
    bootstrap_repository: ScratchRepository,
):
    """
    The save drops the finished item from its dependent's dependencies, which is not
    taken for an edit of the session's that the other writer's edit replaced.
    """
    manifest_path = PlanDocument.MANIFEST.path_within_notes_branch(
        plan_identifier=PLAN_IDENTIFIER
    )
    read = set_item_fields(
        read_version(), SECOND_ITEM, {ManifestKey.DEPENDS_ON: [EXISTING_ITEM]}
    )
    bootstrap_repository.update_notes_branch_file(
        relative_path=manifest_path, content=read.manifest_text
    )
    documents = PlanDocuments.load(
        plan_identifier=PLAN_IDENTIFIER, project_root=bootstrap_repository.project_root
    )
    bootstrap_repository.update_notes_branch_file(
        relative_path=manifest_path, content=deferred(read, SECOND_ITEM).manifest_text
    )

    documents.save(
        manifest_text=set_item_fields(
            read, EXISTING_ITEM, {ManifestKey.STATUS: ItemStatus.DONE}
        ).manifest_text,
        roadmap_text=documents.roadmap_text,
        project_root=bootstrap_repository.project_root,
    )

    assert published_items(bootstrap_repository) == {
        SECOND_ITEM: {
            **item_named(PLAN_MANIFEST, SECOND_ITEM),
            ManifestKey.STATUS.key: ItemStatus.DEFERRED,
        }
    }


def test_finishing_the_last_item_removes_the_plan(
    bootstrap_repository: ScratchRepository,
):
    """
    Finishing a plan's last item succeeds, and the plan is gone from the notes branch.
    """
    for item_identifier in (SECOND_ITEM, EXISTING_ITEM):
        update_request(
            item_identifier=item_identifier,
            values_by_key={ManifestKey.STATUS: ItemStatus.DONE.value},
        ).update(project_root=bootstrap_repository.project_root)

    with pytest.raises(UnknownPlanError):
        PlanDocuments.load(
            plan_identifier=PLAN_IDENTIFIER,
            project_root=bootstrap_repository.project_root,
        )


def test_finishing_an_item_whose_dependent_has_just_merged_removes_the_plan(
    repository_with_a_merged_dependent: ScratchRepository,
):
    """
    Finishing the item another, just merged, item depends on succeeds, and the plan is
    gone with both of them.
    """
    update_request(values_by_key={ManifestKey.STATUS: ItemStatus.DONE.value}).update(
        project_root=repository_with_a_merged_dependent.project_root
    )

    with pytest.raises(UnknownPlanError):
        PlanDocuments.load(
            plan_identifier=PLAN_IDENTIFIER,
            project_root=repository_with_a_merged_dependent.project_root,
        )


@pytest.fixture
def repository_with_one_item_left(
    bootstrap_repository: ScratchRepository,
) -> ScratchRepository:
    """
    :return: A scratch repository whose plan has only :data:`EXISTING_ITEM` left.
    """
    update_request(
        item_identifier=SECOND_ITEM,
        values_by_key={ManifestKey.STATUS: ItemStatus.DONE.value},
    ).update(project_root=bootstrap_repository.project_root)
    return bootstrap_repository


def test_a_roadmap_entry_recorded_with_the_last_finished_item_is_refused(
    repository_with_one_item_left: ScratchRepository,
):
    """
    The save removes the plan and the roadmap entry with it, which is reported.
    """
    with pytest.raises(PlanNotWrittenError) as refusal:
        record_request(
            repository_with_one_item_left,
            status=ItemStatus.DONE,
            roadmap_entry="A rule for whoever works on this next.",
        ).record(project_root=repository_with_one_item_left.project_root)

    assert refusal.value.documents == (PlanDocument.ROADMAP,)


def test_a_title_changed_with_the_last_finished_item_is_refused(
    repository_with_one_item_left: ScratchRepository,
):
    """
    The save removes the plan and its new title with it, which is reported.
    """
    documents = PlanDocuments.load(
        plan_identifier=PLAN_IDENTIFIER,
        project_root=repository_with_one_item_left.project_root,
    )
    finished = PlanManifest(content=documents.manifest).mark_items_done(
        identifiers={EXISTING_ITEM}
    )
    retitled = PlanManifest(
        content={**finished.content, ManifestKey.TITLE.key: "A plan with a new title"}
    )

    with pytest.raises(PlanNotWrittenError) as refusal:
        documents.save(
            manifest_text=retitled.text,
            roadmap_text=documents.roadmap_text,
            project_root=repository_with_one_item_left.project_root,
        )

    assert refusal.value.documents == (PlanDocument.MANIFEST,)


def test_the_last_finished_item_leaves_a_plan_another_writer_has_just_edited(
    repository_with_one_item_left: ScratchRepository,
):
    """
    Removing the plan would delete what the other writer saved since this session read
    it, so nothing is saved.
    """
    project_root = repository_with_one_item_left.project_root
    documents = PlanDocuments.load(
        plan_identifier=PLAN_IDENTIFIER, project_root=project_root
    )
    edited_path = PlanDocument.ROADMAP.path_within_notes_branch(
        plan_identifier=PLAN_IDENTIFIER
    )
    edited_text = f"{PLAN_ROADMAP}- A rule the other writer added."
    repository_with_one_item_left.update_notes_branch_file(
        relative_path=edited_path, content=f"{edited_text}\n"
    )

    with pytest.raises(PlanSaveRefusedError):
        documents.save(
            manifest_text=PlanManifest(content=documents.manifest)
            .mark_items_done(identifiers={EXISTING_ITEM})
            .text,
            roadmap_text=documents.roadmap_text,
            project_root=project_root,
        )

    ProjectCheckout(project_root=project_root).fetch_notes_branch()
    assert (
        ProjectCheckout(project_root=project_root).notes_branch.text_of(
            path=PurePosixPath(edited_path)
        )
        == edited_text
    )


# %% a plan that is not on the notes branch


def test_a_save_whose_plan_is_missing_from_the_notes_branch_is_refused(
    bootstrap_repository: ScratchRepository,
):
    """
    A plan that still has an item to do and is not on the notes branch was not saved.
    """
    documents = PlanDocuments(
        plan_identifier="a-plan-never-saved",
        manifest_text=without_item(read_version(), SECOND_ITEM).manifest_text,
        roadmap_text=PLAN_ROADMAP,
        read_at=bootstrap_repository.git.commit_at(reference="HEAD"),
    )

    with pytest.raises(PlanNotWrittenError) as refusal:
        documents.confirm_written(
            written={
                PlanDocument.MANIFEST: PLAN_MANIFEST,
                PlanDocument.ROADMAP: PLAN_ROADMAP,
            },
            project_root=bootstrap_repository.project_root,
        )

    assert refusal.value.documents == (PlanDocument.MANIFEST,)


def test_an_edit_of_a_plan_missing_from_the_notes_branch_is_refused(
    bootstrap_repository: ScratchRepository,
):
    """
    A plan that vanished with an item the session edited and did not finish was not
    saved.
    """
    documents = PlanDocuments(
        plan_identifier="a-plan-never-saved",
        manifest_text=PLAN_MANIFEST,
        roadmap_text=PLAN_ROADMAP,
        read_at=bootstrap_repository.git.commit_at(reference="HEAD"),
    )

    with pytest.raises(PlanNotWrittenError):
        documents.confirm_written(
            written={
                PlanDocument.MANIFEST: deferred(
                    read_version(), EXISTING_ITEM
                ).manifest_text,
                PlanDocument.ROADMAP: PLAN_ROADMAP,
            },
            project_root=bootstrap_repository.project_root,
        )


# %% an item sharing its id with a wave and a track


def test_updating_an_item_sharing_its_id_with_a_wave_and_a_track_leaves_them_untouched(
    shared_identifier_plan_repository: ScratchRepository,
):
    """
    Updating an item sharing its id with a wave and a track leaves them untouched.
    """
    update_request(
        item_identifier=SHARED_IDENTIFIER,
        values_by_key={ManifestKey.STATUS: ItemStatus.BLOCKED},
    ).update(project_root=shared_identifier_plan_repository.project_root)

    published = yaml.safe_load(
        published_plan(shared_identifier_plan_repository)[PlanDocument.MANIFEST]
    )
    expected = yaml.safe_load(
        DatasetLocation.SHARED_IDENTIFIER_PLAN.read_text(encoding="utf-8")
    )
    expected[ManifestKey.ITEMS.key][0][ManifestKey.STATUS.key] = ItemStatus.BLOCKED
    assert published == expected
