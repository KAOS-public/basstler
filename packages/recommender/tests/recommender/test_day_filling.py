"""
Tests for how a day's list is filled: steps towards aims, begun work, then new ideas as
the owner's rule lets them in.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder
from basstler.recommender.commitments import Verdict, Verdicts
from basstler.recommender.day_plan import (
    DayPlan,
    DayPlanner,
    HiddenReason,
    ListingReason,
    ShareShortfallReason,
)
from basstler.recommender.exceptions import (
    GoalNoLongerFits,
    IdeasFillDay,
    LeastShareNotServed,
)
from basstler.recommender.goals import Goal, Goals, GoalState
from basstler.recommender.new_ideas import IdeaAdmission, NewIdeaAllowance
from basstler.recommender.observations import (
    DateMeaning,
    ObservationCertainty,
    Observations,
    ObservedDate,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.open_work import OpenWork
from basstler.recommender.owner_settings import NewWorkRule
from basstler.recommender.page_answers import QuestionKind
from basstler.recommender.private_inputs import (
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    SetAsideReason,
    WorkDone,
    WorkLog,
)
from basstler.recommender.work_order import PlacingReason
from basstler.recommender.work_state import WorkState

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    benefit,
    daily_list_policy,
    item_reference,
    open_tasks,
)

MONDAY = date(2030, 1, 21)
"""
The day being planned, the first of its week.
"""

NOW = datetime(2030, 1, 21, 8, tzinfo=UTC)
"""
The moment of the last look.
"""

# %% builders


def item(identifier: str, *, area: str = "teaching", size: str = "S") -> dict:
    """
    :param identifier: The item's identifier, which is also its title here.
    :param area: Its area; teaching has no share.
    :param size: Its size bucket.
    :return: The item as a manifest writes it.
    """
    return manifest_item(identifier, title=identifier, focus=area, size=size)


def goal(*works: str, identifier: str = "defence", **fields: Any) -> Goal:
    """
    :param works: The items it takes.
    :param identifier: Its short name, which is also its title.
    :param fields: What else is said of it.
    :return: A goal of the teaching, due in twenty days unless *fields* say.
    """
    given = {"deadline": MONDAY + timedelta(days=20), **fields}
    return Goal(
        identifier=identifier,
        title=identifier,
        focus_area_name="teaching",
        works=tuple(item_reference(work) for work in works),
        **given,
    )


def begun(*identifiers: str, on: date = MONDAY - timedelta(days=9)) -> Observations:
    """
    :param identifiers: Items.
    :param on: The day of their first commit.
    :return: A look that found them begun.
    """
    return Observations(
        made_at=NOW,
        works=tuple(
            ObservedWork(
                work=item_reference(identifier), is_started=True, started_on=on
            )
            for identifier in identifiers
        ),
    )


def ended(
    *identifiers: str,
    on: date = MONDAY,
    reason: SetAsideReason = SetAsideReason.FINISHED,
    certainty: ObservationCertainty = ObservationCertainty.CERTAIN,
) -> tuple[ObservedWork, ...]:
    """
    :param identifiers: Items.
    :param on: The day they ended.
    :param reason: What became of them.
    :param certainty: How sure that is.
    :return: What was seen of them.
    """
    return tuple(
        ObservedWork(
            work=item_reference(identifier),
            end=ObservedEnd(
                state=reason, certainty=certainty, proof_text="It landed.", seen_at=on
            ),
        )
        for identifier in identifiers
    )


def knowing(*useful: str, best: tuple[str, ...] = (), **inputs: Any) -> OwnerKnowledge:
    """
    :param useful: The items that help somewhat.
    :param best: Those that help a lot.
    :param inputs: The owner's other private inputs.
    :return: An owner who judged only those.
    """
    return OwnerKnowledge(
        benefits=BenefitJudgements(
            judgements=(
                *(benefit(identifier) for identifier in useful),
                *(benefit(identifier, size=BenefitSize.LOT) for identifier in best),
            )
        ),
        **inputs,
    )


def plan_day(
    *items: dict,
    knowledge: OwnerKnowledge,
    new_work: NewWorkRule = NewWorkRule.ONE_OUT_ONE_IN,
) -> DayPlan:
    """
    :param items: The open items.
    :param knowledge: What the owner knows of them.
    :param new_work: When a new idea may be listed.
    :return: The list of :data:`MONDAY`, a day of six points.
    """
    order = BenefitOrder(day=MONDAY)
    return DayPlanner(
        policy=daily_list_policy(),
        knowledge=knowledge,
        benefit_order=order,
        orders=(order,),
        new_work=new_work,
    ).plan(tasks=open_tasks(*items))


def listed(plan: DayPlan) -> list[tuple[str, ListingReason]]:
    """
    :param plan: A day's list.
    :return: The title of each entry and why it was taken.
    """
    return [(entry.task.title, entry.listed_because) for entry in plan.entries]


# %% what comes first


def test_one_goal_step_then_one_begun_piece_then_the_rest():
    """
    The new idea helps most and is kept; of the begun pieces the more helpful leads.
    """
    plan = plan_day(
        *(item(name) for name in ("idea", "begun", "begun-best", "step-2", "step-1")),
        knowledge=knowing(
            "begun",
            "step-1",
            "step-2",
            best=("idea", "begun-best"),
            goals=Goals(goals=(goal("step-1", "step-2"),)),
            observations=begun("begun", "begun-best"),
        ),
    )

    assert listed(plan) == [
        ("step-1", ListingReason.GOAL_STEP),
        ("begun-best", ListingReason.HALF_FINISHED),
        ("step-2", ListingReason.GOAL_STEP),
        ("begun", ListingReason.HALF_FINISHED),
    ]
    assert plan.entries[0].placed_because is PlacingReason.NEXT_STEP
    assert plan.hidden_counts == {HiddenReason.IDEA_KEPT: 1}


def test_a_begun_piece_comes_before_the_area_behind_its_share():
    """
    The thesis takes the first and all later places otherwise.
    """
    plan = plan_day(
        item("write", area="thesis"),
        item("begun"),
        knowledge=knowing("write", "begun", observations=begun("begun")),
    )

    assert listed(plan) == [
        ("begun", ListingReason.HALF_FINISHED),
        ("write", ListingReason.AREA_BEHIND_LEAST_SHARE),
    ]


def test_an_area_short_of_its_share_hears_that_a_begun_piece_took_the_day():
    """
    Rather than that another area is further behind.
    """
    plan = plan_day(
        item("write", area="thesis", size="L"),
        item("begun", size="L"),
        knowledge=knowing("write", "begun", observations=begun("begun")),
    )

    assert listed(plan) == [("begun", ListingReason.HALF_FINISHED)]
    [not_served] = [
        finding for finding in plan.findings if isinstance(finding, LeastShareNotServed)
    ]
    assert not_served.reason is ShareShortfallReason.GOAL_OR_BEGUN_WORK_FIRST


@pytest.mark.parametrize(
    "new_work", [NewWorkRule.ONE_OUT_ONE_IN, NewWorkRule.GOALS_ONLY]
)
def test_an_area_behind_its_share_takes_an_idea_only_without_anything_better(
    new_work: NewWorkRule,
):
    """
    The entry says that this is why; an idea of an area without a share stays out.
    """
    plan = plan_day(
        item("begun"),
        item("write", area="thesis"),
        item("teach"),
        knowledge=knowing("begun", "write", "teach", observations=begun("begun")),
        new_work=new_work,
    )

    assert [entry.task.title for entry in plan.entries] == ["begun", "write"]
    assert plan.entries[1].idea_case.admission is IdeaAdmission.AREA_HAS_NOTHING_ELSE


def test_goals_without_time_to_spare_are_named():
    """
    36 points do not fit five days.
    """
    names = [f"step-{number}" for number in range(9)]
    late = goal(*names, deadline=MONDAY + timedelta(days=4))
    plan = plan_day(
        *(item(name, size="L") for name in names),
        knowledge=knowing(*names, goals=Goals(goals=(late,))),
    )

    assert [type(finding) for finding in plan.findings].count(GoalNoLongerFits) == 1


# %% new ideas


def test_a_day_without_aimed_and_begun_work_holds_ideas_and_says_so():
    """
    The list is not left empty, whatever the rule.
    """
    plan = plan_day(
        item("first"),
        item("second"),
        knowledge=knowing("second", best=("first",)),
        new_work=NewWorkRule.GOALS_ONLY,
    )

    assert listed(plan) == [
        ("first", ListingReason.IDEAS_ONLY),
        ("second", ListingReason.IDEAS_ONLY),
    ]
    assert IdeasFillDay() in plan.findings


def test_a_piece_brought_to_an_end_lets_one_idea_in():
    """
    After everything aimed at and begun.
    """
    seen = begun("begun")
    plan = plan_day(
        *(item(name) for name in ("best", "good", "begun")),
        knowledge=knowing(
            "good",
            "begun",
            best=("best",),
            observations=replace(seen, works=(*seen.works, *ended("done"))),
        ),
    )

    assert listed(plan) == [
        ("begun", ListingReason.HALF_FINISHED),
        ("best", ListingReason.IDEA_ADMITTED),
    ]
    assert plan.entries[1].idea_case.admission is IdeaAdmission.PIECE_ENDED
    assert plan.hidden_counts == {HiddenReason.IDEA_KEPT: 1}


@pytest.mark.parametrize(
    ("inputs", "count"),
    [
        ({}, 0),
        ({"works": ended("a", "b")}, 2),
        ({"works": ended("a", on=MONDAY - timedelta(days=9))}, 1),
        ({"works": ended("a", on=MONDAY - timedelta(days=10))}, 0),
        ({"works": ended("a", reason=SetAsideReason.HANDED_OVER)}, 0),
        ({"works": ended("a", certainty=ObservationCertainty.LIKELY)}, 0),
        (
            {
                "verdicts": Verdicts(
                    works=(
                        Verdict(
                            work=item_reference("a"),
                            text="Nobody needs it.",
                            given_at=NOW,
                        ),
                    )
                )
            },
            1,
        ),
        (
            {
                "work_log": WorkLog(
                    work_done=(
                        WorkDone(
                            focus_area_name="teaching",
                            day=MONDAY,
                            points=1,
                            work=item_reference("a"),
                        ),
                    )
                )
            },
            1,
        ),
    ],
    ids=[
        "nothing ended",
        "two finished",
        "finished the day the last idea was begun",
        "finished before that",
        "handed over",
        "maybe finished",
        "closed with a verdict",
        "done by the owner",
    ],
)
def test_each_piece_ended_since_the_last_new_idea_makes_room_for_one(
    inputs: dict[str, Any], count: int
):
    """
    The last idea was begun nine days ago; a step of a goal begun today is no new idea.
    """
    works = inputs.get("works", ())
    knowledge = replace(
        OwnerKnowledge(goals=Goals(goals=(goal("step"),))),
        observations=Observations(
            made_at=NOW,
            works=(
                *begun("begun").works,
                *begun("step", on=MONDAY + timedelta(days=1)).works,
                *works,
            ),
        ),
        **{name: given for name, given in inputs.items() if name != "works"},
    )
    allowance = NewIdeaAllowance(rule=NewWorkRule.ONE_OUT_ONE_IN, knowledge=knowledge)

    assert allowance.count == count


def test_a_new_idea_says_why_it_and_not_another():
    """
    Its strongest benefit with what that rests on, whom it helps, its day, and what
    nobody knows.
    """
    due = MONDAY + timedelta(days=60)
    plan = plan_day(
        item("idea"),
        knowledge=knowing(
            best=("idea",),
            corrections=Corrections(
                corrections=(Correction(work=item_reference("idea"), deadline=due),)
            ),
        ),
    )

    assert tuple(plan.entries[0].idea_case.sentences()) == (
        "Nothing you aim at and nothing you began can be done today.",
        "This one comes before other ideas because of this: idea helps (this was "
        "measured).",
        "It helps other people's research.",
        "It has to be ready by 22 March 2030.",
        "Nobody knows whether it helps your daily work or your PhD or your tools.",
    )


# %% all open work


def test_open_work_counts_what_is_ready_and_what_was_only_seen():
    """
    The seen piece waits for something; the ended, the closed and those of a dropped
    goal are not open.
    """
    knowledge = OwnerKnowledge(
        goals=Goals(
            goals=(goal("dropped", identifier="old", state=GoalState.DROPPED),)
        ),
        observations=Observations(
            made_at=NOW,
            works=(
                *begun("waits").works,
                *begun("dropped").works,
                *ended("done"),
            ),
        ),
    )
    tasks = knowledge.assess(
        tasks=open_tasks(item("ready", area="thesis")),
        policy=daily_list_policy(),
        day=MONDAY,
    )
    open_work = OpenWork(knowledge=knowledge, tasks=tasks)

    assert {
        area_name: {state for state, count in states.items() if count}
        for area_name, states in open_work.count_by_area.items()
    } == {"thesis": {WorkState.IDEA}, None: {WorkState.HALF_FINISHED}}
    assert sum(open_work.count_by_state.values()) == 2


# %% questions


def test_the_owner_is_asked_what_only_they_know():
    """
    An undecided goal, a likely end, a day in a sentence, and the best begun piece not
    on the list, which five others fill.
    """
    names = [f"begun-{number}" for number in range(6)]
    seen = begun(*names)
    likely = ObservedDate(
        day=MONDAY + timedelta(days=30),
        meaning=DateMeaning.DEADLINE,
        text="The booth opens then.",
        certainty=ObservationCertainty.LIKELY,
    )
    (maybe_done,) = ended("maybe-done", certainty=ObservationCertainty.LIKELY)
    plan = plan_day(
        *(item(name) for name in names),
        knowledge=knowing(
            *names,
            goals=Goals(
                goals=(goal(identifier="undecided", state=GoalState.UNDECIDED),)
            ),
            observations=replace(
                seen,
                works=(
                    *seen.works,
                    maybe_done,
                    ObservedWork(work=item_reference("booth"), dates=(likely,)),
                ),
            ),
        ),
    )

    assert [
        (question.kind, question.goal_identifier, question.work, question.proof_text)
        for question in plan.questions
    ] == [
        (QuestionKind.DECISION, "undecided", None, None),
        (
            QuestionKind.FINISHED,
            None,
            maybe_done.work,
            maybe_done.end.proof_text,
        ),
        (QuestionKind.REAL_DATE, None, item_reference("booth"), likely.text),
        (QuestionKind.FINISH_OR_CLOSE, None, item_reference("begun-5"), None),
    ]
