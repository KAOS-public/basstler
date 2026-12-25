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
    DeadlinePassed,
    OnlyCappedAreasReady,
    ProblemsNotDescribed,
    TaskExceedsMostShare,
    UndeclaredFocusArea,
    WeekBelowPlan,
    WorkWithoutFocusArea,
)
from basstler.recommender.private_inputs import (
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    EvidenceBasis,
    SetAsideReason,
    SettingAside,
    WorkDone,
    WorkLog,
)
from basstler.recommender.work_order import (
    OrderStrategy,
    SmallestFirstOrder,
    WorkOrder,
)
from basstler.recommender.work_task import WaitingReason, WaitingWork, WorkTask

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    PULL_REQUEST_NUMBER,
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
) -> DayPlan:
    """
    :param tasks: What the owner can do now.
    :param knowledge: What they know of it.
    :param orders: The orders proposing the entries.
    :param waiting: The work that waits on someone else.
    :return: The list of :data:`MONDAY`, a day of six points.
    """
    return DayPlanner(
        policy=daily_list_policy(),
        knowledge=knowledge,
        benefit_order=BENEFIT_ORDER,
        orders=orders,
    ).plan(tasks=tasks, waiting=waiting)


def listed(plan: DayPlan) -> list[str]:
    """
    :param plan: A day's list.
    :return: The title of each entry.
    """
    return [entry.task.title for entry in plan.entries]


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
            benefit("small", size=BenefitSize.NONE),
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
            benefit("tiny", size=BenefitSize.NONE),
        ),
        orders=(SmallestFirstOrder(), BENEFIT_ORDER),
    )

    assert [(entry.task.title, entry.proposed_by) for entry in plan.entries] == [
        ("tiny", OrderStrategy.SMALLEST_FIRST),
        ("helpful", OrderStrategy.BENEFIT),
    ]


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


# %% what is never listed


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


def test_the_total_counts_everything_listed_hidden_and_waiting():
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
    assert plan.total == 3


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

    assert plan.findings == (
        DeadlinePassed(title="late", deadline=MONDAY - timedelta(days=3), day=MONDAY),
        DeadlinePassed(title="later", deadline=MONDAY - timedelta(days=1), day=MONDAY),
        WorkWithoutFocusArea(task_count=3),
    )


def test_a_day_with_work_only_in_capped_areas_says_so_and_keeps_the_cap():
    """
    Tooling took its nine points already.
    """
    knowledge = logged(
        judged(benefit("build", size=BenefitSize.LOT)),
        WorkDone(focus_area_name="tooling", day=MONDAY, points=9),
    )
    plan = plan_day(
        *open_tasks(item("build", area="tooling", size="S")), knowledge=knowledge
    )

    assert plan.entries == ()
    assert plan.findings == (OnlyCappedAreasReady(focus_area_names=("tooling",)),)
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

    assert plan.findings == (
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
    assert plan.findings == (ProblemsNotDescribed(problem_ids=("unheard-of",)),)


def test_a_finished_week_below_its_plan_is_a_finding():
    """
    Four of thirty points.
    """
    knowledge = logged(
        judged(),
        WorkDone(focus_area_name="thesis", day=MONDAY - timedelta(days=4), points=4),
    )

    assert plan_day(knowledge=knowledge).findings == (
        WeekBelowPlan(
            monday=MONDAY - timedelta(weeks=1),
            points_by_area={"thesis": 4},
            planned_points=30,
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
