"""
Tests for recording an item in its plan.
"""

from __future__ import annotations

import pytest

from basstler.plan.dependencies import ItemReference
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.item_bootstrap.exceptions import (
    IncompleteNewItemError,
    PlanSaveRefusedError,
    UnknownPlanError,
)
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
)
from basstler.plan.work_classification import WorkKind
from basstler.plan.size_limits import (
    Roadmap,
)

from basstler_testing.manifest_builders import ITEM_SOURCE
from basstler_testing.scratch_repository import ScratchRepository
from .bootstrap_scenario import (
    EXISTING_ITEM,
    NEW_ITEM,
    PLAN_IDENTIFIER,
    PLAN_MANIFEST,
    PLAN_ROADMAP,
    SECOND_ITEM,
    an_entry_over_the_length_limit,
    manifest_line,
    published_items,
    published_plan,
    record_request,
    the_length_violation_of,
)

# %% recording an item


def test_recording_an_existing_item_sets_its_status(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording an existing item sets its status.
    """
    result = record_request(bootstrap_repository).record(
        project_root=bootstrap_repository.project_root
    )

    assert result.exit_code is PlanItemBootstrapExitCode.SUCCESS
    published = published_plan(bootstrap_repository)
    assert (
        manifest_line(ManifestKey.STATUS, ItemStatus.IN_PROGRESS.value)
        in published[PlanDocument.MANIFEST]
    )


def test_recording_leaves_every_other_manifest_line_byte_identical(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording leaves every other manifest line byte identical.
    """
    record_request(bootstrap_repository).record(
        project_root=bootstrap_repository.project_root
    )

    expected = PLAN_MANIFEST.replace(
        manifest_line(ManifestKey.STATUS, ItemStatus.NOT_STARTED.value),
        manifest_line(ManifestKey.STATUS, ItemStatus.IN_PROGRESS.value),
        1,
    )
    assert published_plan(bootstrap_repository)[PlanDocument.MANIFEST] == expected


def test_recording_an_existing_item_sets_the_title_it_is_given(
    bootstrap_repository: ScratchRepository,
):
    """
    The title is written to the item, not only when the item is new.
    """
    recorded = published_items(bootstrap_repository)[EXISTING_ITEM]
    request = record_request(bootstrap_repository, title="A corrected title")

    request.record(project_root=bootstrap_repository.project_root)

    assert published_items(bootstrap_repository)[EXISTING_ITEM] == {
        **recorded,
        ManifestKey.TITLE.key: request.title,
        ManifestKey.STATUS.key: request.status.value,
        ManifestKey.DIFFICULTY.key: request.difficulty.value,
    }


def test_recording_an_existing_item_on_a_track_the_plan_lacks_is_refused(
    bootstrap_repository: ScratchRepository,
):
    """
    A track given for an existing item is written, so a wrong one is not passed over.
    """
    request = record_request(bootstrap_repository, track="no-such-track")

    with pytest.raises(PlanSaveRefusedError) as refusal:
        request.record(project_root=bootstrap_repository.project_root)

    assert request.track in refusal.value.detail


def test_recording_appends_the_roadmap_entry_without_rewriting_the_roadmap(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording appends the roadmap entry without rewriting the roadmap.
    """
    entry = "A rule the item settled,\nwritten over two lines."
    record_request(bootstrap_repository, roadmap_entry=entry).record(
        project_root=bootstrap_repository.project_root
    )

    roadmap = published_plan(bootstrap_repository)[PlanDocument.ROADMAP]
    assert roadmap == record_request(
        bootstrap_repository, roadmap_entry=entry
    ).roadmap_after(roadmap_text=PLAN_ROADMAP)
    assert Roadmap.from_text(text=roadmap).entries[-1] == " ".join(entry.split())


def test_recording_without_a_roadmap_entry_leaves_the_roadmap_untouched(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording without a roadmap entry leaves the roadmap untouched.
    """
    record_request(bootstrap_repository).record(
        project_root=bootstrap_repository.project_root
    )

    assert published_plan(bootstrap_repository)[PlanDocument.ROADMAP] == PLAN_ROADMAP


def test_a_refused_save_carries_the_reason_the_plan_save_gave(
    bootstrap_repository: ScratchRepository,
):
    """
    A refused save carries the reason the plan save gave.
    """
    entry = an_entry_over_the_length_limit()

    with pytest.raises(PlanSaveRefusedError) as refusal:
        record_request(bootstrap_repository, roadmap_entry=entry).record(
            project_root=bootstrap_repository.project_root
        )

    assert str(the_length_violation_of(entry)) in refusal.value.detail


def test_a_refused_save_leaves_the_published_plan_untouched(
    bootstrap_repository: ScratchRepository,
):
    """
    A refused save leaves the published plan untouched.
    """
    request = record_request(
        bootstrap_repository, roadmap_entry=an_entry_over_the_length_limit()
    )

    with pytest.raises(PlanSaveRefusedError):
        request.record(project_root=bootstrap_repository.project_root)

    assert published_plan(bootstrap_repository) == {
        PlanDocument.MANIFEST: PLAN_MANIFEST,
        PlanDocument.ROADMAP: PLAN_ROADMAP,
    }


def test_recording_a_new_item_appends_it_to_the_manifest(
    bootstrap_repository: ScratchRepository,
):
    """
    A new item's block is added after the last item, in the schema's field order.
    """
    record_request(
        bootstrap_repository,
        item_identifier=NEW_ITEM,
        title="A brand new item",
        track="a-track",
        status=ItemStatus.NOT_STARTED,
        kind=WorkKind.FEATURE,
        difficulty=ItemDifficulty.ROUTINE,
    ).record(project_root=bootstrap_repository.project_root)

    manifest = published_plan(bootstrap_repository)[PlanDocument.MANIFEST]
    assert manifest.startswith(PLAN_MANIFEST)
    assert manifest.endswith(
        ManifestKey.IDENTIFIER.render(value=NEW_ITEM, opening_the_item=True)
        + manifest_line(ManifestKey.TITLE, "A brand new item")
        + manifest_line(ManifestKey.BRANCH, None)
        + manifest_line(ManifestKey.TRACK, "a-track")
        + manifest_line(ManifestKey.DEPENDS_ON, ())
        + manifest_line(ManifestKey.STATUS, ItemStatus.NOT_STARTED.value)
        + manifest_line(ManifestKey.DIFFICULTY, ItemDifficulty.ROUTINE.value)
        + manifest_line(ManifestKey.KIND, WorkKind.FEATURE.value)
    )


def test_recording_a_new_item_writes_its_difficulty(
    bootstrap_repository: ScratchRepository,
):
    """
    The difficulty a new item is recorded with is the one its entry holds.
    """
    record_request(
        bootstrap_repository,
        item_identifier=NEW_ITEM,
        title="A brand new item",
        track="a-track",
        status=ItemStatus.NOT_STARTED,
        kind=WorkKind.FEATURE,
        difficulty=ItemDifficulty.DESIGN,
    ).record(project_root=bootstrap_repository.project_root)

    manifest = published_plan(bootstrap_repository)[PlanDocument.MANIFEST]
    assert manifest.endswith(
        manifest_line(ManifestKey.STATUS, ItemStatus.NOT_STARTED.value)
        + manifest_line(ManifestKey.DIFFICULTY, ItemDifficulty.DESIGN.value)
        + manifest_line(ManifestKey.KIND, WorkKind.FEATURE.value)
    )


def test_recording_an_existing_item_sets_its_difficulty(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording an item the plan holds replaces the difficulty it had.
    """
    record_request(bootstrap_repository, difficulty=ItemDifficulty.MECHANICAL).record(
        project_root=bootstrap_repository.project_root
    )

    assert (
        manifest_line(ManifestKey.DIFFICULTY, ItemDifficulty.MECHANICAL.value)
        in published_plan(bootstrap_repository)[PlanDocument.MANIFEST]
    )


def test_recording_an_existing_item_replaces_its_dependencies(
    bootstrap_repository: ScratchRepository,
):
    """
    The dependencies an item is recorded with are the only ones its entry holds.
    """
    record_request(
        bootstrap_repository,
        depends_on=[ItemReference(item_identifier=SECOND_ITEM)],
    ).record(project_root=bootstrap_repository.project_root)
    record_request(
        bootstrap_repository,
        item_identifier=NEW_ITEM,
        title="A brand new item",
        track="a-track",
        kind=WorkKind.FEATURE,
    ).record(project_root=bootstrap_repository.project_root)
    replacement = ItemReference(item_identifier=NEW_ITEM)

    record_request(bootstrap_repository, depends_on=[replacement]).record(
        project_root=bootstrap_repository.project_root
    )

    assert published_items(bootstrap_repository)[EXISTING_ITEM][
        ManifestKey.DEPENDS_ON.key
    ] == [replacement.text]


def test_a_dependency_named_twice_is_written_and_reported_once(
    bootstrap_repository: ScratchRepository,
):
    """
    The report names the dependencies the item has afterwards, so one that was replaced
    is seen to be gone.
    """
    dependency = ItemReference(item_identifier=SECOND_ITEM)

    report = record_request(
        bootstrap_repository, depends_on=[dependency, dependency]
    ).record(project_root=bootstrap_repository.project_root)

    written = published_items(bootstrap_repository)[EXISTING_ITEM][
        ManifestKey.DEPENDS_ON.key
    ]
    assert written == [dependency.text]
    assert report.to_json()[ManifestKey.DEPENDS_ON.key] == written


def test_the_report_leaves_out_a_dependency_the_save_dropped_as_landed(
    bootstrap_repository: ScratchRepository,
):
    """
    A save drops a dependency on an item that landed, and the report names the
    dependencies the saved entry holds.
    """
    bootstrap_repository.update_notes_branch_file(
        relative_path=PlanDocument.MANIFEST.path_within_notes_branch(
            plan_identifier=PLAN_IDENTIFIER
        ),
        content=ManifestText.from_text(manifest_text=PLAN_MANIFEST).set_item_fields(
            plan_identifier=PLAN_IDENTIFIER,
            item_identifier=SECOND_ITEM,
            values_by_key={ManifestKey.STATUS: ItemStatus.DONE.value},
        ),
    )

    report = record_request(
        bootstrap_repository,
        depends_on=[ItemReference(item_identifier=SECOND_ITEM)],
    ).record(project_root=bootstrap_repository.project_root)

    saved = published_items(bootstrap_repository)[EXISTING_ITEM][
        ManifestKey.DEPENDS_ON.key
    ]
    assert saved == []
    assert report.to_json()[ManifestKey.DEPENDS_ON.key] == saved


def test_recording_an_item_as_done_reports_no_dependencies(
    bootstrap_repository: ScratchRepository,
):
    """
    The save removes an item that landed, so no saved entry holds dependencies to
    report.
    """
    report = record_request(
        bootstrap_repository,
        status=ItemStatus.DONE,
        depends_on=[ItemReference(item_identifier=SECOND_ITEM)],
    ).record(project_root=bootstrap_repository.project_root)

    assert EXISTING_ITEM not in published_items(bootstrap_repository)
    assert report.depends_on is None


def test_recording_without_dependencies_leaves_the_items_dependencies(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording an item without naming dependencies leaves the ones it has.
    """
    dependency = ItemReference(item_identifier=SECOND_ITEM)
    record_request(bootstrap_repository, depends_on=[dependency]).record(
        project_root=bootstrap_repository.project_root
    )

    record_request(bootstrap_repository).record(
        project_root=bootstrap_repository.project_root
    )

    assert published_items(bootstrap_repository)[EXISTING_ITEM][
        ManifestKey.DEPENDS_ON.key
    ] == [dependency.text]


def test_recording_a_new_item_writes_its_sources(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording a new item writes its sources.
    """
    record_request(
        bootstrap_repository,
        item_identifier=NEW_ITEM,
        title="A brand new item",
        track="a-track",
        status=ItemStatus.NOT_STARTED,
        kind=WorkKind.FEATURE,
        sources_to_add=[ITEM_SOURCE],
    ).record(project_root=bootstrap_repository.project_root)

    item = PlanItem(content=published_items(bootstrap_repository)[NEW_ITEM])
    assert item.sources == [ITEM_SOURCE]


def test_recording_an_existing_item_sets_its_sources(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording an existing item sets its sources.
    """
    record_request(bootstrap_repository, sources_to_add=[ITEM_SOURCE]).record(
        project_root=bootstrap_repository.project_root
    )

    item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
    assert item.sources == [ITEM_SOURCE]


def test_recording_without_sources_leaves_the_items_sources(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording without sources leaves the items sources.
    """
    record_request(bootstrap_repository, sources_to_add=[ITEM_SOURCE]).record(
        project_root=bootstrap_repository.project_root
    )

    record_request(bootstrap_repository).record(
        project_root=bootstrap_repository.project_root
    )

    item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
    assert item.sources == [ITEM_SOURCE]


def test_recording_a_new_item_without_a_difficulty_names_the_key_it_needs(
    bootstrap_repository: ScratchRepository,
):
    """
    A new item cannot be recorded before its difficulty is judged.
    """
    with pytest.raises(IncompleteNewItemError) as refusal:
        record_request(
            bootstrap_repository,
            item_identifier=NEW_ITEM,
            title="A brand new item",
            track="a-track",
            status=ItemStatus.NOT_STARTED,
            difficulty=None,
        ).record(project_root=bootstrap_repository.project_root)

    assert refusal.value.missing_keys == (ManifestKey.DIFFICULTY,)


def test_recording_a_new_item_without_a_title_names_the_key_it_needs(
    bootstrap_repository: ScratchRepository,
):
    """
    A new item cannot be recorded without a title.
    """
    with pytest.raises(IncompleteNewItemError) as refusal:
        record_request(
            bootstrap_repository,
            item_identifier=NEW_ITEM,
            track="a-track",
            status=ItemStatus.NOT_STARTED,
            difficulty=ItemDifficulty.ROUTINE,
        ).record(project_root=bootstrap_repository.project_root)

    assert refusal.value.missing_keys == (ManifestKey.TITLE,)


def test_recording_against_an_unknown_plan_is_refused(
    bootstrap_repository: ScratchRepository,
):
    """
    Recording against an unknown plan is refused.
    """
    with pytest.raises(UnknownPlanError) as refusal:
        record_request(bootstrap_repository, plan_identifier="no-such-plan").record(
            project_root=bootstrap_repository.project_root
        )

    assert refusal.value.plan_identifier == "no-such-plan"
