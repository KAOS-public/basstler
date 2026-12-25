"""
Tests for what a plan check reports to a person, and for saying no to it.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import PurePosixPath

import pytest

from basstler.plan.locations import PlanProjectLocation
from basstler.plan.model import PlanDocument
from basstler.plan.plan_check.answers import PlanCheckAnswers
from basstler.plan.plan_check.command import check_plans, dismiss
from basstler.plan.plan_check.exceptions import UnknownReportError
from basstler.plan.plan_check.finding import (
    Certainty,
    Evidence,
    FaultKind,
    Finding,
)

from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .conftest import Bakery

# %% items for a reader


def test_the_items_most_like_a_later_change_are_given_to_a_reader(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The items sharing the most telling words with a landed change come first.
    """
    report = bakery.check(pull_requests=pull_requests, reading_list_length=2).report(
        answers=PlanCheckAnswers()
    )

    assert {similar.part for similar in report.similar_changes} == {
        "bakery/mixer",
        "bakery/menu",
    }


def test_an_item_is_not_compared_with_a_change_that_landed_before_it(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Whoever wrote the item knew of it.
    """
    bakery.write_plan(
        identifier="counter", items=[{"title": "Knead the dough in a mixer"}]
    )

    report = bakery.report(pull_requests=pull_requests)

    assert "counter/item-0" not in {similar.part for similar in report.similar_changes}


def test_a_merge_is_compared_by_the_messages_of_what_it_brought(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The merged commit's message, not the merge's own, speaks of a menu of breads.
    """
    report = bakery.report(pull_requests=pull_requests)

    menu = next(
        similar for similar in report.similar_changes if similar.part == "bakery/menu"
    )

    assert menu.evidence[1].quote.startswith("Knead the dough in a mixer")


# %% saying no


def test_a_report_said_no_to_is_not_made_again(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A dismissed finding is left out of the next report, and nothing else is.
    """
    first, *others = bakery.report(pull_requests=pull_requests).findings

    report = bakery.check(pull_requests=pull_requests).report(
        answers=PlanCheckAnswers(dismissed=(first.fingerprint,))
    )

    assert report.findings == tuple(others)


@pytest.fixture
def finding(bakery: Bakery, pull_requests: RecordedPullRequestSource) -> Finding:
    """
    :return: The finding on the folded item whose notes say more than the fold.
    """
    return next(
        finding
        for finding in bakery.report(pull_requests=pull_requests).findings
        if finding.part == "bakery/scones"
    )


def test_a_reworded_program_keeps_what_was_said_no_to(
    finding: Finding, monkeypatch: pytest.MonkeyPatch
):
    """
    A release that words a kind, a proposal or a piece of evidence anew says nothing
    new.
    """
    said, landed, *others = finding.evidence
    reworded = replace(
        finding,
        proposal="Another proposal.",
        evidence=(
            said,
            Evidence(
                quote="Other words", address=landed.address, identity=landed.identity
            ),
            *others,
        ),
    )
    fingerprint = finding.fingerprint
    monkeypatch.setattr(finding.kind, "_value_", "another wording")

    assert reworded.fingerprint == fingerprint


def test_another_quote_of_the_plan_is_another_report(finding: Finding):
    """
    What was said no to is asked again once the plan says something else.
    """
    said, landed, *others = finding.evidence

    changed = replace(
        finding, evidence=(Evidence(quote=f"{said.quote}!"), landed, *others)
    )

    assert changed.fingerprint != finding.fingerprint


@pytest.mark.parametrize(
    ("kind", "part", "written", "changed"),
    [
        (
            FaultKind.HELD_BY_ENDED_WORK,
            "bakery/scones",
            "The recipe is still to be written.",
            "The recipe is half written.",
        ),
        (
            FaultKind.DROPPED_ITEM_KEPT,
            "bakery/pretzels",
            "nobody eats them.",
            "nobody eats them. Salt is dear.",
        ),
        (
            FaultKind.PLANNED_TWICE,
            "bakery/cake-tin",
            "Give CakeTin a lining.",
            "Give CakeTin a good lining.",
        ),
    ],
)
def test_an_edit_beside_the_evidence_does_not_ask_again(
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    kind: FaultKind,
    part: str,
    written: str,
    changed: str,
):
    """
    The words of the item that do not show the fault are not its evidence.
    """

    def fingerprint() -> str:
        """
        :return: The fingerprint of the finding on the item as the plans stand.
        """
        return next(
            finding.fingerprint
            for finding in bakery.findings(pull_requests=pull_requests, kind=kind)
            if finding.part == part
        )

    before = fingerprint()
    path = PlanDocument.MANIFEST.path_within_notes_branch(plan_identifier="bakery")
    text = bakery.repository.published_file(path=PurePosixPath(path))
    bakery.write_notes(files={path: text.replace(written, changed)})

    assert fingerprint() == before


def test_each_text_naming_what_is_gone_is_said_no_to_on_its_own(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Two entries of one roadmap may name the same item, and only one of them be right.
    """
    bakery.write_plan(
        identifier="counter",
        items=[{}],
        roadmap="# Counter\n\n- See cellar-shelves.\n- Paint cellar-shelves.\n",
    )

    findings = [
        finding
        for finding in bakery.report(pull_requests=pull_requests).findings
        if finding.part == "counter roadmap"
    ]

    assert len({finding.fingerprint for finding in findings}) == 2


def test_the_report_counts_what_is_certain_apart_from_what_is_to_read(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Whoever reads it knows how much of it is a question.
    """
    report = bakery.report(pull_requests=pull_requests)
    certain = [each for each in report.findings if each.certainty is Certainty.CERTAIN]

    assert report.certain == tuple(certain)
    assert (
        f"{len(certain)} certain, {len(report.findings) - len(certain)} to read"
        in report.text.splitlines()[0]
    )


def test_a_report_dismissed_before_is_known_though_it_is_made_no_more():
    """
    Saying no twice is no mistake.
    """
    answers = PlanCheckAnswers(dismissed=("earlier",))

    assert answers.unknown(fingerprints=("earlier", "mistyped"), reports=()) == (
        "mistyped",
    )


# %% the commands


def published_answers(*, bakery: Bakery) -> PlanCheckAnswers:
    """
    :param bakery: The project.
    :return: What the notes remote holds of what was said no to.
    """
    return PlanCheckAnswers.from_yaml(
        text=bakery.repository.published_file(
            path=PurePosixPath(PlanProjectLocation.PLAN_CHECK_ANSWERS)
        )
    )


def test_a_dismissal_is_kept_beside_the_earlier_ones(
    command_line: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Saying no adds to what the notes branch already holds, each report once.
    """
    report = command_line.report(pull_requests=pull_requests)
    first = report.findings[0].fingerprint
    second = report.similar_changes[-1].fingerprint
    dismiss(first, default_branch_commit="HEAD")
    dismiss(second, first, default_branch_commit="HEAD")

    assert published_answers(bakery=command_line).dismissed == (first, second)


def test_a_fingerprint_no_report_has_is_refused(
    command_line: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A mistyped fingerprint is said, and nothing of the call is saved.
    """
    notes = command_line.check(pull_requests=pull_requests).plans.commit
    known = command_line.report(pull_requests=pull_requests).findings[0].fingerprint

    with pytest.raises(UnknownReportError) as raised:
        dismiss(known, "mistyped", default_branch_commit="HEAD")

    assert raised.value.fingerprints == ("mistyped",)
    assert command_line.check(pull_requests=pull_requests).plans.commit == notes


def test_checking_changes_no_plan(
    command_line: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The check only shows, and leaves the notes as they were.
    """
    notes = command_line.check(pull_requests=pull_requests).plans.commit

    check_plans(default_branch_commit="HEAD")

    assert command_line.check(pull_requests=pull_requests).plans.commit == notes
