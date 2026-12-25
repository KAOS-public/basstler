"""
Tests for basstler.plan.item_path: the unfinished steps before a plan item, and what the
path says it cannot know.
"""

from __future__ import annotations

from dataclasses import replace
from http import HTTPStatus
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandFailed
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import PullRequestReference, Repository
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import DependencyReference, PlanDirectory
from basstler.plan.exceptions import UnknownPathTargetError
from basstler.plan.item_bootstrap.exceptions import NotesBranchUnavailableError
from basstler.plan.item_path import ItemPath, show_path
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fixture_plans import FixturePlanId, ForeignItemId
from basstler_testing.github.pull_request_api import rate_limited, refusal
from basstler_testing.plan.other_repository_notes import (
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

CLOSED = replace(MERGED, merged_at=None)
"""
A pull request GitHub reports closed without merging.
"""

BOTH_IN_DRAFT = RecordedPullRequestSource(records={ASSEMBLY: DRAFT, STORAGE: DRAFT})
"""
Both of the plans' pull requests, in draft.
"""


@pytest.fixture
def plan_directory(tmp_path: Path) -> PlanDirectory:
    """
    :return: The plans of :attr:`DatasetLocation.ITEM_PATH_PLANS`, reading other
        repositories' notes from ``remotes`` in the test's directory.
    """
    return replace(
        plans_reading_other_repositories(tmp_path / "remotes", tmp_path / "scratch"),
        directory=DatasetLocation.ITEM_PATH_PLANS,
    )


def path_to(
    target: str,
    plan_directory: PlanDirectory,
    pull_requests: RecordedPullRequestSource = BOTH_IN_DRAFT,
) -> ItemPath:
    """
    :param target: The item, as a manifest of another plan names it.
    :param plan_directory: The plans.
    :param pull_requests: The pull requests GitHub has.
    :return: The path to the item.
    """
    path = ItemPath(plan_directory=plan_directory, pull_requests=pull_requests)
    path.add_steps_to(
        dependency=plan_directory.resolve(
            reference=DependencyReference.from_text(text=target)
        )
    )
    return path


def waits_by_step(path: ItemPath) -> dict[str, list[str]]:
    """
    :param path: A path.
    :return: What each step waits for, by the step, in the path's order.
    """
    return {
        item.text: [awaited.reference.text for awaited in step.waits_for]
        for item, step in path.steps.items()
    }


# %% the steps


class TestStepsBeforeAnItem:
    """
    A path holds the unfinished work before the item, each after what it depends on.
    """

    def test_a_merged_pull_request_finishes_its_step_and_what_only_it_needed(
        self, plan_directory: PlanDirectory
    ):
        path = path_to(
            "groundwork-plan/faster-storage",
            plan_directory,
            RecordedPullRequestSource(records={STORAGE: MERGED}),
        )

        assert waits_by_step(path) == {"groundwork-plan/faster-storage": []}

    def test_a_step_out_of_draft_is_unfinished_but_not_waited_for(
        self, plan_directory: PlanDirectory
    ):
        path = path_to(
            "delivery-plan/release",
            plan_directory,
            RecordedPullRequestSource(records={ASSEMBLY: DRAFT, STORAGE: OPEN}),
        )

        waits = waits_by_step(path)
        assert "groundwork-plan/storage" in waits
        assert waits["delivery-plan/release"] == [
            "delivery-plan/assembly",
            "delivery-plan/announcement",
        ]

    def test_a_deferred_item_is_no_step_to_the_whole_plan_holding_it(
        self, plan_directory: PlanDirectory
    ):
        path = path_to("delivery-plan/on-every-groundwork-item", plan_directory)

        assert waits_by_step(path) == {
            "groundwork-plan/interface": [],
            "groundwork-plan/storage": ["groundwork-plan/interface"],
            "delivery-plan/on-every-groundwork-item": ["groundwork-plan/*"],
        }

    def test_the_path_goes_on_in_another_repositorys_notes(
        self, plan_directory: PlanDirectory, tmp_path: Path
    ):
        draft = item_in_other_repository(ForeignItemId.DRAFT)
        trial = item_in_other_repository(
            ForeignItemId.TRIAL_NOT_STARTED, FixturePlanId.EXPERIMENT
        )
        publish_fixture_plans(
            tmp_path / "remotes",
            manifests={
                FixturePlanId.OTHER: manifest_depending_on(
                    FixturePlanId.OTHER, ForeignItemId.DRAFT, trial
                )
            },
        )

        path = path_to("delivery-plan/on-other-notes", plan_directory)

        assert waits_by_step(path) == {
            trial.text: [],
            draft.text: [trial.text],
            "delivery-plan/on-other-notes": [draft.text],
        }

    def test_items_that_wait_for_each_other_give_no_path(
        self, plan_directory: PlanDirectory
    ):
        with pytest.raises(RecursionError):
            path_to("delivery-plan/first-of-circle", plan_directory)


@pytest.mark.parametrize(
    "target",
    [
        "delivery-plan/on-every-groundwork-item",
        "delivery-plan/abandoned-work",
        "handed-over-plan/entrusted-work",
    ],
    ids=["waits for others", "has a recorded blocker", "is somebody else's"],
)
def test_a_step_something_holds_back_cannot_start_now(
    target: str, plan_directory: PlanDirectory
):
    """
    The target, a step not started yet, is held back.
    """
    path = path_to(target, plan_directory)

    assert not path.steps[DependencyReference.from_text(text=target)].can_start_now


# %% what a path cannot know


@pytest.mark.parametrize(
    ("target", "unsure_step", "named"),
    [
        (
            "delivery-plan/on-a-missing-item",
            "delivery-plan/on-a-missing-item",
            "groundwork-plan/removed",
        ),
        (
            "delivery-plan/on-an-empty-plan",
            "delivery-plan/on-an-empty-plan",
            "empty-plan/*",
        ),
        (
            "delivery-plan/on-unreadable-notes",
            "delivery-plan/on-unreadable-notes",
            "another-owner/unreadable-notes:other-plan/foreign-done",
        ),
        (
            "delivery-plan/on-work-not-handed-over",
            "delivery-plan/on-work-not-handed-over",
            "sender-plan/kept-work",
        ),
        (
            "delivery-plan/on-a-handed-over-item",
            "handed-over-plan/entrusted-work",
            "@receiving-person",
        ),
    ],
)
def test_a_path_that_may_lack_steps_says_where(
    target: str, unsure_step: str, named: str, plan_directory: PlanDirectory
):
    """
    The top says that steps may be missing, and the step says what is not known.
    """
    path = path_to(target, plan_directory)

    [(item, [uncertainty])] = [
        (item.text, step.uncertainties)
        for item, step in path.steps.items()
        if step.uncertainties
    ]
    assert item == unsure_step
    assert named in uncertainty
    assert path.render().splitlines()[1].startswith("May lack steps")
    assert f"Unsure: {uncertainty}" in path.render()


@pytest.mark.parametrize(
    "pull_requests",
    [
        RecordedPullRequestSource(),
        RecordedPullRequestSource(
            read_failures={
                STORAGE.repository: refusal(STORAGE.repository, HTTPStatus.NOT_FOUND)
            }
        ),
        RecordedPullRequestSource(
            read_failures={STORAGE.repository: rate_limited(STORAGE.repository)}
        ),
        RecordedPullRequestSource(records={STORAGE: CLOSED}),
    ],
    ids=["no such pull request", "a refused repository", "the rate limit", "closed"],
)
def test_a_step_whose_pull_request_was_not_read_or_was_closed_is_unsure(
    pull_requests: RecordedPullRequestSource, plan_directory: PlanDirectory
):
    """
    It may be finished, so leaving it out would make the path look shorter than it is.
    """
    path = path_to("groundwork-plan/storage", plan_directory, pull_requests)

    assert [
        (item.text, len(step.uncertainties)) for item, step in path.steps.items()
    ] == [("groundwork-plan/interface", 0), ("groundwork-plan/storage", 1)]


def test_a_deferred_target_is_not_named_to_itself(plan_directory: PlanDirectory):
    """
    The top says that the item itself is deferred.
    """
    target = "delivery-plan/announcement"
    path = path_to(target, plan_directory)

    summary = path.render().partition("\n1. ")[0]
    assert "Cannot finish while deferred: this item itself" in summary
    assert target not in summary


# %% the command


@pytest.fixture
def published_plans(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository, entered, whose notes branch carries the plans of
        :attr:`DatasetLocation.ITEM_PATH_PLANS`, both pull requests in draft on GitHub.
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
        GitHubPullRequestSource, "from_environment", lambda **options: BOTH_IN_DRAFT
    )
    return scratch_repository


def test_the_command_prints_the_path_read_off_the_notes_branch(
    published_plans: ScratchRepository, capsys: pytest.CaptureFixture[str]
):
    """
    Steps that could start now, and deferred ones, are named at the top.
    """
    show_path("delivery-plan/release")

    assert (
        capsys.readouterr().out
        == TextFile(path=DatasetLocation.PRINTED_ITEM_PATH).read()
    )


@pytest.mark.parametrize(
    "target", ["delivery-plan/no-such-item", "no-such-plan/release", "release"]
)
def test_an_item_no_plan_holds_is_refused_by_name(
    target: str, published_plans: ScratchRepository
):
    """
    The error carries the item as it was named.
    """
    with pytest.raises(UnknownPathTargetError) as raised:
        show_path(target)

    assert raised.value.target == DependencyReference.from_text(text=target)


def test_a_notes_branch_that_cannot_be_reached_is_not_called_absent(
    published_plans: ScratchRepository, tmp_path: Path
):
    """
    Git's own reason is raised, as without a network.
    """
    published_plans.notes_remote_path.rename(tmp_path / "unreachable.git")

    with pytest.raises(GitCommandFailed):
        show_path("delivery-plan/release")


def test_a_repository_without_a_notes_branch_says_so(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The error is the one that tells how to create the branch.
    """
    monkeypatch.chdir(scratch_repository.project_root)

    with pytest.raises(NotesBranchUnavailableError):
        show_path("delivery-plan/release")
