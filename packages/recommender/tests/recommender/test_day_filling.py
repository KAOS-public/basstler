"""
Tests for how a day's list is filled: steps towards aims, begun work, then new ideas as
the owner's rule lets them in.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from functools import cached_property
from pathlib import Path
from random import Random
from typing import Any

import pytest

from basstler.github.account import GitHubAccount
from basstler.github.repository import IssueReference
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.recommender.absence import AbsenceReason
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import (
    BenefitOrder,
    BenefitWeights,
    InheritedFeature,
)
from basstler.recommender.commitments import (
    Commitment,
    Commitments,
    Verdict,
    Verdicts,
)
from basstler.recommender.day_plan import (
    DayPlan,
    DayPlanEntry,
    DayPlanner,
    HiddenReason,
    LeftOutWork,
    ListingReason,
    ShareShortfallReason,
    StandingEntry,
)
from basstler.recommender.exceptions import (
    GoalNoLongerFits,
    HeldGoalNotFound,
    IdeasFillDay,
    LeastShareNotServed,
)
from basstler.recommender.extra_work import ExtraWork, ExtraWorks, ExtraWorkBenefit
from basstler.recommender.goal_outlook import GoalReview
from basstler.recommender.goals import Goal, Goals, GoalState, WorkResult
from basstler.recommender.held_work import HeldWork, HeldWorks
from basstler.recommender.new_ideas import IdeaAdmission, NewIdeaAllowance
from basstler.recommender.observations import (
    DateMeaning,
    ObservationCertainty,
    Observations,
    ObservedDate,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.open_pull_request_task import OpenPullRequestTask
from basstler.recommender.open_work import OpenWork
from basstler.recommender.owner_settings import NewWorkRule, OwnerSettings
from basstler.recommender.page_answers import (
    NotNeededAnswer,
    PageAnswers,
    QuestionAnswer,
    QuestionKind,
    StillWantedOption,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import QuestionDocument
from basstler.recommender.priority_issue import PriorityIssue, PriorityIssueTask
from basstler.recommender.priority_policy import SizeBucket
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    EvidenceBasis,
    NeedStrength,
    OccurrenceOrigin,
    Preference,
    PreferenceDirection,
    Preferences,
    Problem,
    ProblemOccurrence,
    Problems,
    SetAsideReason,
    SettingAside,
    WorkDone,
    WorkLog,
)
from basstler.recommender.seen_pull_request import (
    OwnerTurn,
    PlanItemResolution,
    PullRequestResolution,
    SeenPullRequest,
)
from basstler.recommender.shown_days import (
    RestRule,
    ShownDay,
    ShownDays,
    ShownQuestion,
)
from basstler.recommender.snoozed_work import (
    ReturnCondition,
    ReturnEvent,
    SnoozedWork,
    SnoozedWorks,
)
from basstler.recommender.weekly_ledger import WeeklyRhythm
from basstler.recommender.work_order import PlacingReason
from basstler.recommender.work_reference import WorkReference
from basstler.recommender.work_state import WorkState
from basstler.recommender.work_task import TaskKind, WaitingReason, WaitingWork

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    REPOSITORY,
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


def due_soon(*identifiers: str) -> Corrections:
    """
    :param identifiers: Items.
    :return: Each due in two days.
    """
    return Corrections(
        corrections=tuple(
            Correction(
                work=item_reference(identifier), deadline=MONDAY + timedelta(days=2)
            )
            for identifier in identifiers
        )
    )


def wanted(identifier: str, *, day: date) -> Commitments:
    """
    :param identifier: An item.
    :param day: A day.
    :return: That the owner wants a demonstration of it by then.
    """
    return Commitments(
        works=(
            Commitment(
                work=item_reference(identifier),
                result=WorkResult.DEMO,
                day=day,
                given_at=NOW,
            ),
        )
    )


def done(*, points: int, area: str) -> WorkLog:
    """
    :param points: Some points.
    :param area: A focus area.
    :return: That they were done for it on :data:`MONDAY`.
    """
    return WorkLog(
        work_done=(WorkDone(focus_area_name=area, day=MONDAY, points=points),)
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


def shown_on(*days: date, works: tuple[str, ...]) -> ShownDays:
    """
    :param days: Some days.
    :param works: Items.
    :return: That the page showed them on each of the days.
    """
    return ShownDays(
        days=tuple(
            ShownDay(day=day, works=tuple(item_reference(work) for work in works))
            for day in days
        )
    )


def put_off_since_yesterday(*works: WorkReference) -> SnoozedWorks:
    """
    :param works: Some work.
    :return: That the owner put it off until after :data:`MONDAY`.
    """
    return SnoozedWorks(
        works=tuple(
            SnoozedWork(
                work=work,
                reason="later",
                put_off_on=MONDAY - timedelta(days=1),
                until=MONDAY + timedelta(days=3),
            )
            for work in works
        )
    )


def asked_if_finished(
    work: str, *, on: date, kind: QuestionKind = QuestionKind.FINISHED
) -> ShownDays:
    """
    :param work: An item.
    :param on: A day before :data:`MONDAY`.
    :param kind: What the question settles.
    :return: That the page asked it of the item from that day until the last one.
    """
    last_day = MONDAY - timedelta(days=1)
    return ShownDays(
        questions=(
            ShownQuestion(
                identifier="asked",
                last_day=last_day,
                document=QuestionDocument(
                    day=last_day,
                    asked_on=on,
                    order=1,
                    kind=kind,
                    title=work,
                    text="Is this finished?",
                    options=(),
                    work=item_reference(work),
                ),
            ),
        )
    )


LAST_WORKING_DAYS = tuple(MONDAY - timedelta(days=before) for before in (5, 4, 3))
"""
The last three days before :data:`MONDAY` the owner worked on.
"""


def plan_day(
    *items: dict,
    knowledge: OwnerKnowledge,
    new_work: NewWorkRule = NewWorkRule.ONE_OUT_ONE_IN,
    day: date = MONDAY,
    standing: tuple[StandingEntry, ...] = (),
) -> DayPlan:
    """
    :param items: The open items.
    :param knowledge: What the owner knows of them.
    :param new_work: When a new idea may be listed.
    :param day: The day of the list.
    :param standing: What an earlier list of the day had.
    :return: Its list, of six points.
    """
    order = BenefitOrder(day=day)
    return DayPlanner(
        policy=daily_list_policy(),
        knowledge=knowledge,
        benefit_order=order,
        orders=(order,),
        new_work=new_work,
        standing=standing,
    ).plan(tasks=open_tasks(*items))


def listed(plan: DayPlan) -> list[tuple[str, ListingReason]]:
    """
    :param plan: A day's list.
    :return: The title of each entry and why it was taken.
    """
    return [(entry.task.title, entry.listed_because) for entry in plan.entries]


# %% issues of accounts that go first

CLIENT = GitHubAccount(login="Bakery-Client")
"""
An account whose issues the owner wants first.
"""


def issue_of(*, number: int, days_old: int, **fields: Any) -> PriorityIssue:
    """
    :param number: Its number, which is also its title.
    :param days_old: How many days ago it was opened.
    :param fields: What else is said of it.
    :return: An open issue of :data:`CLIENT` that counts for the tooling.
    """
    given = {"focus_area_name": "tooling", "author": CLIENT, **fields}
    return PriorityIssue(
        work=IssueReference(repository=REPOSITORY, number=number),
        title=f"Issue {number}",
        opened_at=NOW - timedelta(days=days_old),
        **given,
    )


def clients_day(
    *issues: PriorityIssue, authors: tuple[GitHubAccount, ...], **inputs: Any
) -> DayPlan:
    """
    :param issues: What the last look saw open.
    :param authors: The accounts whose issues go first.
    :param inputs: The owner's other private inputs.
    :return: The list of a day whose thesis is behind its least share.
    """
    return plan_day(
        item("chapter", area="thesis"),
        knowledge=knowing(
            "chapter",
            settings=OwnerSettings(priority_issue_authors=authors),
            observations=Observations(made_at=NOW, priority_issues=issues),
            **inputs,
        ),
        new_work=NewWorkRule.FREE,
    )


def test_an_issue_of_a_named_account_comes_before_every_share_the_oldest_first():
    """
    Nobody judged whom it helps, and it is no new idea that needs a case.
    """
    plan = clients_day(
        issue_of(number=8, days_old=1),
        issue_of(number=9, days_old=4),
        authors=(GitHubAccount(login="bakery-client"),),
    )

    assert listed(plan) == [
        ("Issue 9", ListingReason.PRIORITY_ISSUE),
        ("Issue 8", ListingReason.PRIORITY_ISSUE),
        ("chapter", ListingReason.AREA_BEHIND_LEAST_SHARE),
    ]
    first = plan.entries[0]
    assert (first.task.focus_area_name, first.idea_case, first.start.url) == (
        "tooling",
        None,
        REPOSITORY.issue_url(number=9),
    )
    assert plan.hidden_counts == {}


def test_a_week_that_is_full_does_not_hold_such_an_issue_back():
    """
    Its area is past its most share and the day has no points left.
    """
    plan = clients_day(
        issue_of(number=8, days_old=1),
        authors=(CLIENT,),
        work_log=done(points=9, area="tooling"),
    )

    assert listed(plan) == [("Issue 8", ListingReason.PRIORITY_ISSUE)]


def test_the_list_counts_the_listed_issues_that_go_first():
    """
    Not one that was put off; without an account that goes first there is no number, not
    even none.
    """
    issues = (issue_of(number=8, days_old=1), issue_of(number=9, days_old=4))
    put_off = put_off_since_yesterday(issues[0].work)

    assert [
        clients_day(*issues, authors=authors, **inputs).account.priority_issue_count
        for authors, inputs in (
            ((CLIENT,), {}),
            ((CLIENT,), {"snoozed": put_off}),
            ((), {}),
        )
    ] == [2, 1, None]


def test_a_ranked_issue_that_goes_first_counts_for_the_area_of_its_repository():
    """
    The ranking knows no area for it.
    """
    issue = issue_of(number=8, days_old=1)
    ranked = PriorityIssueTask(issue=replace(issue, focus_area_name=None))
    knowledge = knowing(
        settings=OwnerSettings(priority_issue_authors=(CLIENT,)),
        observations=Observations(made_at=NOW, priority_issues=(issue,)),
    )

    [task] = knowledge.assess(tasks=(ranked,), policy=daily_list_policy(), day=MONDAY)

    assert task.focus_area_name == issue.focus_area_name


def test_issues_that_filled_the_day_are_why_an_area_got_nothing():
    """
    Not that another area waited longer or was further behind.
    """
    plan = clients_day(
        *(issue_of(number=number, days_old=number) for number in range(1, 6)),
        authors=(CLIENT,),
    )
    [thesis] = [area for area in plan.account.areas if area.focus_area_name == "thesis"]
    [left_out] = plan.account.left_out

    assert (thesis.shortfall_reason, left_out.reason) == (
        ShareShortfallReason.PRIORITY_ISSUES_FIRST,
        ShareShortfallReason.PRIORITY_ISSUES_FIRST,
    )


def test_an_issue_of_an_account_named_no_more_is_not_listed():
    """
    Although the last look still saw it.
    """
    plan = clients_day(issue_of(number=8, days_old=1), authors=())

    assert listed(plan) == [("chapter", ListingReason.AREA_BEHIND_LEAST_SHARE)]


def test_such_an_issue_that_was_put_off_stays_away():
    """
    The owner's answer about the issue itself counts more.
    """
    issue = issue_of(number=8, days_old=1)
    plan = clients_day(
        issue, authors=(CLIENT,), snoozed=put_off_since_yesterday(issue.work)
    )

    assert listed(plan) == [("chapter", ListingReason.AREA_BEHIND_LEAST_SHARE)]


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


def test_the_area_behind_its_share_comes_before_a_begun_piece():
    """
    The thesis takes the first place, whoever began what.
    """
    plan = plan_day(
        item("write", area="thesis", size="L"),
        item("begun"),
        knowledge=knowing("write", "begun", observations=begun("begun")),
    )

    assert listed(plan) == [
        ("write", ListingReason.AREA_BEHIND_LEAST_SHARE),
        ("begun", ListingReason.HALF_FINISHED),
    ]


def test_the_area_behind_its_share_gets_what_it_needs_a_day_before_anything_else():
    """
    Three of the thesis' fifteen points, one of them before the nearest deadline.
    """
    chapters = [f"chapter-{number}" for number in range(4)]
    plan = plan_day(
        *(item(name, area="thesis") for name in chapters),
        *(item(name) for name in ("due", "step")),
        knowledge=knowing(
            *chapters,
            "due",
            "step",
            goals=Goals(goals=(goal("step"),)),
            observations=begun(*chapters, "due"),
            corrections=due_soon("due"),
        ),
    )

    assert listed(plan) == [
        ("chapter-0", ListingReason.AREA_BEHIND_LEAST_SHARE),
        ("due", ListingReason.NEAR_DEADLINE),
        ("chapter-1", ListingReason.AREA_BEHIND_LEAST_SHARE),
        ("chapter-2", ListingReason.AREA_BEHIND_LEAST_SHARE),
        ("step", ListingReason.GOAL_STEP),
    ]


def test_an_area_behind_its_share_takes_an_idea_only_without_anything_better():
    """
    The entry says that this is why; an idea of an area without a share stays out.
    """
    plan = plan_day(
        item("begun"),
        item("write", area="thesis"),
        item("teach"),
        knowledge=knowing("begun", "write", "teach", observations=begun("begun")),
    )

    assert [entry.task.title for entry in plan.entries] == ["write", "begun"]
    assert plan.entries[0].idea_case.admission is IdeaAdmission.AREA_HAS_NOTHING_ELSE


def test_an_area_takes_no_idea_because_its_begun_work_is_too_large_for_the_day():
    """
    It is not true that nothing begun can be done: of six points four are taken.
    """
    plan = plan_day(
        item("due", size="L"),
        item("chapter", area="thesis", size="L"),
        item("next-chapter", area="thesis", size="L"),
        item("small-idea", area="thesis"),
        knowledge=knowing(
            "due",
            "next-chapter",
            "small-idea",
            best=("chapter",),
            observations=begun("due", "chapter", "next-chapter"),
            work_log=done(points=1, area="teaching"),
            corrections=due_soon("due"),
        ),
    )

    assert listed(plan) == [("chapter", ListingReason.AREA_BEHIND_LEAST_SHARE)]


# %% goals that cannot be met


def test_a_goal_that_cannot_be_met_waits_for_those_that_can():
    """
    Its 36 points do not fit five days, so it takes nothing from the later goal.
    """
    names = [f"step-{number}" for number in range(9)]
    late = goal(*names, identifier="late", deadline=MONDAY + timedelta(days=4))
    plan = plan_day(
        *(item(name, size="L") for name in names),
        item("later-step"),
        knowledge=knowing(
            "later-step",
            best=tuple(names),
            goals=Goals(goals=(late, goal("later-step"))),
        ),
    )

    assert [entry.task.title for entry in plan.entries] == ["later-step", "step-0"]
    assert [outlook.points_due_earlier for outlook in plan.outlooks] == [0, 0]
    assert plan.entries[1].task.state is WorkState.AIMED


def test_a_result_wanted_too_soon_does_not_lead_as_the_nearest_deadline():
    """
    Four points are not ready today; the goal's step comes first.
    """
    too_soon = wanted("large", day=MONDAY)
    plan = plan_day(
        item("large", size="L"),
        item("step"),
        knowledge=knowing(
            "large", "step", goals=Goals(goals=(goal("step"),)), commitments=too_soon
        ),
    )

    assert listed(plan) == [
        ("step", ListingReason.GOAL_STEP),
        ("large", ListingReason.GOAL_STEP),
    ]


def test_a_goal_whose_last_day_passed_aims_at_nothing():
    """
    Its begun step is half finished again, the other an idea, and the owner is asked.
    """
    passed = goal(
        "begun", "never-begun", identifier="passed", deadline=MONDAY - timedelta(days=1)
    )
    plan = plan_day(
        item("begun"),
        item("never-begun"),
        knowledge=knowing(
            "begun",
            "never-begun",
            goals=Goals(goals=(passed,)),
            observations=begun("begun"),
        ),
    )

    assert listed(plan) == [("begun", ListingReason.HALF_FINISHED)]
    assert plan.outlooks == ()
    assert [
        (question.kind, question.goal_identifier) for question in plan.questions
    ] == [(QuestionKind.GOAL_PASSED, "passed")]


def held_until_answered(*works: str, **fields: Any) -> HeldWork:
    """
    :param works: The items held.
    :param fields: What else is said of it.
    :return: That it waits for an answer asked for on another page.
    """
    return HeldWork(
        works=tuple(item_reference(work) for work in works),
        until="you answer whether the course moves",
        asked_at="https://example.org/questions",
        **fields,
    )


def test_what_waits_for_an_answer_given_elsewhere_is_not_listed(tmp_path: Path):
    """
    One piece by its name and all of a goal, but for the piece another goal takes too;
    no question about the held goal is asked here.
    """
    knowledge = knowing(
        "alone",
        "held-step",
        "shared-step",
        goals=Goals(
            goals=(
                goal("held-step", "shared-step", identifier="course"),
                goal("shared-step", identifier="defence"),
            )
        ),
        held=HeldWorks(
            held=(
                held_until_answered("alone"),
                held_until_answered(goal_identifier="course"),
            )
        ),
    )
    for given in (knowledge.benefits, knowledge.goals, knowledge.held):
        given.write_to(folder=tmp_path)
    plan = plan_day(
        *(item(name) for name in ("alone", "held-step", "shared-step")),
        knowledge=OwnerKnowledge.read_from(folder=tmp_path),
    )

    assert listed(plan) == [("shared-step", ListingReason.GOAL_STEP)]
    assert plan.hidden_counts == {AbsenceReason.HELD: 2}
    assert [outlook.aim.title for outlook in plan.outlooks] == ["defence"]
    assert plan.questions == ()


def test_a_held_goal_nobody_has_is_refused(tmp_path: Path):
    """
    Its work would otherwise be listed although the file says to hold it.
    """
    Goals(goals=(goal(identifier="defence"),)).write_to(folder=tmp_path)
    HeldWorks(held=(held_until_answered(goal_identifier="course"),)).write_to(
        folder=tmp_path
    )

    with pytest.raises(HeldGoalNotFound) as refusal:
        OwnerKnowledge.read_from(folder=tmp_path)
    assert refusal.value.goal_identifiers == ("course",)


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
    The list is not left empty.
    """
    plan = plan_day(
        item("first"),
        item("second"),
        knowledge=knowing("second", best=("first",)),
    )

    assert listed(plan) == [
        ("first", ListingReason.IDEAS_ONLY),
        ("second", ListingReason.IDEAS_ONLY),
    ]
    assert IdeasFillDay() in plan.findings


@pytest.mark.parametrize("area", ["teaching", "thesis"])
def test_only_goals_and_begun_work_means_no_idea_at_all(area: str):
    """
    Not even for an area behind its share or a day without anything else.
    """
    plan = plan_day(
        item("idea", area=area),
        knowledge=knowing(best=("idea",)),
        new_work=NewWorkRule.GOALS_ONLY,
    )

    assert plan.entries == ()
    assert plan.hidden_counts == {HiddenReason.IDEA_KEPT: 1}


def test_an_area_with_nothing_but_kept_ideas_says_so():
    """
    Rather than that the list is full.
    """
    plan = plan_day(
        item("idea", area="thesis"),
        knowledge=knowing("idea"),
        new_work=NewWorkRule.GOALS_ONLY,
    )

    [not_served] = [
        finding for finding in plan.findings if isinstance(finding, LeastShareNotServed)
    ]
    assert not_served.reason is ShareShortfallReason.ONLY_IDEAS_LEFT


def test_a_decision_about_existing_work_needs_no_ended_piece():
    """
    It is counted with the ideas and comes after everything begun.
    """
    decide = ExtraWork(
        identifier="decide",
        title="decide",
        focus_area_name="teaching",
        task_kind=TaskKind.DECIDE,
        effort_points=1,
        why="It is open.",
        basis=EvidenceBasis.OPINION,
        benefits={
            Beneficiary.RESEARCH: ExtraWorkBenefit(
                size=BenefitSize.LOT, counter_argument="It may wait."
            )
        },
    )
    plan = plan_day(
        item("begun"),
        item("idea"),
        knowledge=knowing(
            "begun",
            "idea",
            observations=begun("begun"),
            extra_work=ExtraWorks(works=(decide,)),
        ),
    )

    assert listed(plan) == [
        ("begun", ListingReason.HALF_FINISHED),
        ("decide", ListingReason.ABOUT_EXISTING_WORK),
    ]
    assert plan.entries[1].task.state is WorkState.IDEA
    assert plan.entries[1].idea_case.admission is IdeaAdmission.ABOUT_EXISTING_WORK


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
    open_work = OpenWork(knowledge=knowledge, tasks=tasks, day=MONDAY)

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
    names = [f"begun-{number}" for number in range(7)]
    seen = begun(*names)
    likely = ObservedDate(
        day=MONDAY + timedelta(days=30),
        meaning=DateMeaning.DEADLINE,
        text="The booth opens then.",
        certainty=ObservationCertainty.LIKELY,
    )
    first_begun, *others_begun = seen.works
    (likely_end,) = ended("begun-0", certainty=ObservationCertainty.LIKELY)
    maybe_done = replace(first_begun, end=likely_end.end)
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
                    maybe_done,
                    *others_begun,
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
        (QuestionKind.FINISH_OR_CLOSE, None, item_reference("begun-6"), None),
    ]


def test_work_that_may_be_finished_is_asked_about_and_not_offered():
    """
    The next work takes its place, and one that would not come up is only counted.
    """
    names = [f"piece-{number}" for number in range(12)]
    maybe_over = ("piece-0", "piece-11")
    plan = plan_day(
        *(item(name) for name in names),
        knowledge=knowing(
            *names,
            observations=Observations(
                works=ended(*maybe_over, certainty=ObservationCertainty.LIKELY)
            ),
        ),
    )

    assert [entry.task.title for entry in plan.entries] == names[1:6]
    assert [
        (question.kind, question.title, question.holds_off_entry)
        for question in plan.questions
    ] == [(QuestionKind.FINISHED, "piece-0", True)]
    assert plan.ends_not_asked_count == 1
    assert plan.hidden_counts[AbsenceReason.MAY_BE_FINISHED] == len(maybe_over)


@pytest.mark.parametrize(
    ("kind", "days_ago", "is_offered"),
    [
        (QuestionKind.FINISHED, 1, False),
        (QuestionKind.FINISHED, 2, False),
        (QuestionKind.FINISHED, 3, True),
        (QuestionKind.FINISH_OR_CLOSE, 3, False),
    ],
)
def test_work_that_may_be_finished_is_offered_again_without_an_answer(
    kind: QuestionKind, days_ago: int, is_offered: bool
):
    """
    After three days, and the same page does not ask about it then.
    """
    plan = plan_day(
        item("maybe"),
        item("other"),
        knowledge=knowing(
            "maybe",
            "other",
            observations=Observations(
                works=ended("maybe", certainty=ObservationCertainty.LIKELY)
            ),
            shown=asked_if_finished(
                "maybe", on=MONDAY - timedelta(days=days_ago), kind=kind
            ),
        ),
    )

    assert ("maybe" in [entry.task.title for entry in plan.entries]) is is_offered
    assert (
        QuestionKind.FINISHED in [question.kind for question in plan.questions]
    ) is not is_offered


def test_an_end_asked_about_stays_asked_while_the_work_waits_for_the_answer():
    """
    Although other work would come before it by now.
    """
    names = [f"piece-{number}" for number in range(12)]
    plan = plan_day(
        *(item(name) for name in names),
        knowledge=knowing(
            *names,
            observations=Observations(
                works=ended("piece-11", certainty=ObservationCertainty.LIKELY)
            ),
            shown=asked_if_finished("piece-11", on=MONDAY - timedelta(days=1)),
        ),
    )

    assert [
        question.title
        for question in plan.questions
        if question.kind is QuestionKind.FINISHED
    ] == ["piece-11"]
    assert plan.ends_not_asked_count == 0


def test_an_end_is_asked_about_when_it_changes_this_list_or_the_next():
    """
    What would be on the list first; the others are counted until they come up.
    """
    names = [f"piece-{number}" for number in range(13)]
    seen = ended(*reversed(names), certainty=ObservationCertainty.LIKELY)
    plan = plan_day(
        *(item(name) for name in names),
        knowledge=knowing(*names, observations=Observations(works=seen)),
    )
    asked = [
        question.title
        for question in plan.questions
        if question.kind is QuestionKind.FINISHED
    ]
    listed_titles = [
        question.title for question in plan.questions if question.holds_off_entry
    ]

    assert asked[: len(listed_titles)] == listed_titles
    assert len(listed_titles) == DayPlanner.most_tasks_a_day
    assert len(asked) == 2 * len(listed_titles)
    assert plan.ends_not_asked_count == len(names) - len(asked)


def test_what_stopped_work_taught_is_asked_for_first():
    """
    Before a goal nobody decided on.
    """
    given_at = datetime(2030, 1, 20, 9, tzinfo=UTC)
    stopped, explained = (
        Verdict(work=item_reference(name), text=text, given_at=given_at)
        for name, text in (("stopped", None), ("explained", "Nobody waits for it."))
    )
    plan = plan_day(
        item("stopped"),
        item("explained"),
        knowledge=knowing(
            goals=Goals(
                goals=(goal(identifier="undecided", state=GoalState.UNDECIDED),)
            ),
            verdicts=Verdicts(works=(explained, stopped)),
        ),
    )

    assert [(question.kind, question.work) for question in plan.questions] == [
        (QuestionKind.WHAT_LEARNED, stopped.work),
        (QuestionKind.DECISION, None),
    ]


# %% what was passed over


@pytest.mark.parametrize(
    ("days_later", "listed_first"),
    [(0, "second"), (4, "second"), (5, "first")],
    ids=["the next working day", "a week after the third day", "the day after that"],
)
def test_a_piece_passed_over_on_three_days_gives_its_place_for_a_week(
    days_later: int, listed_first: str
):
    """
    To the next of its kind, although it helps more.
    """
    plan = plan_day(
        item("first"),
        item("second"),
        knowledge=knowing(
            "second",
            best=("first",),
            observations=begun("first", "second"),
            shown=shown_on(*LAST_WORKING_DAYS, works=("first",)),
        ),
        day=MONDAY + timedelta(days=days_later),
    )

    assert plan.entries[0].task.title == listed_first


@pytest.mark.parametrize(
    ("shown_on", "last_sign", "rests"),
    [
        (LAST_WORKING_DAYS, None, True),
        (LAST_WORKING_DAYS[1:], None, False),
        (LAST_WORKING_DAYS, LAST_WORKING_DAYS[0], False),
        (LAST_WORKING_DAYS, LAST_WORKING_DAYS[0] - timedelta(days=1), True),
        ((*LAST_WORKING_DAYS[1:], MONDAY - timedelta(days=2)), None, False),
    ],
    ids=["three", "two", "worked on it", "worked on it before", "one was a Saturday"],
)
def test_only_three_working_days_without_a_sign_make_something_rest(
    shown_on: tuple[date, ...], last_sign: date | None, rests: bool
):
    """
    A day the owner worked on it or answered counts for nothing.
    """
    rest = RestRule().last_rest(shown_on=shown_on, last_sign=last_sign)

    assert (rest is not None) == rests


def test_an_area_behind_its_share_shows_what_it_was_longest_without():
    """
    When all of its work rests, rather than nothing of it.
    """
    earlier = tuple(day - timedelta(days=1) for day in LAST_WORKING_DAYS[:2])
    shown = {
        day: tuple(
            work
            for work, days in (
                ("shown-lately", LAST_WORKING_DAYS),
                ("shown-before", (MONDAY - timedelta(days=7), *earlier)),
            )
            if day in days
        )
        for day in {MONDAY - timedelta(days=7), *earlier, *LAST_WORKING_DAYS}
    }
    works = ("shown-lately", "shown-before")
    plan = plan_day(
        *(item(work, area="thesis", size="L") for work in works),
        item("lesson"),
        knowledge=knowing(
            "shown-before",
            "lesson",
            best=("shown-lately",),
            observations=begun(*works, "lesson"),
            shown=ShownDays(
                days=tuple(
                    ShownDay(day=day, works=tuple(item_reference(work) for work in on))
                    for day, on in sorted(shown.items())
                )
            ),
        ),
    )

    assert [entry.task.title for entry in plan.entries] == ["shown-before", "lesson"]
    assert plan.hidden_counts == {HiddenReason.RESTS: 1}


@pytest.mark.parametrize(
    ("days_left", "is_listed"),
    [(1, True), (60, False)],
    ids=["it has to begin now", "it can wait"],
)
def test_a_goal_whose_work_has_to_begin_now_lets_none_of_it_rest(
    days_left: int, is_listed: bool
):
    """
    As long as the goal can still be met.
    """
    plan = plan_day(
        item("chapter", size="L"),
        item("lesson"),
        knowledge=knowing(
            "chapter",
            "lesson",
            observations=begun("lesson"),
            goals=Goals(
                goals=(goal("chapter", deadline=MONDAY + timedelta(days=days_left)),)
            ),
            shown=shown_on(*LAST_WORKING_DAYS, works=("chapter",)),
        ),
    )

    assert ("chapter" in [entry.task.title for entry in plan.entries]) == is_listed


# %% reviews


def open_on(
    identifier: str | None,
    *,
    number: int,
    builds_on: tuple[str, ...] = (),
    **fields: Any,
) -> ObservedWork | SeenPullRequest:
    """
    :param identifier: The item a pull request lands, ``None`` when no plan names it.
    :param number: Its number.
    :param builds_on: The items its plan says it cannot start before.
    :param fields: What else was read of it.
    :return: What a look saw of it.
    """
    pull_request = SeenPullRequest(
        repository=REPOSITORY,
        number=number,
        state=RestPullRequestState.OPEN,
        read_at=NOW,
        **fields,
    )
    if identifier is None:
        return pull_request
    return ObservedWork(
        work=item_reference(identifier),
        title=identifier,
        focus_area_name="teaching",
        is_started=True,
        waits_for=tuple(item_reference(needed) for needed in builds_on),
        pull_request=pull_request,
    )


def test_an_open_pull_request_the_ranking_does_not_name_is_a_review():
    """
    It takes a quarter of its change, and is begun on its page on GitHub.
    """
    work = open_on("shelf", number=12, changed_line_count=400)
    plan = plan_day(
        knowledge=knowing("shelf", observations=Observations(works=(work,)))
    )

    (entry,) = plan.entries
    bucket = daily_list_policy().size_bucket_holding(changed_line_count=400)
    assert entry.task.task_kind is TaskKind.REVIEW
    assert entry.task.ledger_points == bucket.for_review().points
    assert entry.task.start.url == work.pull_request.reference.url


@pytest.mark.parametrize(
    "fields",
    [
        {"conflicts_with_base": True},
        {"checks": CombinedCheckState.FAILURE},
        {"open_thread_count": 7},
    ],
)
def test_an_open_pull_request_a_session_can_mend_takes_no_longer_than_its_review(
    fields: dict[str, Any],
):
    """
    Its change is written already, so only reading it again is left to the owner.
    """
    work = open_on("shelf", number=12, changed_line_count=400, **fields)
    plan = plan_day(
        knowledge=knowing("shelf", observations=Observations(works=(work,)))
    )

    (entry,) = plan.entries
    bucket = daily_list_policy().size_bucket_holding(changed_line_count=400)
    assert (entry.task.task_kind, entry.task.ledger_points) == (
        TaskKind.BUILD,
        bucket.for_review().points,
    )


def test_finished_work_of_unknown_size_counts_as_a_whole_piece_not_as_a_review():
    """
    Even when the first task is to read a pull request, which takes less.
    """
    knowledge = knowing(observations=Observations(works=ended("finished")))
    pull_request = open_on(None, number=12)
    policy = daily_list_policy()
    tasks = knowledge.assess(
        tasks=(
            OpenPullRequestTask(pull_request=pull_request),
            *open_tasks(item("large", size="L")),
        ),
        policy=policy,
        day=MONDAY,
    )

    review = GoalReview.from_assessed(
        knowledge=knowledge,
        tasks=tasks,
        policy=policy,
        day=MONDAY,
        rhythm=WeeklyRhythm(),
    )

    assert [piece.points for piece in review.finished.pieces] == [
        policy.size_bucket_named(bucket_name="L").points
    ]


@pytest.mark.parametrize(
    ("fields", "task_kind"),
    [
        ({}, TaskKind.REVIEW),
        ({"checks": CombinedCheckState.FAILURE}, TaskKind.BUILD),
        ({"conflicts_with_base": True}, TaskKind.BUILD),
        ({"conflicts_with_base": True, "unsent_comment_count": 2}, TaskKind.REVIEW),
        ({"open_thread_count": 2}, TaskKind.BUILD),
        ({"open_thread_count": 2, "unsent_comment_count": 2}, TaskKind.REVIEW),
        (
            {
                "open_thread_count": 2,
                "conflicts_with_base": True,
                "owner_turn": OwnerTurn.CONVERSATIONS_ANSWERED,
            },
            TaskKind.REVIEW,
        ),
    ],
    ids=[
        "nothing broken",
        "checks failed",
        "conflicts",
        "comments not sent",
        "comments not answered",
        "comments not answered and others not sent",
        "comments answered",
    ],
)
def test_what_an_open_pull_request_needs_says_what_the_owner_does(
    fields: dict[str, Any], task_kind: TaskKind
):
    """
    Also where the ranking names its item as one to start.
    """
    plan = plan_day(
        item("shelf"),
        knowledge=knowing(
            "shelf",
            observations=Observations(works=(open_on("shelf", number=12, **fields),)),
        ),
    )

    assert [entry.task.task_kind for entry in plan.entries] == [task_kind]


@pytest.mark.parametrize(
    ("fields", "task_kinds"),
    [
        ({"is_review_sent": True}, []),
        ({"is_review_sent": False}, [TaskKind.REVIEW]),
        ({"is_review_sent": True, "unsent_comment_count": 2}, [TaskKind.REVIEW]),
        ({"is_review_sent": True, "open_thread_count": 2}, [TaskKind.BUILD]),
        (
            {
                "is_review_sent": True,
                "open_thread_count": 2,
                "owner_turn": OwnerTurn.CONVERSATIONS_ANSWERED,
            },
            [TaskKind.REVIEW],
        ),
    ],
    ids=[
        "sent",
        "a newer commit came",
        "further comments not sent",
        "its comments not answered",
        "its comments answered",
    ],
)
@pytest.mark.parametrize("identifier", ["shelf", None])
def test_a_review_the_owner_sent_leaves_the_list(
    identifier: str | None, fields: dict[str, Any], task_kinds: list[TaskKind]
):
    """
    Until there is something new to read, or a session has something to answer.
    """
    seen = open_on(identifier, number=12, title="shelf", **fields)
    observations = (
        Observations(waiting_pull_requests=(seen,))
        if identifier is None
        else Observations(works=(seen,))
    )

    plan = plan_day(knowledge=knowing("shelf", observations=observations))

    assert [entry.task.task_kind for entry in plan.entries] == task_kinds


@pytest.mark.parametrize("is_planned", [True, False])
def test_a_session_answers_the_comments_the_owner_sent(is_planned: bool):
    """
    The entry gives the command that starts it, by the item or else the pull request.
    """
    work = open_on("shelf", number=12, open_thread_count=3)
    (task,) = knowing().assess(
        tasks=(
            OpenPullRequestTask(
                pull_request=work.pull_request, landed_work=work if is_planned else None
            ),
        ),
        policy=daily_list_policy(),
        day=MONDAY,
    )
    invocation = (
        PlanItemResolution(item=item_reference("shelf"))
        if is_planned
        else PullRequestResolution(pull_request=work.pull_request.reference)
    )

    assert task.start.command == invocation.command_line


def test_a_begun_review_comes_before_a_new_one_although_nobody_judged_its_use():
    """
    Its comments help nobody until they are sent.
    """
    plan = plan_day(
        knowledge=knowing(
            best=("shelf",),
            observations=Observations(
                works=(open_on("shelf", number=12),),
                waiting_pull_requests=(
                    open_on(None, number=13, title="lamp", unsent_comment_count=4),
                ),
            ),
        )
    )

    assert listed(plan) == [
        ("lamp", ListingReason.REVIEW_BEGUN),
        ("shelf", ListingReason.HALF_FINISHED),
    ]


def test_a_stack_is_reviewed_from_its_bottom():
    """
    However much more what builds on it helps.
    """
    plan = plan_day(
        knowledge=knowing(
            "base",
            "middle",
            best=("top",),
            observations=Observations(
                works=(
                    open_on("top", number=14, builds_on=("middle",)),
                    open_on("middle", number=13, builds_on=("base",)),
                    open_on("base", number=12),
                )
            ),
        )
    )

    assert [entry.task.title for entry in plan.entries] == ["base", "middle", "top"]
    assert plan.entries[0].placed_because is PlacingReason.BELOW_IN_STACK


@pytest.mark.parametrize(("unsent_comment_count", "count"), [(0, 0), (2, 1)])
def test_what_waits_for_someone_else_is_listed_only_for_a_begun_review(
    unsent_comment_count: int, count: int
):
    """
    A pull request the ranking says waits for a colleague.
    """
    work = open_on("shelf", number=12, unsent_comment_count=unsent_comment_count)
    order = BenefitOrder(day=MONDAY)
    plan = DayPlanner(
        policy=daily_list_policy(),
        knowledge=knowing("shelf", observations=Observations(works=(work,))),
        benefit_order=order,
        orders=(order,),
    ).plan(
        tasks=(),
        waiting=(
            WaitingWork(
                repository=REPOSITORY,
                title="shelf",
                page_url=work.pull_request.reference.url,
                reason=WaitingReason.REVIEW,
            ),
        ),
    )

    assert len(plan.entries) == count


# %% work put off until something else happened


def waiting_until(words: str, **fields: Any) -> SnoozedWorks:
    """
    :param words: What the owner wrote.
    :param fields: What they confirmed since.
    :return: That the poster stays away until then.
    """
    return SnoozedWorks(
        works=(
            SnoozedWork(
                work=item_reference("poster"),
                until=None,
                reason="not now",
                waits_for=words,
                **fields,
            ),
        )
    )


SEEN_OPEN = Observations(
    made_at=NOW,
    works=(
        open_on("menu-prices", number=7),
        open_on("menu-colours", number=12),
        ObservedWork(work=item_reference("prices-table"), title="prices-table"),
    ),
)
"""
Two open pull requests and an item without one.
"""

MENU_MERGED = ReturnCondition(
    work=item_reference("menu-prices"), pull_request_number=7, event=ReturnEvent.MERGED
)
"""
That the first of them is merged.
"""

ONLY_OWNER_CAN_TELL = ReturnCondition(event=ReturnEvent.ASKED)
"""
That the owner says so.
"""


@pytest.mark.parametrize(
    ("words", "proposed"),
    [
        ("when #7 is in", MENU_MERGED),
        ("After https://example.org/owner/repo/pull/7.", MENU_MERGED),
        ("The menu with the prices has to be there.", MENU_MERGED),
        (
            "Once the prices table is there",
            ReturnCondition(
                work=item_reference("prices-table"), event=ReturnEvent.DONE
            ),
        ),
        ("when #99 is in", ONLY_OWNER_CAN_TELL),
        ("My talk with the printer.", ONLY_OWNER_CAN_TELL),
        ("Something about prices.", ONLY_OWNER_CAN_TELL),
    ],
)
def test_the_owner_is_asked_which_work_they_wait_for(
    words: str, proposed: ReturnCondition
):
    """
    The match is only proposed, and one shared word is no match.
    """
    plan = plan_day(
        item("poster"),
        knowledge=knowing(
            "poster", snoozed=waiting_until(words), observations=SEEN_OPEN
        ),
    )

    assert [
        (question.kind, question.work, question.proof_text, question.returns_after)
        for question in plan.questions
        if question.kind is QuestionKind.WAITS_FOR
    ] == [(QuestionKind.WAITS_FOR, item_reference("poster"), words, proposed)]
    assert "poster" not in dict(listed(plan))


def poster_after_menu(*, menu: ObservedWork) -> DayPlan:
    """
    :param menu: What the last look saw of the menu, which the owner said the poster
        waits for.
    :return: The day's list.
    """
    return plan_day(
        item("poster"),
        item("menu-prices"),
        knowledge=knowing(
            "poster",
            "menu-prices",
            snoozed=waiting_until("The menu.", returns_after=MENU_MERGED),
            observations=Observations(made_at=NOW, works=(menu,)),
        ),
    )


def test_what_other_work_waits_for_is_on_the_list_in_its_place():
    """
    It knows what waits, and the owner is not asked again.
    """
    plan = poster_after_menu(menu=open_on("menu-prices", number=7))

    assert [
        (entry.task.title, entry.task.titles_waiting) for entry in plan.entries
    ] == [("menu-prices", ("poster",))]
    assert QuestionKind.WAITS_FOR not in {question.kind for question in plan.questions}


def put_off_for(*pairs: tuple[str, str]) -> SnoozedWorks:
    """
    :param pairs: An item each, and the one the owner said it waits for.
    :return: That each stays away until the other is done.
    """
    return SnoozedWorks(
        works=tuple(
            SnoozedWork(
                work=item_reference(waiting),
                until=None,
                reason="not now",
                returns_after=ReturnCondition(
                    work=item_reference(awaited), event=ReturnEvent.DONE
                ),
            )
            for waiting, awaited in pairs
        )
    )


@pytest.mark.parametrize(
    ("pairs", "asked"),
    [
        ((("poster", "flyer"), ("flyer", "poster")), [("poster", "flyer")]),
        (
            (("poster", "flyer"), ("flyer", "banner"), ("banner", "poster")),
            [("poster", "flyer")],
        ),
        (
            (("banner", "poster"), ("poster", "flyer"), ("flyer", "poster")),
            [("poster", "flyer")],
        ),
        ((("poster", "flyer"), ("flyer", "banner")), []),
    ],
    ids=["two", "three", "another waits for one of two", "no circle"],
)
def test_work_put_off_for_each_other_is_asked_about_once(
    pairs: tuple[tuple[str, str], ...], asked: list[tuple[str, str]]
):
    """
    Nothing else would ever bring any of it back.
    """
    titles = ("poster", "flyer", "banner")
    plan = plan_day(
        *(item(title) for title in titles),
        knowledge=knowing(*titles, snoozed=put_off_for(*pairs)),
    )

    assert [
        (question.work, question.returns_after)
        for question in plan.questions
        if question.kind is QuestionKind.WAITS_FOR
    ] == [
        (
            item_reference(waiting),
            ReturnCondition(work=item_reference(awaited), event=ReturnEvent.ASKED),
        )
        for waiting, awaited in asked
    ]


MENU_TO_REVIEW = open_on("menu-prices", number=7)
"""
The menu, whose pull request waits for the owner's review.
"""


def day_of_menu(
    *,
    waiting: tuple[str, ...] = ("poster",),
    menu: ObservedWork = MENU_TO_REVIEW,
    others: tuple[ObservedWork, ...] = (),
    is_told: bool = True,
    **inputs: Any,
) -> DayPlan:
    """
    :param waiting: The items, each of much use, put off until the menu is there.
    :param menu: What was seen of the menu, which helps a little.
    :param others: What was seen of other items.
    :param is_told: Whether the owner said that it is the menu they mean.
    :param inputs: The owner's other private inputs.
    :return: The day of an owner who also has begun a shelf, of some use.
    """
    condition = {"returns_after": MENU_MERGED} if is_told else {}
    return plan_day(
        *(item(identifier) for identifier in (*waiting, "menu-prices", "shelf")),
        knowledge=OwnerKnowledge(
            benefits=BenefitJudgements(
                judgements=(
                    *(benefit(work, size=BenefitSize.LOT) for work in waiting),
                    benefit("menu-prices", size=BenefitSize.LITTLE),
                    benefit("shelf"),
                )
            ),
            snoozed=SnoozedWorks(
                works=tuple(
                    SnoozedWork(
                        work=item_reference(work),
                        until=None,
                        reason="not now",
                        waits_for="The menu.",
                        **condition,
                    )
                    for work in waiting
                )
            ),
            observations=Observations(
                made_at=NOW, works=(menu, open_on("shelf", number=8), *others)
            ),
            **inputs,
        ),
    )


def task_of(plan: DayPlan, identifier: str) -> AssessedTask:
    """
    :param plan: A day's list.
    :param identifier: An item on it.
    :return: What is known of it.
    """
    [task] = [
        entry.task
        for entry in plan.entries
        if entry.task.work_reference == item_reference(identifier)
    ]
    return task


def frees_value(plan: DayPlan) -> float:
    """
    :param plan: A day's list with the menu on it.
    :return: What the menu counts for the work it frees.
    """
    explained = BenefitOrder(day=MONDAY).explain(task=task_of(plan, "menu-prices"))
    return sum(
        contribution.amount
        for contribution in explained
        if contribution.feature is InheritedFeature.FREED_WORK
    )


ONE_LACKS = (
    BenefitWeights().benefit_values[BenefitSize.LOT]
    - BenefitWeights().benefit_values[BenefitSize.LITTLE]
)
"""
How much less the menu helps than a poster.
"""


@pytest.mark.parametrize("waiting", [("poster",), ("poster", "flyer", "banner")])
def test_what_waits_for_the_owner_counts_as_much_as_the_best_of_what_it_frees(
    waiting: tuple[str, ...],
):
    """
    Three that wait count no more than one.
    """
    plan = day_of_menu(waiting=waiting)

    assert [title for title, _ in listed(plan)][:2] == ["menu-prices", "shelf"]
    assert frees_value(plan) == pytest.approx(ONE_LACKS)


@pytest.mark.parametrize(
    "inputs",
    [
        {"is_told": False},
        {
            "corrections": Corrections(
                corrections=(
                    Correction(
                        work=item_reference("poster"),
                        set_aside=SettingAside(
                            reason=SetAsideReason.NOT_MINE, explanation="No."
                        ),
                    ),
                )
            )
        },
        {"goals": Goals(goals=(goal("poster", state=GoalState.HELD),))},
        {"goals": Goals(goals=(goal("poster", state=GoalState.DROPPED),))},
        {"others": (ObservedWork(work=item_reference("poster"), is_blocked=True),)},
        {"menu": replace(MENU_TO_REVIEW, pull_request=None)},
    ],
    ids=[
        "nobody knows what it waits for",
        "what it frees is dropped",
        "what it frees is held",
        "the goal of what it frees is dropped",
        "something else blocks what it frees",
        "it waits for a session",
    ],
)
def test_nothing_is_counted_for_work_that_frees_nothing_now(inputs: dict[str, Any]):
    """
    The shelf, which helps more, stays before it.
    """
    plan = day_of_menu(**inputs)

    assert [title for title, _ in listed(plan)][:2] == ["shelf", "menu-prices"]
    assert frees_value(plan) == 0


def test_a_review_the_work_of_a_goal_builds_on_counts_as_much_as_that_work():
    """
    By what the plan says, and nobody judged the review itself.
    """
    plan = plan_day(
        item("menu-prices"),
        knowledge=knowing(
            best=("poster",),
            goals=Goals(goals=(goal("poster"),)),
            observations=Observations(
                made_at=NOW,
                works=(
                    MENU_TO_REVIEW,
                    ObservedWork(
                        work=item_reference("poster"),
                        title="poster",
                        waits_for=(item_reference("menu-prices"),),
                    ),
                ),
            ),
        ),
    )

    [entry] = plan.entries
    assert (entry.task.title, entry.question) == ("menu-prices", None)
    assert frees_value(plan) == BenefitWeights().benefit_values[BenefitSize.LOT]


def test_what_begun_work_was_put_off_for_is_a_step_of_its_goal():
    """
    An open pull request waits for nothing its plan names, yet for what the owner says.
    """
    plan = day_of_menu(
        others=(open_on("poster", number=9),), goals=Goals(goals=(goal("poster"),))
    )

    assert [aim.identifier for aim in task_of(plan, "menu-prices").goals] == ["defence"]


def test_work_returns_when_what_it_waited_for_is_over():
    """
    The end is read, no day is guessed.
    """
    (merged,) = ended("menu-prices")
    plan = poster_after_menu(menu=merged)

    assert [entry.task.title for entry in plan.entries] == ["poster"]


def test_a_likely_end_brings_nothing_back():
    """
    It is asked about first.
    """
    (maybe_merged,) = ended("menu-prices", certainty=ObservationCertainty.LIKELY)
    plan = poster_after_menu(menu=maybe_merged)

    assert "poster" not in dict(listed(plan))


# %% work the owner can do without


NOT_NEEDED = NotNeededAnswer(
    work=item_reference("lamp"),
    day=MONDAY - timedelta(days=2),
    words="It is only a convenience.",
)
"""
The owner's word about the lamp.
"""


def with_lamp_problem(*days: date, strength: NeedStrength) -> OwnerKnowledge:
    """
    :param days: The days the problem the lamp solves was met.
    :param strength: How much a solution was needed then.
    :return: An owner who judged the lamp to help a lot, then said they need it little.
    """
    judged = benefit("lamp", size=BenefitSize.LOT, solved_problem_ids=("dark",))
    return OwnerKnowledge(
        benefits=BenefitJudgements(judgements=(judged,)),
        problems=Problems(
            problems=(
                Problem(
                    identifier="dark",
                    statement="The desk is dark.",
                    occurrences=tuple(
                        ProblemOccurrence(
                            day=day, strength=strength, origin=OccurrenceOrigin.REAL
                        )
                        for day in days
                    ),
                ),
            )
        ),
        page_answers=PageAnswers(not_needed=(NOT_NEEDED,)),
    )


@pytest.mark.parametrize(
    ("day", "strength", "is_listed"),
    [
        (NOT_NEEDED.day, NeedStrength.BLOCKED, False),
        (MONDAY - timedelta(days=1), NeedStrength.WAS_THERE, False),
        (MONDAY - timedelta(days=1), NeedStrength.BLOCKED, True),
    ],
    ids=["met before they said so", "there again", "stopped them since"],
)
def test_work_the_owner_can_do_without_returns_when_something_new_speaks_for_it(
    day: date, strength: NeedStrength, is_listed: bool
):
    """
    Until then it is off the list and judged to help little.
    """
    knowledge = with_lamp_problem(day, strength=strength)
    plan = plan_day(item("lamp"), knowledge=knowledge)
    (judged,) = knowledge.benefits_by_work_name[NOT_NEEDED.work_name]

    assert bool(plan.entries) is is_listed
    assert judged.size is (BenefitSize.LOT if is_listed else BenefitSize.LITTLE)


# %% wishes without an end


def wish(*, stated_on: date, last_day: date | None = None) -> Preference:
    """
    :param stated_on: The day the owner stated it.
    :param last_day: The last day it holds, ``None`` until they change it.
    :return: A wish for more teaching.
    """
    return Preference(
        text="more teaching",
        direction=PreferenceDirection.MORE,
        focus_area_names=("teaching",),
        stated_on=stated_on,
        last_day=last_day,
        page_answer=PageDocumentPath(
            collection=PageCollection.PREFERENCES, identifier="more-teaching"
        ),
    )


EIGHT_WEEKS_AGO = MONDAY - timedelta(weeks=8)
"""
The latest day a wish was stated on that is asked about.
"""


@pytest.mark.parametrize(
    ("stated", "is_asked"),
    [
        (wish(stated_on=EIGHT_WEEKS_AGO), True),
        (wish(stated_on=EIGHT_WEEKS_AGO + timedelta(days=1)), False),
        (wish(stated_on=EIGHT_WEEKS_AGO, last_day=MONDAY), False),
    ],
    ids=["eight weeks", "a day less", "with an end"],
)
def test_a_wish_without_an_end_is_asked_about_after_eight_weeks(
    stated: Preference, is_asked: bool
):
    """
    One with an end takes care of itself.
    """
    plan = plan_day(knowledge=knowing(preferences=Preferences(preferences=(stated,))))

    assert [question.preference_identifier for question in plan.questions] == (
        ["more-teaching"] if is_asked else []
    )


@pytest.mark.parametrize("option", list(StillWantedOption))
def test_a_wish_is_asked_about_once_and_ends_when_the_owner_drops_it(
    option: StillWantedOption,
):
    """
    Kept, it holds on without another question.
    """
    knowledge = knowing(
        preferences=Preferences(preferences=(wish(stated_on=EIGHT_WEEKS_AGO),)),
        page_answers=PageAnswers(
            questions=(
                QuestionAnswer(
                    kind=QuestionKind.STILL_WANTED,
                    option=option,
                    title="more teaching",
                    option_text=option,
                    answered_at=NOW,
                    preference_identifier="more-teaching",
                ),
            )
        ),
    )

    assert plan_day(knowledge=knowledge).questions == ()
    assert bool(knowledge.preferences_on(day=MONDAY)) is (
        option is StillWantedOption.KEEP
    )


# %% a list chosen again on its day

SMALL_ITEMS = tuple(item(name) for name in ("a", "b", "c", "d", "e", "f", "g"))
"""
More small items than a day takes.
"""

SMALL_WORK = tuple(item["id"] for item in SMALL_ITEMS)
"""
Their identifiers.
"""


def standing_of(plan: DayPlan) -> tuple[StandingEntry, ...]:
    """
    :param plan: A day's list.
    :return: Its entries, to be kept in a later list of the day.
    """
    return tuple(StandingEntry.of_entry(entry=entry) for entry in plan.entries)


def test_a_list_chosen_again_with_nothing_changed_is_the_same():
    """
    Each entry with the reasons it was taken for, though it was taken by no order now.
    """
    items = (*SMALL_ITEMS, item("unjudged"))
    knowledge = knowing(*SMALL_WORK[:3], best=("e", "g"))
    first = plan_day(*items, knowledge=knowledge, new_work=NewWorkRule.FREE)

    again = plan_day(
        *items,
        knowledge=knowledge,
        standing=standing_of(first),
        new_work=NewWorkRule.FREE,
    )

    assert [
        (entry.task.title, entry.listed_because, entry.placed_because, entry.question)
        for entry in again.entries
    ] == [
        (entry.task.title, entry.listed_because, entry.placed_because, entry.question)
        for entry in first.entries
    ]
    assert again.account == first.account


@pytest.mark.parametrize("place", range(5))
def test_what_is_put_off_gives_its_place_to_the_next_after_all_others(place: int):
    """
    The others stand as they stood, the question among them, and one task comes in.
    """
    items = (*SMALL_ITEMS, item("unjudged"))
    knowledge = knowing(*SMALL_WORK, commitments=wanted("c", day=MONDAY))
    first = plan_day(*items, knowledge=knowledge, new_work=NewWorkRule.FREE)
    titles = [entry.task.title for entry in first.entries]

    again = plan_day(
        *items,
        knowledge=replace(
            knowledge,
            snoozed=put_off_since_yesterday(item_reference(titles[place])),
        ),
        standing=standing_of(first),
        new_work=NewWorkRule.FREE,
    )

    *kept, incoming = [entry.task.title for entry in again.entries]
    assert titles[-1] == "unjudged"
    assert kept == [title for title in titles if title != titles[place]]
    assert incoming in set(SMALL_WORK).difference(titles)


def test_a_task_too_large_for_what_is_left_does_not_come_in():
    """
    The entry put off was small, and only a large task is left.
    """
    items = (item("a"), item("b", size="L"), item("c", size="L"))
    knowledge = knowing("a", "b", "c")
    first = plan_day(*items[:2], knowledge=knowledge, new_work=NewWorkRule.FREE)

    again = plan_day(
        *items,
        knowledge=replace(
            knowledge, snoozed=put_off_since_yesterday(item_reference("a"))
        ),
        standing=standing_of(first),
        new_work=NewWorkRule.FREE,
    )

    assert [entry.task.title for entry in again.entries] == ["b"]


def test_an_entry_that_may_be_listed_no_more_does_not_stand():
    """
    Its place is given away like that of an answered one.
    """
    knowledge = knowing("a", "b")
    first = plan_day(*SMALL_ITEMS[:2], knowledge=knowledge)

    again = plan_day(
        *SMALL_ITEMS[:2], knowledge=knowing("b"), standing=standing_of(first)
    )

    assert [entry.task.title for entry in again.entries if not entry.question] == ["b"]


# %% what the list says of what it gave and left out


def test_work_done_on_the_day_is_named_as_what_fills_it():
    """
    Two of the six points were done for the tooling and four are listed for the thesis.
    """
    plan = plan_day(
        item("chapter", area="thesis", size="L"),
        item("sweep", area="household"),
        knowledge=knowing("chapter", "sweep", work_log=done(points=2, area="tooling")),
        new_work=NewWorkRule.FREE,
    )

    assert [entry.task.title for entry in plan.entries] == ["chapter"]
    assert plan.account.done_points == 2
    assert plan.account.left_out == (
        LeftOutWork(
            work=item_reference("sweep"),
            reason=ShareShortfallReason.OTHER_AREA_FIRST,
        ),
    )
    area_by_name = {area.focus_area_name: area for area in plan.account.areas}
    thesis, tooling = area_by_name["thesis"], area_by_name["tooling"]
    assert (thesis.least_points, thesis.listed_count) == (15, 1)
    assert (tooling.most_points, tooling.counted_points) == (9, 2)
    assert area_by_name["household"].shortfall_reason is (
        ShareShortfallReason.OTHER_AREA_FIRST
    )


@pytest.mark.parametrize(
    ("size", "expected"),
    [("S", ShareShortfallReason.LIST_FULL), ("L", ShareShortfallReason.NO_ROOM_LEFT)],
    ids=["the list holds its five tasks", "too large for the day"],
)
def test_work_left_out_names_the_rule_that_stopped_it(
    size: str, expected: ShareShortfallReason
):
    """
    Of sixteen points nine were done for the tooling, and five chapters of a point each
    are listed in every case.
    """
    chapters = [f"chapter-{number}" for number in range(5)]
    policy = daily_list_policy()
    order = BenefitOrder(day=MONDAY)
    plan = DayPlanner(
        policy=replace(
            policy,
            daily_queue=replace(
                policy.daily_queue, maximum_point_budget_for_the_day=16
            ),
        ),
        knowledge=knowing(
            "other", best=tuple(chapters), work_log=done(points=9, area="tooling")
        ),
        benefit_order=order,
        orders=(order,),
    ).plan(
        tasks=open_tasks(
            *(item(name, area="thesis") for name in chapters),
            item("other", area="thesis", size=size),
        )
    )

    assert [entry.task.title for entry in plan.entries] == chapters
    [left_out] = plan.account.left_out
    assert left_out.reason is expected


def test_work_whose_area_is_full_was_no_choice_for_the_day():
    """
    The tooling has nine points of at most nine, which the full day does not hide.
    """
    plan = plan_day(
        item("build", area="tooling"),
        knowledge=knowing("build", work_log=done(points=9, area="tooling")),
    )

    [left_out] = plan.account.left_out
    assert left_out.reason is ShareShortfallReason.SHARE_USED_UP


def test_resting_work_does_not_hide_why_an_area_has_no_task():
    """
    The small piece would still fit and rests; the large one is what the day has no room
    for.
    """
    plan = plan_day(
        item("chapter", area="thesis", size="M"),
        item("small", area="household"),
        item("large", area="household", size="L"),
        knowledge=knowing(
            "chapter",
            "small",
            "large",
            shown=shown_on(*LAST_WORKING_DAYS, works=("small",)),
            work_log=done(points=1, area="tooling"),
        ),
        new_work=NewWorkRule.FREE,
    )

    assert [entry.task.title for entry in plan.entries] == ["chapter"]
    [household] = [
        area for area in plan.account.areas if area.focus_area_name == "household"
    ]
    assert household.shortfall_reason is ShareShortfallReason.OTHER_AREA_FIRST


@dataclass(frozen=True, kw_only=True)
class RandomDay:
    """
    A day nobody chose, whose inputs say what is true of its list.
    """

    number: int
    """
    What it is drawn from.
    """

    @cached_property
    def draw(self) -> Random:
        """
        What draws it.
        """
        return Random(self.number)

    @cached_property
    def area_by_name(self) -> dict[str, str]:
        """
        The area of each item.
        """
        return {
            f"item-{number}": self.draw.choice(
                ("thesis", "tooling", "household", "teaching")
            )
            for number in range(self.draw.randint(0, 12))
        }

    def some(self, *, share: float) -> frozenset[str]:
        """
        :param share: How many of the items, 1 for all.
        :return: Some of them.
        """
        return frozenset(
            name for name in self.area_by_name if self.draw.random() < share
        )

    @cached_property
    def useful(self) -> frozenset[str]:
        """
        The items that help; nobody judged the others.
        """
        return self.some(share=0.8)

    @cached_property
    def resting(self) -> frozenset[str]:
        """
        The items that rest.
        """
        return self.some(share=0.2)

    @cached_property
    def put_off(self) -> frozenset[str]:
        """
        The items that were put off.
        """
        return self.some(share=0.2)

    @cached_property
    def dated(self) -> frozenset[str]:
        """
        The items due soon.
        """
        return self.some(share=0.1)

    @cached_property
    def issues(self) -> tuple[PriorityIssue, ...]:
        """
        The issues that go first, the last of them put off.
        """
        return tuple(
            issue_of(number=number, days_old=number)
            for number in range(1, self.draw.choice((1, 1, 2, 3, 4)))
        )

    @cached_property
    def done_points(self) -> dict[str, int]:
        """
        What was done on the day for each area.
        """
        return {
            area_name: self.draw.randint(0, most_points)
            for area_name, most_points in (("tooling", 9), ("household", 2))
            if self.draw.random() < 0.4
        }

    @cached_property
    def size_by_name(self) -> dict[str, SizeBucket]:
        """
        The size of each item, mostly small.
        """
        small, medium, large = daily_list_policy().size_buckets
        return {
            name: self.draw.choice((*[small] * 5, medium, large))
            for name in self.area_by_name
        }

    @cached_property
    def new_work(self) -> NewWorkRule:
        """
        The rule on new ideas.
        """
        return self.draw.choice(list(NewWorkRule))

    @cached_property
    def goals(self) -> tuple[Goal, ...]:
        """
        On every second day two goals that share out the items of the thesis, the first
        due before the second.
        """
        names = [name for name, area in self.area_by_name.items() if area == "thesis"]
        if self.number % 2 or len(names) < 2:
            return ()
        return tuple(
            replace(
                goal(*works, identifier=identifier),
                focus_area_name="thesis",
                deadline=due,
            )
            for identifier, works, due in (
                ("earlier", names[:1], MONDAY + timedelta(days=20)),
                ("later", names[1:], MONDAY + timedelta(days=30)),
            )
        )

    @cached_property
    def plan(self) -> DayPlan:
        """
        Its list.
        """
        return plan_day(
            *(
                item(name, area=area_name, size=self.size_by_name[name].name)
                for name, area_name in self.area_by_name.items()
            ),
            knowledge=knowing(
                *self.useful,
                goals=Goals(goals=self.goals),
                settings=OwnerSettings(priority_issue_authors=(CLIENT,)),
                observations=Observations(made_at=NOW, priority_issues=self.issues),
                shown=shown_on(*LAST_WORKING_DAYS, works=tuple(self.resting)),
                snoozed=put_off_since_yesterday(
                    *(item_reference(name) for name in self.put_off),
                    *(issue.work for issue in self.issues[-1:]),
                ),
                corrections=due_soon(*self.dated),
                work_log=WorkLog(
                    work_done=tuple(
                        WorkDone(focus_area_name=area_name, day=MONDAY, points=points)
                        for area_name, points in self.done_points.items()
                        if points
                    )
                ),
            ),
            new_work=self.new_work,
        )

    @cached_property
    def listed(self) -> list[DayPlanEntry]:
        """
        The entries to work on.
        """
        return [entry for entry in self.plan.entries if entry.question is None]

    @cached_property
    def points_left(self) -> int:
        """
        What is left of the day.
        """
        listed_points = sum(entry.task.ledger_points for entry in self.listed)
        return 6 - sum(self.done_points.values()) - listed_points

    def is_true(self, *, reason: ShareShortfallReason | None, name: str) -> bool:
        """
        :param reason: A reason.
        :param name: An item that is not listed.
        :return: Whether it holds for the item, by the inputs and the entries alone.
        """
        area_name = self.area_by_name[name]
        points = self.size_by_name[name].points
        room = 9 - sum(
            entry.task.ledger_points
            for entry in self.listed
            if entry.task.focus_area_name == "tooling"
        )
        room -= self.done_points.get("tooling", 0)
        is_kept_out = points > self.points_left or len(self.listed) == 5
        others = [
            entry for entry in self.listed if entry.task.focus_area_name != area_name
        ]
        match reason:
            case ShareShortfallReason.PUT_OFF:
                return name in self.put_off
            case ShareShortfallReason.RESTS:
                return name in self.resting
            case ShareShortfallReason.ONLY_IDEAS_LEFT:
                return self.new_work is not NewWorkRule.FREE
            case ShareShortfallReason.SHARE_USED_UP:
                return area_name == "tooling" and room <= 0
            case ShareShortfallReason.AREA_AT_MOST_SHARE:
                return area_name == "tooling" and 0 < room < points
            case ShareShortfallReason.DAY_FULL:
                return self.points_left <= 0
            case ShareShortfallReason.NO_ROOM_LEFT:
                return 0 < self.points_left < points
            case ShareShortfallReason.LIST_FULL:
                return len(self.listed) == 5 and points <= self.points_left
            case ShareShortfallReason.PRIORITY_ISSUES_FIRST:
                return is_kept_out and any(
                    entry.task.priority_issue is not None for entry in self.listed
                )
            case ShareShortfallReason.DATED_WORK_FIRST:
                return is_kept_out and any(
                    entry.listed_because.is_about_deadline for entry in others
                )
            case ShareShortfallReason.OTHER_AREA_FIRST:
                return is_kept_out and bool(others)
            case ShareShortfallReason.EARLIER_GOAL_FIRST:
                listed_names = {entry.task.title for entry in self.listed}
                earlier, later = (
                    {work.item_identifier for work in aimed.works}
                    for aimed in self.goals
                )
                can_be_done = self.useful - self.put_off - self.resting
                return (
                    name in later
                    and not listed_names.isdisjoint(later)
                    and not (listed_names | can_be_done).isdisjoint(earlier)
                )
            case None:
                return False

    @property
    def untrue_claims(self) -> Iterator[tuple[str, ShareShortfallReason | None]]:
        """
        What the account says of an area or a piece of work that is not so.
        """
        listed_names = {entry.task.title for entry in self.listed}
        left_out = self.useful - listed_names
        title_by_reference = {item_reference(name): name for name in left_out}
        for piece in self.plan.account.left_out:
            if piece.work in title_by_reference:
                name = title_by_reference[piece.work]
                if not self.is_true(reason=piece.reason, name=name):
                    yield name, piece.reason
        for area in self.plan.account.areas:
            pool = {
                name
                for name in left_out
                if self.area_by_name[name] == area.focus_area_name
            }
            for absent in (self.put_off, self.resting):
                pool = pool - absent or pool
            reason = area.shortfall_reason
            is_so = any(self.is_true(reason=reason, name=name) for name in pool)
            if not pool:
                put_off_areas = {issue.focus_area_name for issue in self.issues[-1:]}
                is_so = reason is (
                    ShareShortfallReason.PUT_OFF
                    if area.focus_area_name in put_off_areas
                    else None
                )
            if not is_so:
                yield area.focus_area_name, reason


def test_what_the_list_says_of_itself_is_true_on_days_nobody_chose():
    """
    Each reason is held against the inputs and the entries, never against what the
    planner thought.
    """
    days = [RandomDay(number=number) for number in range(300)]

    untrue = {day.number: claims for day in days if (claims := [*day.untrue_claims])}
    given_reasons = {
        reason
        for day in days
        for reason in (
            *(piece.reason for piece in day.plan.account.left_out),
            *(area.shortfall_reason for area in day.plan.account.areas),
        )
    }

    assert untrue == {}
    assert given_reasons == {None, *ShareShortfallReason}
    assert [
        (
            day.plan.account.done_points,
            day.plan.account.listed_points,
            day.plan.account.priority_issue_count,
        )
        for day in days
    ] == [
        (
            sum(day.done_points.values()),
            sum(entry.task.ledger_points for entry in day.listed),
            sum(entry.task.priority_issue is not None for entry in day.listed),
        )
        for day in days
    ]


# %% one place for the next goal

FIRST_STEPS = tuple(f"first-{number}" for number in range(1, 6))
"""
The steps of the goal due first, which alone fill a day's five places.
"""


def first_goal(**fields: Any) -> Goal:
    """
    :param fields: What else is said of it.
    :return: The goal due first.
    """
    return goal(*FIRST_STEPS, identifier="first", **fields)


def next_goal(*works: str, days: int = 30, **fields: Any) -> Goal:
    """
    :param works: The items it takes.
    :param days: In how many days it is due.
    :param fields: What else is said of it.
    :return: A goal due after :func:`first_goal`.
    """
    return goal(
        *works, identifier="next", deadline=MONDAY + timedelta(days=days), **fields
    )


def day_of_goals(
    *goals: Goal, sizes: dict[str, str] | None = None, **inputs: Any
) -> DayPlan:
    """
    :param goals: What the owner aims at besides :func:`first_goal`.
    :param sizes: The size bucket of each item that is not small.
    :param inputs: The owner's other private inputs.
    :return: The day's list.
    """
    others = (work.item_identifier for aimed in goals for work in aimed.works)
    names = tuple(dict.fromkeys((*FIRST_STEPS, *others)))
    return plan_day(
        *(item(name, size=(sizes or {}).get(name, "S")) for name in names),
        knowledge=knowing(*names, goals=Goals(goals=(first_goal(), *goals)), **inputs),
    )


def test_one_place_of_a_full_day_goes_to_the_next_goal():
    """
    Its first step takes the place of the last one of the goal due first.
    """
    plan = day_of_goals(next_goal("next-1", "next-2"))

    assert listed(plan) == [
        *((name, ListingReason.GOAL_STEP) for name in FIRST_STEPS[:4]),
        ("next-1", ListingReason.NEXT_GOAL),
    ]


def test_the_place_goes_to_the_nearest_of_the_later_goals_that_has_ready_work():
    """
    No third goal gets one too.
    """
    plan = day_of_goals(
        next_goal(days=28),
        goal("later-1", identifier="later", deadline=MONDAY + timedelta(days=29)),
        goal("last-1", identifier="last", deadline=MONDAY + timedelta(days=30)),
    )

    assert [title for title, _ in listed(plan)] == [*FIRST_STEPS[:4], "later-1"]


@pytest.mark.parametrize(
    "others",
    [
        (next_goal("next-1", days=60),),
        (next_goal("next-1", state=GoalState.DROPPED),),
        (next_goal("first-1", "next-1"),),
    ],
    ids=["starts late", "dropped", "shares a listed step"],
)
def test_no_place_is_kept_for_a_goal_that_needs_none(others: tuple[Goal, ...]):
    """
    One that can wait, one the owner gave up, and one that the day moves already.
    """
    plan = day_of_goals(*others)

    assert [title for title, _ in listed(plan)] == list(FIRST_STEPS)


@pytest.mark.parametrize(
    "far_work", ["first-1", "next-1"], ids=["of the first goal", "of the next goal"]
)
def test_a_goal_far_away_does_not_take_the_place_of_the_next_one(far_work: str):
    """
    Although it shares a step with one of the two.
    """
    far = goal(
        far_work, "far-1", identifier="far", deadline=MONDAY + timedelta(days=90)
    )
    plan = day_of_goals(next_goal("next-1"), far)

    assert [title for title, _ in listed(plan)] == [*FIRST_STEPS[:4], "next-1"]


@pytest.mark.parametrize(
    "inputs",
    [
        {"held": HeldWorks(held=(held_until_answered("next-1"),))},
        {"snoozed": put_off_since_yesterday(item_reference("next-1"))},
        {"shown": shown_on(*LAST_WORKING_DAYS, works=("next-1",))},
    ],
    ids=["held", "put off", "resting"],
)
def test_the_kept_place_never_goes_to_work_that_is_not_ready(inputs: dict[str, Any]):
    """
    The step after it is taken instead.
    """
    plan = day_of_goals(next_goal("next-1", "next-2"), **inputs)

    assert listed(plan)[-1] == ("next-2", ListingReason.NEXT_GOAL)


def test_begun_work_never_gives_its_place():
    """
    The last step that nobody began does, and the day keeps the first step.
    """
    plan = day_of_goals(next_goal("next-1"), observations=begun(*FIRST_STEPS[2:]))
    unmoved = day_of_goals(next_goal("next-1"), observations=begun(*FIRST_STEPS[1:]))

    assert [title for title, _ in listed(plan)] == [
        "first-1",
        "first-3",
        "first-4",
        "first-5",
        "next-1",
    ]
    assert [title for title, _ in listed(unmoved)] == list(FIRST_STEPS)


def test_work_with_a_near_deadline_never_gives_its_place():
    """
    The last step that is not due soon does, and without one nothing changes.
    """
    plan = day_of_goals(
        next_goal("next-1"), corrections=due_soon("first-1", *FIRST_STEPS[2:])
    )
    unmoved = day_of_goals(next_goal("next-1"), corrections=due_soon(*FIRST_STEPS))

    assert {title for title, _ in listed(plan)} == {*FIRST_STEPS, "next-1"} - {
        "first-2"
    }
    assert [title for title, _ in listed(unmoved)] == list(FIRST_STEPS)


def test_work_due_soon_of_a_goal_out_of_reach_never_gives_its_place():
    """
    It is listed as a step of its goal, not for its deadline.
    """
    late = ("next-1", "next-2", "next-3")
    names = (*FIRST_STEPS, *late)
    goals = (replace(first_goal(), deadline=MONDAY), next_goal(*late, days=1))
    plan = plan_day(
        *(item(name, size="L" if name in late[1:] else "S") for name in names),
        knowledge=knowing(
            *names, goals=Goals(goals=goals), corrections=due_soon(*FIRST_STEPS)
        ),
    )

    assert listed(plan) == [(name, ListingReason.GOAL_STEP) for name in FIRST_STEPS]


def test_an_issue_that_goes_first_never_gives_its_place():
    """
    Two of them and three begun steps take all of the day's places.
    """
    issues = (issue_of(number=8, days_old=4), issue_of(number=9, days_old=1))
    steps = FIRST_STEPS[:3]
    due_first = replace(
        first_goal(),
        works=(*(issue.work for issue in issues), *map(item_reference, steps)),
    )
    plan = plan_day(
        *map(item, (*steps, "next-1")),
        knowledge=knowing(
            *steps,
            "next-1",
            goals=Goals(goals=(due_first, next_goal("next-1"))),
            settings=OwnerSettings(priority_issue_authors=(CLIENT,)),
            observations=replace(begun(*steps), priority_issues=issues),
        ),
    )

    assert [title for title, _ in listed(plan)] == [
        *(issue.title for issue in issues),
        *steps,
    ]


def test_a_task_of_the_next_goal_done_today_was_its_one():
    """
    The day's first list gives that goal no place more.
    """
    plan = day_of_goals(
        next_goal("next-1", "next-2"),
        work_log=WorkLog(
            work_done=(
                WorkDone(
                    work=item_reference("next-1"),
                    focus_area_name="teaching",
                    day=MONDAY,
                    points=1,
                ),
            )
        ),
    )

    assert [title for title, _ in listed(plan)] == list(FIRST_STEPS)


def test_an_idea_the_owner_keeps_back_never_takes_the_kept_place():
    """
    A step of the next goal is none, although nobody began it.
    """
    names = (*FIRST_STEPS, "next-1", "idea")
    first, *_ = goals = (first_goal(), next_goal("next-1"))
    knowledge = knowing(*names[:-1], best=names[-1:], goals=Goals(goals=goals))
    plan = plan_day(
        *map(item, names), knowledge=knowledge, new_work=NewWorkRule.GOALS_ONLY
    )
    without_next = plan_day(
        *map(item, names),
        knowledge=replace(knowledge, goals=Goals(goals=(first,))),
        new_work=NewWorkRule.GOALS_ONLY,
    )

    assert [title for title, _ in listed(plan)] == [*FIRST_STEPS[:4], "next-1"]
    assert [title for title, _ in listed(without_next)] == list(FIRST_STEPS)


LARGE_LATER_STEPS = dict.fromkeys(FIRST_STEPS[2:], "L")
"""
Sizes with which three steps of the goal due first fill a day of six points, the last
with four of them.
"""


def test_the_room_a_large_task_leaves_holds_no_second_step_of_the_next_goal():
    """
    Three points stay free, and no other task is there for them.
    """
    plan = day_of_goals(
        next_goal("next-1", "next-2", "next-3"), sizes=LARGE_LATER_STEPS
    )

    assert listed(plan) == [
        *((name, ListingReason.GOAL_STEP) for name in FIRST_STEPS[:2]),
        ("next-1", ListingReason.NEXT_GOAL),
    ]


def test_a_step_of_both_goals_is_the_one_of_the_next_goal():
    """
    Two points stay free once it has the place.
    """
    plan = day_of_goals(
        next_goal("first-5", "next-1", "next-2"),
        sizes={**LARGE_LATER_STEPS, "first-5": "M"},
    )

    assert listed(plan) == [
        *((name, ListingReason.GOAL_STEP) for name in FIRST_STEPS[:2]),
        ("first-5", ListingReason.NEXT_GOAL),
    ]


MEDIUM_FIRST_STEPS = dict.fromkeys(FIRST_STEPS, "M")
"""
Sizes with which three steps of the goal due first fill a day of six points.
"""


def test_a_step_the_goals_share_leaves_the_next_goal_its_one():
    """
    The shared step is all there is of the first goal, and places stay free.
    """
    names = ("first-1", "next-1", "next-2")
    goals = (goal("first-1", identifier="first"), next_goal(*names))
    plan = plan_day(
        *map(item, names), knowledge=knowing(*names, goals=Goals(goals=goals))
    )

    assert [title for title, _ in listed(plan)] == ["first-1", "next-1"]


def test_all_later_goals_of_an_area_share_one_place():
    """
    The third goal gets none when the second has it, although a point stays free.
    """
    plan = day_of_goals(
        next_goal("next-1", "next-2"),
        goal("last-1", identifier="last", deadline=MONDAY + timedelta(days=90)),
        sizes=MEDIUM_FIRST_STEPS,
    )

    assert [title for title, _ in listed(plan)] == [*FIRST_STEPS[:2], "next-1"]


@pytest.mark.parametrize("days", [30, 90], ids=["starts soon", "starts late"])
def test_points_the_first_goal_cannot_use_take_one_step_of_a_later_goal(days: int):
    """
    Three points stay free after two steps of the first goal, whose others need four.
    """
    plan = day_of_goals(
        next_goal("next-1", "next-2", "next-3", days=days),
        sizes={**LARGE_LATER_STEPS, "first-2": "M"},
    )

    assert [title for title, _ in listed(plan)] == [*FIRST_STEPS[:2], "next-1"]
    assert {piece.reason for piece in plan.account.left_out} <= {
        ShareShortfallReason.EARLIER_GOAL_FIRST,
        ShareShortfallReason.NO_ROOM_LEFT,
    }
    assert ShareShortfallReason.EARLIER_GOAL_FIRST in {
        piece.reason for piece in plan.account.left_out
    }


def test_the_step_of_a_later_goal_done_today_was_the_one_where_points_stay_free():
    """
    Two steps of the first goal leave one point, and a step of one point is ready.
    """
    plan = day_of_goals(
        next_goal("next-1", "next-2"),
        sizes=MEDIUM_FIRST_STEPS,
        work_log=WorkLog(
            work_done=(
                WorkDone(
                    work=item_reference("next-1"),
                    focus_area_name="teaching",
                    day=MONDAY,
                    points=1,
                ),
            )
        ),
    )

    assert [title for title, _ in listed(plan)] == list(FIRST_STEPS[:2])


def test_listed_work_of_the_first_goal_is_work_left():
    """
    Its only step is in the day, so the next goal has one place.
    """
    names = ("first-1", "next-1", "next-2")
    goals = (goal("first-1", identifier="first"), next_goal("next-1", "next-2"))
    plan = plan_day(
        *map(item, names), knowledge=knowing(*names, goals=Goals(goals=goals))
    )

    assert [title for title, _ in listed(plan)] == ["first-1", "next-1"]


def test_an_earlier_goal_of_another_area_leaves_a_goal_all_its_places():
    """
    Only the goals of one area share a place.
    """
    names = ("first-1", "next-1", "next-2")
    other_area = replace(goal("first-1", identifier="first"), focus_area_name="tooling")
    plan = plan_day(
        item("first-1", area="tooling"),
        *map(item, names[1:]),
        knowledge=knowing(
            *names, goals=Goals(goals=(other_area, next_goal("next-1", "next-2")))
        ),
    )

    assert [title for title, _ in listed(plan)] == list(names)


def test_resting_work_of_the_first_goal_is_no_work_left():
    """
    It cannot be done today, so the day is the next goal's.
    """
    names = ("first-1", "next-1", "next-2")
    goals = (goal("first-1", identifier="first"), next_goal("next-1", "next-2"))
    plan = plan_day(
        *map(item, names),
        knowledge=knowing(
            *names,
            goals=Goals(goals=goals),
            shown=shown_on(*LAST_WORKING_DAYS, works=names[:1]),
        ),
    )

    assert [title for title, _ in listed(plan)] == ["next-1", "next-2"]


def test_a_step_due_soon_comes_in_although_the_next_goal_has_its_place():
    """
    Once the owner puts off the large task that left no room for it.
    """
    sizes = {
        "urgent": "L",
        "first-1": "S",
        "first-2": "L",
        "next-1": "S",
        "next-2": "L",
    }
    knowledge = knowing(
        *sizes,
        goals=Goals(
            goals=(
                goal("first-1", "first-2", identifier="first"),
                next_goal("next-1", "next-2"),
            )
        ),
        corrections=Corrections(
            corrections=tuple(
                Correction(work=item_reference(work), deadline=MONDAY + timedelta(days))
                for days, work in enumerate(("urgent", "next-2"), start=1)
            )
        ),
    )
    items = tuple(item(name, size=size) for name, size in sizes.items())
    before = plan_day(*items, knowledge=knowledge)
    after = plan_day(
        *items,
        knowledge=replace(
            knowledge, snoozed=put_off_since_yesterday(item_reference("urgent"))
        ),
        standing=tuple(StandingEntry.of_entry(entry=entry) for entry in before.entries),
    )

    kept = ["first-1", "next-1"]
    assert [title for title, _ in listed(before)] == ["urgent", *kept]
    assert [title for title, _ in listed(after)] == [*kept, "next-2"]


def test_the_room_a_large_task_leaves_goes_to_other_work():
    """
    A new idea that belongs to no goal.
    """
    names = (*FIRST_STEPS, "next-1", "next-2", "other")
    plan = plan_day(
        *(item(name, size=LARGE_LATER_STEPS.get(name, "S")) for name in names[:-1]),
        item("other", size="M"),
        knowledge=knowing(
            *names,
            goals=Goals(goals=(first_goal(), next_goal("next-1", "next-2"))),
        ),
        new_work=NewWorkRule.FREE,
    )

    assert [title for title, _ in listed(plan)] == [
        *FIRST_STEPS[:2],
        "next-1",
        "other",
    ]


@pytest.mark.parametrize(
    ("steps_left", "listed_after"),
    [
        (FIRST_STEPS[1:], ["first-2", "next-1"]),
        ((), ["next-1", "next-2", "next-3"]),
    ],
    ids=["a large step is left", "the first goal has none left"],
)
def test_an_answer_gives_the_next_goal_no_second_place_before_the_first_is_done(
    steps_left: tuple[str, ...], listed_after: list[str]
):
    """
    What was listed for it stays, and what the answer freed goes to no other step of it.
    """
    others = ("next-1", "next-2", "next-3")
    goals = (first_goal(), next_goal(*others))
    seen = day_of_goals(goals[1], sizes=LARGE_LATER_STEPS)
    names = (*steps_left, *others)
    again = plan_day(
        *(item(name, size=LARGE_LATER_STEPS.get(name, "S")) for name in names),
        knowledge=knowing(
            *names,
            goals=Goals(goals=goals),
            work_log=done(points=1, area="teaching"),
        ),
        standing=tuple(StandingEntry.of_entry(entry=entry) for entry in seen.entries),
    )

    assert [title for title, _ in listed(again)] == listed_after


def test_the_kept_place_never_goes_past_the_points_of_the_day():
    """
    A day of six points: a step of two fits for the one of one it replaces, a step of
    four does not, and the smaller step after it is taken.
    """
    plans = [
        day_of_goals(next_goal("next-1", "next-2"), sizes={"next-1": size})
        for size in ("M", "L")
    ]

    assert [listed(plan)[-1][0] for plan in plans] == ["next-1", "next-2"]


def test_a_list_made_again_during_the_day_moves_nothing_for_the_next_goal():
    """
    What the owner saw stays, and a task of the next goal that they finished today was
    that goal's one.
    """
    goals = Goals(goals=(first_goal(), next_goal("next-1", "next-2")))
    names = (*FIRST_STEPS, "next-1", "next-2")
    knowledge = knowing(*names, goals=goals)
    seen = plan_day(*map(item, FIRST_STEPS), knowledge=knowledge)
    standing = tuple(StandingEntry.of_entry(entry=entry) for entry in seen.entries)

    again = plan_day(*map(item, names), knowledge=knowledge, standing=standing)
    after_one = plan_day(
        *map(item, names),
        knowledge=replace(
            knowledge,
            work_log=WorkLog(
                work_done=(
                    WorkDone(
                        work=item_reference("next-1"),
                        focus_area_name="teaching",
                        day=MONDAY,
                        points=1,
                    ),
                )
            ),
        ),
        standing=standing[:3],
    )

    assert listed(again) == listed(seen)
    assert ListingReason.NEXT_GOAL not in dict(map(reversed, listed(after_one)))
