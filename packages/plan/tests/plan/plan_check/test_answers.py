"""
Tests for what a plan check reports to a person, and for saying no to it.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import PurePosixPath

import pytest

from basstler.git.command_options import GitOption
from basstler.git.remote_branch import RemoteBranch
from basstler.github.repository import PullRequestReference
from basstler.plan.locations import PlanProjectLocation
from basstler.plan.model import ItemStatus, PlanDocument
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

from .conftest import LANDED, REPOSITORY, Bakery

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


def counter_fingerprint(
    *, bakery: Bakery, pull_requests: RecordedPullRequestSource
) -> str:
    """
    :param bakery: The project.
    :param pull_requests: What GitHub says.
    :return: The fingerprint of the one finding on the plan ``counter``.
    """
    (finding,) = (
        finding
        for finding in bakery.report(pull_requests=pull_requests).findings
        if finding.part == "counter/item-0"
    )
    return finding.fingerprint


def test_an_item_that_ends_otherwise_is_another_report(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Leaving a dependency on a deferred item says nothing of one that was done since.
    """
    bakery.write_plan(
        identifier="counter", items=[{"depends_on": ["stand/bread-knife"]}]
    )
    fingerprints = set()
    for status in (ItemStatus.DEFERRED, ItemStatus.DONE):
        bakery.write_plan(
            identifier="stand", items=[{"id": "bread-knife", "status": status.value}]
        )
        fingerprints.add(
            counter_fingerprint(bakery=bakery, pull_requests=pull_requests)
        )

    assert len(fingerprints) == 2


def test_a_pull_request_that_ends_otherwise_is_another_report(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A closed pull request may be opened again and merged.
    """
    bakery.write_plan(identifier="counter", items=[{"notes": "Waits for #9."}])
    closed = counter_fingerprint(bakery=bakery, pull_requests=pull_requests)

    pull_requests.records[PullRequestReference(repository=REPOSITORY, number=9)] = (
        LANDED
    )

    assert counter_fingerprint(bakery=bakery, pull_requests=pull_requests) != closed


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


def test_a_sentence_that_does_not_say_it_waits_is_counted(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    It names ended work, so the report does not keep silent on it, nor lists it.
    """
    before = len(bakery.report(pull_requests=pull_requests).mentions)
    bakery.write_plan(
        identifier="counter",
        items=[{"notes": "As #7 shows, bake. Waits for #7. Look at #8."}],
    )

    report = bakery.report(pull_requests=pull_requests)

    assert [
        [evidence.quote for evidence in mention.evidence]
        for mention in report.mentions
        if mention.part == "counter/item-0"
    ] == [["As #7 shows, bake.", "Names #7, merged on 2030-06-30"]]
    assert (
        f"{before + 1} more sentences name ended work without saying they wait"
        in report.text
    )
    assert "As #7 shows, bake." not in report.text


def test_a_counted_sentence_can_be_said_no_to(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    It is then counted no more.
    """
    bakery.write_plan(identifier="counter", items=[{"notes": "As #7 shows, bake."}])
    first, *others = bakery.report(pull_requests=pull_requests).mentions

    report = bakery.check(pull_requests=pull_requests).report(
        answers=PlanCheckAnswers(dismissed=(first.fingerprint,))
    )

    assert report.mentions == tuple(others)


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


@pytest.mark.parametrize("lists_all", [False, True])
def test_the_counted_sentences_are_listed_when_asked(
    command_line: Bakery,
    caplog: pytest.LogCaptureFixture,
    *,
    lists_all: bool,
):
    """
    Whoever wants every sentence naming ended work can read them.
    """
    command_line.write_plan(
        identifier="counter", items=[{"notes": "As #7 shows, bake."}]
    )

    check_plans(default_branch_commit="HEAD", lists_all=lists_all)

    assert ("As #7 shows, bake." in caplog.text) is lists_all


def test_the_counted_sentences_leave_json_whole(
    command_line: Bakery, caplog: pytest.LogCaptureFixture
):
    """
    JSON holds them already, so nothing is printed after it.
    """
    command_line.write_plan(
        identifier="counter", items=[{"notes": "As #7 shows, bake."}]
    )

    check_plans(default_branch_commit="HEAD", as_json=True, lists_all=True)

    (message,) = caplog.messages
    assert "As #7 shows, bake." in {
        mention["evidence"][0]["quote"] for mention in json.loads(message)["mentions"]
    }


def test_a_counted_sentence_can_be_dismissed_by_its_fingerprint(
    command_line: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Its fingerprint is a report's as any other.
    """
    command_line.write_plan(
        identifier="counter", items=[{"notes": "As #7 shows, bake."}]
    )
    mention = command_line.report(pull_requests=pull_requests).mentions[0]

    dismiss(mention.fingerprint, default_branch_commit="HEAD")

    assert published_answers(bakery=command_line).dismissed == (mention.fingerprint,)


def test_a_run_removes_the_references_of_branches_recorded_no_more(
    command_line: Bakery,
):
    """
    What other commands fetched, of a branch no plan ever recorded, is left alone.
    """
    git = command_line.repository.git
    commit = git.commit_at(reference="HEAD")
    prefix = RemoteBranch.local_reference_prefix
    others = (
        "refs/basstler/other/old",
        "refs/heads/old",
        "refs/remotes/origin/old",
        f"{prefix}/main",
        f"{prefix}/kept/one",
    )
    for reference in (*others, f"{prefix}/old"):
        git.run("update-ref", reference, commit)
    for branch_name in ("old", "kept/one"):
        command_line.write_plan(identifier="counter", items=[{"branch": branch_name}])

    check_plans(default_branch_commit="HEAD")

    references = git.run("for-each-ref", GitOption.REFERENCE_NAME_FORMAT).splitlines()
    assert f"{prefix}/old" not in references
    assert set(others) <= set(references)


def test_checking_changes_no_plan(
    command_line: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The check only shows, and leaves the notes as they were.
    """
    notes = command_line.check(pull_requests=pull_requests).plans.commit

    check_plans(default_branch_commit="HEAD")

    assert command_line.check(pull_requests=pull_requests).plans.commit == notes
