"""
Tests for the group each open pull request is sorted into.
"""

from __future__ import annotations

from datetime import UTC, datetime

from basstler.github.pull_request_models import CheckResult
from basstler.github.states import CheckOutcome
from basstler.open_pull_requests.groups import PileGroup, SortedPullRequest
from basstler.open_pull_requests.rules import OvertakenRule, TooLargeRule
from basstler.open_pull_requests.sorting import GroupRelease, SortedPile

from basstler_testing.fork_checkout import UPSTREAM_BASE

from .opened_pile import PASSED_CHECK

ADDED = {"added.txt": "a line this pull request adds\n"}
"""
What a small pull request adds.
"""

# %% one pull request


def test_a_clean_pull_request_with_passed_checks_is_ready(opened_pile):
    """
    Nothing stands against landing it.
    """
    opened_pile.write(branch="work", start=UPSTREAM_BASE, files=ADDED)

    found = opened_pile.sorted(pull_request=opened_pile.add_pull_request(branch="work"))

    assert found.group is PileGroup.READY


def test_what_landed_under_other_commits_is_already_there(opened_pile):
    """
    The default branch holds the change though not the commit.
    """
    opened_pile.write(branch="work", start=UPSTREAM_BASE, files=ADDED)
    opened_pile.land(files=ADDED)

    found = opened_pile.sorted(pull_request=opened_pile.add_pull_request(branch="work"))

    assert found.group is PileGroup.ALREADY_THERE


def test_the_later_of_two_equal_pull_requests_is_already_there(opened_pile):
    """
    One of two alike stays, and the other names it.
    """
    opened_pile.write(branch="first", start=UPSTREAM_BASE, files=ADDED)
    opened_pile.write(branch="second", start=UPSTREAM_BASE, files=ADDED)
    first = opened_pile.add_pull_request(branch="first")
    second = opened_pile.add_pull_request(branch="second")

    assert opened_pile.sorted(pull_request=first).group is PileGroup.READY
    found = opened_pile.sorted(pull_request=second)
    assert found.group is PileGroup.ALREADY_THERE
    assert f"#{first.number}" in found.evidence[0]


def test_an_experiment_holds_nothing_for_another(opened_pile):
    """
    What only a pull request that never merges holds is not there already.
    """
    opened_pile.write(branch="trial", start=UPSTREAM_BASE, files=ADDED)
    opened_pile.write(branch="work", start=UPSTREAM_BASE, files=ADDED)
    trial = opened_pile.add_pull_request(branch="trial", description="Never merged.")
    work = opened_pile.add_pull_request(branch="work")

    assert opened_pile.sorted(pull_request=work).group is PileGroup.READY
    assert opened_pile.sorted(pull_request=trial).group is PileGroup.NEVER_MERGES


def test_a_branch_without_a_change_is_not_already_there(opened_pile):
    """
    Work that has only begun is left to its session.
    """
    opened_pile.write(branch="work", start=UPSTREAM_BASE, files={})
    opened_pile.checkout.run_git(
        "commit", "--quiet", "--allow-empty", "-m", "begin the work"
    )

    found = opened_pile.sorted(pull_request=opened_pile.add_pull_request(branch="work"))

    assert found.group is PileGroup.SESSION_CAN_FINISH


def test_a_stacked_pull_request_waits(opened_pile):
    """
    It names what it waits for.
    """
    opened_pile.write(branch="first", start=UPSTREAM_BASE, files=ADDED)
    opened_pile.write(branch="second", start="first", files={"more.txt": "more\n"})
    first = opened_pile.add_pull_request(branch="first")
    second = opened_pile.add_pull_request(branch="second", base="first")

    found = opened_pile.sorted(pull_request=second)

    assert found.group is PileGroup.WAITS
    assert found.waits_for == (first.number,)


def test_a_pull_request_on_a_branch_nobody_opened_is_overtaken(opened_pile):
    """
    Landing it would bring commits along that no pull request asks for.
    """
    opened_pile.write(branch="forgotten", start=UPSTREAM_BASE, files=ADDED)
    opened_pile.write(branch="work", start="forgotten", files={"more.txt": "more\n"})

    found = opened_pile.sorted(
        pull_request=opened_pile.add_pull_request(branch="work", base="forgotten")
    )

    assert found.group is PileGroup.OVERTAKEN
    assert found.line_count == 1


def test_a_change_conflicting_in_most_lines_is_overtaken(opened_pile):
    """
    What it changes was changed meanwhile, in more lines than are resolved in passing.
    """
    line_count = OvertakenRule().most_lines
    opened_pile.land(files={"text.txt": "a line there is\n" * line_count})
    opened_pile.write(
        branch="work",
        start=UPSTREAM_BASE,
        files={"text.txt": "a line this pull request rewrote\n" * line_count},
    )
    opened_pile.land(files={"text.txt": "a line somebody else rewrote\n" * line_count})

    found = opened_pile.sorted(pull_request=opened_pile.add_pull_request(branch="work"))

    assert found.group is PileGroup.OVERTAKEN


def test_a_conflict_of_a_few_lines_is_left_to_a_session(opened_pile):
    """
    All of a change of two lines conflicts, which is still quickly resolved.
    """
    opened_pile.land(files=ADDED)
    opened_pile.write(
        branch="work",
        start=UPSTREAM_BASE,
        files={"added.txt": "a line this pull request rewrote\n"},
    )
    opened_pile.land(files={"added.txt": "a line somebody else rewrote\n"})

    found = opened_pile.sorted(pull_request=opened_pile.add_pull_request(branch="work"))

    assert found.group is PileGroup.SESSION_CAN_FINISH


def test_a_conflict_in_a_small_part_is_left_to_a_session(opened_pile):
    """
    A tenth of the lines it changes conflict.
    """
    line_count = OvertakenRule().most_lines
    opened_pile.land(files={"text.txt": "a line there is\n" * line_count})
    opened_pile.write(
        branch="work",
        start=UPSTREAM_BASE,
        files={
            "text.txt": "a line this pull request rewrote\n" * line_count,
            "more.txt": "one of many lines beside it\n" * 18 * line_count,
        },
    )
    opened_pile.land(files={"text.txt": "a line somebody else rewrote\n" * line_count})

    found = opened_pile.sorted(pull_request=opened_pile.add_pull_request(branch="work"))

    assert found.group is PileGroup.SESSION_CAN_FINISH


def test_a_pull_request_longer_than_one_sitting_is_split(opened_pile):
    """
    One line more than one sitting is too long.
    """
    longest = TooLargeRule().longest_reading
    opened_pile.write(
        branch="work",
        start=UPSTREAM_BASE,
        files={"long.txt": "one of very many lines\n" * (longest + 1)},
    )
    opened_pile.write(
        branch="shorter",
        start=UPSTREAM_BASE,
        files={"short.txt": "one of many lines\n" * longest},
    )
    work = opened_pile.add_pull_request(branch="work")
    shorter = opened_pile.add_pull_request(branch="shorter")

    assert opened_pile.sorted(pull_request=work).group is PileGroup.TOO_LARGE
    assert opened_pile.sorted(pull_request=shorter).group is PileGroup.READY


def test_a_long_pull_request_names_the_one_that_holds_its_lines(opened_pile):
    """
    A split somebody made already is not proposed again.
    """
    longest = TooLargeRule().longest_reading
    text = "".join(f"line {number} of the long file\n" for number in range(longest + 1))
    for branch in ("whole", "cut"):
        opened_pile.write(
            branch=branch,
            start=UPSTREAM_BASE,
            files={"long.txt": text, f"{branch}.txt": f"only in {branch}\n"},
        )
    whole = opened_pile.add_pull_request(branch="whole")
    cut = opened_pile.add_pull_request(branch="cut")

    found = opened_pile.sorted(pull_request=whole)

    assert found.group is PileGroup.TOO_LARGE
    assert any(f"#{cut.number}" in sentence for sentence in found.evidence)


def test_unfinished_checks_are_told_apart(opened_pile):
    """
    A failed check, a stopped one and a running one are three different findings.
    """
    opened_pile.write(branch="work", start=UPSTREAM_BASE, files=ADDED)
    unfinished = {
        CheckOutcome.FAILURE: "ruff",
        CheckOutcome.CANCELLED: "docs",
        CheckOutcome.PENDING: "types",
    }
    checks = [
        PASSED_CHECK,
        *(
            CheckResult(name=name, outcome=outcome, target_url="")
            for outcome, name in unfinished.items()
        ),
    ]

    found = opened_pile.sorted(
        pull_request=opened_pile.add_pull_request(branch="work", checks=checks)
    )

    assert found.group is PileGroup.SESSION_CAN_FINISH
    assert [
        next(name for name in unfinished.values() if name in sentence)
        for sentence in found.evidence
    ] == list(unfinished.values())


def test_a_pull_request_without_checks_is_not_ready(opened_pile):
    """
    Checks that never ran have not passed.
    """
    opened_pile.write(branch="work", start=UPSTREAM_BASE, files=ADDED)

    found = opened_pile.sorted(
        pull_request=opened_pile.add_pull_request(branch="work", checks=[])
    )

    assert found.group is PileGroup.SESSION_CAN_FINISH


# %% the whole pile


def sorted_pull_request(
    number: int,
    *,
    group: PileGroup,
    line_count: int = 10,
    waits_for: tuple[int, ...] = (),
) -> SortedPullRequest:
    """
    :return: A sorted pull request of the given number.
    """
    return SortedPullRequest(
        number=number,
        title=f"Work {number}",
        web_url=f"https://github.com/an-owner/a-project/pull/{number}",
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
        head_commit="0" * 40,
        line_count=line_count,
        group=group,
        evidence=("It was looked at.",),
        waits_for=waits_for,
    )


A_PILE = SortedPile(
    pull_requests=(
        sorted_pull_request(1, group=PileGroup.READY, line_count=30),
        sorted_pull_request(2, group=PileGroup.READY),
        sorted_pull_request(3, group=PileGroup.TOO_LARGE),
        sorted_pull_request(4, group=PileGroup.TOO_LARGE, line_count=20),
        sorted_pull_request(5, group=PileGroup.WAITS, waits_for=(3,)),
        sorted_pull_request(6, group=PileGroup.WAITS, line_count=50, waits_for=(5, 3)),
        sorted_pull_request(7, group=PileGroup.SESSION_CAN_FINISH),
    )
)
"""
Two ready pull requests, two too large ones with two waiting behind the first of them,
and one a session finishes.
"""


def test_settling_a_group_frees_what_waits_for_it_step_by_step():
    """
    Only those that wait for its members alone can go on at once.
    """
    assert A_PILE.release(group=PileGroup.TOO_LARGE) == GroupRelease(
        member_count=2, next_count=1, later_count=1
    )
    assert A_PILE.release(group=PileGroup.READY) == GroupRelease(
        member_count=2, next_count=0, later_count=0
    )


def test_the_group_freeing_the_most_lines_comes_first():
    """
    What waits behind a member counts for its group, and the waiting come last.
    """
    assert A_PILE.groups == (
        PileGroup.TOO_LARGE,
        PileGroup.READY,
        PileGroup.SESSION_CAN_FINISH,
        PileGroup.WAITS,
    )
    assert [one.number for one in A_PILE.members(group=PileGroup.TOO_LARGE)] == [3, 4]


def test_a_batch_takes_one_answer_and_a_split_one_each():
    """
    One for the two ready ones, two for the large ones, none for the others.
    """
    assert A_PILE.answer_count == 3
