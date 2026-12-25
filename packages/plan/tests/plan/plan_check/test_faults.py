"""
Tests for the faults :mod:`basstler.plan.plan_check` finds in the items of plans, and
how sure it is of each.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

from basstler.github.repository import PullRequestReference
from basstler.plan.model import ItemStatus
from basstler.plan.plan_check.dates import WrittenDate
from basstler.plan.plan_check.finding import Certainty, FaultKind
from basstler.plan.plan_check.written_plans import DatedText

from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .conftest import FIRST_DAY, LANDED, REPOSITORY, Bakery

EXACT = Certainty.EXACT
"""
The certainty of a text that says the fault itself.
"""

LIKELY = Certainty.LIKELY
"""
The certainty of a text a reader has to judge.
"""

# %% each kind of fault


def test_each_fault_is_found_in_the_items_that_have_it(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A kind of fault is found in every item of the plans that has it, and in no other.
    """
    findings = bakery.report(pull_requests=pull_requests).findings

    assert {
        kind: [finding.part for finding in findings if finding.kind is kind]
        for kind in FaultKind
    } == {
        FaultKind.FOLDED_WORK_LANDED: ["bakery/hand-kneading", "bakery/scones"],
        FaultKind.LANDED_AS_ANOTHER_CHANGE: ["bakery/mixer"],
        FaultKind.WAIT_IS_OVER: ["bakery/pizza", "bakery/rolls", "bakery/sourdough"],
        FaultKind.NAME_GONE: ["bakery/chimney"],
        FaultKind.PULL_REQUEST_CLOSED: ["bakery/waffles"],
        FaultKind.DROPPED_ITEM_KEPT: ["bakery/pretzels"],
        FaultKind.PLANNED_TWICE: ["bakery/cake-tin"],
        FaultKind.ITEM_GONE: [],
        FaultKind.DATE_PASSED: [],
        FaultKind.TRACKING_ISSUE_CLOSED: [],
        FaultKind.TRACKING_ISSUE_WITHOUT_PLAN: [],
    }


def test_a_finding_quotes_the_item_and_addresses_what_landed(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A wait that is over is shown by the sentence saying so and the merged pull request.
    """
    rolls = next(
        finding
        for finding in bakery.findings(
            pull_requests=pull_requests, kind=FaultKind.WAIT_IS_OVER
        )
        if finding.part == "bakery/rolls"
    )

    said, landed = rolls.evidence

    assert said.quote == "Starts after #7 merges."
    assert landed.address == REPOSITORY.pull_request_url(number=7)


# %% waits


def test_a_wait_is_over_where_the_text_waits_for_what_landed(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Only a sentence that is the wait itself is exact; one that says the wait ended, or
    may name another repository's number, is none.
    """
    expected = {
        "Waits for #7.": EXACT,
        "Waits for: #7.": EXACT,
        "Blocked by #7, which moves the oven.": EXACT,
        "Starts after #7 merges.": EXACT,
        "Waits for PR #7.": EXACT,
        "Waits for cook/bakery#7.": EXACT,
        "Waits for https://github.com/cook/bakery/pull/7.": EXACT,
        "Bake them (cold until #7 lands), then serve.": LIKELY,
        "Waits for #7, and for the flour in CRAM.": EXACT,
        "`proofing-box` lands first.": EXACT,
        "`proofing-box` needs nothing and can start at once.": LIKELY,
        "No longer waits for #7.": None,
        "This is not blocked by #7.": None,
        "It was blocked by #7 until May.": None,
        "Waits for #8.": None,
        "Waits for #9.": None,
        "Waits for #10.": None,
        "Waits for CRAM #7.": None,
        "Waits for the upstream's #7.": None,
        "Waits for upstream #7.": None,
        "Waits for #7. Cold (until #5 lands).": LIKELY,
        "Waits for cook/courier#7.": None,
        "Waits for https://github.com/cook/courier/pull/7.": None,
        "Colour abc#7 waits for abc#7.": None,
    }

    assert (
        bakery.certainty_by_notes(
            notes=tuple(expected),
            pull_requests=pull_requests,
            kind=FaultKind.WAIT_IS_OVER,
        )
        == expected
    )


def test_a_wait_written_after_the_merge_is_for_a_reader(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Whoever wrote it may mean another number, as the pull request had merged already.
    """
    reference = PullRequestReference(repository=REPOSITORY, number=7)
    pull_requests.records[reference] = replace(LANDED, merged_at=FIRST_DAY)

    assert bakery.certainty_by_notes(
        notes=["Waits for #7."],
        pull_requests=pull_requests,
        kind=FaultKind.WAIT_IS_OVER,
    ) == {"Waits for #7.": LIKELY}


def test_a_blocker_on_a_merged_branch_is_exact_where_it_says_nothing_else(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A blocker holding more than the branch and that it has not landed is for a reader,
    and one written after the merge is no fault.
    """
    bakery.repository.run_git("checkout", "--quiet", "-b", "proofing-cellar")
    bakery.commit(files={Path("cellar.txt"): "cold\n"}, message="Dig a cellar")
    bakery.repository.run_git("checkout", "--quiet", "-")
    expected = {
        "proofing-cellar": EXACT,
        "proofing-cellar has not landed.": EXACT,
        "proofing-cellar, then the owner's word on salt": LIKELY,
        "dough-mixer": None,
    }
    bakery.write_plan(
        identifier="counter",
        items=[{"blockers": [blocker]} for blocker in expected],
    )
    bakery.start_day()
    bakery.repository.run_git(
        "merge",
        "--quiet",
        "--no-ff",
        "-m",
        "Merge pull request #5 from cook/proofing-cellar\n\nDig a cellar",
        "proofing-cellar",
    )

    assert (
        bakery.certainty_by_counter_item(
            texts=tuple(expected),
            pull_requests=pull_requests,
            kind=FaultKind.WAIT_IS_OVER,
        )
        == expected
    )


# %% folded work


def test_folded_work_landed_where_every_pull_request_named_first_merged(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Only notes that are nothing but the fold are exact; a condition, an exception or a
    rest to do is for a reader, and a number of another repository is no evidence.
    """
    expected = {
        "Folded into #7.": EXACT,
        "Folded into #7": EXACT,
        "Folded into dough-mixer, #7.": EXACT,
        "Folded into dough-mixer (#7).": EXACT,
        "Absorbed by #7.": EXACT,
        "Folded into #7, except the tests, which still have to be written.": LIKELY,
        "Folded into #7; the crust is still to be done.": LIKELY,
        "Folded into #7\n- still to do: the crust": LIKELY,
        "Folded into #7. The crust is still to be done.": LIKELY,
        "Folded into #7 by mistake, still wanted": LIKELY,
        "Folded into the follow-up of #7.": LIKELY,
        "Folded into #7 and #5.": LIKELY,
        "Folded into #8, stacked on #7.": None,
        "Folded into #8 and #7.": None,
        "Folded into #10.": None,
        "Folded into CRAM #7 with the ovens.": None,
        "Folded into the upstream's #7.": None,
        "Folded into cook/courier#7.": None,
        "Not folded into #7.": None,
    }

    assert (
        bakery.certainty_by_notes(
            notes=tuple(expected),
            pull_requests=pull_requests,
            kind=FaultKind.FOLDED_WORK_LANDED,
        )
        == expected
    )


def test_a_deferred_item_is_only_reported_as_dropped(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Neither its landed fold nor its closed pull request is a second finding.
    """
    bakery.write_plan(
        identifier="counter",
        items=[
            {
                "status": ItemStatus.DEFERRED.value,
                "notes": "Folded into #7.",
                "pull_request_number": 9,
            }
        ],
    )

    findings = bakery.report(pull_requests=pull_requests).findings

    assert [
        finding.kind for finding in findings if finding.part == "counter/item-0"
    ] == [FaultKind.DROPPED_ITEM_KEPT]


# %% landed titles


def test_a_landed_title_is_exact_where_it_landed_after_the_item_was_written(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    An item written after a change of its title may ask for the work again.
    """
    bakery.write_plan(
        identifier="counter",
        items=[{"title": "Paint the door"}, {"title": "Oil the hinges"}],
    )
    bakery.commit(files={Path("hinge.txt"): "oil\n"}, message="Oil the Hinges!")

    findings = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.LANDED_AS_ANOTHER_CHANGE
    )

    assert {
        finding.part: finding.certainty
        for finding in findings
        if finding.part.startswith("counter/")
    } == {"counter/item-0": LIKELY, "counter/item-1": EXACT}


# %% reverted work


def test_work_that_was_reverted_has_not_landed(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A pull request GitHub says merged is no evidence once the default branch reverted
    it.
    """
    merge = bakery.repository.git.commit_at(reference="HEAD~1")
    bakery.start_day()
    bakery.repository.run_git("revert", "-m", "1", "--no-edit", merge)
    bakery.write_plan(
        identifier="counter",
        items=[{"notes": "Folded into #7."}, {"notes": "Waits for #7."}],
    )

    findings = bakery.report(pull_requests=pull_requests).findings

    assert {
        finding.part
        for finding in findings
        if finding.kind
        in {
            FaultKind.FOLDED_WORK_LANDED,
            FaultKind.LANDED_AS_ANOTHER_CHANGE,
            FaultKind.WAIT_IS_OVER,
        }
    } == {"bakery/sourdough"}


def test_a_revert_that_was_reverted_leaves_the_work_landed(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Work taken out and put back is on the default branch.
    """
    for reverted in ("HEAD~1", "HEAD"):
        commit = bakery.repository.git.commit_at(reference=reverted)
        parent = ("-m", "1") if reverted == "HEAD~1" else ()
        bakery.start_day()
        bakery.repository.run_git("revert", *parent, "--no-edit", commit)

    findings = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.LANDED_AS_ANOTHER_CHANGE
    )

    assert [finding.part for finding in findings] == ["bakery/mixer"]


# %% names of code


def test_a_name_is_gone_where_the_default_branch_defined_it_before(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A name the default branch never defined, holds still or makes from others is not
    gone, and a text that says itself what became of one misleads no one.
    """
    expected = {
        "Keep light_the_wood.": LIKELY,
        "Keep WoodOven.light_the_wood warm.": LIKELY,
        "Read kitchen/chimney.py first.": LIKELY,
        "Read chimney.py first.": None,
        "Set the clock with oven_timer.": LIKELY,
        "Give ElectricOven a timer.": None,
        "Read kitchen/oven.py first.": None,
        "Add bake_the_bread.": None,
        "Ask with AskTheBaker.": None,
        "The mixer replaced light_the_wood.": None,
        "Generate price_list.py again.": None,
    }
    bakery.commit(
        files={
            Path("kitchen/chimney.py"): "\n",
            Path("price_list.py"): "\n",
            Path("oven_timer.py"): "\n",
        },
        message="Build a chimney",
    )
    bakery.write_plan(
        identifier="counter", items=[{"notes": notes} for notes in expected]
    )
    bakery.repository.run_git(
        "rm", "--quiet", "kitchen/chimney.py", "price_list.py", "oven_timer.py"
    )
    bakery.commit(
        files={Path(".gitignore"): "**/price_list.py\n"},
        message="Take the chimney down",
    )

    assert (
        bakery.certainty_by_counter_item(
            texts=tuple(expected),
            pull_requests=pull_requests,
            kind=FaultKind.NAME_GONE,
        )
        == expected
    )


def test_a_name_defined_after_the_plans_named_it_first_can_be_gone(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A text written while the default branch had the name counts on it.
    """
    bakery.write_plan(identifier="counter", items=[{"notes": "Add ring_the_bell."}])
    bell = {Path("bell.py"): "def ring_the_bell():\n    ...\n"}
    bakery.commit(files=bell, message="Hang a bell")
    bakery.write_plan(
        identifier="counter", items=[{"notes": "Use ring_the_bell at noon."}]
    )
    bakery.repository.run_git("rm", "--quiet", "bell.py")
    bakery.commit(files={}, message="Take the bell down")

    findings = bakery.findings(pull_requests=pull_requests, kind=FaultKind.NAME_GONE)

    assert "counter/item-0" in {finding.part for finding in findings}


def test_a_name_is_gone_though_its_sentence_was_written_again_since(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    What counts is when the plans named it first, not when its line was last saved.
    """
    bakery.write_plan(
        identifier="counter", items=[{"notes": "Once more: keep light_the_wood."}]
    )

    findings = bakery.findings(pull_requests=pull_requests, kind=FaultKind.NAME_GONE)

    assert "counter/item-0" in {finding.part for finding in findings}


def test_a_name_an_older_commit_the_text_cites_defines_is_gone(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A text citing a commit speaks of the code at that commit.
    """
    first = bakery.repository.git.commit_at(reference="HEAD~2")
    notes = f"At {first[:9]}, WoodOven bakes."

    assert bakery.certainty_by_notes(
        notes=[notes], pull_requests=pull_requests, kind=FaultKind.NAME_GONE
    ) == {notes: LIKELY}


def test_only_a_branch_that_brings_a_name_back_keeps_it(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A branch that has not caught up with the default branch still holds what it lost,
    and one that defines the name itself is what the item means, unless its text cites a
    commit of the default branch.
    """
    git = bakery.repository.git
    before_removal = git.commit_at(reference="HEAD~2")
    slicer = {Path("bread_slicer.py"): "\n"}
    bakery.commit(files=slicer, message="Buy a slicer")
    bakery.write_plan(identifier="shop", items=[{"notes": "Use bread_slicer."}])
    bakery.repository.run_git("rm", "--quiet", "bread_slicer.py")
    bakery.commit(files={}, message="Sell the slicer")
    after_removal = git.commit_at(reference="HEAD")
    bakery.repository.run_git("checkout", "--quiet", before_removal)
    bakery.commit(
        files={Path("stove.py"): "def light_the_wood():\n    ...\n", **slicer},
        message="Light the wood again",
    )
    brought_back = git.commit_at(reference="HEAD")
    bakery.repository.run_git("checkout", "--quiet", after_removal)
    for branch, commit in {"old": before_removal, "wood-again": brought_back}.items():
        bakery.repository.run_git("update-ref", f"refs/remotes/origin/{branch}", commit)
    notes = "Keep light_the_wood."
    cited = f"The bakery has light_the_wood since {before_removal[:9]}."
    bakery.write_plan(
        identifier="counter",
        items=[
            {"notes": notes, "branch": "old"},
            {"notes": notes, "branch": "wood-again"},
            {"notes": cited, "branch": "wood-again"},
            {"notes": "Use bread_slicer.", "branch": "old"},
            {"notes": "Use bread_slicer.", "branch": "wood-again"},
        ],
    )

    findings = bakery.findings(pull_requests=pull_requests, kind=FaultKind.NAME_GONE)

    assert [
        finding.part for finding in findings if finding.part.startswith("counter")
    ] == ["counter/item-0", "counter/item-2", "counter/item-3"]


# %% items underway


def test_an_item_whose_pull_request_merged_is_not_reported_as_closed(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    GitHub calls a merged pull request closed too.
    """
    bakery.write_plan(
        identifier="counter",
        items=[
            {"status": ItemStatus.IN_PROGRESS.value, "pull_request_number": number}
            for number in (7, 8, 9)
        ],
    )

    findings = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.PULL_REQUEST_CLOSED
    )

    assert [finding.part for finding in findings] == [
        "bakery/waffles",
        "counter/item-2",
    ]


# %% items of one name


def test_items_of_one_name_about_other_code_are_not_planned_twice(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The name alone does not make them one item.
    """
    bakery.write_plan(
        identifier="counter", items=[{"id": "rolls", "notes": "Roll CounterTop."}]
    )

    findings = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.PLANNED_TWICE
    )

    assert [finding.part for finding in findings] == ["bakery/cake-tin"]


# %% dates


def test_a_date_passed_where_it_was_ahead_when_written(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A date a text looks back on, and one still to come, are no faults.
    """
    expected = {
        "Serve by 2030-06-20.": LIKELY,
        "Serve by June 20.": LIKELY,
        "Serve on 20 June 2030.": LIKELY,
        "Baking (Jun 2-20), then selling.": LIKELY,
        "Baking (Jun 2 - Dec 18).": None,
        "Agreed on 2030-05-02.": None,
        "Agreed on May 2.": None,
        "Serve by 2030-12-18.": None,
        "Serve by 2030-13-45.": None,
    }

    assert (
        bakery.certainty_by_notes(
            notes=tuple(expected),
            pull_requests=pull_requests,
            kind=FaultKind.DATE_PASSED,
        )
        == expected
    )


def test_a_date_without_a_year_is_the_nearest_one():
    """
    A text of December speaks of the January that follows.
    """
    text = DatedText(
        text="Serve by January 2.", written_at=datetime(2030, 12, 20, tzinfo=UTC)
    )

    assert [written.day for written in WrittenDate.all_in(text=text)] == [
        date(2031, 1, 2)
    ]


def test_a_date_of_a_wave_passed_while_its_items_are_open(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A wave is late by the items of its own tracks, and a plan by any of its items.
    """
    bakery.write_plan(
        identifier="counter",
        description="Sell from 2030-06-01.",
        waves=[
            {"id": "bread", "name": "Bread (Jun 2 - Jun 20)"},
            {"id": "cake", "name": "Cake (Jun 2 - Jun 20)"},
        ],
        tracks=[
            {"id": "dough", "name": "Dough by June 3", "wave": "bread"},
            {"id": "icing", "name": "Icing by June 3", "wave": "cake"},
        ],
        items=[
            {"track": "dough"},
            {"track": "icing", "status": ItemStatus.DONE.value},
            {"track": "icing", "status": ItemStatus.DEFERRED.value},
        ],
    )

    findings = bakery.findings(pull_requests=pull_requests, kind=FaultKind.DATE_PASSED)

    assert [finding.part for finding in findings] == [
        "counter description",
        "counter wave bread",
        "counter track dough",
    ]
