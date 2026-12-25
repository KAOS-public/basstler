"""
Tests for basstler.recommender.phd_work: every reason work counts for the PhD.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from basstler.github.repository import Repository
from basstler.github.states import RestPullRequestState
from basstler.recommender.area_scope import AreaScope
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.extra_work import ExtraWorks
from basstler.recommender.phd_problem import ServedParts
from basstler.recommender.phd_work import (
    BelongsToGoal,
    IsDuty,
    NeededFirst,
    PhdReason,
    ServesQuestion,
    WrittenDownForPhd,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.commitments import Verdict, Verdicts
from basstler.recommender.goals import Goals, GoalState
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.wording import QuotedWords
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

KNOWLEDGE = OwnerKnowledge.read_from(folder=DailyListDataset.PHD_INPUTS.value)
"""
The inputs giving work each reason, and other work none.
"""

POLICY = PriorityPolicy.from_yaml(
    text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
)
"""
The policy whose thesis is the PhD.
"""


def scope(*, knowledge: OwnerKnowledge = KNOWLEDGE) -> AreaScope:
    """
    :param knowledge: What the owner knows.
    :return: Which work counts for which area by it.
    """
    return knowledge.area_scope_under(policy=POLICY)


def reasons_of(
    *, work_name: str, knowledge: OwnerKnowledge = KNOWLEDGE
) -> tuple[PhdReason, ...]:
    """
    :param work_name: A piece of work.
    :param knowledge: What the owner knows.
    :return: Why it counts for the PhD.
    """
    return scope(knowledge=knowledge).phd_reasons_by_work_name.get(work_name, ())


# %% each reason


def test_work_serving_two_parts_says_both():
    """
    The same work twice is no mistake.
    """
    assert reasons_of(work_name="owner/repo:toolbox/faster-build") == tuple(
        ServesQuestion(served=served) for served in KNOWLEDGE.served_parts.works
    )


def test_a_duty_counts_whatever_the_problem_is():
    """
    With the reason the file gives.
    """
    [duty] = KNOWLEDGE.served_parts.duties

    assert reasons_of(work_name="owner/repo:thesis/outline") == (IsDuty(duty=duty),)


def test_a_duty_alone_names_the_work_of_the_phd():
    """
    What was only judged to be for the PhD then counts for it no longer.
    """
    duties_alone = replace(
        KNOWLEDGE,
        served_parts=ServedParts(duties=KNOWLEDGE.served_parts.duties),
    )

    assert scope(knowledge=duties_alone).is_phd_work_named


@pytest.mark.parametrize(
    ("work_name", "goal_identifier"),
    [
        ("owner/repo:thesis/figure-script", "first-paper"),
        ("owner/repo:thesis/second-draft", "second-paper"),
        ("owner/repo:thesis/poster", None),
        ("owner/repo:teaching/slides", None),
    ],
)
def test_work_of_a_goal_of_the_phd_counts_unless_it_is_dropped(
    work_name: str, goal_identifier: str | None
):
    """
    A goal nobody decided on yet is still one of the PhD.
    """
    expected = tuple(
        BelongsToGoal(goal=goal)
        for goal in KNOWLEDGE.goals.goals
        if goal.identifier == goal_identifier
    )

    assert reasons_of(work_name=work_name) == expected


def test_extra_work_of_the_phd_counts():
    """
    Extra work of another area does not by itself.
    """
    for_phd, for_tools = KNOWLEDGE.extra_work.works
    without_waiting = replace(
        KNOWLEDGE,
        extra_work=ExtraWorks(works=(for_phd, replace(for_tools, unblocks=()))),
    )

    assert reasons_of(work_name="extra:choose-experiments") == (
        WrittenDownForPhd(extra=for_phd),
    )
    assert (
        reasons_of(work_name="extra:borrow-computer", knowledge=without_waiting) == ()
    )


# %% needed first


@pytest.mark.parametrize(
    "work_name", ["owner/repo:toolbox/build-cache", "extra:borrow-computer"]
)
def test_the_step_directly_before_counted_work_is_needed_first(work_name: str):
    """
    Whether a plan or extra work says that the work waits.
    """
    assert reasons_of(work_name=work_name) == (
        NeededFirst(
            waiting_name="owner/repo:toolbox/faster-build",
            waiting_title="Build in under a minute",
        ),
    )


@pytest.mark.parametrize(
    "work_name",
    [
        "owner/repo:toolbox/cache-folder",
        "owner/repo:toolbox/chart-colours",
        "owner/repo:toolbox/menu",
    ],
)
def test_what_no_next_step_of_the_phd_waits_for_does_not_count(work_name: str):
    """
    The folder is two steps away, the figures are drawn already, and the menu serves
    nothing.
    """
    assert reasons_of(work_name=work_name) == ()


def knowing_pull_request(
    *, work_name: str, state: RestPullRequestState
) -> OwnerKnowledge:
    """
    :param work_name: The work it is opened for.
    :param state: Whether it is open.
    :return: What is known once the work's pull request was seen.
    """
    observations = KNOWLEDGE.observations
    seen = SeenPullRequest(
        repository=Repository(owner="owner", name="repo"),
        number=7,
        state=state,
        read_at=observations.made_at,
    )
    return replace(
        KNOWLEDGE,
        observations=replace(
            observations,
            works=tuple(
                (
                    replace(observed, pull_request=seen)
                    if observed.work_name == work_name
                    else observed
                )
                for observed in observations.works
            ),
        ),
    )


@pytest.mark.parametrize(
    ("state", "is_needed_first"),
    [(RestPullRequestState.OPEN, False), (RestPullRequestState.CLOSED, True)],
)
def test_work_with_an_open_pull_request_waits_for_nothing(
    state: RestPullRequestState, is_needed_first: bool
):
    """
    It began, so what stood before it no longer keeps the PhD waiting.
    """
    knowledge = knowing_pull_request(
        work_name="owner/repo:toolbox/faster-build", state=state
    )

    reasons = reasons_of(
        work_name="owner/repo:toolbox/build-cache", knowledge=knowledge
    )

    assert bool(reasons) is is_needed_first


@pytest.mark.parametrize(
    ("state", "is_needed_first"),
    [(GoalState.ACTIVE, True), (GoalState.UNDECIDED, False)],
)
def test_only_an_active_goal_needs_the_step_before_its_work(
    state: GoalState, is_needed_first: bool
):
    """
    A goal nobody decided on keeps nothing else waiting.
    """
    [goal] = [
        goal for goal in KNOWLEDGE.goals.goals if goal.identifier == "first-paper"
    ]
    menu_work = KNOWLEDGE.observations.work_by_name["owner/repo:toolbox/unneeded"].work
    knowledge = replace(
        KNOWLEDGE, goals=Goals(goals=(replace(goal, state=state, works=(menu_work,)),))
    )

    reasons = reasons_of(work_name="owner/repo:toolbox/menu", knowledge=knowledge)

    assert bool(reasons) is is_needed_first


def test_work_closed_with_a_verdict_waits_for_nothing():
    """
    So what it waited for is no longer needed first.
    """
    [closed, _] = KNOWLEDGE.served_parts.works
    knowledge = replace(
        KNOWLEDGE,
        verdicts=Verdicts(
            works=(
                Verdict(
                    work=closed.work,
                    text="A minute was never the problem.",
                    given_at=KNOWLEDGE.observations.made_at,
                ),
            )
        ),
    )

    assert (
        reasons_of(work_name="owner/repo:toolbox/build-cache", knowledge=knowledge)
        == ()
    )


# %% the areas


@pytest.mark.parametrize(
    ("work_name", "counted"),
    [
        ("owner/repo:toolbox/build-cache", ("thesis",)),
        ("extra:borrow-computer", ("thesis",)),
        ("owner/repo:toolbox/menu", ("tooling",)),
    ],
)
def test_work_counts_for_the_phd_by_any_reason(
    work_name: str, counted: tuple[str, ...]
):
    """
    Whatever area it was judged to be for.
    """
    assert (
        scope().areas_counted(
            judged_area_name="tooling", label=None, work_name=work_name
        )
        == counted
    )


# %% the words


@pytest.mark.parametrize(
    ("work_name", "text"),
    [
        (
            "owner/repo:thesis/outline",
            "Your PhD needs it whatever its problem is. The faculty asks for an "
            "outline.",
        ),
        (
            "owner/repo:thesis/second-draft",
            "It belongs to \u201cthe second paper\u201d, a goal of your PhD.",
        ),
        (
            "owner/repo:toolbox/build-cache",
            "Your PhD needs it first for \u201cBuild in under a minute\u201d.",
        ),
        ("extra:choose-experiments", "It is written down as work of your PhD."),
    ],
)
def test_a_reason_is_one_short_statement(work_name: str, text: str):
    """
    That names what the work is for.
    """
    [reason] = reasons_of(work_name=work_name)

    assert reason.plain_text(problem=KNOWLEDGE.phd_problem) == text


@pytest.mark.parametrize(
    ("words", "text"),
    [
        ("one two", "\u201cone two\u201d"),
        ("one two three", "\u201cone two\u2026\u201d"),
    ],
    ids=["short enough", "too long"],
)
def test_a_long_question_is_quoted_by_its_first_words(words: str, text: str):
    """
    Whoever wants the rest finds it on the page of the PhD.
    """
    assert QuotedWords(words=words, most_words=2).text == text


def test_a_served_question_is_quoted():
    """
    Each of them in its own words.
    """
    assert [
        reason.plain_text(problem=KNOWLEDGE.phd_problem)
        for reason in reasons_of(work_name="owner/repo:toolbox/faster-build")
    ] == [
        "It serves this question of your PhD: "
        f"{QuotedWords(words=part.question).text} {served.reason}"
        for part, served in zip(
            KNOWLEDGE.phd_problem.parts, KNOWLEDGE.served_parts.works, strict=True
        )
    ]
