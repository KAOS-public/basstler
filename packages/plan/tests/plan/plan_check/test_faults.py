"""
Tests for the faults :mod:`basstler.plan.plan_check` finds in the items of plans, and
how sure it is of each.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path, PurePosixPath

import pytest

from basstler.github.repository import PullRequestReference
from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import NotesBranchWriter, NotesFileChanges
from basstler.plan.model import ItemStatus
from basstler.plan.plan_check.dates import WrittenDate
from basstler.plan.plan_check.finding import Certainty, FaultKind
from basstler.plan.plan_check.written_plans import DatedText

from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .conftest import DATASET, REPOSITORY, Bakery, dataset_files, plan_files

CERTAIN = Certainty.CERTAIN
"""
The certainty of a field that says the fault itself.
"""

TO_READ = Certainty.TO_READ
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
        FaultKind.LANDED_AS_ANOTHER_CHANGE: ["bakery/mixer"],
        FaultKind.HELD_BY_ENDED_WORK: [
            "bakery/hand-kneading",
            "bakery/scones",
            "bakery/rolls",
            "bakery/baguettes",
            "bakery/sourdough",
            "bakery/pizza",
        ],
        FaultKind.NAME_GONE: ["bakery/chimney"],
        FaultKind.PULL_REQUEST_CLOSED: ["bakery/waffles"],
        FaultKind.DROPPED_ITEM_KEPT: ["bakery/pretzels"],
        FaultKind.PLANNED_TWICE: ["bakery/cake-tin"],
        FaultKind.DATE_PASSED: [],
        FaultKind.TRACKING_ISSUE_CLOSED: [],
        FaultKind.TRACKING_ISSUE_WITHOUT_PLAN: [],
    }


def test_a_finding_quotes_the_item_and_addresses_what_landed(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A wait on a merged pull request is shown by its sentence and by when that merged.
    """
    rolls = next(
        finding
        for finding in bakery.findings(
            pull_requests=pull_requests, kind=FaultKind.HELD_BY_ENDED_WORK
        )
        if finding.part == "bakery/rolls"
    )

    said, landed = rolls.evidence

    assert said.quote == "Starts after #7 merges."
    assert landed.quote == "Names #7, merged on 2030-06-30"
    assert landed.address == REPOSITORY.pull_request_url(number=7)


# %% what holds an item


def test_a_sentence_naming_ended_work_in_a_wait_is_given_to_a_reader(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Whatever the sentence says of the work, a reader judges it: nothing is certain, and
    no wait is missed.

    One without a word of waiting is left alone.
    """
    pull_requests.issue_urls[PullRequestReference(repository=REPOSITORY, number=3)] = (
        REPOSITORY.issue_url(number=3)
    )
    expected = {
        "Waits for #7.": TO_READ,
        "Blocked by #7, which moves the oven.": TO_READ,
        "Starts after #7 merges.": TO_READ,
        "After #7 merges, bake.": TO_READ,
        "Waits for PR #7.": TO_READ,
        "Waits for cook/bakery#7.": TO_READ,
        "Waits for https://github.com/cook/bakery/pull/7.": TO_READ,
        "Do not start until #7 merges.": TO_READ,
        "Waits for #8 and #7.": TO_READ,
        "Start when #7 lands.": TO_READ,
        "Depends on #7.": TO_READ,
        "Waits for #7's follow-up.": TO_READ,
        "Waits for #7 to be reverted.": TO_READ,
        "Waits for #7 or #8.": TO_READ,
        "Folded into #7.": TO_READ,
        "Absorbed by dough-mixer.": TO_READ,
        "Nothing waits for #7.": TO_READ,
        "Draft #7 blocks this.": TO_READ,
        "cellar-shelves": TO_READ,
        "Waits for #9.": TO_READ,
        "Waits for #10.": TO_READ,
        "Waits for #3.": TO_READ,
        "Needs #7 first.": TO_READ,
        "Requires #7.": TO_READ,
        "Pending #7.": TO_READ,
        "On hold for #7.": TO_READ,
        "Stacked on #7.": TO_READ,
        "Follows #7.": TO_READ,
        "When #7 is merged, bake.": TO_READ,
        "As soon as #7 is in, bake.": TO_READ,
        "The recipe exists only on #9.": TO_READ,
        "Waits for PR no. #7.": TO_READ,
        "Waits for proofing-box.": TO_READ,
        "Waits for bakery/proofing-box.": TO_READ,
        "Waits for `bakery/proofing-box`.": TO_READ,
        "Waits for pretzel-stand.": TO_READ,
        "Waits for clean-counter.": TO_READ,
        "Waits for #8.": None,
        "Waits for #1.": None,
        "Waits for open-fold.": None,
        "Waits for a well-known baker.": None,
        "As #7 shows, bake.": None,
        "Absorbs dough-mixer.": None,
        "The oven holds #7.": None,
        "Bake. #7 is about dough. Then wait.": None,
        "Waits for CRAM #7.": None,
        "Waits for the upstream's #7.": None,
        "Waits for #7 upstream.": None,
        "Waits for cook/courier#7.": None,
    }
    bakery.write_plan(
        identifier="stand",
        items=[
            {"id": "pretzel-stand", "status": ItemStatus.DEFERRED.value},
            {"id": "clean-counter", "status": ItemStatus.DONE.value},
        ],
    )

    assert (
        bakery.certainty_by_notes(
            notes=tuple(expected),
            pull_requests=pull_requests,
            kind=FaultKind.HELD_BY_ENDED_WORK,
        )
        == expected
    )


@pytest.mark.parametrize(
    ("number", "ending"),
    [
        (7, "merged on 2030-06-30"),
        (9, "closed without merging"),
        (10, "merged on 2030-06-30 into another branch"),
        (3, "closed"),
    ],
)
def test_a_reader_is_told_how_the_work_ended(
    bakery: Bakery, pull_requests: RecordedPullRequestSource, number: int, ending: str
):
    """
    Work that was given up is told apart from work that landed.
    """
    pull_requests.issue_urls[PullRequestReference(repository=REPOSITORY, number=3)] = (
        REPOSITORY.issue_url(number=3)
    )
    bakery.write_plan(identifier="counter", items=[{"notes": f"Waits for #{number}."}])

    finding = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.HELD_BY_ENDED_WORK
    )[-1]

    assert [evidence.quote for evidence in finding.evidence] == [
        f"Waits for #{number}.",
        f"Names #{number}, {ending}",
    ]


def test_each_sentence_is_a_finding_of_its_own(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    So saying no to one leaves the others.
    """
    bakery.write_plan(
        identifier="counter",
        items=[{"notes": "Waits for #7. Cold until #5 and #7 land."}],
    )

    findings = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.HELD_BY_ENDED_WORK
    )

    assert [
        [evidence.address for evidence in finding.evidence[1:]]
        for finding in findings
        if finding.part == "counter/item-0"
    ] == [
        [REPOSITORY.pull_request_url(number=number) for number in numbers]
        for numbers in ((7,), (5, 7))
    ]


def test_a_field_naming_ended_work_is_certain(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A dependency, and a blocker that is a reference and nothing else, say what they
    mean; any other blocker is prose.
    """
    bakery.write_plan(
        identifier="stand",
        items=[
            {"id": "sold", "status": ItemStatus.DONE.value},
            {"id": "parked", "status": ItemStatus.DEFERRED.value},
            {"id": "open"},
        ],
    )
    bakery.write_plan(
        identifier="closed", items=[{"id": "all", "status": ItemStatus.DONE.value}]
    )
    fields = {
        "depends_on": {
            "stand/sold": CERTAIN,
            "stand/parked": CERTAIN,
            "stand/unheard-of": CERTAIN,
            "no-such-plan/*": CERTAIN,
            "closed/*": CERTAIN,
            "item-0": None,
            "stand/open": None,
            "stand/*": None,
            "cook/courier:routes/bicycle": None,
        },
        "blockers": {
            "#7": CERTAIN,
            "PR #7": CERTAIN,
            "dough-mixer": TO_READ,
            "proofing-box": CERTAIN,
            "https://github.com/cook/bakery/pull/7": CERTAIN,
            "#7 has not landed.": TO_READ,
            "dough-mixer has not landed.": TO_READ,
            "dough-mixer, then the owner's word on salt": TO_READ,
            "#8": None,
            "the owner's word on salt": None,
        },
    }
    expected = {
        text: certainty
        for certainties in fields.values()
        for text, certainty in certainties.items()
    }
    bakery.write_plan(
        identifier="counter",
        items=[{field: [text]} for field, texts in fields.items() for text in texts],
    )

    assert (
        bakery.certainty_by_counter_item(
            texts=tuple(expected),
            pull_requests=pull_requests,
            kind=FaultKind.HELD_BY_ENDED_WORK,
        )
        == expected
    )


def test_a_blocker_means_the_item_of_its_name_before_a_branch(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A plan named with it says which item, and a name several items or only a merged
    branch have is not certain.
    """
    bakery.write_plan(
        identifier="stand",
        items=[
            {"id": "rye-oven", "status": ItemStatus.DEFERRED.value},
            {"id": "jam-jar", "status": ItemStatus.DONE.value},
            {"id": "bread-knife"},
        ],
    )
    bakery.write_plan(
        identifier="shelf",
        items=[
            {"id": "rye-oven"},
            {"id": "jam-jar", "status": ItemStatus.DONE.value},
            {"id": "tea-pot", "status": ItemStatus.DONE.value},
        ],
    )
    expected = {
        "stand/rye-oven": CERTAIN,
        "shelf/rye-oven": None,
        "rye-oven": None,
        "stand/tea-pot": CERTAIN,
        "tea-pot": CERTAIN,
        "stand/jam-jar": CERTAIN,
        "jam-jar": TO_READ,
        "dough-mixer": TO_READ,
    }

    def certainties() -> dict[str, Certainty | None]:
        """
        :return: How sure the check is that each blocker has ended.
        """
        return bakery.certainty_by_counter_item(
            texts=tuple(expected),
            pull_requests=pull_requests,
            kind=FaultKind.HELD_BY_ENDED_WORK,
        )

    bakery.write_plan(
        identifier="counter", items=[{"blockers": [text]} for text in expected]
    )
    before = certainties()
    bakery.write_plan(identifier="kitchen", items=[{"id": "dough-mixer"}])

    assert before == expected
    assert certainties() == {**expected, "dough-mixer": None}


def test_a_plan_named_with_an_item_that_left_is_the_one_it_left(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    An item of the same id that left another plan says nothing of it.
    """
    left_store = [
        {"id": "far-pan", "status": ItemStatus.DONE.value},
        {"id": "lost-pan"},
        {"id": "moved-pan"},
    ]
    bakery.write_plan(identifier="store", items=left_store)
    bakery.write_plan(identifier="store", items=[{}])
    bakery.write_plan(identifier="stand", items=[{"id": "moved-pan"}])
    for identifier, status in (
        ("attic", ItemStatus.DEFERRED),
        ("shed", ItemStatus.DONE),
    ):
        bakery.write_plan(
            identifier=identifier, items=[{"id": "old-pan", "status": status.value}]
        )
    NotesBranchWriter(branch=bakery.notes_branch, push_attempts=1).write(
        edit=NotesFileChanges(
            changes={
                PurePosixPath(ProjectLocation.PLANS / identifier): None
                for identifier in ("attic", "shed")
            }
        ),
        message="Drop two plans at once",
    )
    expected = {
        "store/far-pan": "Names store/far-pan, which is done",
        "store/lost-pan": "Names store/lost-pan, which no plan holds any more",
        "store/moved-pan": "Names store/moved-pan, which only another plan holds",
        "stand/far-pan": "Names stand/far-pan, which no plan holds any more",
        "attic/old-pan": "Names attic/old-pan, which no plan holds any more",
        "shed/old-pan": "Names shed/old-pan, which is done",
        "nowhere/far-pan": None,
        "nowhere/lost-pan": None,
        "nowhere/moved-pan": None,
    }
    for field in ("blockers", "depends_on"):
        bakery.write_plan(
            identifier="counter", items=[{field: [text]} for text in expected]
        )
        quotes = {
            finding.part: (finding.evidence[1].quote, finding.certainty)
            for finding in bakery.findings(
                pull_requests=pull_requests, kind=FaultKind.HELD_BY_ENDED_WORK
            )
        }
        assert {
            text: quotes[f"counter/item-{number}"]
            for number, (text, quote) in enumerate(expected.items())
            if quote is not None
        } == {
            text: (quote, CERTAIN)
            for text, quote in expected.items()
            if quote is not None
        }
        if field == "blockers":
            assert {
                f"counter/item-{number}"
                for number, quote in enumerate(expected.values())
                if quote is None
            }.isdisjoint(quotes)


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


def test_a_deferred_item_is_dropped_where_its_notes_open_by_saying_so(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A word of the work is no word on the item.
    """
    expected = {
        "Dropped: nobody eats them.": TO_READ,
        "Dropped (2030-05-02).": TO_READ,
        "Dropped.": TO_READ,
        "Folded into rolls.": TO_READ,
        "Superseded by rolls.": TO_READ,
        "Dropped frames are counted here.": None,
        "After the summer.": None,
    }
    bakery.write_plan(
        identifier="counter",
        items=[
            {"notes": notes, "status": ItemStatus.DEFERRED.value} for notes in expected
        ],
    )

    assert (
        bakery.certainty_by_counter_item(
            texts=tuple(expected),
            pull_requests=pull_requests,
            kind=FaultKind.DROPPED_ITEM_KEPT,
        )
        == expected
    )


# %% landed titles


def test_a_title_landed_however_its_change_was_merged(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    GitHub adds a squashed pull request's number to its title.
    """
    bakery.write_plan(
        identifier="counter",
        items=[
            {"title": "Paint the door"},
            {"title": "Oil the hinges"},
            {"title": "Oil the lock"},
            {"title": "Oil the key"},
        ],
    )
    bakery.commit(files={Path("hinge.txt"): "oil\n"}, message="Oil the Hinges!")
    bakery.commit(files={Path("lock.txt"): "oil\n"}, message="Oil the lock (#5)")

    findings = bakery.findings(
        pull_requests=pull_requests, kind=FaultKind.LANDED_AS_ANOTHER_CHANGE
    )

    assert {
        finding.part: finding.certainty
        for finding in findings
        if finding.part.startswith("counter/")
    } == {f"counter/item-{number}": TO_READ for number in range(3)}


# %% reverted work


def test_a_reader_is_told_that_the_work_was_reverted(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    GitHub still says merged once the default branch reverted a pull request.
    """
    merge = bakery.repository.git.commit_at(reference="HEAD~1")
    bakery.start_day()
    bakery.repository.run_git("revert", "-m", "1", "--no-edit", merge)
    bakery.write_plan(identifier="counter", items=[{"notes": "Waits for #7."}])

    findings = bakery.report(pull_requests=pull_requests).findings

    assert [
        finding.evidence[1].quote
        for finding in findings
        if finding.part == "counter/item-0"
    ] == ["Names #7, merged on 2030-06-30 and reverted since"]
    assert FaultKind.LANDED_AS_ANOTHER_CHANGE not in {
        finding.kind for finding in findings
    }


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
        "Keep light_the_wood.": TO_READ,
        "Keep WoodOven.light_the_wood warm.": TO_READ,
        "Read kitchen/chimney.py first.": TO_READ,
        "Read chimney.py first.": None,
        "Set the clock with oven_timer.": TO_READ,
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
    bell = dataset_files(directory=DATASET / "project-with-bell")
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
    ) == {notes: TO_READ}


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
        files={**dataset_files(directory=DATASET / "project-with-stove"), **slicer},
        message="Light the wood again",
    )
    brought_back = git.commit_at(reference="HEAD")
    bakery.repository.run_git("checkout", "--quiet", after_removal)
    for branch, commit in {"old": before_removal, "wood-again": brought_back}.items():
        bakery.publish_branch(name=branch, commit=commit)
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

    assert {
        finding.part: finding.evidence[1].quote
        for finding in findings
        if finding.part.startswith("counter")
    } == {
        "counter/item-0": "light_the_wood left the default branch after old was cut "
        "from it, and was here",
        "counter/item-2": "light_the_wood is on the default branch no more, and was "
        "here",
        "counter/item-3": "bread_slicer is on the default branch no more, and was here",
    }


def test_a_name_in_quoted_notes_is_read_as_any_other(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A line break written as an escape is no part of the name after it.
    """
    bakery.write_notes(files=plan_files(directory=DATASET / "quoted-notes"))

    findings = bakery.findings(pull_requests=pull_requests, kind=FaultKind.NAME_GONE)

    assert [
        finding.evidence[0].quote for finding in findings if "counter" in finding.part
    ] == ["light_the_wood early."]


def test_a_name_defined_the_second_a_text_was_written_was_there(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A change that lands at a moment is part of what the default branch held then.
    """
    change = bakery.check(pull_requests=pull_requests).default_branch.changes[-1]

    assert (
        bakery.check(pull_requests=pull_requests).default_branch.commit_at(
            moment=change.landed_at
        )
        == change.commit
    )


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
        "Serve by 2030-06-20.": TO_READ,
        "Serve by June 20.": TO_READ,
        "Serve on 20 June 2030.": TO_READ,
        "Baking (Jun 2-20), then selling.": TO_READ,
        "Baking (Jun 2 - Dec 18).": None,
        "Agreed on 2030-05-02.": None,
        "Agreed on May 2.": None,
        "Serve by 2030-12-18.": None,
        "Serve by 2030-07-29.": TO_READ,
        "Serve by 2030-07-30.": None,
        "Agreed on 2030-05-08.": None,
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


def test_a_due_day_that_passed_is_certain(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A plan's, a wave's and an item's, while work it is about is open; the day itself is
    still in time.
    """
    passed = {"due": date(2030, 7, 29), "due_for": "The fair"}
    bakery.write_plan(
        identifier="counter",
        items=[
            {**passed},
            {"due": date(2030, 7, 30)},
            {"due": date(2030, 7, 29), "status": ItemStatus.DONE.value},
            {"track": "sweet", "due": date(2030, 7, 29)},
        ],
        waves=[{"id": "summer", **passed}, {"id": "winter", **passed}],
        tracks=[{"id": "sweet", "wave": "summer"}],
        **passed,
    )

    findings = bakery.findings(pull_requests=pull_requests, kind=FaultKind.DATE_PASSED)

    assert {
        finding.part: (finding.certainty, finding.evidence[0].quote)
        for finding in findings
        if finding.part.startswith("counter")
    } == {
        "counter/item-0": (CERTAIN, "Due 2030-07-29 for The fair"),
        "counter/item-3": (CERTAIN, "Due 2030-07-29"),
        "counter description": (CERTAIN, "Due 2030-07-29 for The fair"),
        "counter wave summer": (CERTAIN, "Due 2030-07-29 for The fair"),
    }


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
