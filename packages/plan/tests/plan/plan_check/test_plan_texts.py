"""
Tests for the faults :mod:`basstler.plan.plan_check` finds beside the items: in a plan's
roadmap and descriptions, and on its tracking issue.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.github.repository import Repository
from basstler.plan.model import ItemStatus, PlanDocument
from basstler.plan.plan_check.finding import FaultKind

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
        (FaultKind.WAIT_IS_OVER, "Waits for #7."),
        (FaultKind.WAIT_IS_OVER, "`proofing-box` lands first."),
        (FaultKind.DATE_PASSED, "Open by June 20."),
        (FaultKind.ITEM_GONE, "`cellar-shelves` lands first."),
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


def test_an_item_is_gone_where_plans_held_it_and_it_did_not_land(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    An item that landed left its plan as it should, a word no plan held is no item, and
    a text saying where its own work came from looks for nothing.
    """
    expected = {
        "Builds on `cellar-shelves`.": True,
        "Builds on `cellar-shelves` (#8).": True,
        "Builds on `cellar-shelves` (#7).": False,
        "Builds on `cellar-shelves` (cook/courier#7).": False,
        "Split from bakery/cellar-shelves.": False,
        "Folds in cellar-shelves.": False,
        "Replaces cellar-shelves.": False,
        "Builds on `proofing-box`.": False,
        "Builds on `sourdough`.": False,
        "Builds on `well-known`.": False,
    }
    bakery.write_plan(
        identifier="counter", items=[{"notes": notes} for notes in expected]
    )

    gone = {
        finding.part
        for finding in bakery.findings(
            pull_requests=pull_requests, kind=FaultKind.ITEM_GONE
        )
    }

    assert {
        notes: f"counter/item-{number}" in gone for number, notes in enumerate(expected)
    } == expected


@pytest.fixture
def left_plans(bakery: Bakery) -> dict[str, bool]:
    """
    Take items out of the plan ``store``, one of them into another plan.

    :return: Whether each of them is gone, by its id.
    """
    expected = {
        "closed-shelf": True,
        "done-shelf": False,
        "merged-shelf": False,
        "side-shelf": False,
        "courier-shelf": False,
        "moved-shelf": False,
    }
    fields = {
        "closed-shelf": {"pull_request_number": 9},
        "done-shelf": {"status": ItemStatus.DONE.value},
        "merged-shelf": {"branch": "dough-mixer"},
        "side-shelf": {"pull_request_number": 10},
        "courier-shelf": {"pull_request_number": 3, "repository": "cook/courier"},
        "moved-shelf": {},
    }
    bakery.write_plan(
        identifier="store",
        items=[{"id": identifier, **fields[identifier]} for identifier in expected],
    )
    bakery.write_plan(identifier="cellar", items=[{"id": "moved-shelf"}])
    bakery.write_plan(identifier="store", items=[{}])
    return expected


def test_an_item_that_landed_or_moved_is_not_gone(
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    left_plans: dict[str, bool],
):
    """
    Done, merged by its branch or its pull request, held by another plan, or landing in
    a repository that is not read: nothing shows that it is gone.
    """
    bakery.write_plan(
        identifier="counter",
        items=[{"notes": f"Builds on {identifier}."} for identifier in left_plans],
    )

    gone = {
        finding.part
        for finding in bakery.findings(
            pull_requests=pull_requests, kind=FaultKind.ITEM_GONE
        )
    }

    assert {
        identifier: f"counter/item-{number}" in gone
        for number, identifier in enumerate(left_plans)
    } == left_plans


@pytest.mark.usefixtures("left_plans")
def test_a_wait_for_an_item_of_another_repository_is_not_checked(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Its pull request's number is not looked up here.
    """
    bakery.write_plan(
        identifier="counter", items=[{"notes": "Waits for courier-shelf."}]
    )

    report = bakery.report(pull_requests=pull_requests)

    assert "courier-shelf in counter/item-0" in {
        unchecked.subject for unchecked in report.not_checked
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

    assert [(finding.part, finding.evidence[0].address) for finding in findings] == [
        ("counter", REPOSITORY.issue_url(number=2))
    ]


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
