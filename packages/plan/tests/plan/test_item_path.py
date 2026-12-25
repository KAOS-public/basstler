"""
Tests for basstler.plan.item_path and its command: the unfinished steps before a plan
item, and what the path says it cannot know.
"""

from __future__ import annotations

from dataclasses import replace
from http import HTTPStatus
from pathlib import Path

import pytest

from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import PullRequestReference, Repository
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import (
    DependencyReference,
    ItemReference,
    PlanDirectory,
)
from basstler.plan.exceptions import (
    DependencyCycle,
    PlanValidationError,
    UnknownPathTargetError,
)
from basstler.plan.item_path import ItemPath, PathGapReason
from basstler.plan.item_path_command import PlanPathExitCode, show_path
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fixture_plans import FixturePlanId, ForeignItemId
from basstler_testing.github.pull_request_api import refusal
from basstler_testing.plan.other_repository_notes import (
    NotesRepository,
    item_in_other_repository,
    manifest_depending_on,
    plans_reading_other_repositories,
    publish_fixture_plans,
)
from basstler_testing.recorded_pull_requests import (
    MERGED,
    OPEN,
    RecordedPullRequestSource,
)
from basstler_testing.scratch_repository import ScratchRepository

# %% the plans and their pull requests

ASSEMBLY = PullRequestReference(
    repository=Repository.parse(text="example/delivery"), number=11
)
"""
The pull request of ``delivery-plan/assembly``.
"""

STORAGE = PullRequestReference(
    repository=Repository.parse(text="example/groundwork"), number=21
)
"""
The pull request of ``groundwork-plan/storage``.
"""

DRAFT = replace(OPEN, draft=True)
"""
A pull request GitHub reports open and in draft.
"""


def path_to(
    target: str,
    *,
    plan_directory: PlanDirectory | None = None,
    pull_requests: RecordedPullRequestSource | None = None,
) -> ItemPath:
    """
    :param target: The item, as a manifest of another plan names it.
    :param plan_directory: The plans, :attr:`DatasetLocation.ITEM_PATH_PLANS` when
        ``None``.
    :param pull_requests: The pull requests GitHub has, both of the plans' in draft when
        ``None``.
    :return: The path to the item.
    """
    return ItemPath.compute(
        target=DependencyReference.from_text(text=target),
        plan_directory=plan_directory
        or PlanDirectory(directory=DatasetLocation.ITEM_PATH_PLANS),
        pull_requests=pull_requests
        or RecordedPullRequestSource(records={ASSEMBLY: DRAFT, STORAGE: DRAFT}),
    )


def waits_by_step(path: ItemPath) -> dict[str, list[str]]:
    """
    :param path: A path.
    :return: What each unfinished step waits for, by the step, in the path's order.
    """
    return {
        step.dependency.reference.text: [
            dependency.reference.text for dependency in step.waits_for
        ]
        for step in path.unfinished_steps
    }


def gaps_by_step(path: ItemPath) -> dict[str, list[tuple[str, PathGapReason]]]:
    """
    :param path: A path.
    :return: What each step waits for that names no item, and why, by the step.
    """
    return {
        step.dependency.reference.text: [
            (gap.reference.text, PathGapReason.explaining(dependency=gap))
            for gap in step.gaps
        ]
        for step in path.steps
        if step.gaps
    }


# %% the steps


class TestStepsBeforeAnItem:
    """
    A path holds every unfinished step before the item, each after what it depends on.
    """

    def test_an_item_that_depends_on_nothing_is_its_own_path(self):
        assert waits_by_step(path_to("delivery-plan/early-work")) == {
            "delivery-plan/early-work": []
        }

    def test_steps_come_after_what_they_depend_on(self):
        """
        The path crosses into another plan, and goes on behind the step that is done.
        """
        waits = waits_by_step(path_to("delivery-plan/release"))

        assert waits == {
            "delivery-plan/early-work": [],
            "delivery-plan/assembly": [],
            "groundwork-plan/interface": [],
            "groundwork-plan/storage": ["groundwork-plan/interface"],
            "delivery-plan/release": [
                "delivery-plan/assembly",
                "groundwork-plan/storage",
            ],
        }
        steps = list(waits)
        assert all(
            steps.index(awaited) < steps.index(step)
            for step in steps
            for awaited in waits[step]
        )
        assert steps[-1] == "delivery-plan/release"

    def test_a_merged_pull_request_finishes_its_step(self):
        path = path_to(
            "groundwork-plan/storage",
            pull_requests=RecordedPullRequestSource(records={STORAGE: MERGED}),
        )

        assert waits_by_step(path) == {"groundwork-plan/interface": []}

    def test_a_step_out_of_draft_is_unfinished_but_not_waited_for(self):
        path = path_to(
            "delivery-plan/release",
            pull_requests=RecordedPullRequestSource(
                records={ASSEMBLY: DRAFT, STORAGE: OPEN}
            ),
        )

        waits = waits_by_step(path)
        assert "groundwork-plan/storage" in waits
        assert waits["delivery-plan/release"] == ["delivery-plan/assembly"]

    def test_every_item_of_a_plan_waited_for_as_a_whole_is_a_step(self):
        assert waits_by_step(path_to("delivery-plan/on-every-groundwork-item")) == {
            "groundwork-plan/interface": [],
            "groundwork-plan/storage": ["groundwork-plan/interface"],
            "delivery-plan/on-every-groundwork-item": ["groundwork-plan/*"],
        }

    def test_the_path_goes_on_in_another_repositorys_notes(self, tmp_path: Path):
        """
        The item read there depends on one of a second plan, which those notes hold too.
        """
        trial = ItemReference(
            plan_id=FixturePlanId.EXPERIMENT,
            item_identifier=ForeignItemId.TRIAL_NOT_STARTED,
        )
        publish_fixture_plans(
            tmp_path / "remotes",
            manifests={
                FixturePlanId.OTHER: manifest_depending_on(
                    FixturePlanId.OTHER, ForeignItemId.DRAFT, trial
                )
            },
        )

        path = path_to(
            "delivery-plan/on-other-notes",
            plan_directory=item_path_plans_reading(tmp_path),
        )

        draft = item_in_other_repository(ForeignItemId.DRAFT).text
        trial_there = item_in_other_repository(
            ForeignItemId.TRIAL_NOT_STARTED, FixturePlanId.EXPERIMENT
        ).text
        assert waits_by_step(path) == {
            trial_there: [],
            draft: [trial_there],
            "delivery-plan/on-other-notes": [draft],
        }
        assert path.is_complete


def item_path_plans_reading(tmp_path: Path) -> PlanDirectory:
    """
    :param tmp_path: The test's directory, whose ``remotes`` stands in for GitHub.
    :return: The plans of :attr:`DatasetLocation.ITEM_PATH_PLANS`, reading other
        repositories' notes from there.
    """
    return replace(
        plans_reading_other_repositories(tmp_path / "remotes", tmp_path / "scratch"),
        directory=DatasetLocation.ITEM_PATH_PLANS,
    )


# %% what a path cannot know


class TestWhatAPathCannotKnow:
    """
    A path never looks complete when a step before the item may be missing from it.
    """

    @pytest.mark.parametrize(
        ("target", "step", "missing", "reason"),
        [
            (
                "delivery-plan/on-a-missing-item",
                "delivery-plan/on-a-missing-item",
                "groundwork-plan/removed",
                PathGapReason.NOT_FOUND,
            ),
            (
                "delivery-plan/behind-a-done-item",
                "delivery-plan/done-on-a-missing-item",
                "groundwork-plan/removed",
                PathGapReason.NOT_FOUND,
            ),
            (
                "delivery-plan/on-an-empty-plan",
                "delivery-plan/on-an-empty-plan",
                "empty-plan/*",
                PathGapReason.PLAN_WITHOUT_ITEMS,
            ),
            (
                "delivery-plan/on-work-not-handed-over",
                "delivery-plan/on-work-not-handed-over",
                "sender-plan/kept-work",
                PathGapReason.NOT_FOUND,
            ),
        ],
    )
    def test_a_dependency_nothing_describes_leaves_the_path_incomplete(
        self, target: str, step: str, missing: str, reason: PathGapReason
    ):
        path = path_to(target)

        assert gaps_by_step(path) == {step: [(missing, reason)]}
        assert not path.is_complete
        assert f"- {step} waits for {missing}, but {reason}." in path.render()

    def test_notes_that_cannot_be_read_leave_the_path_incomplete(self, tmp_path: Path):
        path = path_to(
            "delivery-plan/on-unreadable-notes",
            plan_directory=item_path_plans_reading(tmp_path),
        )

        unreadable = item_in_other_repository(
            ForeignItemId.DONE, notes_repository=NotesRepository.UNREADABLE
        ).text
        assert gaps_by_step(path) == {
            "delivery-plan/on-unreadable-notes": [
                (unreadable, PathGapReason.NOTES_UNREADABLE)
            ]
        }

    @pytest.mark.parametrize(
        "pull_requests",
        [
            RecordedPullRequestSource(records={ASSEMBLY: DRAFT}),
            RecordedPullRequestSource(
                records={ASSEMBLY: DRAFT},
                read_failures={
                    STORAGE.repository: refusal(
                        STORAGE.repository, HTTPStatus.NOT_FOUND
                    )
                },
            ),
        ],
        ids=["the pull request is not there", "the repository is refused"],
    )
    def test_a_step_whose_state_was_not_read_stays_and_says_so(
        self, pull_requests: RecordedPullRequestSource
    ):
        path = path_to("delivery-plan/release", pull_requests=pull_requests)

        assert [
            step.dependency.reference.text
            for step in path.unfinished_steps
            if "may already be finished" in step.render()
        ] == ["groundwork-plan/storage"]

    @pytest.mark.parametrize(
        ("target", "reason"),
        [
            ("delivery-plan/no-such-item", PathGapReason.NOT_FOUND),
            ("no-such-plan/release", PathGapReason.NOT_FOUND),
            ("release", PathGapReason.NOT_FOUND),
            (
                "another-owner/unreadable-notes:other-plan/foreign-done",
                PathGapReason.NOTES_UNREADABLE,
            ),
        ],
    )
    def test_there_is_no_path_to_an_item_that_cannot_be_found(
        self, target: str, reason: PathGapReason
    ):
        with pytest.raises(UnknownPathTargetError) as raised:
            path_to(target)

        assert (raised.value.target, raised.value.reason) == (
            DependencyReference.from_text(text=target),
            reason,
        )

    def test_there_is_no_path_through_a_circle(self):
        with pytest.raises(PlanValidationError) as raised:
            path_to("delivery-plan/on-the-circle")

        assert raised.value.problems == [
            DependencyCycle(
                cycle_identifiers=[
                    "delivery-plan/first-of-circle",
                    "delivery-plan/second-of-circle",
                    "delivery-plan/first-of-circle",
                ]
            )
        ]


# %% the printed path


def test_the_printed_path_says_what_each_step_waits_for():
    """
    Each step is printed with its status, its pull request, its title, what it waits for
    and the blockers its plan records.
    """
    assert path_to("delivery-plan/release").render() == TextFile(
        path=DatasetLocation.PRINTED_ITEM_PATH
    ).read().rstrip("\n")


# %% the command


@pytest.fixture
def published_plans(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository, entered, whose notes branch carries the plans of
        :attr:`DatasetLocation.ITEM_PATH_PLANS`, with no pull request on GitHub.
    """
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={
            ProjectLocation.PLANS
            / manifest.relative_to(DatasetLocation.ITEM_PATH_PLANS): TextFile(
                path=manifest
            ).read()
            for manifest in DatasetLocation.ITEM_PATH_PLANS.rglob("*.yaml")
        }
    )
    scratch_repository.resolve_notes_remote_to()
    monkeypatch.chdir(scratch_repository.project_root)
    monkeypatch.setattr(
        GitHubPullRequestSource,
        "from_environment",
        lambda **options: RecordedPullRequestSource(
            records={ASSEMBLY: DRAFT, STORAGE: DRAFT}
        ),
    )
    return scratch_repository


@pytest.mark.parametrize(
    ("target", "status"),
    [
        ("delivery-plan/release", PlanPathExitCode.SUCCESS),
        ("delivery-plan/on-a-missing-item", PlanPathExitCode.INCOMPLETE),
    ],
)
def test_the_command_prints_the_path_read_off_the_notes_branch(
    target: str,
    status: PlanPathExitCode,
    published_plans: ScratchRepository,
    capsys: pytest.CaptureFixture[str],
):
    """
    Its status tells a path that may lack steps from a complete one.
    """
    assert show_path(target) == status
    assert capsys.readouterr().out.rstrip("\n") == path_to(target).render()
