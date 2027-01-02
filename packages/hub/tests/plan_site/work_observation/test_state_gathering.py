"""
Tests of what a look at the plans, their history, the merged code and the pull requests
says about each piece of work.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from basstler.directory_tree import DirectoryTree
from basstler.git.commit import GitCommit
from basstler.git.commands import GitCommandResult
from basstler.github.account import GitHubAccount
from basstler.github.constants import MergeableState
from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.issue import ClosingReason, DatedIssue, ListedPullRequest
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import IssueReference, PullRequestReference, Repository
from basstler.github.rest_models import (
    CommitAuthor,
    RestReview,
    WrittenReviewComment,
)
from basstler.github.review_models import Author
from basstler.github.states import (
    CombinedCheckState,
    RestPullRequestState,
    ReviewState,
)
from basstler.plan.model import ItemStatus
from basstler.plan_site.build_progress import (
    BuildStep,
    LatestProgress,
    ProgressTeller,
)
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.recommender_command import recommender_app
from basstler.plan_site.work_observation.fetched_repository import FetchedRepository
from basstler.plan_site.work_observation.state_gathering import SourceLook
from basstler.recommender.observations import (
    DateMeaning,
    ObservationCertainty,
    Observations,
    ObservedEnd,
    ObservedWork,
    PaperDay,
    SentReview,
)
from basstler.recommender.owner_identity import (
    MergeCredit,
    OwnerIdentity,
    RepositoryOfArea,
)
from basstler.recommender.owner_settings import OwnerSettings
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.seen_pull_request import OwnerTurn, SeenPullRequest
from basstler.recommender.shown_days import (
    ListedTask,
    ShownDay,
    ShownDays,
    ShownEntry,
)
from basstler.recommender.work_reference import WorkReference
from basstler.recommender.work_task import TaskKind
from basstler.text_file import TextFile
from basstler_testing.calls_awaiting_company import CallsAwaitingCompany
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.recorded_pull_requests import MERGED, OPEN

from .conftest import FIRST_DAY, FORK, LOOK, UPSTREAM, ObservedWorld
from .dated_repository import DatedRepository

# %% what the tests share

PLANNED_DAY = FIRST_DAY + timedelta(days=1)
"""
The day the plan under test is first saved.
"""

LATER_DAY = FIRST_DAY + timedelta(days=20)
"""
A later day something happens on.
"""


def plan_of(*items: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """
    :param items: Items of the plan under test.
    :param overrides: Further top-level keys.
    :return: The plan, its work done in the fork.
    """
    return minimal_plan(items=list(items), default_repository=str(FORK), **overrides)


def finishing(**overrides: Any) -> dict[str, Any]:
    """
    :param overrides: Further keys of the item.
    :return: An item a branch of the fork does the work of.
    """
    return manifest_item("paint-door", title="Paint the door", **overrides)


def state_and_certainty(
    *, end: ObservedEnd | None
) -> tuple[SetAsideReason, ObservationCertainty] | None:
    """
    :param end: A sign that work is over.
    :return: What it says and how sure it is, ``None`` without a sign.
    """
    return None if end is None else (end.state, end.certainty)


# %% what the plan says itself


def test_a_deferred_item_is_put_off_for_certain(observed_world: ObservedWorld):
    """
    An item its plan defers is put off.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(status=ItemStatus.DEFERRED.value)), day=PLANNED_DAY
    )

    end = observed_world.observed(item_identifier="paint-door").end

    assert state_and_certainty(end=end) == (
        SetAsideReason.DEFERRED,
        ObservationCertainty.CERTAIN,
    )


@pytest.mark.parametrize(
    ("fields", "is_blocked"),
    [
        ({"status": ItemStatus.BLOCKED.value}, True),
        (
            {
                "status": ItemStatus.IN_PROGRESS.value,
                "blockers": ["The paint is not delivered."],
            },
            True,
        ),
        ({"status": ItemStatus.NOT_STARTED.value, "blockers": [""]}, False),
        ({"status": ItemStatus.IN_PROGRESS.value}, False),
    ],
    ids=["the status", "a blocker of begun work", "an empty blocker", "neither"],
)
def test_an_item_is_blocked_by_its_status_or_by_what_blocks_it(
    observed_world: ObservedWorld, fields: dict[str, Any], is_blocked: bool
):
    """
    Work that began can wait for something too.
    """
    observed_world.notes.save_plans(plan_of(finishing(**fields)), day=PLANNED_DAY)

    observed = observed_world.observed(item_identifier="paint-door")

    assert observed.is_blocked == is_blocked


def test_the_day_a_plan_was_handed_over_stays_known_once_its_work_is_finished(
    observed_world: ObservedWorld,
):
    """
    So that a later merge is not taken for the owner's work.
    """
    receiver = {"handed_over": {"receiver_login": "colleague"}}
    days = []
    for plan, made_at in (
        (plan_of(finishing()), LOOK - timedelta(days=1)),
        (plan_of(finishing(), **receiver), LOOK),
        (
            plan_of(finishing(status=ItemStatus.DONE.value), **receiver),
            LOOK + timedelta(days=1),
        ),
    ):
        observed_world.notes.save_plans(plan, day=PLANNED_DAY)
        observed = observed_world.observed(
            item_identifier="paint-door", made_at=made_at
        )
        days.append(observed.set_aside_on)

    assert observed.end.state is SetAsideReason.FINISHED
    assert days == [None, LOOK.date(), LOOK.date()]


def test_every_item_of_a_plan_handed_over_is_handed_over(
    observed_world: ObservedWorld,
):
    """
    A handed over plan's items are, with the pull request that offered it as the proof.
    """
    offer = PullRequestReference(repository=FORK, number=4).url
    observed_world.notes.save_plans(
        plan_of(
            finishing(),
            handed_over={"receiver_login": "colleague", "pull_request_url": offer},
        ),
        day=PLANNED_DAY,
    )

    end = observed_world.observed(item_identifier="paint-door").end

    assert state_and_certainty(end=end) == (
        SetAsideReason.HANDED_OVER,
        ObservationCertainty.CERTAIN,
    )
    assert end.proof_url == offer


@pytest.mark.parametrize(
    ("notes", "is_replaced"),
    [
        ("Superseded by the new door.", True),
        ("The old paint was superseded.", False),
        ("Use the new brush, the old one is superseded by it.", False),
    ],
)
def test_a_note_naming_a_replacement_is_a_likely_end(
    notes: str, is_replaced: bool, observed_world: ObservedWorld
):
    """
    Only a sentence naming what replaced the work asks whether it is over.
    """
    observed_world.notes.save_plans(plan_of(finishing(notes=notes)), day=PLANNED_DAY)

    end = observed_world.observed(item_identifier="paint-door").end

    expected = (SetAsideReason.SUPERSEDED, ObservationCertainty.LIKELY)
    assert state_and_certainty(end=end) == (expected if is_replaced else None)


def test_other_work_saying_it_replaces_a_pull_request_is_a_likely_end(
    observed_world: ObservedWorld,
):
    """
    The item whose pull request another item replaces may be over, the other is not.
    """
    observed_world.notes.save_plans(
        plan_of(
            finishing(pull_request_number=7),
            manifest_item("new-door", notes="Supersedes #7."),
        ),
        day=PLANNED_DAY,
    )

    replaced = observed_world.observed(item_identifier="paint-door")
    replacing = observed_world.observed(item_identifier="new-door")

    assert state_and_certainty(end=replaced.end) == (
        SetAsideReason.SUPERSEDED,
        ObservationCertainty.LIKELY,
    )
    assert replacing.end is None


# %% the copies of the repositories


def test_repositories_are_fetched_side_by_side_and_once(
    observed_world: ObservedWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Each counts as gone through, also one that cannot be read.
    """
    missing = Repository(owner="someone", name="lost")
    repositories = (FORK, UPSTREAM, missing)
    company = CallsAwaitingCompany(expected_count=len(repositories))
    fetch = FetchedRepository.fetch

    def fetch_in_company(copy: FetchedRepository) -> GitCommandResult:
        """
        Fetch *copy* once the others are fetched too.
        """
        company.wait()
        return fetch(copy)

    monkeypatch.setattr(FetchedRepository, "fetch", fetch_in_company)
    latest = LatestProgress()
    progress = ProgressTeller(readers=(latest,))
    progress.begin(step=BuildStep.FETCH_PLANS)
    look = SourceLook(
        folder=tmp_path / "copies",
        remote_root=observed_world.remote_root.as_posix(),
        made_at=LOOK,
        previous=Observations(made_at=LOOK),
        progress=progress,
    )

    copies = look.copies_of(repositories=(*repositories, FORK))

    assert look.copies_of(repositories=repositories) == copies
    assert list(copies) == list(repositories)
    assert [repository for repository in copies if copies[repository] is None] == [
        missing
    ]
    [step] = latest.progress.steps
    assert (step.done_count, step.total_count) == (3, 3)


# %% finished work that left its plan


def test_an_item_dropped_as_landed_was_finished(observed_world: ObservedWorld):
    """
    Dropping an item while counting it as landed finishes it on that day.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    observed_world.notes.save_plans(plan_of(landed_item_count=1), day=LATER_DAY)

    end = observed_world.observed(item_identifier="paint-door").end

    assert state_and_certainty(end=end) == (
        SetAsideReason.FINISHED,
        ObservationCertainty.CERTAIN,
    )
    assert end.seen_at == LATER_DAY


def test_an_item_dropped_after_it_was_done_was_finished(
    observed_world: ObservedWorld,
):
    """
    An item keeps being finished after a save drops it.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(status=ItemStatus.DONE.value)), day=PLANNED_DAY
    )
    observed_world.notes.save_plans(plan_of(manifest_item("other")), day=LATER_DAY)

    end = observed_world.observed(item_identifier="paint-door").end

    assert (end.state, end.seen_at) == (SetAsideReason.FINISHED, PLANNED_DAY)


def test_an_item_that_only_left_its_plan_is_not_called_finished(
    observed_world: ObservedWorld,
):
    """
    Nothing is said of an item dropped without a word, such as one split into others.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    observed_world.notes.save_plans(plan_of(manifest_item("other")), day=LATER_DAY)

    assert observed_world.observed(item_identifier="paint-door") is None


def test_finished_work_keeps_the_size_and_area_its_plan_last_gave_it(
    observed_world: ObservedWorld,
):
    """
    How fast an area goes is read from what it finished, after the plan dropped it.
    """
    for size, day in (("S", FIRST_DAY), ("L", PLANNED_DAY)):
        observed_world.notes.save_plans(
            plan_of(finishing(size=size, focus="tooling")), day=day
        )
    observed_world.notes.save_plans(plan_of(landed_item_count=1), day=LATER_DAY)

    work = observed_world.observed(item_identifier="paint-door")

    assert (work.size, work.focus_area_name) == ("L", "tooling")


# %% work under a new name

RENAMED = "door-painting"
"""
The id the work under test gets when it is renamed.
"""


@pytest.mark.parametrize(
    "renamed",
    [
        manifest_item(RENAMED, title="Paint the door"),
        manifest_item(RENAMED, branch="paint-door"),
    ],
    ids=["same title", "same branch"],
)
def test_an_item_renamed_while_another_lands_is_not_finished(
    renamed: dict[str, Any], observed_world: ObservedWorld
):
    """
    It goes on under its new name, with its age.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7), manifest_item("mow-lawn")),
        day=PLANNED_DAY,
    )
    observed_world.notes.save_plans(
        plan_of(renamed, landed_item_count=1), day=LATER_DAY
    )

    works = {work.work.item_identifier: work for work in observed_world.look().works}

    assert {name: work.end and work.end.state for name, work in works.items()} == {
        RENAMED: None,
        "mow-lawn": SetAsideReason.FINISHED,
    }
    assert works[RENAMED].earlier_names == (
        observed_world.reference_of(item_identifier="paint-door"),
    )


def test_a_renamed_plan_finishes_nothing_again(observed_world: ObservedWorld):
    """
    Its finished work keeps its day and its begun work its start, whichever save takes
    the old plan away.
    """
    items = (
        finishing(status=ItemStatus.IN_PROGRESS.value),
        manifest_item("mow-lawn", status=ItemStatus.DONE.value),
    )
    observed_world.notes.save_plans(plan_of(*items), day=PLANNED_DAY)
    observed_world.notes.save_plans(plan_of(*items, id="house"), day=LATER_DAY)
    observed_world.notes.remove_plan(
        plan_id=plan_of()["id"], day=LATER_DAY + timedelta(days=1)
    )

    works = {work.work: work for work in observed_world.look().works}

    begun = works[
        observed_world.reference_of(item_identifier="paint-door", plan_id="house")
    ]
    finished = works[
        observed_world.reference_of(item_identifier="mow-lawn", plan_id="house")
    ]
    assert len(works) == 2
    assert begun.started_on == PLANNED_DAY
    assert finished.end.seen_at == PLANNED_DAY


def test_an_item_taken_back_into_its_plan_is_not_finished(
    observed_world: ObservedWorld,
):
    """
    It is open again, and as old as it was.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )
    observed_world.notes.save_plans(plan_of(landed_item_count=1), day=LATER_DAY)
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7), landed_item_count=1),
        day=LATER_DAY + timedelta(days=1),
    )

    work = observed_world.observed(item_identifier="paint-door")

    assert (work.end, work.started_on) == (None, PLANNED_DAY)


def test_other_work_with_the_title_of_finished_work_is_its_own(
    observed_world: ObservedWorld,
):
    """
    A door painted once can be painted again.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    observed_world.notes.save_plans(plan_of(landed_item_count=1), day=LATER_DAY)
    observed_world.notes.save_plans(
        plan_of(manifest_item(RENAMED, title="Paint the door"), landed_item_count=1),
        day=LATER_DAY + timedelta(days=1),
    )

    assert {
        work.work.item_identifier: work.end and work.end.state
        for work in observed_world.look().works
    } == {"paint-door": SetAsideReason.FINISHED, RENAMED: None}


def test_open_work_on_the_branch_of_finished_work_is_its_own(
    observed_world: ObservedWorld,
):
    """
    Another plan goes on with a branch after the piece that began it is done.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(status=ItemStatus.DONE.value)),
        plan_of(manifest_item("varnish-door", branch="paint-door"), id="house"),
        day=PLANNED_DAY,
    )
    observed_world.notes.remove_plan(plan_id=plan_of()["id"], day=LATER_DAY)

    assert {
        work.work.item_identifier: work.end and work.end.state
        for work in observed_world.look().works
    } == {"paint-door": SetAsideReason.FINISHED, "varnish-door": None}


# %% a save that broke a plan


def test_a_save_that_is_no_yaml_is_named_with_the_way_out(
    observed_world: ObservedWorld,
):
    """
    The error says which commit broke which file, and how to leave it out.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    broken = observed_world.notes.save_manifest_text(
        plan_id=plan_of()["id"], text="items: [\n a: b: c", day=LATER_DAY
    )

    with pytest.raises(yaml.YAMLError) as raised:
        observed_world.look()

    assert f"--skipped-plan-version {broken.object_hash}" in str(raised.value)


@pytest.mark.parametrize("text", ["items: [\n a: b: c", "gone wrong", "items: 3"])
def test_a_skipped_save_changes_nothing_and_is_named(
    text: str, observed_world: ObservedWorld
):
    """
    The plan is read from the save before and the save after it.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    broken = observed_world.notes.save_manifest_text(
        plan_id=plan_of()["id"], text=text, day=LATER_DAY
    )
    observed_world.notes.save_plans(
        plan_of(finishing(status=ItemStatus.BLOCKED.value)),
        day=LATER_DAY + timedelta(days=1),
    )
    observed_world.skipped_plan_commits = frozenset({broken})

    observations = observed_world.look()

    [work] = observations.works
    problems = [source.name for source in observations.sources if source.problem]
    assert (work.last_real_change, work.end) == (PLANNED_DAY, None)
    assert len(problems) == 1
    assert problems[0].endswith(broken.object_hash)


def test_a_save_that_holds_no_plan_is_left_out_unasked(observed_world: ObservedWorld):
    """
    What reads as YAML but is no plan takes no item out of the plan.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    broken = observed_world.notes.save_manifest_text(
        plan_id=plan_of()["id"], text="gone wrong", day=LATER_DAY
    )

    observations = observed_world.look()

    [work] = observations.works
    assert work.work.item_identifier == "paint-door"
    assert [
        source.name.endswith(broken.object_hash)
        for source in observations.sources
        if source.problem
    ] == [True]


def test_a_plan_whose_repository_is_no_text_stops_nothing(
    observed_world: ObservedWorld,
):
    """
    What was finished under it is still known.
    """
    finished = finishing(pull_request_number=7, status=ItemStatus.DONE.value)
    observed_world.notes.save_plans(
        {**plan_of(finished, 3), "default_repository": 3}, day=PLANNED_DAY
    )
    observed_world.notes.save_plans(
        {**plan_of(), "default_repository": 3}, day=LATER_DAY
    )

    end = observed_world.observed(item_identifier="paint-door").end

    assert (end.state, end.seen_at) == (SetAsideReason.FINISHED, PLANNED_DAY)


# %% the code


FRAME = Path("frame.txt")
"""
The file holding the colour of the frame.
"""


def paint_on_branch(*, world: ObservedWorld) -> None:
    """
    Plan the work, and commit it to its branch in the fork.

    :param world: The world to do it in, its default branch checked out afterwards.
    """
    world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    world.fork.start_branch(branch_name="paint-door")
    world.fork.commit(subject="Paint it red", day=LATER_DAY)
    world.fork.return_to_default_branch()


def test_a_branch_carried_upstream_is_done_there_for_certain(
    observed_world: ObservedWorld,
):
    """
    The same commit on the upstream's default branch, under another hash, ends the work,
    with that commit as the proof.
    """
    paint_on_branch(world=observed_world)
    observed_world.upstream.git.run(
        "fetch",
        "--quiet",
        observed_world.fork.git.working_directory.as_posix(),
        "paint-door:carried",
    )
    observed_world.upstream.carry(branch_name="carried", day=LATER_DAY)
    landed = observed_world.upstream.git.commit_at(reference="HEAD")

    end = observed_world.observed(item_identifier="paint-door").end

    assert state_and_certainty(end=end) == (
        SetAsideReason.DONE_ELSEWHERE,
        ObservationCertainty.CERTAIN,
    )
    assert end.proof_url == f"{UPSTREAM.url}/commit/{landed}"


def carry_upstream(*, world: ObservedWorld, day: date) -> None:
    """
    Carry the last commit of the work's branch to the upstream's default branch.

    :param world: A world whose fork has the branch.
    :param day: The day it is carried on.
    """
    world.upstream.git.run(
        "fetch",
        "--quiet",
        world.fork.git.working_directory.as_posix(),
        "paint-door:carried",
    )
    world.upstream.carry(branch_name="carried", day=day)
    world.upstream.git.run("branch", "--quiet", "-D", "carried")


@pytest.mark.parametrize(
    ("reverts", "certainty"),
    [
        (['Revert "Paint it red"'], ObservationCertainty.LIKELY),
        (
            ['Revert "Paint it red"', 'Revert "Revert "Paint it red""'],
            ObservationCertainty.CERTAIN,
        ),
    ],
    ids=["reverted", "revert reverted"],
)
def test_a_branch_reverted_upstream_is_asked_about(
    reverts: list[str], certainty: ObservationCertainty, observed_world: ObservedWorld
):
    """
    Work taken back is not done for certain, unless that was taken back too.
    """
    paint_on_branch(world=observed_world)
    carry_upstream(world=observed_world, day=LATER_DAY)
    for days, subject in enumerate(reverts, start=1):
        observed_world.upstream.commit(
            subject=subject, day=LATER_DAY + timedelta(days=days)
        )

    end = observed_world.observed(item_identifier="paint-door").end

    assert state_and_certainty(end=end) == (SetAsideReason.DONE_ELSEWHERE, certainty)


@pytest.mark.parametrize("is_reverted", [False, True])
def test_only_a_branch_that_stayed_upstream_is_proven_to_have_landed(
    is_reverted: bool, observed_world: ObservedWorld
):
    """
    A sign of an end that shows less recommends no answer.
    """
    paint_on_branch(world=observed_world)
    carry_upstream(world=observed_world, day=LATER_DAY)
    if is_reverted:
        observed_world.upstream.commit(
            subject='Revert "Paint it red"', day=LATER_DAY + timedelta(days=1)
        )

    end = observed_world.observed(item_identifier="paint-door").end

    assert end.is_landing == (not is_reverted)


def test_a_reverted_merge_takes_back_what_it_brought(observed_world: ObservedWorld):
    """
    Git names the merge by its hash, not the commits it joined.
    """
    paint_on_branch(world=observed_world)
    upstream = observed_world.upstream
    upstream.start_branch(branch_name="incoming")
    carry_upstream(world=observed_world, day=LATER_DAY)
    upstream.return_to_default_branch()
    upstream.merge(branch_name="incoming", day=LATER_DAY + timedelta(days=1))
    merge = upstream.git.commit_at(reference="HEAD")
    upstream.commit(
        subject=f"Take it back\n\nThis reverts commit {merge}, reversing",
        day=LATER_DAY + timedelta(days=2),
    )

    end = observed_world.observed(item_identifier="paint-door").end

    assert state_and_certainty(end=end) == (
        SetAsideReason.DONE_ELSEWHERE,
        ObservationCertainty.LIKELY,
    )


@pytest.mark.parametrize(
    ("frame_upstream", "expected"),
    [
        ("green", (SetAsideReason.DONE_ELSEWHERE, ObservationCertainty.LIKELY)),
        ("red", None),
        (None, None),
    ],
    ids=["as the branch has it", "another way", "not at all"],
)
def test_a_branch_of_which_a_part_landed_is_asked_about_when_its_files_did(
    frame_upstream: str | None,
    expected: tuple[SetAsideReason, ObservationCertainty] | None,
    observed_world: ObservedWorld,
):
    """
    One of its two commits is upstream, and the other only by what it wrote.
    """
    paint_on_branch(world=observed_world)
    carry_upstream(world=observed_world, day=LATER_DAY)
    observed_world.fork.check_out(branch_name="paint-door")
    observed_world.fork.commit(
        subject="Paint the frame", day=LATER_DAY, files={FRAME: "green"}
    )
    observed_world.fork.return_to_default_branch()
    if frame_upstream is not None:
        for text in (frame_upstream, "white"):
            observed_world.upstream.commit(
                subject="Paint every frame", day=LATER_DAY, files={FRAME: text}
            )

    end = observed_world.observed(item_identifier="paint-door").end

    assert state_and_certainty(end=end) == expected


def test_a_branch_whose_base_is_gone_is_held_against_the_default_branch(
    observed_world: ObservedWorld,
):
    """
    The base was deleted after the last read of the pull request.
    """
    paint_on_branch(world=observed_world)
    carry_upstream(world=observed_world, day=LATER_DAY)
    observed_world.fork.check_out(branch_name="paint-door")
    observed_world.fork.commit(
        subject="Paint the frame", day=LATER_DAY, files={FRAME: "green"}
    )
    observed_world.fork.return_to_default_branch()
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=LATER_DAY
    )
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = PullRequestRecord(state=RestPullRequestState.OPEN, base="gone")

    assert observed_world.observed(item_identifier="paint-door").end is None


@pytest.mark.parametrize("is_restacked", [False, True])
def test_commits_of_the_branch_below_prove_nothing_of_a_pull_request(
    is_restacked: bool, observed_world: ObservedWorld
):
    """
    Also where the branch still holds older copies of them.
    """
    fork = observed_world.fork
    fork.start_branch(branch_name="below")
    fork.commit(subject="Paint it red", day=PLANNED_DAY)
    fork.start_branch(branch_name="paint-door")
    fork.commit(subject="Paint the frame", day=PLANNED_DAY, files={FRAME: "green"})
    if is_restacked:
        fork.git.run("branch", "--quiet", "older", "below")
        fork.return_to_default_branch()
        fork.commit(subject="Tidy up", day=PLANNED_DAY)
        fork.git.run("switch", "--quiet", "--force-create", "below")
        fork.carry(branch_name="older", day=LATER_DAY)
        fork.git.run("branch", "--quiet", "-D", "older")
    fork.return_to_default_branch()
    observed_world.upstream.git.run(
        "fetch", "--quiet", fork.git.working_directory.as_posix(), "below:carried"
    )
    observed_world.upstream.carry(branch_name="carried", day=LATER_DAY)
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = PullRequestRecord(state=RestPullRequestState.OPEN, base="below")

    assert observed_world.observed(item_identifier="paint-door").end is None


def test_a_branch_with_a_commit_upstream_lacks_is_not_done(
    observed_world: ObservedWorld,
):
    """
    Work not carried upstream stays open.
    """
    paint_on_branch(world=observed_world)

    assert observed_world.observed(item_identifier="paint-door").end is None


def test_a_branch_without_a_commit_of_its_own_is_not_done(
    observed_world: ObservedWorld,
):
    """
    A branch only opened holds nothing that could have landed.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    observed_world.fork.start_branch(branch_name="paint-door")
    observed_world.fork.return_to_default_branch()

    assert observed_world.observed(item_identifier="paint-door").end is None


@pytest.mark.parametrize(
    ("landed_on", "certainty"),
    [
        (LATER_DAY, ObservationCertainty.LIKELY),
        (FIRST_DAY, None),
    ],
)
def test_the_same_title_merged_since_the_work_was_planned_is_a_likely_end(
    landed_on: date,
    certainty: ObservationCertainty | None,
    observed_world: ObservedWorld,
):
    """
    A title merged before the work was planned was other work.
    """
    observed_world.upstream.commit(subject="Paint the door (#12)", day=landed_on)
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)

    end = observed_world.observed(item_identifier="paint-door").end

    expected = (SetAsideReason.DONE_ELSEWHERE, certainty)
    assert state_and_certainty(end=end) == (expected if certainty else None)


# %% the pull requests


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (
            replace(MERGED, merges_into_default_branch=True),
            (SetAsideReason.FINISHED, ObservationCertainty.CERTAIN),
        ),
        (replace(MERGED, merges_into_default_branch=False), None),
        (
            PullRequestRecord(state=RestPullRequestState.CLOSED),
            (SetAsideReason.SUPERSEDED, ObservationCertainty.LIKELY),
        ),
        (OPEN, None),
    ],
    ids=["merged", "merged into another branch", "closed", "open"],
)
def test_a_pull_request_of_a_repository_that_is_no_fork_ends_its_work(
    record: PullRequestRecord,
    expected: tuple[SetAsideReason, ObservationCertainty] | None,
    observed_world: ObservedWorld,
):
    """
    Merged into the default branch the work is finished, closed it may be.
    """
    observed_world.landing_repositories = ()
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = record

    end = observed_world.observed(item_identifier="paint-door").end

    assert state_and_certainty(end=end) == expected


@pytest.mark.parametrize("item_is_dropped", [True, False])
def test_finished_work_tells_how_many_lines_its_pull_request_changed(
    item_is_dropped: bool, observed_world: ObservedWorld
):
    """
    Later looks keep the count without asking again.
    """
    finished = finishing(pull_request_number=7, status=ItemStatus.DONE.value)
    observed_world.notes.save_plans(plan_of(finished), day=PLANNED_DAY)
    if item_is_dropped:
        observed_world.notes.save_plans(plan_of(landed_item_count=1), day=LATER_DAY)
    pull_request = PullRequestReference(repository=FORK, number=7)
    observed_world.pull_requests.records[pull_request] = replace(
        MERGED, changed_line_count=120
    )

    first = observed_world.observed(item_identifier="paint-door")
    del observed_world.pull_requests.records[pull_request]
    second = observed_world.observed(item_identifier="paint-door")

    assert (first.changed_line_count, second.changed_line_count) == (120, 120)


def test_work_keeps_what_its_pull_request_said_and_when(observed_world: ObservedWorld):
    """
    A look that cannot read the repository keeps what was read, with its time.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )
    reference = PullRequestReference(repository=FORK, number=7)
    observed_world.pull_requests.records[reference] = replace(
        OPEN,
        title="Paint the door",
        draft=True,
        check_state=CombinedCheckState.FAILURE,
        mergeable_state=MergeableState.DIRTY,
        changed_line_count=120,
        unresolved_review_thread_count=2,
    )
    observed_world.pull_requests.unsent_comment_counts[reference] = 3
    seen = SeenPullRequest(
        repository=FORK,
        number=7,
        state=RestPullRequestState.OPEN,
        read_at=LOOK,
        title="Paint the door",
        is_draft=True,
        checks=CombinedCheckState.FAILURE,
        conflicts_with_base=True,
        changed_line_count=120,
        unsent_comment_count=3,
        open_thread_count=2,
    )

    first = observed_world.observed(item_identifier="paint-door")
    observed_world.pull_requests.read_failures[FORK] = GitHubUnreachableError(
        method="GET", path="pulls/7", reason="gone"
    )
    second = observed_world.look(made_at=NEXT_LOOK).works[0]

    assert (first.pull_request, second.pull_request) == (seen, seen)


@pytest.mark.parametrize(
    ("record", "finished_on"),
    [
        (MERGED, MERGED.merged_at.date()),
        (OPEN, None),
        (PullRequestRecord(state=RestPullRequestState.CLOSED), None),
    ],
    ids=["merged", "open", "closed without a merge"],
)
@pytest.mark.parametrize("plan_recorded_it_done", [True, False])
def test_the_pull_request_of_a_dropped_item_says_whether_it_was_finished(
    record: PullRequestRecord,
    finished_on: date | None,
    plan_recorded_it_done: bool,
    observed_world: ObservedWorld,
):
    """
    Whatever its plan recorded, and on the day of the merge.
    """
    status = ItemStatus.DONE if plan_recorded_it_done else ItemStatus.IN_PROGRESS
    observed_world.notes.save_plans(
        plan_of(
            finishing(pull_request_number=7, status=status.value),
            manifest_item("mow-lawn"),
        ),
        day=PLANNED_DAY,
    )
    observed_world.notes.save_plans(plan_of(manifest_item("mow-lawn")), day=LATER_DAY)
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = record

    observed = observed_world.observed(item_identifier="paint-door")

    end = None if observed is None else observed.end
    assert (None if end is None else end.seen_at) == finished_on


# %% merged pull requests of no plan

OWNER = OwnerIdentity(commit_emails=("Me@Example.com",))
"""
The owner, who writes commits with one address.
"""

OWNER_AUTHORSHIP = CommitAuthor(name="Someone", email="me@example.com")
"""
What git says of a commit of the owner's.
"""

COLLEAGUE_AUTHORSHIP = CommitAuthor(name="Colleague", email="colleague@example.com")
"""
Somebody else who writes commits.
"""

ASSISTANT_AUTHORSHIP = CommitAuthor(name="Helper", email="helper@example.com")
"""
What git says of a commit an assistant wrote in a session.
"""


@pytest.fixture
def merging_world(observed_world: ObservedWorld) -> ObservedWorld:
    """
    :return: A world with a merged pull request no plan holds, the owner among those who
        wrote it, one item done in the same repository.
    """
    world = replace(observed_world, owner=OWNER)
    world.notes.save_plans(plan_of(finishing(focus="tooling")), day=PLANNED_DAY)
    reference = PullRequestReference(repository=FORK, number=9)
    world.pull_requests.records[reference] = replace(
        MERGED,
        merged_at=LOOK - timedelta(days=3),
        title="Oil the door",
        changed_line_count=40,
    )
    world.pull_requests.commit_authors_by_reference[reference] = frozenset(
        {OWNER_AUTHORSHIP, COLLEAGUE_AUTHORSHIP}
    )
    return world


def merged_works(*, observations: Observations) -> list[ObservedWork]:
    """
    :param observations: What a look saw.
    :return: The finished work no plan holds.
    """
    return [
        work for work in observations.works if isinstance(work.work, IssueReference)
    ]


def test_a_merged_pull_request_of_no_plan_is_finished_work(
    merging_world: ObservedWorld,
):
    """
    Of the area the items in its repository serve, and once however often it is seen.
    """
    merging_world.look()

    [work] = merged_works(observations=merging_world.look(made_at=NEXT_LOOK))

    assert work.title == "Oil the door"
    assert work.focus_area_name == "tooling"
    assert work.changed_line_count == 40
    assert work.certain_end.state is SetAsideReason.FINISHED
    assert work.certain_end.seen_at == (LOOK - timedelta(days=3)).date()


def test_a_merged_pull_request_an_item_names_is_no_work_of_its_own(
    merging_world: ObservedWorld,
):
    """
    Its item stands for it, whether its plan still holds it.
    """
    merging_world.notes.save_plans(
        plan_of(finishing(pull_request_number=9)), day=LATER_DAY
    )
    held = merged_works(observations=merging_world.look())
    merging_world.notes.save_plans(
        plan_of(manifest_item("mow-lawn")), day=LATER_DAY + timedelta(days=1)
    )

    assert (held, merged_works(observations=merging_world.look())) == ([], [])


@pytest.mark.parametrize(
    ("owner", "author"),
    [(OWNER, COLLEAGUE_AUTHORSHIP), (OwnerIdentity(), OWNER_AUTHORSHIP)],
    ids=["nobody but a colleague wrote it", "nobody says who the owner is"],
)
def test_a_merged_pull_request_without_a_known_commit_of_the_owner_is_left_out(
    owner: OwnerIdentity, author: CommitAuthor, merging_world: ObservedWorld
):
    """
    Whoever opened or merged it.
    """
    world = replace(merging_world, owner=owner)
    [reference] = world.pull_requests.commit_authors_by_reference
    world.pull_requests.commit_authors_by_reference[reference] = frozenset({author})

    assert merged_works(observations=world.look()) == []


def test_a_merged_pull_request_is_the_owners_by_their_name_too(
    merging_world: ObservedWorld,
):
    """
    Whatever address the commit was written with.
    """
    world = replace(merging_world, owner=OwnerIdentity(commit_names=("Some One",)))
    [reference] = world.pull_requests.commit_authors_by_reference
    world.pull_requests.commit_authors_by_reference[reference] = frozenset(
        {CommitAuthor(name="some one", email="elsewhere@example.com")}
    )

    assert [work.title for work in merged_works(observations=world.look())] == [
        "Oil the door"
    ]


def test_a_merged_pull_request_stays_while_its_repository_cannot_be_read(
    merging_world: ObservedWorld,
):
    """
    As it was last seen.
    """
    before = merged_works(observations=merging_world.look())
    merging_world.pull_requests.read_failures[FORK] = GitHubUnreachableError(
        method="GET", path="pulls/9", reason="gone"
    )

    after = merged_works(observations=merging_world.look(made_at=NEXT_LOOK))

    assert [work.title for work in before] == ["Oil the door"]
    assert after == before


def test_a_merge_somebody_else_opened_is_theirs_whatever_its_commits_say(
    merging_world: ObservedWorld,
):
    """
    So its commits are not asked for.
    """
    merging_world.notes.save_plans(
        plan_of(finishing(pull_request_number=9)), day=LATER_DAY
    )
    [reference] = merging_world.pull_requests.commit_authors_by_reference
    records = merging_world.pull_requests.records
    records[reference] = replace(
        records[reference], author=GitHubAccount(login="colleague")
    )
    merging_world.pull_requests.commit_authors_by_reference.clear()
    world = replace(merging_world, owner=replace(OWNER, accounts=("me",)))

    observed = world.observed(item_identifier="paint-door")

    assert observed.pull_request.merge_credit is MergeCredit.SOMEBODY_ELSE


def test_work_says_whether_the_owner_wrote_a_commit_of_it(
    merging_world: ObservedWorld,
):
    """
    An item's merged pull request may be another person's alone.
    """
    merging_world.notes.save_plans(
        plan_of(finishing(pull_request_number=9)), day=LATER_DAY
    )
    [reference] = merging_world.pull_requests.commit_authors_by_reference
    merging_world.pull_requests.commit_authors_by_reference[reference] = frozenset(
        {COLLEAGUE_AUTHORSHIP}
    )

    observed = merging_world.observed(item_identifier="paint-door")

    assert observed.pull_request.merge_credit is MergeCredit.SOMEBODY_ELSE


@pytest.mark.parametrize(
    ("opener_login", "expected"),
    [("SomeOne", MergeCredit.SESSION_COMMITS), ("colleague", None)],
    ids=["opened by the owner", "opened by a colleague"],
)
def test_a_merge_an_assistant_wrote_alone_is_the_owners_when_they_opened_it(
    opener_login: str, expected: MergeCredit | None, merging_world: ObservedWorld
):
    """
    The next look keeps whose it is without asking again.
    """
    [reference] = merging_world.pull_requests.commit_authors_by_reference
    source = merging_world.pull_requests
    source.records[reference] = replace(
        source.records[reference], author=GitHubAccount(login=opener_login)
    )
    source.commit_authors_by_reference[reference] = frozenset({ASSISTANT_AUTHORSHIP})
    merging_world.owner = replace(
        OWNER, accounts=("someone",), session_emails=(ASSISTANT_AUTHORSHIP.email,)
    )

    before = merged_works(observations=merging_world.look())
    del source.commit_authors_by_reference[reference]
    after = merged_works(observations=merging_world.look(made_at=NEXT_LOOK))

    assert [work.pull_request.merge_credit for work in (*before, *after)] == (
        [] if expected is None else [expected, expected]
    )


def test_a_merge_without_a_commit_of_the_owner_is_named_as_anothers(
    merging_world: ObservedWorld,
):
    """
    It counts for nothing, and the page says how many there are.
    """
    [reference] = merging_world.pull_requests.commit_authors_by_reference
    merging_world.pull_requests.commit_authors_by_reference[reference] = frozenset(
        {COLLEAGUE_AUTHORSHIP}
    )

    observations = merging_world.look()

    assert [seen.reference for seen in observations.merges_by_others] == [reference]
    assert merged_works(observations=observations) == []


def test_a_merge_in_a_repository_no_plan_covers_serves_the_area_the_owner_names(
    merging_world: ObservedWorld,
):
    """
    Such a repository is named with the owner's other settings.
    """
    shop = Repository(owner="someone", name="shop")
    reference = PullRequestReference(repository=shop, number=4)
    source = merging_world.pull_requests
    [record] = source.records.values()
    source.records = {reference: record}
    source.commit_authors_by_reference = {reference: frozenset({OWNER_AUTHORSHIP})}
    world = replace(
        merging_world,
        owner=replace(
            OWNER,
            other_repositories=(
                RepositoryOfArea(repository=shop, focus_area_name="company"),
            ),
        ),
    )

    [work] = merged_works(observations=world.look())

    assert (work.work.repository, work.focus_area_name) == (shop, "company")


# %% issues and pull requests of the owner's lists

CLOSED_AT = LOOK - timedelta(days=2)
"""
When what the lists held was closed.
"""


def listed_on_github(
    *, number: int, pull_request: ListedPullRequest | None, closed_at: datetime | None
) -> DatedIssue:
    """
    :param number: Its number in the fork.
    :param pull_request: The pull request it is, ``None`` for an issue.
    :param closed_at: When it was closed, ``None`` while it is open.
    :return: An issue or pull request of the fork.
    """
    return DatedIssue(
        number=number,
        url=FORK.issue_url(number=number),
        title=f"Fetch bucket {number}",
        author=GitHubAccount(login="colleague"),
        assignees=(),
        listed_pull_request=pull_request,
        opened_at=LOOK - timedelta(days=9),
        updated_at=LOOK,
        closed_at=closed_at,
    )


@pytest.fixture
def listing_world(observed_world: ObservedWorld) -> ObservedWorld:
    """
    :return: A world where the list of the day before held an issue, #21, and three pull
        requests, #22 to #24, and closed ones exist that were on no list.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(focus="tooling")), day=PLANNED_DAY
    )
    merged = ListedPullRequest(merged_at=CLOSED_AT)
    observed_world.pull_requests.dated_issues[FORK] = [
        listed_on_github(number=21, pull_request=None, closed_at=CLOSED_AT),
        listed_on_github(number=22, pull_request=merged, closed_at=CLOSED_AT),
        listed_on_github(
            number=23, pull_request=ListedPullRequest(), closed_at=CLOSED_AT
        ),
        listed_on_github(number=24, pull_request=ListedPullRequest(), closed_at=None),
        listed_on_github(number=31, pull_request=None, closed_at=CLOSED_AT),
        listed_on_github(number=32, pull_request=merged, closed_at=CLOSED_AT),
    ]
    works = tuple(
        IssueReference(repository=FORK, number=number) for number in (21, 22, 23, 24)
    )
    ShownDays(
        days=(
            ShownDay(
                day=FIRST_DAY,
                works=works,
                tasks=tuple(
                    ListedTask(
                        work=work,
                        task_kind=TaskKind.REVIEW,
                        points_by_area={"tooling": 1},
                    )
                    for work in works
                ),
            ),
        )
    ).write_to(folder=observed_world.private_folder)
    return observed_world


def test_what_a_list_held_is_seen_closed_or_merged(listing_world: ObservedWorld):
    """
    An open one is not over, and nothing else of the repository is looked at.
    """
    listing_world.look()
    works = merged_works(observations=listing_world.look(made_at=NEXT_LOOK))

    assert {
        (work.work.number, work.title, work.focus_area_name): (
            work.certain_end.state,
            work.certain_end.seen_at,
        )
        for work in works
    } == {
        (21, "Fetch bucket 21", "tooling"): (
            SetAsideReason.DONE_ELSEWHERE,
            CLOSED_AT.date(),
        ),
        (22, "Fetch bucket 22", "tooling"): (
            SetAsideReason.DONE_ELSEWHERE,
            CLOSED_AT.date(),
        ),
        (23, "Fetch bucket 23", "tooling"): (
            SetAsideReason.SUPERSEDED,
            CLOSED_AT.date(),
        ),
    }


@pytest.mark.parametrize(
    ("reason", "end"),
    [
        (ClosingReason.COMPLETED, SetAsideReason.DONE_ELSEWHERE),
        (ClosingReason.NOT_PLANNED, SetAsideReason.SUPERSEDED),
        (ClosingReason.DUPLICATE, SetAsideReason.SUPERSEDED),
    ],
)
def test_a_listed_issue_is_done_only_when_it_was_closed_as_completed(
    reason: ClosingReason, end: SetAsideReason, listing_world: ObservedWorld
):
    """
    Closed for another reason, it is over without having been done.
    """
    issue = listed_on_github(number=21, pull_request=None, closed_at=CLOSED_AT)
    listing_world.pull_requests.dated_issues[FORK] = [
        replace(issue, closing_reason=reason)
    ]

    [work] = merged_works(observations=listing_world.look())

    assert work.certain_end.state is end


def test_a_listed_pull_request_that_is_seen_otherwise_is_no_second_work(
    listing_world: ObservedWorld,
):
    """
    #22 is a merge of the owner's now, and #23 of an item of a plan.
    """
    world = replace(listing_world, owner=OWNER)
    reference = PullRequestReference(repository=FORK, number=22)
    world.pull_requests.records[reference] = replace(MERGED, merged_at=CLOSED_AT)
    world.pull_requests.commit_authors_by_reference[reference] = frozenset(
        {OWNER_AUTHORSHIP}
    )
    world.notes.save_plans(plan_of(finishing(pull_request_number=23)), day=LATER_DAY)

    works = merged_works(observations=world.look())

    assert [(work.work.number, work.certain_end.state) for work in works] == [
        (22, SetAsideReason.FINISHED),
        (21, SetAsideReason.DONE_ELSEWHERE),
    ]


def test_a_closed_issue_of_a_list_stays_while_its_repository_cannot_be_read(
    listing_world: ObservedWorld,
):
    """
    As it was last seen.
    """
    before = merged_works(observations=listing_world.look())
    listing_world.pull_requests.read_failures[FORK] = GitHubUnreachableError(
        method="GET", path="issues", reason="gone"
    )

    assert (
        merged_works(observations=listing_world.look(made_at=NEXT_LOOK)) == before != []
    )


# %% what waits for the owner's review, and the reviews they sent

OWNER_ACCOUNT = GitHubAccount(login="Someone")
"""
The owner's account.
"""

COLLEAGUE = GitHubAccount(login="colleague")
"""
Another account.
"""


@pytest.fixture
def reviewing_world(observed_world: ObservedWorld) -> ObservedWorld:
    """
    :return: A world read with the owner's account, one item with pull request 7.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7, focus="tooling")), day=PLANNED_DAY
    )
    observed_world.pull_requests.reading_account = OWNER_ACCOUNT
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = replace(OPEN, title="Paint the door", author=OWNER_ACCOUNT)
    return observed_world


def test_an_open_pull_request_of_no_plan_waits_when_it_is_the_owners_or_asks_for_them(
    reviewing_world: ObservedWorld,
):
    """
    Another's pull request that asks nobody does not.
    """
    records = reviewing_world.pull_requests.records
    for number, author, reviewers in (
        (11, OWNER_ACCOUNT, []),
        (12, COLLEAGUE, [OWNER_ACCOUNT]),
        (13, COLLEAGUE, []),
    ):
        records[PullRequestReference(repository=FORK, number=number)] = replace(
            OPEN, author=author, requested_reviewers=reviewers
        )

    waiting = reviewing_world.look().waiting_pull_requests

    assert [seen.number for seen in waiting] == [11, 12]


def test_what_waits_and_what_was_sent_stays_while_its_repository_cannot_be_read(
    reviewing_world: ObservedWorld,
):
    """
    As it was last seen.
    """
    source = reviewing_world.pull_requests
    source.records[PullRequestReference(repository=FORK, number=11)] = replace(
        OPEN, author=OWNER_ACCOUNT
    )
    source.review_comments[FORK] = (comment_on(number=7),)
    before = reviewing_world.look()
    source.read_failures[FORK] = GitHubUnreachableError(
        method="GET", path="pulls", reason="gone"
    )

    after = reviewing_world.look(made_at=NEXT_LOOK)

    assert len(before.sent_reviews) == len(before.waiting_pull_requests) == 1
    assert after.sent_reviews == before.sent_reviews
    assert after.waiting_pull_requests == before.waiting_pull_requests


def comment_on(
    *,
    number: int,
    days_ago: int = 1,
    account: GitHubAccount = OWNER_ACCOUNT,
    body: str = "Why red?",
) -> WrittenReviewComment:
    """
    :param number: A pull request of the fork.
    :param days_ago: How many days before the look it was posted.
    :param account: Who posted it.
    :param body: What it says.
    :return: The comment.
    """
    return WrittenReviewComment(
        author=account,
        body=body,
        created_at=LOOK - timedelta(days=days_ago),
        pull_request_url=f"https://api.example/{FORK.pull_request_path(number=number)}",
    )


OPENING = 51
"""
The comment of the owner that began a conversation.
"""

SESSION_ANSWER = "Renamed in 0123456789, as you asked."
"""
What an assistant posted under the owner's account.
"""


def conversation(
    *answers: WrittenReviewComment, opening: int = OPENING
) -> tuple[WrittenReviewComment, ...]:
    """
    :param answers: The answers, the oldest first.
    :param opening: The identifier of the comment that began it.
    :return: A conversation of pull request 7 the owner began, as GitHub lists its
        comments.
    """
    return (
        replace(comment_on(number=7, days_ago=9), identifier=opening),
        *(replace(answer, answered_comment=opening) for answer in answers),
    )


OWNER_ASKS = comment_on(number=7, days_ago=8, body="And the handle?")
"""
A further question of the owner's own.
"""

SESSION_ANSWERS = comment_on(number=7, days_ago=7, body=SESSION_ANSWER)
"""
An assistant's answer, a day later.
"""

COLLEAGUE_ANSWERS = comment_on(number=7, days_ago=6, account=COLLEAGUE)
"""
A colleague's answer, a day after that.
"""

OWNER_ASKS_AGAIN = comment_on(number=7, days_ago=5, body="Still red?")
"""
What the owner says to all of it.
"""


@pytest.mark.parametrize(
    ("fields", "comments", "expected"),
    [
        ({"requested_reviewers": [OWNER_ACCOUNT]}, (), OwnerTurn.REVIEW_REQUESTED),
        ({"requested_reviewers": [COLLEAGUE]}, (), None),
        (
            {"unresolved_thread_openings": (OPENING,)},
            conversation(OWNER_ASKS, SESSION_ANSWERS),
            OwnerTurn.CONVERSATIONS_ANSWERED,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            conversation(SESSION_ANSWERS, COLLEAGUE_ANSWERS),
            OwnerTurn.CONVERSATIONS_ANSWERED,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            conversation(SESSION_ANSWERS, OWNER_ASKS_AGAIN),
            None,
        ),
        ({"unresolved_thread_openings": (OPENING,)}, conversation(), None),
        (
            {"unresolved_thread_openings": (OPENING, OPENING + 1)},
            (*conversation(SESSION_ANSWERS), *conversation(opening=OPENING + 1)),
            None,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            (*conversation(SESSION_ANSWERS), *conversation(opening=OPENING + 1)),
            OwnerTurn.CONVERSATIONS_ANSWERED,
        ),
        ({"unresolved_thread_openings": ()}, (), None),
        (
            {"unresolved_thread_openings": None},
            conversation(SESSION_ANSWERS),
            None,
        ),
        (
            {
                "unresolved_thread_openings": (OPENING,),
                "state": RestPullRequestState.CLOSED,
            },
            conversation(SESSION_ANSWERS),
            None,
        ),
    ],
    ids=[
        "asked for their review",
        "a colleague asked",
        "a session answered under their name",
        "a colleague answered",
        "they answered last",
        "nobody answered",
        "one of two not answered",
        "the one not answered is resolved",
        "no open conversation",
        "not every conversation known",
        "closed",
    ],
)
def test_a_pull_request_waits_for_the_owner_when_asked_or_once_all_is_answered(
    fields: dict[str, Any],
    comments: tuple[WrittenReviewComment, ...],
    expected: OwnerTurn | None,
    reviewing_world: ObservedWorld,
):
    """
    A conversation they began waits for a session until it is answered.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = reviewing_world.pull_requests
    source.records[reference] = replace(source.records[reference], **fields)
    source.review_comments[FORK] = comments

    observed = reviewing_world.observed(item_identifier="paint-door")

    assert observed.pull_request.owner_turn is expected


COLLEAGUE_ASKS_OWNER = comment_on(
    number=7, days_ago=4, account=COLLEAGUE, body=f"@{OWNER_ACCOUNT.login}, which red?"
)
"""
A question a colleague puts to the owner.
"""


def colleagues_conversation(
    *answers: WrittenReviewComment, opening: int = OPENING
) -> tuple[WrittenReviewComment, ...]:
    """
    :param answers: The answers, the oldest first.
    :param opening: The identifier of the comment that began it.
    :return: :func:`conversation`, begun by a colleague.
    """
    _, *rest = conversation(*answers, opening=opening)
    begun = replace(
        comment_on(number=7, days_ago=9, account=COLLEAGUE), identifier=opening
    )
    return (begun, *rest)


@pytest.mark.parametrize(
    ("fields", "comments", "owner_turn", "is_colleagues_turn"),
    [
        (
            {"unresolved_thread_openings": (OPENING,)},
            colleagues_conversation(SESSION_ANSWERS),
            None,
            True,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            colleagues_conversation(OWNER_ASKS_AGAIN),
            None,
            True,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            colleagues_conversation(),
            None,
            False,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            colleagues_conversation(SESSION_ANSWERS, COLLEAGUE_ANSWERS),
            None,
            False,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            colleagues_conversation(SESSION_ANSWERS, COLLEAGUE_ASKS_OWNER),
            OwnerTurn.CONVERSATIONS_ANSWERED,
            False,
        ),
        (
            {"unresolved_thread_openings": (OPENING, OPENING + 1)},
            (
                *colleagues_conversation(SESSION_ANSWERS),
                *conversation(SESSION_ANSWERS, opening=OPENING + 1),
            ),
            OwnerTurn.CONVERSATIONS_ANSWERED,
            False,
        ),
        (
            {"unresolved_review_thread_count": 0, "requested_reviewers": [COLLEAGUE]},
            (),
            None,
            True,
        ),
        (
            {
                "unresolved_review_thread_count": 0,
                "requested_reviewers": [COLLEAGUE, OWNER_ACCOUNT],
            },
            (),
            OwnerTurn.REVIEW_REQUESTED,
            False,
        ),
        (
            {
                "unresolved_thread_openings": (OPENING,),
                "requested_reviewers": [COLLEAGUE],
            },
            conversation(),
            None,
            False,
        ),
        ({"unresolved_review_thread_count": 0, "draft": True}, (), None, False),
    ],
    ids=[
        "a session answered the colleague",
        "the owner answered the colleague",
        "nobody answered the colleague",
        "the colleague answered last",
        "the colleague asks the owner",
        "the owner's own conversation is answered too",
        "the colleague is asked for a review",
        "both are asked for a review",
        "asked, but the owner's conversation is not answered",
        "a draft with nothing asked",
    ],
)
def test_what_waits_for_a_colleague_does_not_wait_for_the_owner(
    fields: dict[str, Any],
    comments: tuple[WrittenReviewComment, ...],
    owner_turn: OwnerTurn | None,
    is_colleagues_turn: bool,
    reviewing_world: ObservedWorld,
):
    """
    A conversation is whose who began it, or who is asked by name in its last comment.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = reviewing_world.pull_requests
    source.records[reference] = replace(source.records[reference], **fields)
    source.review_comments[FORK] = comments

    seen = reviewing_world.observed(item_identifier="paint-door").pull_request

    assert (seen.owner_turn, seen.is_colleagues_turn) == (
        owner_turn,
        is_colleagues_turn,
    )


REVIEW_BOT = GitHubAccount(login="some-reviewer[bot]")
"""
An app that reviews pull requests.
"""

BOT_SPEAKS = comment_on(number=7, days_ago=3, account=REVIEW_BOT, body="A typo here.")
"""
What it posted.
"""

BOT_CALLS_OWNER = replace(BOT_SPEAKS, body=f"@{OWNER_ACCOUNT.login}, a typo here?")
"""
The same, with the owner called by name.
"""

THIRD_PERSON_SPEAKS = comment_on(
    number=7, days_ago=2, account=GitHubAccount(login="guest"), body="Blue is nicer."
)
"""
A remark of somebody else, the newest of all.
"""


def bots_conversation(
    *answers: WrittenReviewComment, opening: int = OPENING
) -> tuple[WrittenReviewComment, ...]:
    """
    :param answers: The answers, the oldest first.
    :param opening: The identifier of the comment that began it.
    :return: :func:`conversation`, begun by an app.
    """
    begun, *rest = conversation(*answers, opening=opening)
    return (replace(begun, author=REVIEW_BOT, body=BOT_SPEAKS.body), *rest)


@pytest.mark.parametrize(
    ("fields", "comments", "owner_turn"),
    [
        (
            {"unresolved_thread_openings": (OPENING, OPENING + 1)},
            (
                *bots_conversation(),
                *conversation(SESSION_ANSWERS, opening=OPENING + 1),
            ),
            OwnerTurn.CONVERSATIONS_ANSWERED,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            bots_conversation(SESSION_ANSWERS),
            None,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            bots_conversation(COLLEAGUE_ASKS_OWNER),
            OwnerTurn.CONVERSATIONS_ANSWERED,
        ),
        (
            {"unresolved_thread_openings": (OPENING, OPENING + 1)},
            (
                *bots_conversation(OWNER_ASKS_AGAIN),
                *conversation(SESSION_ANSWERS, opening=OPENING + 1),
            ),
            None,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            conversation(SESSION_ANSWERS, BOT_SPEAKS),
            OwnerTurn.CONVERSATIONS_ANSWERED,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            conversation(BOT_SPEAKS),
            None,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            conversation(BOT_CALLS_OWNER),
            None,
        ),
        (
            {"unresolved_thread_openings": (OPENING,)},
            bots_conversation(BOT_CALLS_OWNER),
            None,
        ),
        (
            {"unresolved_thread_openings": (OPENING, OPENING + 1)},
            (
                *bots_conversation(
                    OWNER_ASKS_AGAIN,
                    replace(BOT_SPEAKS, created_at=THIRD_PERSON_SPEAKS.created_at),
                ),
                *conversation(SESSION_ANSWERS, opening=OPENING + 1),
            ),
            None,
        ),
        (
            {"unresolved_review_thread_count": 0, "requested_reviewers": [REVIEW_BOT]},
            (),
            None,
        ),
        (
            {
                "unresolved_review_thread_count": 0,
                "requested_reviewers": [GitHubAccount(login="Copilot")],
            },
            (),
            None,
        ),
    ],
    ids=[
        "an app remarked beside the owner's answered conversation",
        "a session answered the app",
        "a colleague asks the owner below an app's remark",
        "the owner asks a session below an app's remark",
        "an app remarked in the owner's answered conversation",
        "an app alone remarked in the owner's conversation",
        "an app calls the owner in their own conversation",
        "an app calls the owner below its own remark",
        "an app remarked after the owner below its own remark",
        "an app is asked for a review",
        "GitHub's own reviewer is asked",
    ],
)
def test_an_app_that_reviews_never_takes_the_owners_turn(
    fields: dict[str, Any],
    comments: tuple[WrittenReviewComment, ...],
    owner_turn: OwnerTurn | None,
    reviewing_world: ObservedWorld,
):
    """
    It is no colleague whose answer anybody waits for.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = reviewing_world.pull_requests
    source.records[reference] = replace(source.records[reference], **fields)
    source.review_comments[FORK] = comments

    seen = reviewing_world.observed(item_identifier="paint-door").pull_request

    assert (seen.owner_turn, seen.is_colleagues_turn) == (owner_turn, False)


@pytest.mark.parametrize(
    ("body", "is_question"),
    [
        (f"@{OWNER_ACCOUNT.login}, which red?", True),
        (f"Which red, (@{OWNER_ACCOUNT.login})?", True),
        (f"`x` or `y`, @{OWNER_ACCOUNT.login}?", True),
        (f"> which red?\n\n@{OWNER_ACCOUNT.login}?", True),
        (f"The ` key.\n\n@{OWNER_ACCOUNT.login}?\n\nOr the ` key.", True),
        (f"The ` key.\r\n\r\n@{OWNER_ACCOUNT.login}, or the ` key?", True),
        (f"`@{OWNER_ACCOUNT.login}` is the decorator.", False),
        (f"`paint(\n@{OWNER_ACCOUNT.login})` is the decorator.", False),
        (f"```python\n@{OWNER_ACCOUNT.login}\nx = `y`\n```\nlooks wrong", False),
        (f"> @{OWNER_ACCOUNT.login}, which red?\n\nThe dark one.", False),
        (f"Write to paint@{OWNER_ACCOUNT.login}.example.", False),
    ],
)
def test_only_a_call_by_name_asks_the_owner(
    body: str, is_question: bool, reviewing_world: ObservedWorld
):
    """
    Their name in code, in a quote or in a mail address calls nobody.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = reviewing_world.pull_requests
    source.records[reference] = replace(
        source.records[reference], unresolved_thread_openings=(OPENING,)
    )
    source.review_comments[FORK] = colleagues_conversation(
        SESSION_ANSWERS, replace(COLLEAGUE_ASKS_OWNER, body=body)
    )

    seen = reviewing_world.observed(item_identifier="paint-door").pull_request

    assert (seen.owner_turn is OwnerTurn.CONVERSATIONS_ANSWERED) is is_question


@pytest.mark.parametrize(
    ("answers", "is_owners_turn"),
    [
        ((COLLEAGUE_ASKS_OWNER, THIRD_PERSON_SPEAKS), True),
        ((COLLEAGUE_ASKS_OWNER, BOT_SPEAKS, THIRD_PERSON_SPEAKS), True),
        (
            (
                COLLEAGUE_ASKS_OWNER,
                replace(SESSION_ANSWERS, created_at=BOT_SPEAKS.created_at),
                THIRD_PERSON_SPEAKS,
            ),
            False,
        ),
    ],
    ids=["a third person speaks", "an app and a third person speak", "it was answered"],
)
def test_a_question_to_the_owner_stays_one_until_it_is_answered(
    answers: tuple[WrittenReviewComment, ...],
    is_owners_turn: bool,
    reviewing_world: ObservedWorld,
):
    """
    Whoever speaks after it.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = reviewing_world.pull_requests
    source.records[reference] = replace(
        source.records[reference], unresolved_thread_openings=(OPENING,)
    )
    source.review_comments[FORK] = colleagues_conversation(*answers)

    seen = reviewing_world.observed(item_identifier="paint-door").pull_request

    assert (seen.owner_turn is OwnerTurn.CONVERSATIONS_ANSWERED) is is_owners_turn


def test_an_app_that_speaks_last_leaves_a_colleague_their_turn(
    reviewing_world: ObservedWorld,
):
    """
    A session answered the colleague before.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = reviewing_world.pull_requests
    source.records[reference] = replace(
        source.records[reference], unresolved_thread_openings=(OPENING,)
    )
    source.review_comments[FORK] = colleagues_conversation(SESSION_ANSWERS, BOT_SPEAKS)

    seen = reviewing_world.observed(item_identifier="paint-door").pull_request

    assert (seen.owner_turn, seen.is_colleagues_turn) == (None, True)


def test_a_review_the_owner_sent_is_seen_once_a_pull_request_and_day(
    reviewing_world: ObservedWorld,
):
    """
    With the item it lands, and without what others or an assistant posted.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = reviewing_world.pull_requests
    source.records[reference] = replace(
        source.records[reference], changed_line_count=120
    )
    source.review_comments[FORK] = (
        comment_on(number=7),
        comment_on(number=7, body="And why here?"),
        comment_on(number=8, account=COLLEAGUE),
        comment_on(number=9, body="Important: this is wrong"),
        comment_on(number=10, days_ago=30),
        replace(
            comment_on(number=7, days_ago=30), submitted_at=LOOK - timedelta(days=1)
        ),
    )

    assert reviewing_world.look().sent_reviews == (
        SentReview(
            pull_request=IssueReference(repository=FORK, number=7),
            day=(LOOK - timedelta(days=1)).date(),
            work=reviewing_world.reference_of(item_identifier="paint-door"),
            title="Paint the door",
            focus_area_name="tooling",
            changed_line_count=120,
        ),
    )


# %% the reviews a list asked for

NEWEST_COMMIT = GitCommit(object_hash="b" * 40)
"""
The newest commit of the pull request a list gave to review.
"""

EARLIER_COMMIT = GitCommit(object_hash="a" * 40)
"""
The commit before it.
"""


def review_of(
    *,
    state: ReviewState = ReviewState.APPROVED,
    commit: GitCommit = NEWEST_COMMIT,
    days_ago: int = 1,
    body: str = "",
    login: str = OWNER_ACCOUNT.login,
) -> RestReview:
    """
    :param state: Its verdict.
    :param commit: The commit it is of.
    :param days_ago: How many days before the look it was sent.
    :param body: What it says.
    :param login: Whose it is.
    :return: A review.
    """
    return RestReview(
        author=Author(login=login),
        state=state,
        body=body,
        commit=commit,
        submitted_at=(
            None
            if state is ReviewState.PENDING
            else (LOOK - timedelta(days=days_ago)).isoformat()
        ),
        identifier=days_ago,
    )


def list_review(*, world: ObservedWorld, work: WorkReference, days_ago: int) -> None:
    """
    :param world: A world.
    :param work: What a list gave the owner to review.
    :param days_ago: How many days before the look it did.
    """
    ShownDays(
        days=(
            ShownDay(
                day=(LOOK - timedelta(days=days_ago)).date(),
                works=(work,),
                tasks=(
                    ListedTask(
                        work=work,
                        task_kind=TaskKind.REVIEW,
                        points_by_area={"tooling": 1},
                    ),
                ),
            ),
        )
    ).write_to(folder=world.private_folder)


@pytest.fixture
def review_listing_world(reviewing_world: ObservedWorld) -> ObservedWorld:
    """
    :return: The world where a list gave the item with pull request 7 to review three
        days before the look.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    records = reviewing_world.pull_requests.records
    records[reference] = replace(
        records[reference], head_commit=NEWEST_COMMIT.object_hash
    )
    list_review(
        world=reviewing_world,
        work=reviewing_world.reference_of(item_identifier="paint-door"),
        days_ago=3,
    )
    return reviewing_world


@pytest.mark.parametrize(
    ("review", "is_sent"),
    [
        (review_of(), True),
        (review_of(state=ReviewState.CHANGES_REQUESTED), True),
        (review_of(state=ReviewState.COMMENTED, body="Fine so far."), True),
        (review_of(state=ReviewState.PENDING), False),
        (review_of(state=ReviewState.DISMISSED), False),
        (review_of(login=COLLEAGUE.login), False),
        (review_of(days_ago=4), False),
        (review_of(commit=EARLIER_COMMIT), False),
    ],
    ids=[
        "approved",
        "changes requested",
        "commented",
        "not sent",
        "dismissed",
        "by a colleague",
        "before it was listed",
        "of an earlier commit",
    ],
)
def test_a_listed_review_is_sent_once_the_owner_reviewed_the_newest_commit(
    review: RestReview, is_sent: bool, review_listing_world: ObservedWorld
):
    """
    Whatever their verdict is, but not while GitHub shows it to them alone.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    review_listing_world.pull_requests.reviews[reference] = [review]

    observed = review_listing_world.observed(item_identifier="paint-door")

    assert observed.pull_request.is_review_sent is is_sent


@pytest.mark.parametrize(
    ("body", "is_sent"),
    [("Why red?", True), ("Important: the red is wrong.", False)],
    ids=["typed by the owner", "posted by an assistant"],
)
def test_a_review_of_comments_alone_is_the_owners_when_they_typed_one(
    body: str, is_sent: bool, review_listing_world: ObservedWorld
):
    """
    An answer an assistant posts under their account is a review on GitHub too.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = review_listing_world.pull_requests
    review = review_of(state=ReviewState.COMMENTED)
    source.reviews[reference] = [review]
    source.review_comments[FORK] = (
        replace(comment_on(number=7, body=body), review_identifier=review.identifier),
    )

    observed = review_listing_world.observed(item_identifier="paint-door")

    assert observed.pull_request.is_review_sent is is_sent


def test_a_review_that_only_answers_in_existing_threads_is_no_review(
    review_listing_world: ObservedWorld,
):
    """
    Nobody looked at the change to say that a proposal is fine.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = review_listing_world.pull_requests
    review = review_of(state=ReviewState.COMMENTED)
    source.reviews[reference] = [review]
    source.review_comments[FORK] = (
        replace(
            comment_on(number=7, body="Sounds good"),
            review_identifier=review.identifier,
            answered_comment=12,
        ),
    )

    observed = review_listing_world.observed(item_identifier="paint-door")

    assert not observed.pull_request.is_review_sent


@pytest.mark.parametrize("state", [ReviewState.APPROVED, ReviewState.CHANGES_REQUESTED])
@pytest.mark.parametrize(
    ("body", "is_sent"),
    [("Nice red.", True), ("Important: the red is wrong.", False)],
    ids=["typed by the owner", "posted by an assistant"],
)
def test_a_verdict_with_words_is_the_owners_when_they_typed_them(
    state: ReviewState, body: str, is_sent: bool, review_listing_world: ObservedWorld
):
    """
    An assistant can send a verdict under their account too.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    review_listing_world.pull_requests.reviews[reference] = [
        review_of(state=state, body=body)
    ]

    observed = review_listing_world.observed(item_identifier="paint-door")

    assert observed.pull_request.is_review_sent is is_sent


def test_a_listed_review_is_seen_once_for_each_commit_it_is_of(
    review_listing_world: ObservedWorld,
):
    """
    On the day it was sent, also when it holds no comment on a line.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    review_listing_world.pull_requests.reviews[reference] = [
        review_of(commit=EARLIER_COMMIT, days_ago=4),
        review_of(commit=EARLIER_COMMIT, days_ago=3),
        review_of(state=ReviewState.CHANGES_REQUESTED, days_ago=2),
        review_of(days_ago=1),
    ]

    assert [review.day for review in review_listing_world.look().sent_reviews] == [
        (LOOK - timedelta(days=days_ago)).date() for days_ago in (3, 2)
    ]


def test_a_pull_request_listed_by_its_number_is_read_and_one_never_listed_is_not(
    reviewing_world: ObservedWorld,
):
    """
    Both were approved.
    """
    source = reviewing_world.pull_requests
    for number in (11, 12):
        reference = PullRequestReference(repository=FORK, number=number)
        source.records[reference] = replace(
            OPEN, author=OWNER_ACCOUNT, head_commit=NEWEST_COMMIT.object_hash
        )
        source.reviews[reference] = [review_of()]
    list_review(
        world=reviewing_world,
        work=IssueReference(repository=FORK, number=11),
        days_ago=3,
    )

    waiting = reviewing_world.look().waiting_pull_requests

    assert {seen.number: seen.is_review_sent for seen in waiting} == {
        11: True,
        12: False,
    }
    assert source.reviews_looked_up == [
        PullRequestReference(repository=FORK, number=11)
    ]


def show_beside_list(
    *, world: ObservedWorld, work: WorkReference, task_kind: TaskKind, days_ago: int = 1
) -> None:
    """
    :param world: A world.
    :param work: What the page showed on no list.
    :param task_kind: What the owner was to do.
    :param days_ago: How many days before the look it was last shown.
    """
    ShownDays(
        entries=(
            ShownEntry(
                identifier="beside",
                last_day=(LOOK - timedelta(days=days_ago)).date(),
                title="Beside the list",
                work=work,
                task_kind=task_kind,
            ),
        )
    ).write_to(folder=world.private_folder)


@pytest.mark.parametrize(
    ("commit", "days_ago", "task_kind", "covers_newest_commit"),
    [
        (NEWEST_COMMIT, 5, TaskKind.REVIEW, [True]),
        (NEWEST_COMMIT, 30, TaskKind.REVIEW, [True]),
        (EARLIER_COMMIT, 5, TaskKind.REVIEW, [False]),
        (NEWEST_COMMIT, 5, TaskKind.READ, []),
    ],
    ids=["reviewed", "long ago", "of an earlier commit", "only to be read"],
)
def test_a_review_asked_for_beside_the_list_is_seen_sent(
    commit: GitCommit,
    days_ago: int,
    task_kind: TaskKind,
    covers_newest_commit: list[bool],
    reviewing_world: ObservedWorld,
):
    """
    Of a colleague's pull request no plan names and nobody asked them on GitHub.
    """
    reference = PullRequestReference(repository=FORK, number=15)
    source = reviewing_world.pull_requests
    source.records[reference] = replace(
        OPEN, author=COLLEAGUE, head_commit=NEWEST_COMMIT.object_hash
    )
    source.reviews[reference] = [review_of(commit=commit, days_ago=days_ago)]
    show_beside_list(
        world=reviewing_world,
        work=IssueReference(repository=FORK, number=15),
        task_kind=task_kind,
        days_ago=days_ago,
    )

    sent = reviewing_world.look().sent_reviews

    assert [review.covers_newest_commit for review in sent] == covers_newest_commit


@pytest.mark.parametrize("days_ago", [1, 20])
def test_an_issue_shown_beside_the_list_is_seen_closed(
    days_ago: int, listing_world: ObservedWorld
):
    """
    As one of the list is, however long ago it was shown.
    """
    work = IssueReference(repository=FORK, number=31)
    show_beside_list(
        world=listing_world, work=work, task_kind=TaskKind.BUILD, days_ago=days_ago
    )

    works = merged_works(observations=listing_world.look())

    assert [seen.work for seen in works] == [work]


@pytest.mark.parametrize(
    ("merged_days_ago", "is_read"), [(2, True), (20, False)], ids=["lately", "before"]
)
def test_the_reviews_of_a_merged_pull_request_are_read_only_for_a_while(
    merged_days_ago: int, is_read: bool, review_listing_world: ObservedWorld
):
    """
    So that a look gets no slower with every list; an open one is always read.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    source = review_listing_world.pull_requests
    list_review(
        world=review_listing_world,
        work=review_listing_world.reference_of(item_identifier="paint-door"),
        days_ago=30,
    )
    source.records[reference] = replace(
        MERGED, merged_at=LOOK - timedelta(days=merged_days_ago)
    )

    review_listing_world.look()

    assert source.reviews_looked_up == ([reference] if is_read else [])


def test_an_open_pull_request_is_counted_anew_only_at_a_new_commit(
    reviewing_world: ObservedWorld,
):
    """
    Counting its lines takes a read of all its files.
    """
    reference = PullRequestReference(repository=FORK, number=7)
    records = reviewing_world.pull_requests.records
    counts = []
    for head_commit, line_count in (("a1", 120), ("a1", 300), ("b2", 300)):
        records[reference] = replace(
            OPEN, head_commit=head_commit, changed_line_count=line_count
        )
        observed = reviewing_world.observed(item_identifier="paint-door")
        counts.append(observed.pull_request.changed_line_count)

    assert counts == [120, 120, 300]


# %% papers


def test_the_days_of_a_paper_are_those_of_the_owners_commits(
    observed_world: ObservedWorld,
):
    """
    Or of a session they ran; on any branch, each day once, and the commits of the
    others do not count.
    """
    paper = Repository(owner="someone", name="paper")
    dated = DatedRepository.create_under(
        remote_root=observed_world.remote_root, repository=paper
    )
    for author_email, day in (
        ("colleague@example.com", FIRST_DAY),
        ("me@example.com", LATER_DAY),
        ("me@example.com", LATER_DAY),
    ):
        dated.commit(subject="Write", day=day, author_email=author_email)
    dated.start_branch(branch_name="answer")
    answer_day, session_day, named_day = (
        LATER_DAY + timedelta(days=days) for days in (2, 3, 4)
    )
    dated.commit(subject="Answer", day=answer_day, author_email="me@example.com")
    dated.commit(subject="Polish", day=session_day, author_email="session@example.com")
    dated.commit(
        subject="Send",
        day=named_day,
        author_name="Some One",
        author_email="elsewhere@example.com",
    )
    owner = replace(
        OWNER,
        commit_names=("some one",),
        paper_repositories=(paper,),
        session_emails=("Session@example.com",),
    )
    world = replace(observed_world, owner=owner)

    assert world.look().paper_days == (
        PaperDay(repository=paper, day=LATER_DAY),
        PaperDay(repository=paper, day=answer_day),
        PaperDay(repository=paper, day=session_day),
        PaperDay(repository=paper, day=named_day),
    )


def test_lines_are_asked_of_the_repository_the_plan_names_today(
    observed_world: ObservedWorld,
):
    """
    A repository renamed since the work was finished is read by its new name.
    """
    before = plan_of(finishing(pull_request_number=7))
    before["default_repository"] = "someone/old-name"
    observed_world.notes.save_plans(before, day=PLANNED_DAY)
    observed_world.notes.save_plans(plan_of(landed_item_count=1), day=LATER_DAY)
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = replace(MERGED, changed_line_count=120)

    assert observed_world.observed(item_identifier="paint-door").changed_line_count == (
        120
    )


def test_finished_work_without_an_area_takes_the_one_its_plan_names_today(
    observed_world: ObservedWorld,
):
    """
    Plans name areas since later than most work was finished.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=FIRST_DAY)
    observed_world.notes.save_plans(plan_of(landed_item_count=1), day=PLANNED_DAY)
    observed_world.notes.save_plans(
        plan_of(landed_item_count=1, focus=["tooling"]), day=LATER_DAY
    )

    assert observed_world.observed(item_identifier="paint-door").focus_area_name == (
        "tooling"
    )


def test_work_a_merge_finished_was_finished_on_the_day_of_the_merge(
    observed_world: ObservedWorld,
):
    """
    A first look finds old merges too, which were not all done that day.
    """
    observed_world.landing_repositories = ()
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )
    merged = replace(MERGED, merges_into_default_branch=True)
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = merged

    end = observed_world.observed(item_identifier="paint-door").end

    assert end.seen_at == merged.merged_at.date()


def test_a_pull_request_merged_in_a_fork_does_not_end_its_work(
    observed_world: ObservedWorld,
):
    """
    Work that ends up upstream is not finished by a merge in the fork.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = replace(MERGED, merges_into_default_branch=True)

    assert observed_world.observed(item_identifier="paint-door").end is None


def test_a_pull_request_closed_in_a_fork_is_a_likely_end(
    observed_world: ObservedWorld,
):
    """
    Given up there, the work may be over.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = PullRequestRecord(state=RestPullRequestState.CLOSED)

    end = observed_world.observed(item_identifier="paint-door").end

    assert state_and_certainty(end=end) == (
        SetAsideReason.SUPERSEDED,
        ObservationCertainty.LIKELY,
    )


def test_a_fork_whose_pull_requests_cannot_be_read_is_named(
    observed_world: ObservedWorld,
):
    """
    So that nobody takes the missing signs for open work.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )
    observed_world.pull_requests.read_failures[FORK] = GitHubUnreachableError(
        method="GET", path="pulls/7", reason="gone"
    )

    sources = observed_world.look().source_by_name

    assert sources[f"pull requests of {FORK}"].problem is not None


# %% the last real change


def last_change(*, world: ObservedWorld) -> date:
    """
    :param world: A world whose plan holds the item.
    :return: The last day something real happened to it.
    """
    return world.observed(item_identifier="paint-door").last_real_change


def test_a_new_sentence_is_a_real_change(observed_world: ObservedWorld):
    """
    Writing something new about an item counts.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    observed_world.notes.save_plans(
        plan_of(finishing(notes="Use blue paint.")), day=LATER_DAY
    )

    assert last_change(world=observed_world) == LATER_DAY


def test_a_new_status_is_no_real_change(observed_world: ObservedWorld):
    """
    What tools keep up to date does not count.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    observed_world.notes.save_plans(
        plan_of(finishing(status=ItemStatus.BLOCKED.value)), day=LATER_DAY
    )

    assert last_change(world=observed_world) == PLANNED_DAY


def test_a_save_rewriting_many_items_is_no_real_change(
    observed_world: ObservedWorld,
):
    """
    A bulk edit changes nothing about each item.
    """
    others = [f"other-{number}" for number in range(5)]
    observed_world.notes.save_plans(
        plan_of(finishing(), *(manifest_item(other) for other in others)),
        day=PLANNED_DAY,
    )
    observed_world.notes.save_plans(
        plan_of(
            finishing(notes="Checked the door."),
            *(manifest_item(other, notes=f"Checked {other}.") for other in others),
        ),
        day=LATER_DAY,
    )

    assert last_change(world=observed_world) == PLANNED_DAY


def test_an_item_moved_to_another_plan_keeps_its_age(observed_world: ObservedWorld):
    """
    The same words in another plan are no new work.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    observed_world.notes.save_plans(
        plan_of(manifest_item("other")),
        plan_of(finishing(), id="house"),
        day=LATER_DAY,
    )
    moved = observed_world.reference_of(item_identifier="paint-door", plan_id="house")

    assert (
        observed_world.look().work_by_name[moved.text].last_real_change == PLANNED_DAY
    )


@pytest.mark.parametrize(
    ("author_name", "expected"),
    [("Someone", LATER_DAY), ("some-app[bot]", PLANNED_DAY)],
)
def test_a_commit_a_person_wrote_is_a_real_change(
    author_name: str, expected: date, observed_world: ObservedWorld
):
    """
    A commit on the work's branch counts, unless an app wrote it.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    observed_world.fork.start_branch(branch_name="paint-door")
    observed_world.fork.commit(
        subject="Paint it red", day=LATER_DAY, author_name=author_name
    )
    observed_world.fork.return_to_default_branch()

    assert last_change(world=observed_world) == expected


def test_a_commit_of_the_branch_below_is_no_change_of_the_work_above(
    observed_world: ObservedWorld,
):
    """
    Work stacked on other work is not touched by the other's commits.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(), manifest_item("varnish-door")), day=PLANNED_DAY
    )
    observed_world.fork.start_branch(branch_name="varnish-door")
    observed_world.fork.commit(subject="Varnish it", day=LATER_DAY)
    observed_world.fork.start_branch(branch_name="paint-door")
    observed_world.fork.commit(subject="Paint it red", day=PLANNED_DAY)
    observed_world.fork.return_to_default_branch()

    assert last_change(world=observed_world) == PLANNED_DAY


# %% what was begun


def test_work_with_a_commit_of_its_own_is_started(observed_world: ObservedWorld):
    """
    On the day of the first one.
    """
    paint_on_branch(world=observed_world)

    work = observed_world.observed(item_identifier="paint-door")

    assert (work.is_started, work.started_on) == (True, LATER_DAY)


@pytest.mark.parametrize(
    ("item", "is_started"),
    [
        ({}, False),
        ({"status": ItemStatus.IN_PROGRESS.value}, True),
        ({"status": ItemStatus.IN_PROGRESS.value, "branch": None}, False),
        ({"status": ItemStatus.BLOCKED.value}, False),
        ({"pull_request_number": 7}, True),
    ],
)
def test_work_without_a_commit_is_started_by_its_branch_or_its_pull_request(
    item: dict[str, Any], is_started: bool, observed_world: ObservedWorld
):
    """
    On the day its plan first said so; a status without a branch may be about someone
    else's work, and a blocked item may only wait.
    """
    observed_world.notes.save_plans(plan_of(finishing(**item)), day=PLANNED_DAY)

    work = observed_world.observed(item_identifier="paint-door")

    assert (work.is_started, work.started_on) == (
        is_started,
        PLANNED_DAY if is_started else None,
    )


def test_a_branch_in_the_repository_starts_the_work(observed_world: ObservedWorld):
    """
    Although nothing was committed to it and the plan says nothing.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    observed_world.fork.start_branch(branch_name="paint-door")
    observed_world.fork.return_to_default_branch()

    assert observed_world.observed(item_identifier="paint-door").is_started


def test_a_plan_recording_the_start_before_the_first_commit_dates_it(
    observed_world: ObservedWorld,
):
    """
    Work is never younger than its plan says it is.
    """
    paint_on_branch(world=observed_world)
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )

    assert observed_world.observed(item_identifier="paint-door").started_on == (
        PLANNED_DAY
    )


# %% what the work waits for


def test_work_waits_for_the_items_its_plan_names(observed_world: ObservedWorld):
    """
    Every item of a plan it names whole, over or not.
    """
    observed_world.notes.save_plans(
        plan_of(
            manifest_item("sand-door"),
            finishing(depends_on=["sand-door", "house/*"]),
        ),
        plan_of(
            manifest_item("buy-paint"),
            manifest_item("lay-floor", status=ItemStatus.DONE.value),
            id="house",
        ),
        day=PLANNED_DAY,
    )

    assert observed_world.observed(item_identifier="paint-door").waits_for == (
        observed_world.reference_of(item_identifier="sand-door"),
        observed_world.reference_of(item_identifier="buy-paint", plan_id="house"),
        observed_world.reference_of(item_identifier="lay-floor", plan_id="house"),
    )
    assert observed_world.observed(item_identifier="sand-door").waits_for == ()


def test_work_names_its_place_on_the_plan_site(observed_world: ObservedWorld):
    """
    So that every page naming it can link to it.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    reference = observed_world.reference_of(item_identifier="paint-door")

    page_url = observed_world.observed(item_identifier="paint-door").page_url

    assert page_url == SiteAddress(
        site_url="https://plans.example",
        listed_repositories=(reference.notes_repository,),
    ).item_url(
        repository=reference.notes_repository,
        plan_identifier=reference.plan_id,
        item_identifier=reference.item_identifier,
    )


# %% the days a plan names


@pytest.mark.parametrize(
    ("notes", "expected"),
    [
        ("The deadline is 2030-04-15.", [(date(2030, 4, 15), DateMeaning.DEADLINE)]),
        (
            "Show it at the workshop on 3 April.",
            [(date(2030, 4, 3), DateMeaning.EVENT)],
        ),
        ("Have it ready by 2030-03-20.", [(date(2030, 3, 20), DateMeaning.OWN_TARGET)]),
        ("Measured on 2030-01-09.", []),
        ("The deadline was 2029-12-01.", []),
    ],
)
def test_a_sentence_naming_a_day_is_a_likely_date(
    notes: str,
    expected: list[tuple[date, DateMeaning]],
    observed_world: ObservedWorld,
):
    """
    A day with a meaning is noted with it, one long past or without a meaning is not.
    """
    observed_world.notes.save_plans(plan_of(finishing(notes=notes)), day=PLANNED_DAY)

    dates = observed_world.observed(item_identifier="paint-door").dates

    assert [(named.day, named.meaning) for named in dates] == expected
    assert {named.certainty for named in dates} <= {ObservationCertainty.LIKELY}


# %% looking again

NEXT_LOOK = LOOK + timedelta(days=1)
"""
The look a day later.
"""


def test_a_proof_keeps_the_day_it_was_first_seen(observed_world: ObservedWorld):
    """
    Seeing the same proof again does not make it new.
    """
    observed_world.upstream.commit(subject="Paint the door (#12)", day=LATER_DAY)
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    first = observed_world.observed(item_identifier="paint-door")

    second = observed_world.observed(item_identifier="paint-door", made_at=NEXT_LOOK)

    assert first.end.seen_at == LOOK.date()
    assert second == first


def test_a_plan_that_cannot_be_read_keeps_what_was_seen_before(
    observed_world: ObservedWorld,
):
    """
    A notes repository that is gone is a problem of that source, and its work stays.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    before = observed_world.look()
    notes_repository = observed_world.notes.dated_repository
    DirectoryTree(root=notes_repository.git.working_directory).remove()

    after = observed_world.look(made_at=NEXT_LOOK)

    source = after.source_by_name[notes_repository.repository.full_name]
    assert after.works == before.works
    assert source.read_at == LOOK
    assert source.problem is not None


def test_an_upstream_never_read_proves_nothing(observed_world: ObservedWorld):
    """
    Without the upstream, a merge in the fork is not taken for the end of the work.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(pull_request_number=7)), day=PLANNED_DAY
    )
    observed_world.pull_requests.records[
        PullRequestReference(repository=FORK, number=7)
    ] = replace(MERGED, merges_into_default_branch=True)
    DirectoryTree(root=observed_world.upstream.git.working_directory).remove()

    observations = observed_world.look()

    source = observations.source_by_name[UPSTREAM.full_name]
    assert [work.end for work in observations.works] == [None]
    assert source.read_at is None
    assert source.problem is not None


def test_an_end_only_the_upstream_shows_stays_while_it_cannot_be_read(
    observed_world: ObservedWorld,
):
    """
    A proof seen before is not forgotten because its source fails.
    """
    observed_world.upstream.commit(subject="Paint the door (#12)", day=LATER_DAY)
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    first = observed_world.observed(item_identifier="paint-door")
    DirectoryTree(root=observed_world.upstream.git.working_directory).remove()

    assert (
        observed_world.observed(item_identifier="paint-door", made_at=NEXT_LOOK)
        == first
    )


def test_a_sign_that_is_gone_is_forgotten_although_an_unrelated_source_fails(
    observed_world: ObservedWorld,
):
    """
    The sentence was taken out of the plan, and only another item's repository is gone.
    """
    elsewhere = manifest_item("mow-lawn", repository="team/gone")
    observed_world.notes.save_plans(
        plan_of(finishing(notes="Superseded by the new door."), elsewhere),
        day=PLANNED_DAY,
    )
    first = observed_world.observed(item_identifier="paint-door")
    observed_world.notes.save_plans(plan_of(finishing(), elsewhere), day=LATER_DAY)

    second = observed_world.look(made_at=NEXT_LOOK)

    assert first.end.state is SetAsideReason.SUPERSEDED
    assert second.source_by_name["team/gone"].problem is not None
    assert [work.end for work in second.works] == [None, None]


# %% the command


def gather_state(
    *options: str, world: ObservedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Run the command.

    :param options: Its further options.
    :param world: What it looks at.
    :param monkeypatch: Puts the world's pull requests in place of GitHub's.
    """
    monkeypatch.setattr(
        GitHubPullRequestSource, "from_environment", lambda **_: world.pull_requests
    )
    recommender_app(
        [
            "gather-state",
            *("--private-folder", world.private_folder.as_posix()),
            *("--registry", str(world.notes.dated_repository.repository)),
            *("--landing-repository", str(UPSTREAM)),
            *("--remote-root", world.remote_root.as_posix()),
            *options,
        ],
        result_action="return_value",
    )


def test_the_command_writes_what_the_look_sees(
    observed_world: ObservedWorld,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    The observations file holds the work, and each source that could not be read is
    named.
    """
    observed_world.notes.save_plans(
        plan_of(finishing(status=ItemStatus.DEFERRED.value)), day=PLANNED_DAY
    )
    missing = Repository(owner="team", name="gone")

    gather_state(
        *("--landing-repository", str(missing)),
        world=observed_world,
        monkeypatch=monkeypatch,
    )

    written = Observations.read_from(folder=observed_world.private_folder)
    work = written.work_by_name[
        observed_world.reference_of(item_identifier="paint-door").text
    ]
    assert work.certain_end.state is SetAsideReason.DEFERRED
    assert written.source_by_name[missing.full_name].problem is not None
    assert f"{missing} could not be read" in capsys.readouterr().err


def test_the_command_rebuilds_a_broken_observations_file_only_when_asked(
    observed_world: ObservedWorld, monkeypatch: pytest.MonkeyPatch
):
    """
    Until then the error names the file.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    broken = TextFile(path=observed_world.private_folder / Observations.file_name)
    broken.write(text='{"works": [')

    with pytest.raises(ValidationError, match=Observations.file_name):
        gather_state(world=observed_world, monkeypatch=monkeypatch)
    gather_state("--rebuild", world=observed_world, monkeypatch=monkeypatch)

    rebuilt = Observations.read_from(folder=observed_world.private_folder)
    assert [work.work.item_identifier for work in rebuilt.works] == ["paint-door"]


def test_the_command_leaves_out_the_saves_it_is_given(
    observed_world: ObservedWorld, monkeypatch: pytest.MonkeyPatch
):
    """
    By the full hash the error names.
    """
    observed_world.notes.save_plans(plan_of(finishing()), day=PLANNED_DAY)
    broken = observed_world.notes.save_manifest_text(
        plan_id=plan_of()["id"], text="items: [", day=LATER_DAY
    )

    gather_state(
        *("--skipped-plan-version", broken.object_hash),
        world=observed_world,
        monkeypatch=monkeypatch,
    )

    written = Observations.read_from(folder=observed_world.private_folder)
    assert [work.work.item_identifier for work in written.works] == ["paint-door"]


# %% issues of accounts that go first

CLIENT = GitHubAccount(login="Bakery-Client")
"""
An account whose issues the owner wants first.
"""


def clients_issue(*, number: int, **fields: Any) -> DatedIssue:
    """
    :param number: Its number in the fork.
    :param fields: What else GitHub says of it.
    :return: An open issue the client opened there, assigned to nobody.
    """
    issue = listed_on_github(number=number, pull_request=None, closed_at=None)
    return replace(issue, **{"author": CLIENT, **fields})


def with_clients_issues(*, world: ObservedWorld) -> ObservedWorld:
    """
    :param world: A world without plans.
    :return: It with an owner who wants the client's issues first, of which #41 and #42
        wait for them.
    """
    OwnerSettings(
        priority_issue_authors=(GitHubAccount(login="bakery-client"),)
    ).write_to(folder=world.private_folder)
    world.pull_requests.reading_account = OWNER_ACCOUNT
    world.pull_requests.dated_issues[FORK] = [
        clients_issue(number=41),
        clients_issue(number=42, assignees=(COLLEAGUE, OWNER_ACCOUNT)),
        clients_issue(number=43, assignees=(COLLEAGUE,)),
        clients_issue(number=44, author=COLLEAGUE),
        clients_issue(number=45, closed_at=CLOSED_AT),
        clients_issue(number=46, listed_pull_request=ListedPullRequest()),
    ]
    return replace(
        world,
        owner=OwnerIdentity(
            other_repositories=(
                RepositoryOfArea(repository=FORK, focus_area_name="startup"),
            )
        ),
    )


def test_the_open_issues_of_a_named_account_that_wait_for_the_owner_are_seen(
    observed_world: ObservedWorld,
):
    """
    Assigned to nobody or to the owner too; in a repository no plan covers.
    """
    issues = with_clients_issues(world=observed_world).look().priority_issues

    assert [issue.work.number for issue in issues] == [41, 42]
    first = issues[0]
    assert (first.title, first.author, first.opened_at, first.focus_area_name) == (
        "Fetch bucket 41",
        CLIENT,
        LOOK - timedelta(days=9),
        "startup",
    )


def test_such_an_issue_stays_while_its_repository_cannot_be_read(
    observed_world: ObservedWorld,
):
    """
    As it was last seen.
    """
    client_world = with_clients_issues(world=observed_world)
    before = client_world.look()
    client_world.pull_requests.read_failures[FORK] = GitHubUnreachableError(
        method="GET", path="issues", reason="gone"
    )

    after = client_world.look(made_at=NEXT_LOOK)

    assert after.priority_issues == before.priority_issues != ()


def test_issues_stay_and_are_told_of_while_their_repository_refuses_them(
    observed_world: ObservedWorld,
):
    """
    Its pull requests can still be read.
    """
    client_world = with_clients_issues(world=observed_world)
    before = client_world.look()
    client_world.pull_requests.dated_issues.pop(FORK)
    client_world.pull_requests.issue_refusals[FORK] = GitHubUnreachableError(
        method="GET", path="issues", reason="gone"
    )

    after = client_world.look(made_at=NEXT_LOOK)

    assert after.priority_issues == before.priority_issues != ()
    assert (before.unread_repository_count, after.unread_repository_count) == (0, 1)
