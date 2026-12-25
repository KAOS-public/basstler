"""
Tests for basstler.recommender.day_plan: what a day's list holds, why, and what it
leaves out.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from itertools import pairwise
from typing import Any

import pytest
from krrood.exceptions import DataclassException

from basstler.plan.dependencies import PlanReference
from basstler.plan.model import ItemStatus
from basstler.plan.tracking_issue import NewPlanTrackingIssue
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.benefit_order import (
    BenefitOrder,
    BenefitWeights,
    WorkFeature,
)
from basstler.recommender.day_plan import (
    DayPlan,
    DayPlanner,
    FindOutQuestion,
    HiddenReason,
    ListingReason,
)
from basstler.recommender.exceptions import (
    CorrectionNamesNoSizeBucket,
    DatedWorkNotListed,
    DatedWorkNotReady,
    DeadlinePassed,
    LeastShareOutOfReach,
    NoWorkLogged,
    OnlyCappedAreasReady,
    ProblemsNotDescribed,
    RankingOutdated,
    ReferencesNotReady,
    TaskExceedsMostShare,
    UndeclaredFocusArea,
    UnknownPrivateFiles,
    WeekBelowPlan,
    WorkWithoutFocusArea,
)
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    EvidenceBasis,
    Preference,
    PreferenceDirection,
    Preferences,
    SetAsideReason,
    SettingAside,
    WorkDone,
    WorkLog,
)
from basstler.recommender.work_order import (
    OrderStrategy,
    PlacingReason,
    SmallestFirstOrder,
    WorkOrder,
)
from basstler.recommender.work_task import WaitingReason, WaitingWork, WorkTask

from basstler_testing.manifest_builders import PLAN_UNDER_TEST_ID, manifest_item

from .ranked_work_builders import (
    PULL_REQUEST_NUMBER,
    REPOSITORY,
    RecordedIssues,
    benefit,
    daily_list_policy,
    item_reference,
    open_tasks,
)

MONDAY = date(2030, 1, 21)
"""
The day being planned, the first of its week.
"""

TUESDAY = MONDAY + timedelta(days=1)
"""
The day after it, on which Monday's work is done.
"""

BENEFIT_ORDER = BenefitOrder(day=MONDAY)
"""
The benefit order of that day.
"""

WORTH_FIRST = BenefitOrder(
    day=MONDAY, weights=BenefitWeights(feature_weights={WorkFeature.EFFORT: 0})
)
"""
The same order with effort left out.
"""


def judged(*benefits: Any) -> OwnerKnowledge:
    """
    :param benefits: Benefit judgements.
    :return: An owner who judged only those.
    """
    return OwnerKnowledge(benefits=BenefitJudgements(judgements=benefits))


def corrected(
    identifier: str, *, knowledge: OwnerKnowledge, **correction: Any
) -> OwnerKnowledge:
    """
    :param identifier: An item of the plan under test.
    :param knowledge: What the owner knows otherwise.
    :param correction: What they correct of the item.
    :return: The knowledge with the correction added.
    """
    return replace(
        knowledge,
        corrections=Corrections(
            corrections=(
                *knowledge.corrections.corrections,
                Correction(work=item_reference(identifier), **correction),
            )
        ),
    )


def logged(knowledge: OwnerKnowledge, *work_done: WorkDone) -> OwnerKnowledge:
    """
    :param knowledge: What the owner knows otherwise.
    :param work_done: The work done so far.
    :return: The knowledge with that work log.
    """
    return replace(knowledge, work_log=WorkLog(work_done=work_done))


def plan_day(
    *tasks: WorkTask,
    knowledge: OwnerKnowledge,
    orders: tuple[WorkOrder, ...] = (BENEFIT_ORDER,),
    waiting: tuple[WaitingWork, ...] = (),
    day: date = MONDAY,
    built_on: date | None = None,
) -> DayPlan:
    """
    :param tasks: What the owner can do now.
    :param knowledge: What they know of it.
    :param orders: The orders proposing the entries.
    :param waiting: The work that waits on someone else.
    :param day: The day to plan.
    :param built_on: The day the tasks were found.
    :return: The list of that day, a day of six points.
    """
    return DayPlanner(
        policy=daily_list_policy(),
        knowledge=knowledge,
        benefit_order=replace(BENEFIT_ORDER, day=day),
        orders=orders,
    ).plan(tasks=tasks, waiting=waiting, built_on=built_on)


def listed(plan: DayPlan) -> list[str]:
    """
    :param plan: A day's list.
    :return: The title of each entry.
    """
    return [entry.task.title for entry in plan.entries]


def findings_of[Finding: DataclassException](
    plan: DayPlan, *kinds: type[Finding]
) -> tuple[Finding, ...]:
    """
    :param plan: A day's list.
    :param kinds: The kinds of finding a test is about.
    :return: Its findings of those kinds, in order.
    """
    return tuple(finding for finding in plan.findings if isinstance(finding, kinds))


def item(identifier: str, *, area: str | None = None, **entries: Any) -> dict:
    """
    :param identifier: The item's identifier, which is also its title here.
    :param area: The focus area it serves.
    :param entries: What else the manifest says of it.
    :return: The item as a manifest writes it.
    """
    return manifest_item(identifier, title=identifier, focus=area, **entries)


# %% what is listed


def test_the_area_furthest_behind_is_served_first_and_then_rank_decides():
    """
    The thesis misses fifteen points and tooling three, so the more useful teaching
    comes last.
    """
    plan = plan_day(
        *open_tasks(
            item("teach", area="teaching", size="S"),
            item("write", area="thesis", size="M"),
            item("build", area="tooling", size="S"),
        ),
        knowledge=judged(
            benefit("teach", size=BenefitSize.LOT),
            benefit("write", size=BenefitSize.LITTLE),
            benefit("build", size=BenefitSize.LITTLE),
        ),
    )

    assert [(entry.task.title, entry.listed_because) for entry in plan.entries] == [
        ("write", ListingReason.AREA_BEHIND_LEAST_SHARE),
        ("build", ListingReason.AREA_BEHIND_LEAST_SHARE),
        ("teach", ListingReason.RANK),
    ]


def test_an_area_that_waited_too_long_is_served_before_one_behind_its_share():
    """
    Teaching has no target, and was last served two weeks ago.
    """
    knowledge = logged(
        judged(benefit("teach", size=BenefitSize.LITTLE), benefit("write")),
        WorkDone(focus_area_name="teaching", day=MONDAY - timedelta(days=13), points=1),
        WorkDone(focus_area_name="thesis", day=MONDAY - timedelta(days=8), points=1),
    )
    plan = plan_day(
        *open_tasks(
            item("write", area="thesis", size="S"),
            item("teach", area="teaching", size="S"),
        ),
        knowledge=knowledge,
    )

    assert plan.entries[0].task.title == "teach"
    assert plan.entries[0].listed_because is ListingReason.AREA_WAITED_LONGEST


def test_the_day_passes_over_a_task_that_does_not_fit_its_points():
    """
    Of six points, four are taken by the first; the next large one makes way for a
    small.
    """
    plan = plan_day(
        *open_tasks(
            item("first", area="teaching", size="L"),
            item("second", area="teaching", size="L"),
            item("small", area="teaching", size="M"),
        ),
        knowledge=judged(
            benefit("first", size=BenefitSize.LOT),
            benefit("second", size=BenefitSize.LOT),
            benefit("small", size=BenefitSize.LITTLE),
        ),
        orders=(WORTH_FIRST,),
    )

    assert listed(plan) == ["first", "small"]
    assert plan.hidden_counts == {HiddenReason.RANKED_LOWER: 1}


def test_the_day_holds_no_more_tasks_than_its_owner_wants():
    """
    Five, though six small ones fit its points.
    """
    names = [f"item-{number}" for number in range(6)]
    plan = plan_day(
        *open_tasks(*(item(name, area="teaching", size="S") for name in names)),
        knowledge=judged(*(benefit(name) for name in names)),
    )

    assert listed(plan) == names[:5]


def test_orders_take_turns_and_each_entry_names_the_one_that_proposed_it():
    """
    Smallest first takes the small one, then benefit the helpful one.
    """
    plan = plan_day(
        *open_tasks(
            item("helpful", area="teaching", size="L"),
            item("tiny", area="teaching", size="S"),
        ),
        knowledge=judged(
            benefit("helpful", size=BenefitSize.LOT),
            benefit("tiny", size=BenefitSize.LITTLE),
        ),
        orders=(SmallestFirstOrder(), BENEFIT_ORDER),
    )

    assert [(entry.task.title, entry.proposed_by) for entry in plan.entries] == [
        ("tiny", OrderStrategy.SMALLEST_FIRST),
        ("helpful", OrderStrategy.BENEFIT),
    ]


def test_work_nothing_sizes_takes_the_days_points_of_middling_work():
    """
    Two M set the middle, so the unsized item takes the last two of the six points.
    """
    names = ("first", "second", "unsized", "left-over")
    sizes = ({"size": "M"}, {"size": "M"}, {}, {"size": "S"})
    plan = plan_day(
        *open_tasks(
            *(
                item(name, area="teaching", **size)
                for name, size in zip(names, sizes, strict=True)
            )
        ),
        knowledge=judged(
            *(benefit(name, size=BenefitSize.LOT) for name in names[:3]),
            benefit("left-over", size=BenefitSize.LITTLE),
        ),
    )

    assert listed(plan) == ["first", "second", "unsized"]


@pytest.mark.parametrize(
    ("logged_points", "identifiers"),
    [(0, ["large"]), (3, ["small"]), (6, [])],
)
def test_work_already_logged_for_the_day_takes_its_points(
    logged_points: int, identifiers: list[str]
):
    """
    Of six points; the first work of a day may be larger than what is left.
    """
    knowledge = logged(
        judged(
            benefit("large", size=BenefitSize.LOT),
            benefit("small", size=BenefitSize.LITTLE),
        ),
        WorkDone(focus_area_name="household", day=MONDAY, points=logged_points),
    )
    policy = daily_list_policy()
    six_points_large = replace(policy.size_buckets[-1], points=6)
    plan = DayPlanner(
        policy=replace(
            policy, size_buckets=(*policy.size_buckets[:-1], six_points_large)
        ),
        knowledge=knowledge,
        benefit_order=BENEFIT_ORDER,
        orders=(BENEFIT_ORDER,),
    ).plan(
        tasks=open_tasks(
            item("large", area="teaching", size="L"),
            item("small", area="teaching", size="M"),
        )
    )

    assert listed(plan) == identifiers


def test_an_entry_names_what_put_it_there_by_the_order_that_proposed_it():
    """
    Smallest first takes the small one for its size, and then nothing else is left.
    """
    plan = plan_day(
        *open_tasks(
            item("helpful", area="teaching", size="L"),
            item("tiny", area="teaching", size="S"),
        ),
        knowledge=judged(benefit("helpful", size=BenefitSize.LOT), benefit("tiny")),
        orders=(SmallestFirstOrder(),),
    )

    assert [entry.placed_because for entry in plan.entries] == [
        PlacingReason.SMALLER,
        PlacingReason.ONLY_CHOICE,
    ]


# %% work with a deadline


def due(knowledge: OwnerKnowledge, **days_left: int) -> OwnerKnowledge:
    """
    :param knowledge: What the owner knows otherwise.
    :param days_left: How long after :data:`MONDAY` each item is due.
    :return: The knowledge with those deadlines.
    """
    for identifier, days in days_left.items():
        knowledge = corrected(
            identifier, knowledge=knowledge, deadline=MONDAY + timedelta(days=days)
        )
    return knowledge


def test_work_due_soon_comes_before_every_share_the_nearest_first():
    """
    The thesis is furthest behind, and its work is worth the most.
    """
    knowledge = judged(
        benefit("thesis", size=BenefitSize.LOT),
        benefit("later", size=BenefitSize.SOME),
        benefit("sooner", size=BenefitSize.LITTLE, basis=EvidenceBasis.OPINION),
    )
    plan = plan_day(
        *open_tasks(
            item("thesis", area="thesis", size="S"),
            item("later", area="teaching", size="S"),
            item("sooner", area="teaching", size="S"),
        ),
        knowledge=due(knowledge, later=5, sooner=0),
    )

    assert [(entry.task.title, entry.listed_because) for entry in plan.entries] == [
        ("sooner", ListingReason.NEAR_DEADLINE),
        ("later", ListingReason.NEAR_DEADLINE),
        ("thesis", ListingReason.AREA_BEHIND_LEAST_SHARE),
    ]


@pytest.mark.parametrize(
    ("days_left", "first"), [(-1, "write"), (14, "teach"), (15, "write")]
)
def test_only_a_near_deadline_comes_before_the_shares(days_left: int, first: str):
    """
    Two weeks ahead at most; a passed one is reported instead.
    """
    plan = plan_day(
        *open_tasks(
            item("write", area="thesis", size="S"),
            item("teach", area="teaching", size="S"),
        ),
        knowledge=due(judged(benefit("write"), benefit("teach")), teach=days_left),
    )

    assert plan.entries[0].task.title == first


def test_a_deadline_does_not_lift_a_cap_and_says_so():
    """
    Tooling has one point left this week.
    """
    knowledge = logged(
        due(judged(benefit("build"), benefit("teach")), build=2),
        WorkDone(focus_area_name="tooling", day=MONDAY, points=8),
    )
    plan = plan_day(
        *open_tasks(
            item("build", area="tooling", size="M"),
            item("teach", area="teaching", size="S"),
        ),
        knowledge=knowledge,
        day=TUESDAY,
    )

    assert listed(plan) == ["teach"]
    assert findings_of(plan, DatedWorkNotListed) == (
        DatedWorkNotListed(
            title="build",
            deadline=MONDAY + timedelta(days=2),
            day=TUESDAY,
            reason=HiddenReason.AREA_AT_MOST_SHARE,
        ),
    )


def test_dated_work_the_day_has_no_points_for_says_so():
    """
    Two large ones do not fit six points.
    """
    names = ("today", "tomorrow")
    plan = plan_day(
        *open_tasks(*(item(name, area="teaching", size="L") for name in names)),
        knowledge=due(judged(*map(benefit, names)), today=0, tomorrow=1),
    )

    assert listed(plan) == ["today"]
    assert [
        (finding.title, finding.reason)
        for finding in findings_of(plan, DatedWorkNotListed)
    ] == [("tomorrow", HiddenReason.RANKED_LOWER)]


def test_dated_work_of_unknown_benefit_is_asked_about_first():
    """
    The nearest one, before one already started; the next is named with its date.
    """
    plan = plan_day(
        *open_tasks(
            item(
                "started",
                area="teaching",
                status=ItemStatus.IN_PROGRESS.value,
                pull_request_number=PULL_REQUEST_NUMBER,
            ),
            item("later", area="teaching"),
            item("sooner", area="teaching"),
        ),
        knowledge=due(judged(), later=3, sooner=1),
    )

    assert listed(plan) == ["sooner"]
    assert [
        (finding.title, finding.reason)
        for finding in findings_of(plan, DatedWorkNotListed)
    ] == [("later", HiddenReason.BENEFIT_UNKNOWN)]


# %% what is asked


def test_one_question_a_day_is_asked_last_about_work_of_unknown_benefit():
    """
    The other one is only counted.
    """
    plan = plan_day(
        *open_tasks(
            item("known", area="teaching"),
            item("unknown", area="teaching"),
            item("unknown-too", area="teaching"),
        ),
        knowledge=judged(benefit("known")),
    )

    assert [(entry.task.title, entry.listed_because) for entry in plan.entries] == [
        ("known", ListingReason.RANK),
        ("unknown", ListingReason.FIND_OUT),
    ]
    assert plan.hidden_counts == {HiddenReason.BENEFIT_UNKNOWN: 1}


@pytest.mark.parametrize(
    ("tasks", "question"),
    [
        (open_tasks(item("planned")), FindOutQuestion.PLANNED),
        (
            open_tasks(
                item(
                    "started",
                    status=ItemStatus.IN_PROGRESS.value,
                    pull_request_number=PULL_REQUEST_NUMBER,
                )
            ),
            FindOutQuestion.STARTED,
        ),
        (
            open_tasks(issues=(RecordedIssues.read().unassigned,)),
            FindOutQuestion.ISSUE,
        ),
    ],
    ids=("a planned item", "an open pull request", "an issue"),
)
def test_the_question_fits_what_is_known_of_the_work(
    tasks: tuple[WorkTask, ...], question: FindOutQuestion
):
    """
    An open pull request is asked about by what closing it would cost.
    """
    [entry] = plan_day(*tasks, knowledge=OwnerKnowledge()).entries

    assert entry.question is question


def test_an_area_whose_share_is_out_of_reach_is_asked_about_and_named():
    """
    The thesis has two items nobody judged and one that helps nobody, and tooling
    something useful.
    """
    plan = plan_day(
        *open_tasks(
            item(
                "started",
                area="tooling",
                status=ItemStatus.IN_PROGRESS.value,
                pull_request_number=PULL_REQUEST_NUMBER,
            ),
            item("build", area="tooling"),
            item("useless", area="thesis"),
            item("unjudged", area="thesis"),
            item("unjudged-too", area="thesis"),
        ),
        knowledge=judged(benefit("build"), benefit("useless", size=BenefitSize.NONE)),
    )

    assert listed(plan) == ["build", "unjudged"]
    assert findings_of(plan, LeastShareOutOfReach) == (
        LeastShareOutOfReach(
            focus_area_name="thesis", missing_points=15, unjudged_task_count=2
        ),
    )


def test_the_area_furthest_from_its_least_share_is_asked_about_first():
    """
    Nothing is judged; the thesis misses fifteen points and tooling, whose item is
    started, three.
    """
    plan = plan_day(
        *open_tasks(
            item(
                "started",
                area="tooling",
                status=ItemStatus.IN_PROGRESS.value,
                pull_request_number=PULL_REQUEST_NUMBER,
            ),
            item("chapter", area="thesis"),
        ),
        knowledge=OwnerKnowledge(),
    )

    assert listed(plan) == ["chapter"]


def test_nothing_is_asked_about_an_area_that_is_full():
    """
    Tooling took its nine points, so its started item gives way to teaching's.
    """
    knowledge = logged(
        judged(), WorkDone(focus_area_name="tooling", day=MONDAY, points=9)
    )
    plan = plan_day(
        *open_tasks(
            item(
                "started",
                area="tooling",
                status=ItemStatus.IN_PROGRESS.value,
                pull_request_number=PULL_REQUEST_NUMBER,
            ),
            item("teach", area="teaching"),
        ),
        knowledge=knowledge,
    )

    assert listed(plan) == ["teach"]


# %% what is never listed


def test_work_that_helps_nobody_is_hidden_even_when_started():
    """
    One judgement of some help is enough to be listed.
    """
    knowledge = judged(
        benefit("useless", beneficiary=Beneficiary.PHD, size=BenefitSize.NONE),
        benefit("useless", beneficiary=Beneficiary.TOOLS, size=BenefitSize.NONE),
        benefit("useful", beneficiary=Beneficiary.PHD, size=BenefitSize.NONE),
        benefit("useful", beneficiary=Beneficiary.TOOLS, size=BenefitSize.LITTLE),
    )
    plan = plan_day(
        *open_tasks(
            item(
                "useless",
                area="teaching",
                status=ItemStatus.IN_PROGRESS.value,
                pull_request_number=PULL_REQUEST_NUMBER,
            ),
            item("useful", area="teaching"),
        ),
        knowledge=knowledge,
    )

    assert listed(plan) == ["useful"]
    assert plan.hidden_counts == {HiddenReason.HELPS_NOBODY: 1}


@pytest.mark.parametrize("reason", SetAsideReason)
def test_work_set_aside_is_counted_by_its_reason(reason: SetAsideReason):
    """
    However useful it was judged.
    """
    knowledge = corrected(
        "gone",
        knowledge=judged(benefit("gone", size=BenefitSize.LOT)),
        set_aside=SettingAside(reason=reason, explanation="Someone else has it."),
    )
    plan = plan_day(*open_tasks(item("gone", area="teaching")), knowledge=knowledge)

    assert (plan.entries, plan.hidden_counts) == ((), {reason: 1})


def test_an_issue_a_plan_is_tracked_in_is_no_work():
    """
    Its title alone says so when nothing describes it.
    """
    issue = replace(
        RecordedIssues.read().unassigned,
        title=f"{NewPlanTrackingIssue.title_opening} thesis",
    )
    plan = plan_day(*open_tasks(issues=(issue,)), knowledge=OwnerKnowledge())

    assert (plan.entries, plan.hidden_counts) == ((), {HiddenReason.TRACKS_PLAN: 1})


def test_the_count_holds_everything_listed_hidden_and_waiting():
    """
    One entry, one question, one waiting.
    """
    waiting = WaitingWork(
        repository=item_reference("a").notes_repository,
        title="Someone else reviews it",
        reason=WaitingReason.REVIEW,
        page_url="https://example.org/review",
    )
    plan = plan_day(
        *open_tasks(item("known", area="teaching"), item("unknown", area="teaching")),
        knowledge=judged(benefit("known")),
        waiting=(waiting,),
    )

    assert plan.hidden_counts == {WaitingReason.REVIEW: 1}
    assert plan.ready_or_waiting_count == 3


# %% findings


def test_passed_deadlines_lead_the_findings_the_longest_passed_first():
    """
    A deadline today has not passed.
    """
    names = ("late", "later", "today")
    knowledge = judged(*(benefit(name) for name in names))
    for name, days in zip(names, (3, 1, 0), strict=True):
        knowledge = corrected(
            name, knowledge=knowledge, deadline=MONDAY - timedelta(days=days)
        )
    plan = plan_day(*open_tasks(*(item(name) for name in names)), knowledge=knowledge)

    assert plan.findings[:2] == (
        DeadlinePassed(title="late", deadline=MONDAY - timedelta(days=3), day=MONDAY),
        DeadlinePassed(title="later", deadline=MONDAY - timedelta(days=1), day=MONDAY),
    )
    assert findings_of(plan, DeadlinePassed) == plan.findings[:2]


def test_work_without_an_area_is_counted():
    """
    One item names an area and two do not.
    """
    plan = plan_day(
        *open_tasks(item("a", area="thesis"), item("b"), item("c")), knowledge=judged()
    )

    assert findings_of(plan, WorkWithoutFocusArea) == (
        WorkWithoutFocusArea(task_count=2),
    )


def test_a_day_with_work_only_in_capped_areas_says_so_and_keeps_the_cap():
    """
    Tooling took its nine points already.
    """
    knowledge = logged(
        judged(benefit("build", size=BenefitSize.LOT)),
        WorkDone(focus_area_name="tooling", day=TUESDAY - timedelta(days=1), points=9),
    )
    plan = plan_day(
        *open_tasks(item("build", area="tooling", size="S")),
        knowledge=knowledge,
        day=TUESDAY,
    )

    assert plan.entries == ()
    assert findings_of(plan, OnlyCappedAreasReady, TaskExceedsMostShare) == (
        OnlyCappedAreasReady(focus_area_names=("tooling",)),
    )
    assert plan.hidden_counts == {HiddenReason.AREA_AT_MOST_SHARE: 1}


def test_a_task_larger_than_its_areas_most_share_is_named():
    """
    With a tenth of the points a day, tooling's week holds less than a large task.
    """
    policy = daily_list_policy()
    small_days = replace(
        policy,
        daily_queue=replace(policy.daily_queue, maximum_point_budget_for_the_day=2),
    )
    plan = DayPlanner(
        policy=small_days,
        knowledge=judged(benefit("rebuild")),
        benefit_order=BENEFIT_ORDER,
        orders=(BENEFIT_ORDER,),
    ).plan(tasks=open_tasks(item("rebuild", area="tooling", size="L")))

    assert findings_of(plan, OnlyCappedAreasReady, TaskExceedsMostShare) == (
        OnlyCappedAreasReady(focus_area_names=("tooling",)),
        TaskExceedsMostShare(title="rebuild", points=4, most_points=3),
    )


def test_a_judgement_naming_an_undescribed_problem_is_a_finding():
    """
    The judgement still counts.
    """
    plan = plan_day(
        *open_tasks(item("fix", area="teaching")),
        knowledge=judged(benefit("fix", solved_problem_ids=("unheard-of",))),
    )

    assert listed(plan) == ["fix"]
    assert findings_of(plan, ProblemsNotDescribed) == (
        ProblemsNotDescribed(problem_ids=("unheard-of",)),
    )


def test_a_finished_week_below_its_plan_is_a_finding():
    """
    Four of thirty points.
    """
    knowledge = logged(
        judged(),
        WorkDone(focus_area_name="thesis", day=MONDAY - timedelta(days=4), points=4),
    )

    assert findings_of(plan_day(knowledge=knowledge), WeekBelowPlan) == (
        WeekBelowPlan(
            monday=MONDAY - timedelta(weeks=1),
            points_by_area={"thesis": 4},
            planned_points=30,
        ),
    )


@pytest.mark.parametrize(
    ("work_done", "is_named"),
    [
        ((), True),
        ((WorkDone(focus_area_name="thesis", day=TUESDAY, points=1),), True),
        ((WorkDone(focus_area_name="thesis", day=MONDAY, points=1),), False),
    ],
    ids=("nothing", "only work of a later day", "work of the day"),
)
def test_an_empty_work_log_is_a_finding(
    work_done: tuple[WorkDone, ...], is_named: bool
):
    """
    Without one every day looks like the week's first.
    """
    plan = plan_day(knowledge=logged(judged(), *work_done))

    assert findings_of(plan, NoWorkLogged) == (
        (NoWorkLogged(file_name=WorkLog.file_name),) if is_named else ()
    )


@pytest.mark.parametrize(("days_old", "is_named"), [(0, False), (3, False), (4, True)])
def test_a_ranking_older_than_a_weekend_is_a_finding(days_old: int, is_named: bool):
    """
    Work ends and becomes ready meanwhile.
    """
    built_on = MONDAY - timedelta(days=days_old)
    plan = plan_day(knowledge=judged(), built_on=built_on)

    assert findings_of(plan, RankingOutdated) == (
        (RankingOutdated(built_on=built_on, day=MONDAY),) if is_named else ()
    )


# %% inputs about nothing on hand


def test_a_dated_correction_of_work_that_is_not_ready_is_named_with_its_date():
    """
    The nearest first, a passed one included; one set aside is dated in vain.
    """
    knowledge = due(judged(), final=2, ready=2, overdue=-1)
    knowledge = corrected(
        "given-up",
        knowledge=knowledge,
        deadline=MONDAY,
        set_aside=SettingAside(reason=SetAsideReason.DEFERRED, explanation="Later."),
    )
    plan = plan_day(*open_tasks(item("ready")), knowledge=knowledge)

    assert findings_of(plan, DatedWorkNotReady, ReferencesNotReady) == (
        *(
            DatedWorkNotReady(
                work_name=item_reference(identifier).text,
                deadline=MONDAY + timedelta(days=days_left),
                day=MONDAY,
            )
            for identifier, days_left in (("overdue", -1), ("final", 2))
        ),
        ReferencesNotReady(
            file_name=Corrections.file_name, names=(item_reference("given-up").text,)
        ),
    )


def test_names_of_nothing_ready_are_a_finding_for_each_file():
    """
    A misspelt item judged twice, a corrected one and a plan; an ended preference has no
    effect to lose, and letter case is no difference.
    """
    [ready_plan, *other_plans] = (
        PlanReference(plan_id=plan_id, notes_repository=REPOSITORY)
        for plan_id in (PLAN_UNDER_TEST_ID.upper(), "no-such-plan", "ended")
    )
    knowledge = replace(
        corrected(
            "elsewhere",
            knowledge=judged(
                benefit("Ready"),
                benefit("typo", beneficiary=Beneficiary.PHD),
                benefit("typo", beneficiary=Beneficiary.TOOLS),
            ),
            focus_area_name="thesis",
        ),
        preferences=Preferences(
            preferences=tuple(
                Preference(
                    text="For now",
                    direction=PreferenceDirection.MORE,
                    last_day=MONDAY - timedelta(days=days_ended),
                    plans=(plan,),
                )
                for plan, days_ended in zip(
                    (ready_plan, *other_plans), (0, 0, 1), strict=True
                )
            )
        ),
    )
    plan = plan_day(*open_tasks(item("ready")), knowledge=knowledge)

    assert findings_of(plan, ReferencesNotReady) == (
        ReferencesNotReady(
            file_name=BenefitJudgements.file_name, names=(item_reference("typo").text,)
        ),
        ReferencesNotReady(
            file_name=Corrections.file_name, names=(item_reference("elsewhere").text,)
        ),
        ReferencesNotReady(
            file_name=Preferences.file_name, names=(other_plans[0].text,)
        ),
    )


def test_files_nothing_reads_are_a_finding():
    """
    Beside the names that are read.
    """
    knowledge = replace(judged(), unknown_file_names=("benefit.json",))

    assert findings_of(plan_day(knowledge=knowledge), UnknownPrivateFiles) == (
        UnknownPrivateFiles(
            file_names=("benefit.json",),
            known_file_names=tuple(file.name for file in PrivateInputFile),
        ),
    )


# %% names the policy lacks


def test_a_correction_naming_an_undeclared_area_is_refused():
    """
    Rather than leaving its work out of every share.
    """
    knowledge = corrected("a", knowledge=judged(), focus_area_name="gardening")

    with pytest.raises(UndeclaredFocusArea) as refusal:
        plan_day(knowledge=knowledge)

    assert refusal.value.focus_area_names == ("gardening",)


def test_a_correction_naming_no_size_bucket_is_refused():
    """
    Rather than leaving the work unsized.
    """
    knowledge = corrected("a", knowledge=judged(), size_bucket_name="XXL")

    with pytest.raises(CorrectionNamesNoSizeBucket) as refusal:
        plan_day(knowledge=knowledge)

    assert refusal.value.size_bucket_name == "XXL"


# %% eight weeks


SIMULATED_WORK = {
    "tooling": (120, "S", BenefitSize.LOT, EvidenceBasis.MEASURED),
    "thesis": (80, "M", BenefitSize.LITTLE, EvidenceBasis.ONCE),
    "teaching": (90, "M", BenefitSize.SOME, EvidenceBasis.REPEATED),
    "household": (12, "S", BenefitSize.LITTLE, EvidenceBasis.OPINION),
}
"""
A flood of small, very useful tooling work beside other areas' work: how many tasks, how
large and how useful each is, and what that rests on.
"""


@pytest.fixture(scope="module")
def eight_weeks() -> tuple[WorkDone, ...]:
    """
    :return: The work done in eight weeks by an owner who does every list to its end,
        Monday to Friday.
    """
    identifiers = {
        f"{area}-{number}": area
        for area, (task_count, *_) in SIMULATED_WORK.items()
        for number in range(task_count)
    }
    open_work = open_tasks(
        *(
            item(identifier, area=area, size=SIMULATED_WORK[area][1])
            for identifier, area in identifiers.items()
        )
    )
    knowledge = judged(
        *(
            benefit(
                identifier, size=SIMULATED_WORK[area][2], basis=SIMULATED_WORK[area][3]
            )
            for identifier, area in identifiers.items()
        )
    )
    for days_later in range(8 * 7):
        day = MONDAY + timedelta(days=days_later)
        if day.weekday() >= 5:
            continue
        order = BenefitOrder(day=day)
        plan = DayPlanner(
            policy=daily_list_policy(),
            knowledge=knowledge,
            benefit_order=order,
            orders=(order,),
        ).plan(tasks=open_work)
        finished = {entry.task.work_reference for entry in plan.entries}
        open_work = tuple(
            task for task in open_work if task.work_reference not in finished
        )
        knowledge = logged(
            knowledge,
            *knowledge.work_log.work_done,
            *(
                WorkDone(
                    focus_area_name=entry.task.focus_area_name,
                    day=day,
                    points=entry.task.ledger_points,
                )
                for entry in plan.entries
            ),
        )
    return knowledge.work_log.work_done


def test_every_simulated_week_keeps_its_shares(eight_weeks: tuple[WorkDone, ...]):
    """
    At least fifteen points for the thesis, and three to nine for the tooling flood.
    """
    points = Counter()
    for work in eight_weeks:
        points[(work.day - MONDAY).days // 7, work.focus_area_name] += work.points

    assert [week for week in range(8) if points[week, "thesis"] < 15] == []
    assert [week for week in range(8) if not 3 <= points[week, "tooling"] <= 9] == []


def test_no_simulated_area_waits_longer_than_its_longest_wait(
    eight_weeks: tuple[WorkDone, ...],
):
    """
    Not even the household, whose work ranks last.
    """
    last_day = MONDAY + timedelta(days=8 * 7 - 1)
    for area in SIMULATED_WORK:
        days = [
            MONDAY,
            *(work.day for work in eight_weeks if work.focus_area_name == area),
            last_day,
        ]
        waits = [(later - day).days for day, later in pairwise(days)]
        assert (area, max(waits) <= 14) == (area, True)


def test_a_flood_of_one_kind_of_work_does_not_take_over(
    eight_weeks: tuple[WorkDone, ...],
):
    """
    Tooling holds the most and best ranked tasks, and takes at most three tenths of all
    points planned.
    """
    tooling_points = sum(
        work.points for work in eight_weeks if work.focus_area_name == "tooling"
    )

    assert tooling_points <= 0.3 * 8 * 30
    assert {work.focus_area_name for work in eight_weeks} == set(SIMULATED_WORK)
