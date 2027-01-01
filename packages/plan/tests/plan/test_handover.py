"""
Tests for basstler.plan.handover and its command: handing plans over from one personal-
notes branch and taking them on in another.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.locations import FileSuffix
from basstler.plan.dependencies import DependencyReference, ItemReference, PlanReference
from basstler.plan.exceptions import (
    HandoverPlanCycleError,
    PlanOutsideHandoverError,
)
from basstler.plan.handover import HandoverGuide, HandoverPlan, PlanHandover
from basstler.plan.locations import PlanHandoverLocation
from basstler.plan.model import (
    ExternalDependency,
    HandoverRecord,
    ManifestKey,
    PlanManifest,
)
from basstler.plan.repository_rules import RepositoryRules

from basstler_testing.plan.handover import (
    plan_named,
    RECEIVERS_FORK,
    HandedOverPlan,
)

NOT_TEXT = b"\x00\xff\xfe\x80"
"""
What a file that holds no text may hold.
"""


def left_out_upstream(handover: PlanHandover) -> dict[str, PlanManifest]:
    """
    :param handover: The dataset's handover.
    :return: The upstream plan, left out of a handover of the downstream one.
    """
    return {
        HandedOverPlan.UPSTREAM: plan_named(handover, HandedOverPlan.UPSTREAM).manifest
    }


# %% which plans go together


def test_a_plan_is_handed_over_only_with_the_plans_it_depends_on(
    dataset_handover: PlanHandover,
):
    """
    A plan depending on an item of a plan left out could never resolve it after an
    import.
    """
    with pytest.raises(PlanOutsideHandoverError):
        PlanHandover(
            plans=(plan_named(dataset_handover, HandedOverPlan.DOWNSTREAM),),
            progress_notes={},
            repository_rules=RepositoryRules(),
        )


def test_a_plan_detached_from_the_plans_it_depends_on_records_them_as_external(
    dataset_handover: PlanHandover,
):
    """
    Each dependency on a left-out plan moves from ``depends_on`` to
    ``external_dependencies``, and the others stay where they are.
    """
    downstream = plan_named(dataset_handover, HandedOverPlan.DOWNSTREAM)

    left_out = left_out_upstream(dataset_handover)

    detached = downstream.detached_from_plans(left_out_plans=left_out)

    assert [
        (item.dependencies, item.external_dependencies)
        for item in detached.manifest.items
    ] == [
        (
            [
                entry
                for entry in item.dependencies
                if DependencyReference.from_text(text=entry).plan_id
                != HandedOverPlan.UPSTREAM
            ],
            [
                ExternalDependency.from_item(
                    plan=left_out[reference.plan_id],
                    item=left_out[reference.plan_id].item_named(
                        identifier=reference.item_identifier
                    ),
                )
                for entry in item.dependencies
                for reference in [DependencyReference.from_text(text=entry)]
                if reference.plan_id == HandedOverPlan.UPSTREAM
            ],
        )
        for item in downstream.manifest.items
    ]
    assert any(item.external_dependencies for item in detached.manifest.items)


def downstream_depending_on_all_of_upstream(handover: PlanHandover) -> HandoverPlan:
    """
    :param handover: The dataset's handover.
    :return: The downstream plan, its first item depending on every upstream item.
    """
    downstream = plan_named(handover, HandedOverPlan.DOWNSTREAM)
    first, *rest = downstream.manifest.items
    whole_upstream = PlanReference(plan_id=HandedOverPlan.UPSTREAM).text
    return HandoverPlan(
        manifest=PlanManifest(
            content={
                **downstream.manifest.content,
                ManifestKey.ITEMS.key: [
                    {**first.content, ManifestKey.DEPENDS_ON.key: [whole_upstream]},
                    *(item.content for item in rest),
                ],
            }
        ),
        roadmap_text=downstream.roadmap_text,
    )


def test_a_plan_detached_from_a_plan_it_depends_on_as_a_whole_records_every_item(
    dataset_handover: PlanHandover,
):
    """
    A dependency on every item of a left-out plan becomes one external dependency per
    item that plan holds.
    """
    left_out = left_out_upstream(dataset_handover)
    upstream = left_out[HandedOverPlan.UPSTREAM]

    detached = downstream_depending_on_all_of_upstream(
        dataset_handover
    ).detached_from_plans(left_out_plans=left_out)

    first = detached.manifest.items[0]
    assert (first.dependencies, first.external_dependencies) == (
        [],
        [
            ExternalDependency.from_item(plan=upstream, item=item)
            for item in upstream.items
        ],
    )


def test_a_dependency_on_every_item_of_another_plan_links_that_plans_section(
    dataset_handover: PlanHandover,
):
    """
    A dependency on every item of another plan links that plans section.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM)
    downstream = plan_named(dataset_handover, HandedOverPlan.DOWNSTREAM)

    assert (
        downstream.dependency_anchor(
            reference_text=PlanReference(plan_id=upstream.identifier).text
        )
        == upstream.anchor
    )


def test_a_detached_plan_is_handed_over_without_the_plans_it_depended_on(
    dataset_handover: PlanHandover,
):
    """
    With its dependencies recorded as external, nothing in the plan names a left-out
    plan any more, so it is handed over alone.
    """
    detached = plan_named(
        dataset_handover, HandedOverPlan.DOWNSTREAM
    ).detached_from_plans(left_out_plans=left_out_upstream(dataset_handover))

    handover = PlanHandover(
        plans=(detached,), progress_notes={}, repository_rules=RepositoryRules()
    )

    assert handover.plans == (detached,)


def test_a_guide_names_the_external_dependencies_of_an_item(
    dataset_handover: PlanHandover,
):
    """
    The receiver reads which work an item stacked on that was not handed over, what it
    was, and what to do with it.
    """
    detached = plan_named(
        dataset_handover, HandedOverPlan.DOWNSTREAM
    ).detached_from_plans(left_out_plans=left_out_upstream(dataset_handover))
    handover = PlanHandover(
        plans=(detached,), progress_notes={}, repository_rules=RepositoryRules()
    )

    guide = HandoverGuide(handover=handover).render()

    external = [
        entry
        for item in detached.manifest.items
        for entry in item.external_dependencies
    ]
    assert external
    assert ExternalDependency.guidance in guide
    assert all(
        text in guide
        for entry in external
        for text in (
            entry.reference,
            entry.title,
            entry.plan_description,
            entry.notes or entry.title,
        )
    )


def test_plans_depending_on_each_other_in_a_cycle_are_refused(
    dataset_handover: PlanHandover,
):
    """
    No plan of a cycle can be saved before the plan it names, so the handover is
    refused.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM)
    downstream = plan_named(dataset_handover, HandedOverPlan.DOWNSTREAM)
    first, *rest = upstream.manifest.items
    depending_back = {
        **first.content,
        ManifestKey.DEPENDS_ON.key: [
            ItemReference(
                item_identifier=downstream.manifest.items[0].identifier,
                plan_id=downstream.identifier,
            ).text
        ],
    }
    cyclic_upstream = HandoverPlan(
        manifest=PlanManifest(
            content={
                **upstream.manifest.content,
                ManifestKey.ITEMS.key: [
                    depending_back,
                    *(item.content for item in rest),
                ],
            }
        ),
        roadmap_text=upstream.roadmap_text,
    )

    with pytest.raises(HandoverPlanCycleError):
        PlanHandover(
            plans=(cyclic_upstream, downstream),
            progress_notes={},
            repository_rules=RepositoryRules(),
        )


def test_plans_are_saved_after_the_plans_they_depend_on(
    dataset_handover: PlanHandover,
):
    """
    A plan is saved after the plan it depends on, so its cross-plan dependency resolves.
    """
    assert [plan.identifier for plan in dataset_handover.plans_in_saving_order] == [
        HandedOverPlan.UPSTREAM,
        HandedOverPlan.DOWNSTREAM,
    ]


# %% what a plan carries


def test_a_handed_over_plan_names_no_session_and_keeps_everything_else(
    dataset_handover: PlanHandover,
):
    """
    Only the person who ran a session can open it, so the handover drops it alone.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM)

    assert [item.content for item in upstream.without_sessions().manifest.items] == [
        {
            key: value
            for key, value in item.content.items()
            if key != ManifestKey.SESSION.key
        }
        for item in upstream.manifest.items
    ]


def test_a_handed_over_plan_carries_no_handover_record_and_keeps_everything_else(
    dataset_handover: PlanHandover,
):
    """
    The record marks the sender's copy alone, so the receiver's copy stays theirs to
    rank.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM)
    recorded = HandoverPlan(
        manifest=PlanManifest(
            content={
                **upstream.manifest.content,
                ManifestKey.HANDED_OVER.key: HandoverRecord(
                    receiver_login="receiver"
                ).manifest_entry,
            }
        ),
        roadmap_text=upstream.roadmap_text,
    )

    assert recorded.without_handover_record() == upstream


def test_a_dependency_on_another_plans_item_links_that_items_section(
    dataset_handover: PlanHandover,
):
    """
    The guide links a cross-plan dependency to the section of the item it names.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM)
    downstream = plan_named(dataset_handover, HandedOverPlan.DOWNSTREAM)
    (dependency,) = downstream.manifest.items[0].dependencies

    assert downstream.item_anchor(reference_text=dependency) == upstream.item_anchor(
        reference_text=DependencyReference.from_text(text=dependency).item_identifier
    )


# %% the directory and its guide


def test_a_written_handover_reads_back_as_it_was_written(
    dataset_handover: PlanHandover, tmp_path: Path
):
    """
    Writing a handover and reading it back loses nothing.
    """
    dataset_handover.write(directory=tmp_path)

    assert PlanHandover.from_directory(directory=tmp_path) == dataset_handover


def test_files_a_file_manager_left_in_a_written_handover_are_not_read(
    dataset_handover: PlanHandover, tmp_path: Path
):
    """
    A file no handover holds changes nothing, wherever it lies and whatever is in it.
    """
    dataset_handover.write(directory=tmp_path)
    plans = tmp_path / PlanHandoverLocation.PLANS
    progress = tmp_path / PlanHandoverLocation.PULL_REQUEST_PROGRESS
    for left_file in (
        tmp_path / ".DS_Store",
        plans / ".DS_Store",
        plans / HandedOverPlan.UPSTREAM / ".DS_Store",
        progress / ".DS_Store",
        progress / f"._note{FileSuffix.MARKDOWN}",
    ):
        left_file.write_bytes(NOT_TEXT)

    assert PlanHandover.from_directory(directory=tmp_path) == dataset_handover


def test_every_file_of_a_written_handover_that_is_not_text_is_reported(
    dataset_handover: PlanHandover, tmp_path: Path
):
    """
    A broken file the handover does hold is never passed over.
    """
    for number, path in enumerate(dataset_handover.files):
        directory = tmp_path / f"{number}"
        dataset_handover.write(directory=directory)
        (directory / path).write_bytes(NOT_TEXT)

        with pytest.raises(UnicodeDecodeError):
            PlanHandover.from_directory(directory=directory)


def test_the_guide_gives_every_item_a_section_and_links_its_pull_request(
    dataset_handover: PlanHandover,
):
    """
    Every item has a section to link to, with its pull request where it has one.
    """
    guide = HandoverGuide(handover=dataset_handover).render()

    for plan in dataset_handover.plans:
        for item in plan.manifest.items:
            assert (
                f'<a id="{plan.item_anchor(reference_text=item.identifier)}"></a>'
                in guide
            )
            if item.pull_request_number is not None:
                assert (
                    plan.manifest.repository_of(item=item).pull_request_url(
                        number=item.pull_request_number
                    )
                    in guide
                )


# %% exporting


# %% importing


# %% removing handed-over plans


# %% moving onto the receiver's repository


def test_a_plan_moved_to_another_repository_keeps_its_started_items_where_their_work_is(
    dataset_handover: PlanHandover,
):
    """
    Started items stay on their repository, the others follow the new default, and the
    tracking issue, a number on the old default, is dropped; an import first reopens the
    underway items' pull requests on the receiver's repository.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM)

    moved = upstream.moved_to_repository(repository=RECEIVERS_FORK).manifest

    assert moved.default_repository == RECEIVERS_FORK
    assert [moved.repository_of(item=item) for item in moved.items] == [
        upstream.manifest.default_repository
        if item.branch or item.pull_request_number is not None
        else RECEIVERS_FORK
        for item in upstream.manifest.items
    ]
    assert ManifestKey.TRACKING_ISSUE.key not in moved.content


def test_a_plan_already_on_the_receivers_repository_is_not_moved(
    dataset_handover: PlanHandover,
):
    """
    A receiver pushing to the sender's repository takes the plan over unchanged.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM)

    assert (
        upstream.moved_to_repository(repository=upstream.manifest.default_repository)
        == upstream
    )
