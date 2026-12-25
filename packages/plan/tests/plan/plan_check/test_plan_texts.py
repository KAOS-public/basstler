"""
Tests for the faults :mod:`basstler.plan.plan_check` finds beside the items: in a plan's
roadmap and descriptions, and on its tracking issue.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import PurePosixPath

import pytest

from basstler.github.repository import Repository
from basstler.plan.model import ItemStatus, PlanDocument
from basstler.plan.plan_check.finding import Certainty, FaultKind, NotCheckedReason

from basstler.plan.plan_check.written_plans import DatedText

from basstler_testing.recorded_pull_requests import RecordedPullRequestSource
from basstler_testing.constants.paths import DatasetLocation
from basstler.text_file import TextFile

from .conftest import REPOSITORY, Bakery, tracking_issue

ROADMAP = DatasetLocation.PLAN_CHECK.value / "roadmap.md"
"""
A roadmap whose entries each hold one fault or none.
"""

# %% roadmaps and descriptions


def test_every_entry_of_a_roadmap_is_checked(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Each faulty entry is a finding of its own, quoted.
    """
    bakery.write_plan(
        identifier="counter", items=[{}], roadmap=TextFile(path=ROADMAP).read()
    )

    findings = bakery.report(pull_requests=pull_requests).findings

    assert {
        (finding.kind, finding.evidence[0].quote)
        for finding in findings
        if finding.part == "counter roadmap"
    } == {
        (FaultKind.NAME_GONE, "Keep light_the_wood lit."),
        (FaultKind.HELD_BY_ENDED_WORK, "Waits for #7."),
        (FaultKind.HELD_BY_ENDED_WORK, "`proofing-box` lands first."),
        (FaultKind.DATE_PASSED, "Open by June 20."),
        (FaultKind.HELD_BY_ENDED_WORK, "`cellar-shelves` lands first."),
    }


def test_a_description_is_checked(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A name that is gone is found in a plan's, a wave's and a track's description.
    """
    text = "Keep light_the_wood."
    bakery.write_plan(
        identifier="counter",
        description=text,
        waves=[{"id": "bread", "name": "Bread", "description": text}],
        tracks=[{"id": "dough", "name": "Dough", "wave": "bread", "description": text}],
        items=[{"track": "dough"}],
    )

    findings = bakery.findings(pull_requests=pull_requests, kind=FaultKind.NAME_GONE)

    assert [finding.part for finding in findings][1:] == [
        "counter description",
        "counter wave bread",
        "counter track dough",
    ]


def test_a_plan_with_nothing_underway_is_not_read(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    What a parked plan says is not acted on, so it misleads no one.
    """
    bakery.write_plan(
        identifier="counter",
        description="Keep light_the_wood.",
        items=[{"status": ItemStatus.DEFERRED.value}],
    )

    findings = bakery.findings(pull_requests=pull_requests, kind=FaultKind.NAME_GONE)

    assert [finding.part for finding in findings] == ["bakery/chimney"]


# %% items that are gone


def parts_naming_a_gone_item(
    *, bakery: Bakery, pull_requests: RecordedPullRequestSource
) -> set[str]:
    """
    :param bakery: The project.
    :param pull_requests: What GitHub says.
    :return: The parts of plans reported for naming an item no plan holds.
    """
    return {
        finding.part
        for finding in bakery.findings(
            pull_requests=pull_requests, kind=FaultKind.HELD_BY_ENDED_WORK
        )
        for evidence in finding.evidence
        if evidence.quote.endswith("which no plan holds any more")
    }


def test_an_item_no_plan_holds_is_gone_wherever_it_is_named(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The text needs no word of waiting, as whoever looks for the item finds nothing.

    A word no plan held is no item, and a sentence may say itself that one was replaced.
    """
    expected = {
        "See `cellar-shelves`.": True,
        "See bakery/cellar-shelves.": True,
        "Replaces cellar-shelves.": False,
        "See `proofing-box`.": False,
        "See `sourdough`.": False,
        "See `well-known`.": False,
        "See kitchen/cellar-shelves/plank.py.": False,
    }
    bakery.write_plan(
        identifier="counter", items=[{"notes": notes} for notes in expected]
    )

    gone = parts_naming_a_gone_item(bakery=bakery, pull_requests=pull_requests)

    assert {
        notes: f"counter/item-{number}" in gone for number, notes in enumerate(expected)
    } == expected


@pytest.fixture
def left_plans(bakery: Bakery) -> dict[str, bool]:
    """
    Take items out of the plan ``store``, one of them into another plan, then add one
    whose id opens as that of one taken out.

    :return: Whether each of them is gone, by its id.
    """
    expected = {
        "closed-shelf": True,
        "done-shelf": False,
        "merged-shelf": False,
        "side-shelf": False,
        "courier-shelf": False,
        "far-shelf": False,
        "top-shelf": True,
        "moved-shelf": False,
    }
    fields = {
        "closed-shelf": {"pull_request_number": 9},
        "done-shelf": {"status": ItemStatus.DONE.value},
        "merged-shelf": {"branch": "dough-mixer"},
        "side-shelf": {"pull_request_number": 10},
        "courier-shelf": {"pull_request_number": 3, "repository": "cook/courier"},
        "far-shelf": {"pull_request_number": 404},
        "top-shelf": {},
        "moved-shelf": {},
    }
    bakery.write_plan(
        identifier="store",
        items=[{"id": identifier, **fields[identifier]} for identifier in expected],
    )
    bakery.write_plan(identifier="cellar", items=[{"id": "moved-shelf"}])
    bakery.write_plan(identifier="store", items=[{}])
    bakery.write_plan(identifier="store", items=[{}, {"id": "top-shelf-two"}])
    return expected


def test_an_item_that_landed_or_moved_is_not_gone(
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    left_plans: dict[str, bool],
):
    """
    Done, merged by its branch or its pull request, held by another plan, or with a pull
    request that is not read or not known: nothing shows that it is gone.
    """
    bakery.write_plan(
        identifier="counter",
        items=[{"notes": f"Builds on {identifier}."} for identifier in left_plans],
    )

    gone = parts_naming_a_gone_item(bakery=bakery, pull_requests=pull_requests)

    assert {
        identifier: f"counter/item-{number}" in gone
        for number, identifier in enumerate(left_plans)
    } == left_plans


@pytest.mark.usefixtures("left_plans")
def test_a_removed_item_whose_pull_request_was_not_read_is_not_checked(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Neither another repository's number nor one GitHub does not know says how it ended.
    """
    bakery.write_plan(
        identifier="counter",
        items=[
            {"notes": "Waits for courier-shelf."},
            {"notes": "Waits for far-shelf."},
        ],
    )

    report = bakery.report(pull_requests=pull_requests)

    assert {
        unchecked.subject: unchecked.reason
        for unchecked in report.not_checked
        if "counter" in unchecked.subject
    } == {
        "cook/courier#3 of courier-shelf of counter/item-0": (
            NotCheckedReason.OTHER_REPOSITORY
        ),
        "cook/bakery#404 of far-shelf of counter/item-1": (
            NotCheckedReason.UNKNOWN_NUMBER
        ),
    }


# %% when a text was written


def test_a_text_is_as_old_as_its_latest_line(bakery: Bakery):
    """
    Whoever changed a line of it read the rest.
    """
    manifest = PlanDocument.MANIFEST.path_within_notes_branch(plan_identifier="bakery")
    roadmap = PlanDocument.ROADMAP.path_within_notes_branch(plan_identifier="bakery")
    text = bakery.repository.published_file(path=PurePosixPath(manifest))
    bakery.write_notes(files={roadmap: "# Bakery\n\n- Bake early,\n  and bake.\n"})
    line = "Rolls for breakfast. Starts after #7 merges."
    bakery.write_notes(
        files={
            manifest: text.replace(line, f"{line}\n      Twice a day."),
            roadmap: "# Bakery\n\n- Bake early,\n  and bake a lot.\n",
        }
    )
    plan = next(
        plan
        for plan in bakery.check(pull_requests=RecordedPullRequestSource()).plans.plans
        if plan.manifest.identifier == "bakery"
    )
    rolls = next(item for item in plan.items if item.item.identifier == "rolls")

    assert rolls.notes.written_at == bakery.day
    assert plan.sections[-1].texts[0].written_at == bakery.day


@pytest.mark.parametrize(
    ("text", "sentences"),
    [
        ("Bake. Then wait.", ("Bake.", "Then wait.")),
        ("Waits for PR no. #7. Then bake.", ("Waits for PR no. #7.", "Then bake.")),
        ("Is there salt? no. Then buy it.", ("Is there salt? no.", "Then buy it.")),
        ("Bake. #7 waits.", ("Bake.", "#7 waits.")),
    ],
)
def test_a_text_is_read_by_its_sentences(text: str, sentences: tuple[str, ...]):
    """
    The full stop that abbreviates the word number ends none.
    """
    dated = DatedText(text=text, written_at=datetime(2030, 1, 1, tzinfo=UTC))

    assert dated.sentences == sentences
    assert (
        tuple(
            dated.sentence_around(
                start=text.index(sentence), end=text.index(sentence) + 1
            )
            for sentence in sentences
        )
        == sentences
    )


# %% tracking issues


def test_a_plan_with_open_items_needs_its_tracking_issue_open(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A plan that records no issue, or has no open item, or lands elsewhere, needs none.
    """
    bakery.write_plan(identifier="counter", items=[{}], tracking_issue=2)
    bakery.write_plan(
        identifier="terrace",
        items=[{"status": ItemStatus.DONE.value}],
        tracking_issue=3,
    )
    bakery.write_plan(
        identifier="courier",
        items=[{}],
        tracking_issue=4,
        default_repository=Repository.parse(text="cook/courier").full_name,
    )

    findings = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.TRACKING_ISSUE_CLOSED
    )

    assert [
        (finding.part, finding.certainty, finding.evidence[0].address)
        for finding in findings
    ] == [("counter", Certainty.CERTAIN, REPOSITORY.issue_url(number=2))]


def test_a_closed_issue_of_several_plans_is_one_finding(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Opening the issue again mends them all.
    """
    for identifier in ("counter", "terrace"):
        bakery.write_plan(identifier=identifier, items=[{}], tracking_issue=2)
    bakery.write_plan(identifier="stand", items=[{}], tracking_issue=3)

    findings = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.TRACKING_ISSUE_CLOSED
    )

    assert {finding.part: finding.evidence[0].address for finding in findings} == {
        "counter, terrace": REPOSITORY.issue_url(number=2),
        "stand": REPOSITORY.issue_url(number=3),
    }


def test_an_open_tracking_issue_no_plan_records_is_found(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Any other open issue is left alone, and a plan of another repository records an
    issue there.
    """
    bakery.write_plan(
        identifier="courier",
        items=[{}],
        tracking_issue=2,
        default_repository="cook/courier",
    )
    pull_requests.issues[REPOSITORY] += [
        tracking_issue(number=2, title="[plan-tracking] terrace"),
        tracking_issue(number=3, title="The door squeaks"),
    ]

    findings = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.TRACKING_ISSUE_WITHOUT_PLAN
    )

    assert [(finding.part, finding.evidence[0].address) for finding in findings] == [
        ("terrace", REPOSITORY.issue_url(number=2))
    ]
