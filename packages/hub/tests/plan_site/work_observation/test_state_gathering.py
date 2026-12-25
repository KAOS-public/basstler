"""
Tests of what a look at the plans, their history, the merged code and the pull requests
says about each piece of work.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import pytest

from basstler.directory_tree import DirectoryTree
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.states import RestPullRequestState
from basstler.plan.model import ItemStatus
from basstler.plan_site.recommender_command import recommender_app
from basstler.recommender.observations import (
    DateMeaning,
    ObservationCertainty,
    Observations,
    ObservedEnd,
)
from basstler.recommender.private_inputs import SetAsideReason
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.recorded_pull_requests import MERGED, OPEN

from .conftest import FIRST_DAY, FORK, LOOK, UPSTREAM, ObservedWorld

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


# %% the code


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
        ({"pull_request_number": 7}, True),
    ],
)
def test_work_without_a_commit_is_started_by_its_plan_or_its_pull_request(
    item: dict[str, Any], is_started: bool, observed_world: ObservedWorld
):
    """
    No day is known then.
    """
    observed_world.notes.save_plans(plan_of(finishing(**item)), day=PLANNED_DAY)

    work = observed_world.observed(item_identifier="paint-door")

    assert (work.is_started, work.started_on) == (is_started, None)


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
    monkeypatch.setattr(
        GitHubPullRequestSource,
        "from_environment",
        lambda **_: observed_world.pull_requests,
    )
    missing = Repository(owner="team", name="gone")

    recommender_app(
        [
            "gather-state",
            *("--private-folder", observed_world.private_folder.as_posix()),
            *("--registry", str(observed_world.notes.dated_repository.repository)),
            *("--landing-repository", str(UPSTREAM)),
            *("--landing-repository", str(missing)),
            *("--remote-root", observed_world.remote_root.as_posix()),
        ],
        result_action="return_value",
    )

    written = Observations.read_from(folder=observed_world.private_folder)
    work = written.work_by_name[
        observed_world.reference_of(item_identifier="paint-door").text
    ]
    assert work.certain_end.state is SetAsideReason.DEFERRED
    assert written.source_by_name[missing.full_name].problem is not None
    assert f"{missing} could not be read" in capsys.readouterr().err
