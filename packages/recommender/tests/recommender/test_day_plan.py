"""
Tests for basstler.recommender.day_plan: what a day's list holds, why, and what it
leaves out.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from typing import Any

import pytest
from krrood.exceptions import DataclassException

from basstler.github.repository import IssueReference
from basstler.plan.dependencies import PlanReference
from basstler.plan.model import ItemStatus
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
    ShareShortfallReason,
)
from basstler.recommender.exceptions import (
    CorrectionNamesNoSizeBucket,
    DatedWorkNotListed,
    DatedWorkNotReady,
    DeadlinePassed,
    LeastShareMissedLastWeek,
    LeastShareNotServed,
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
    WorkLoggedLater,
    WorkLogOutdated,
    WorkWithoutFocusArea,
)
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.page_answers import (
    PageAnswers,
    QuestionAnswer,
    QuestionKind,
    SentenceAnswer,
    StillWantedOption,
)
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgement,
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
from basstler.recommender.shown_days import ListedTask, ShownDay, ShownDays
from basstler.recommender.work_order import (
    OrderStrategy,
    PlacingReason,
    SmallestFirstOrder,
    WorkOrder,
)
from basstler.recommender.work_task import (
    TaskKind,
    WaitingReason,
    WaitingWork,
    WorkTask,
)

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


def helping_nobody(identifier: str) -> tuple[BenefitJudgement, ...]:
    """
    :param identifier: An item of the plan under test.
    :return: A judgement for every beneficiary that it does not help them.
    """
    return tuple(
        benefit(identifier, beneficiary=beneficiary, size=BenefitSize.NONE)
        for beneficiary in Beneficiary
    )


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


def waiting_at(page_url: str) -> WaitingWork:
    """
    :param page_url: The page showing the work.
    :return: Work someone else reviews.
    """
    return WaitingWork(
        repository=REPOSITORY,
        title="Someone else reviews it",
        reason=WaitingReason.REVIEW,
        page_url=page_url,
    )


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


def test_an_area_that_waited_too_long_is_served_after_the_one_behind_its_share():
    """
    Teaching has no target, was last served two weeks ago, and helps least.
    """
    knowledge = logged(
        judged(
            benefit("teach", size=BenefitSize.LITTLE),
            benefit("clean"),
            benefit("write"),
        ),
        WorkDone(focus_area_name="teaching", day=MONDAY - timedelta(days=13), points=1),
        *(
            WorkDone(focus_area_name=area, day=MONDAY - timedelta(days=8), points=1)
            for area in ("household", "thesis")
        ),
    )
    plan = plan_day(
        *open_tasks(
            item("write", area="thesis", size="S"),
            item("clean", area="household", size="S"),
            item("teach", area="teaching", size="S"),
        ),
        knowledge=knowledge,
    )

    assert [(entry.task.title, entry.listed_because) for entry in plan.entries] == [
        ("write", ListingReason.AREA_BEHIND_LEAST_SHARE),
        ("teach", ListingReason.AREA_WAITED_LONGEST),
        ("clean", ListingReason.RANK),
    ]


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


def test_work_due_soon_comes_right_after_the_area_behind_its_share():
    """
    The nearest first, although it is worth the least.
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
        ("thesis", ListingReason.AREA_BEHIND_LEAST_SHARE),
        ("sooner", ListingReason.NEAR_DEADLINE),
        ("later", ListingReason.NEAR_DEADLINE),
    ]


@pytest.mark.parametrize(
    ("days_left", "first"), [(-1, "clean"), (14, "teach"), (15, "clean")]
)
def test_only_a_near_deadline_comes_before_more_helpful_work(
    days_left: int, first: str
):
    """
    Two weeks ahead at most; a passed one is reported instead.
    """
    plan = plan_day(
        *open_tasks(
            item("clean", area="household", size="S"),
            item("teach", area="teaching", size="S"),
        ),
        knowledge=due(
            judged(benefit("clean", size=BenefitSize.LOT), benefit("teach")),
            teach=days_left,
        ),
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


def test_a_question_that_was_answered_is_not_asked_again():
    """
    Though nobody judged the work by the answer yet.
    """
    answer = SentenceAnswer(
        work=item_reference("planned"), day=MONDAY, words="Nothing."
    )
    knowledge = OwnerKnowledge(page_answers=PageAnswers(sentences=(answer,)))

    assert plan_day(*open_tasks(item("planned")), knowledge=knowledge).entries == ()


def asked_on(*, day: date) -> ShownDays:
    """
    :param day: A day.
    :return: That its page gave the owner one item to do and asked about another.
    """
    known, asked = (item_reference(name) for name in ("known", "asked"))
    return ShownDays(
        days=(
            ShownDay(
                day=day,
                works=(known, asked),
                tasks=(
                    ListedTask(work=known, task_kind=TaskKind.BUILD, points_by_area={}),
                ),
            ),
        )
    )


@pytest.mark.parametrize(
    ("shown", "sentences", "is_open", "question"),
    [
        (asked_on(day=MONDAY), (), True, "asked"),
        (asked_on(day=MONDAY - timedelta(days=1)), (), True, "another"),
        (
            asked_on(day=MONDAY),
            (SentenceAnswer(work=item_reference("asked"), day=MONDAY, words="Me."),),
            True,
            "another",
        ),
        (asked_on(day=MONDAY), (), False, "another"),
    ],
    ids=("asked today", "asked yesterday", "answered", "its work ended"),
)
def test_the_question_of_the_day_stays_until_it_is_answered(
    shown: ShownDays,
    sentences: tuple[SentenceAnswer, ...],
    is_open: bool,
    question: str,
):
    """
    Although other work comes first among what nobody judged, and points done since then
    filled the area.
    """
    items = [item("another", area="teaching"), item("asked", area="tooling")]
    plan = plan_day(
        *open_tasks(*(items if is_open else items[:1])),
        knowledge=OwnerKnowledge(
            page_answers=PageAnswers(sentences=sentences),
            shown=shown,
            work_log=WorkLog(
                work_done=(WorkDone(focus_area_name="tooling", day=MONDAY, points=9),)
            ),
        ),
    )

    assert listed(plan) == [question]


@pytest.mark.parametrize(
    ("days_since_the_answer", "asked"),
    [(0, []), (1, []), (55, []), (56, ["planned"])],
)
def test_work_the_owner_keeps_is_asked_about_again_after_eight_weeks(
    days_since_the_answer: int, asked: list[str]
):
    """
    The answer chooses an option and has no sentence.
    """
    answer = QuestionAnswer(
        kind=QuestionKind.STILL_WANTED,
        title="planned",
        option=StillWantedOption.KEEP,
        option_text="Keep it",
        answered_at=datetime.combine(
            MONDAY - timedelta(days=days_since_the_answer), time(9), tzinfo=UTC
        ),
        work=item_reference("planned"),
    )
    knowledge = OwnerKnowledge(page_answers=PageAnswers(questions=(answer,)))

    assert listed(plan_day(*open_tasks(item("planned")), knowledge=knowledge)) == asked


def test_an_area_whose_share_is_out_of_reach_is_asked_about_and_named():
    """
    The thesis has two items nobody judged and one that helps nobody.

    Tooling has a useful one of middling size, two of the three points it misses, and
    the started one.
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
        knowledge=judged(benefit("build"), *helping_nobody("useless")),
    )

    assert listed(plan) == ["build", "unjudged"]
    assert findings_of(plan, LeastShareOutOfReach) == tuple(
        LeastShareOutOfReach(
            focus_area_name=area_name,
            missing_points=missing_points,
            ready_points=ready_points,
            unjudged_task_count=unjudged_task_count,
            waiting_task_count=0,
            waiting_without_area_count=0,
            set_aside_task_count=0,
        )
        for area_name, missing_points, ready_points, unjudged_task_count in (
            ("thesis", 15, 0, 2),
            ("tooling", 3, 2, 1),
        )
    )


def test_a_share_that_ready_work_cannot_fill_is_named_and_asked_about():
    """
    The thesis misses fifteen points and has one small useful item, and tooling, whose
    item is started, has enough.

    One issue of the thesis waits, as does a pull request whose area nothing names, and
    one item is set aside.
    """
    recorded = RecordedIssues.read().assigned_to_another
    knowledge = corrected(
        "given-up",
        knowledge=judged(benefit("figure"), *map(benefit, ("build", "test"))),
        set_aside=SettingAside(reason=SetAsideReason.DEFERRED, explanation="Later."),
    )
    knowledge = replace(
        knowledge,
        corrections=Corrections(
            corrections=(
                *knowledge.corrections.corrections,
                Correction(
                    work=IssueReference(repository=REPOSITORY, number=recorded.number),
                    focus_area_name="thesis",
                ),
            )
        ),
    )
    plan = plan_day(
        *open_tasks(
            item(
                "started",
                area="tooling",
                status=ItemStatus.IN_PROGRESS.value,
                pull_request_number=PULL_REQUEST_NUMBER,
            ),
            item("build", area="tooling", size="M"),
            item("test", area="tooling", size="M"),
            item("figure", area="thesis", size="S"),
            item("chapter", area="thesis"),
            item("given-up", area="thesis"),
        ),
        knowledge=knowledge,
        waiting=(
            waiting_at(REPOSITORY.issue_url(number=recorded.number).upper()),
            waiting_at(REPOSITORY.pull_request_url(number=PULL_REQUEST_NUMBER)),
        ),
    )

    assert listed(plan) == ["figure", "build", "test", "chapter"]
    assert findings_of(plan, LeastShareOutOfReach) == (
        LeastShareOutOfReach(
            focus_area_name="thesis",
            missing_points=15,
            ready_points=1,
            unjudged_task_count=1,
            waiting_task_count=1,
            waiting_without_area_count=1,
            set_aside_task_count=1,
        ),
    )


@pytest.mark.parametrize(("sizes", "is_named"), [("LLLM", True), ("LLLMS", False)])
def test_a_share_is_out_of_reach_while_ready_points_are_fewer_than_missing(
    sizes: str, is_named: bool
):
    """
    Fourteen points and fifteen, against fifteen missing.
    """
    size_by_name = {f"chapter-{number}": size for number, size in enumerate(sizes)}
    plan = plan_day(
        *open_tasks(
            *(
                item(name, area="thesis", size=size)
                for name, size in size_by_name.items()
            )
        ),
        knowledge=judged(*map(benefit, size_by_name)),
    )

    assert (
        "thesis"
        in {
            finding.focus_area_name
            for finding in findings_of(plan, LeastShareOutOfReach)
        }
    ) is is_named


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


# %% areas the day leaves short of their least share


SMALLEST_CHAPTER = "chapter"
"""
The thesis item every day below has ready.
"""


def shortfall_reasons(plan: DayPlan) -> dict[str, ShareShortfallReason]:
    """
    :param plan: A day's list.
    :return: Why it gives an area less than its least share needs, by the area.
    """
    return {
        finding.focus_area_name: finding.reason
        for finding in findings_of(plan, LeastShareNotServed)
    }


def test_dated_work_taking_the_day_from_a_short_area_is_named():
    """
    After the chapter in the first place, two dated items of two points each fill the
    day before the thesis has the three points it needs a day.
    """
    names = ("form", "letter")
    chapters = (SMALLEST_CHAPTER, "next-chapter")
    plan = plan_day(
        *open_tasks(
            *(item(name, area="teaching", size="M") for name in names),
            *(item(name, area="thesis", size="M") for name in chapters),
        ),
        knowledge=due(
            judged(
                *map(benefit, names),
                benefit(SMALLEST_CHAPTER, size=BenefitSize.LOT),
                benefit("next-chapter"),
            ),
            form=5,
            letter=6,
        ),
    )

    assert listed(plan) == [SMALLEST_CHAPTER, *names]
    assert findings_of(plan, LeastShareNotServed) == (
        LeastShareNotServed(
            focus_area_name="thesis",
            missing_points=15,
            listed_points=2,
            ready_points=2,
            reason=ShareShortfallReason.DATED_WORK_FIRST,
        ),
    )


def test_dated_work_is_named_when_it_leaves_too_little_for_an_area():
    """
    The note and one small dated item take a point each, the chapter needs five of the
    six, and undated work of another area then takes some of what is left.
    """
    policy = daily_list_policy()
    *smaller, largest = policy.size_buckets
    knowledge = due(
        judged(
            benefit("note", size=BenefitSize.LOT),
            *map(benefit, ("form", "sweep", SMALLEST_CHAPTER)),
        ),
        form=3,
    )
    plan = DayPlanner(
        policy=replace(policy, size_buckets=(*smaller, replace(largest, points=5))),
        knowledge=knowledge,
        benefit_order=BENEFIT_ORDER,
        orders=(BENEFIT_ORDER,),
    ).plan(
        tasks=open_tasks(
            item("note", area="thesis", size="S"),
            item("form", area="teaching", size="S"),
            item("sweep", area="household", size="S"),
            item(SMALLEST_CHAPTER, area="thesis", size="L"),
        )
    )

    assert listed(plan) == ["note", "form", "sweep"]
    assert shortfall_reasons(plan) == {"thesis": ShareShortfallReason.DATED_WORK_FIRST}


def test_work_too_large_for_what_the_logged_work_left_is_named():
    """
    Three points were logged already, and the chapter counts four.
    """
    plan = plan_day(
        *open_tasks(
            item(SMALLEST_CHAPTER, area="thesis", size="L"),
            item("sweep", area="household", size="S"),
        ),
        knowledge=logged(
            judged(benefit("sweep"), benefit(SMALLEST_CHAPTER)),
            WorkDone(focus_area_name="household", day=MONDAY, points=3),
        ),
    )

    assert listed(plan) == ["sweep"]
    assert shortfall_reasons(plan) == {"thesis": ShareShortfallReason.NO_ROOM_LEFT}


@pytest.mark.parametrize(
    ("dated_count", "listed_points", "reason"),
    [
        (0, 5, ShareShortfallReason.LIST_FULL),
        (4, 1, ShareShortfallReason.DATED_WORK_FIRST),
    ],
    ids=("the thesis alone", "after dated work"),
)
def test_a_list_ended_by_its_number_of_tasks_is_not_said_to_lack_points(
    dated_count: int, listed_points: int, reason: ShareShortfallReason
):
    """
    Five small tasks leave seven of twelve points, and more small thesis work is ready.
    """
    policy = daily_list_policy()
    dated = [f"form-{number}" for number in range(dated_count)]
    chapters = [f"chapter-{number}" for number in range(6)]
    plan = DayPlanner(
        policy=replace(
            policy,
            daily_queue=replace(
                policy.daily_queue, maximum_point_budget_for_the_day=12
            ),
        ),
        knowledge=due(
            judged(*map(benefit, (*dated, *chapters))), **dict.fromkeys(dated, 3)
        ),
        benefit_order=BENEFIT_ORDER,
        orders=(BENEFIT_ORDER,),
    ).plan(
        tasks=open_tasks(
            *(item(name, area="teaching", size="S") for name in dated),
            *(item(name, area="thesis", size="S") for name in chapters),
        )
    )

    assert findings_of(plan, LeastShareNotServed) == (
        LeastShareNotServed(
            focus_area_name="thesis",
            missing_points=30,
            listed_points=listed_points,
            ready_points=len(chapters) - listed_points,
            reason=reason,
        ),
    )


def test_an_area_served_first_because_it_is_further_behind_is_named():
    """
    Tooling misses three points and the thesis two, and what tooling takes leaves too
    little for the chapter.
    """
    plan = plan_day(
        *open_tasks(
            item(SMALLEST_CHAPTER, area="thesis", size="L"),
            item("build", area="tooling", size="L"),
        ),
        knowledge=logged(
            judged(benefit("build"), benefit(SMALLEST_CHAPTER)),
            WorkDone(focus_area_name="thesis", day=MONDAY, points=13),
        ),
        day=TUESDAY,
    )

    assert listed(plan) == ["build"]
    assert shortfall_reasons(plan) == {"thesis": ShareShortfallReason.OTHER_AREA_FIRST}


def test_work_that_would_take_its_area_past_its_most_share_is_named():
    """
    Tooling took two of the three points it needs, and a large item's four would take it
    past the four and a half it may take.
    """
    policy = daily_list_policy()
    thesis_target, tooling_target = policy.weekly_targets
    plan = DayPlanner(
        policy=replace(
            policy,
            weekly_targets=(
                thesis_target,
                replace(tooling_target, most_point_share_of_the_week=0.15),
            ),
        ),
        knowledge=logged(
            judged(benefit("build")),
            WorkDone(focus_area_name="tooling", day=MONDAY, points=2),
        ),
        benefit_order=replace(BENEFIT_ORDER, day=TUESDAY),
        orders=(BENEFIT_ORDER,),
    ).plan(tasks=open_tasks(item("build", area="tooling", size="L")))

    assert listed(plan) == []
    assert shortfall_reasons(plan) == {
        "tooling": ShareShortfallReason.AREA_AT_MOST_SHARE
    }


@pytest.mark.parametrize(
    ("listed_size", "is_named"), [("S", True), ("M", True), ("L", False)]
)
def test_an_area_is_given_enough_when_the_days_left_can_give_the_rest(
    listed_size: str, is_named: bool
):
    """
    On Monday three points are a fifth of the fifteen the thesis misses.

    The later chapter never fits beside the dated work.
    """
    plan = plan_day(
        *open_tasks(
            item(SMALLEST_CHAPTER, area="thesis", size=listed_size),
            item("later-chapter", area="thesis", size="L"),
            item("form", area="teaching", size="M"),
            item("letter", area="teaching", size="S"),
        ),
        knowledge=due(
            judged(
                *map(benefit, (SMALLEST_CHAPTER, "later-chapter", "form", "letter"))
            ),
            chapter=0,
            form=1,
            letter=2,
        ),
    )

    assert SMALLEST_CHAPTER in listed(plan)
    assert "later-chapter" not in listed(plan)
    assert ("thesis" in shortfall_reasons(plan)) is is_named


def test_the_last_working_day_needs_all_an_area_misses_up_to_the_days_budget():
    """
    On Friday the thesis still misses fifteen: four points are too few, and six are all
    the day holds, whatever is left over.
    """
    friday = MONDAY + timedelta(days=4)
    names = (SMALLEST_CHAPTER, "second", "third", "fourth")
    plans = [
        plan_day(
            *open_tasks(
                *(
                    item(name, area="thesis", size=size)
                    for name, size in zip(names, sizes, strict=True)
                )
            ),
            knowledge=judged(*map(benefit, names)),
            day=friday,
        )
        for sizes in ("LLLL", "MMMM")
    ]

    assert [shortfall_reasons(plan) for plan in plans] == [
        {"thesis": ShareShortfallReason.NO_ROOM_LEFT},
        {},
    ]


# %% what is never listed


def test_work_that_helps_nobody_is_hidden_even_when_started():
    """
    One judgement of some help is enough to be listed.
    """
    knowledge = judged(
        *helping_nobody("useless"),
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


def test_work_judged_to_help_only_some_not_at_all_is_asked_about():
    """
    Whom else it helps is still open; another such item with a deadline is named.
    """
    names = ("sooner", "later", "undated")
    plan = plan_day(
        *open_tasks(*(item(name, area="teaching") for name in names)),
        knowledge=due(
            judged(
                *(
                    benefit(name, beneficiary=Beneficiary.TOOLS, size=BenefitSize.NONE)
                    for name in names
                )
            ),
            sooner=0,
            later=1,
        ),
    )

    assert [(entry.task.title, entry.listed_because) for entry in plan.entries] == [
        ("sooner", ListingReason.FIND_OUT)
    ]
    assert plan.hidden_counts == {HiddenReason.BENEFIT_UNKNOWN: 2}
    assert findings_of(plan, DatedWorkNotListed) == (
        DatedWorkNotListed(
            title="later",
            deadline=TUESDAY,
            day=MONDAY,
            reason=HiddenReason.BENEFIT_UNKNOWN,
        ),
    )


@pytest.mark.parametrize("unjudged", Beneficiary)
def test_work_that_may_still_help_one_beneficiary_is_asked_about(
    unjudged: Beneficiary,
):
    """
    It is judged not to help each of the other three.
    """
    plan = plan_day(
        *open_tasks(item("sweep", area="teaching")),
        knowledge=judged(
            *(
                judgement
                for judgement in helping_nobody("sweep")
                if judgement.beneficiary is not unjudged
            )
        ),
    )

    assert [(entry.task.title, entry.listed_because) for entry in plan.entries] == [
        ("sweep", ListingReason.FIND_OUT)
    ]
    assert plan.hidden_counts == {}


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


def test_the_count_holds_everything_listed_hidden_and_waiting():
    """
    One entry, one question, one waiting.
    """
    plan = plan_day(
        *open_tasks(item("known", area="teaching"), item("unknown", area="teaching")),
        knowledge=judged(benefit("known")),
        waiting=(waiting_at("https://example.org/review"),),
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


def test_every_area_below_its_least_share_last_week_is_named():
    """
    The week held all of its thirty points, one for tooling and none for the thesis.
    """
    last_monday = MONDAY - timedelta(weeks=1)
    knowledge = logged(
        judged(),
        WorkDone(focus_area_name="teaching", day=last_monday, points=29),
        WorkDone(focus_area_name="tooling", day=last_monday, points=1),
    )
    plan = plan_day(knowledge=knowledge)

    assert findings_of(plan, WeekBelowPlan, LeastShareMissedLastWeek) == (
        LeastShareMissedLastWeek(
            monday=last_monday,
            focus_area_name="thesis",
            done_points=0,
            least_points=15,
        ),
        LeastShareMissedLastWeek(
            monday=last_monday,
            focus_area_name="tooling",
            done_points=1,
            least_points=3,
        ),
    )


@pytest.mark.parametrize(
    ("day", "is_named"),
    [
        (MONDAY + timedelta(days=2), False),
        (MONDAY + timedelta(days=3), True),
    ],
    ids=("third working day", "fourth working day"),
)
def test_a_work_log_nobody_kept_up_is_a_finding(day: date, is_named: bool):
    """
    Its last work was done on the Friday before; the weekend is no working time.
    """
    friday = MONDAY - timedelta(days=3)
    plan = plan_day(
        knowledge=logged(
            judged(), WorkDone(focus_area_name="thesis", day=friday, points=1)
        ),
        day=day,
    )

    assert findings_of(plan, WorkLogOutdated) == (
        (WorkLogOutdated(file_name=WorkLog.file_name, last_day=friday, day=day),)
        if is_named
        else ()
    )


def test_logged_work_of_a_later_day_is_a_finding():
    """
    It takes no share yet, so a mistyped date would pass unseen.
    """
    plan = plan_day(
        knowledge=logged(
            judged(),
            *(
                WorkDone(focus_area_name="thesis", day=day, points=1)
                for day in (MONDAY, TUESDAY, TUESDAY)
            ),
        )
    )

    assert findings_of(plan, WorkLoggedLater) == (
        WorkLoggedLater(file_name=WorkLog.file_name, days=(TUESDAY,), day=MONDAY),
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


def test_work_known_to_be_open_is_not_named_as_unknown():
    """
    One item is dated and not ready, which has a finding of its own; one issue waits,
    its page's address in another letter case.
    """
    waiting_issue = IssueReference(repository=REPOSITORY, number=4)
    knowledge = corrected("final", knowledge=judged(), deadline=TUESDAY)
    knowledge = replace(
        knowledge,
        benefits=BenefitJudgements(
            judgements=(
                benefit("final"),
                replace(benefit("final"), work=waiting_issue),
            )
        ),
    )
    plan = plan_day(
        knowledge=knowledge,
        waiting=(waiting_at(REPOSITORY.issue_url(number=4).upper()),),
    )

    assert findings_of(plan, DatedWorkNotReady, ReferencesNotReady) == (
        DatedWorkNotReady(
            work_name=item_reference("final").text, deadline=TUESDAY, day=MONDAY
        ),
    )


def test_a_judgement_and_a_correction_count_in_any_letter_case():
    """
    The plan writes the item with a capital, the private folder each time otherwise.
    """
    plan = plan_day(
        *open_tasks(item("Figure-Script")),
        knowledge=corrected(
            "figure-script",
            knowledge=judged(benefit("FIGURE-script")),
            focus_area_name="thesis",
        ),
    )

    assert [
        (entry.task.title, entry.task.focus_area_name, entry.listed_because)
        for entry in plan.entries
    ] == [("Figure-Script", "thesis", ListingReason.AREA_BEHIND_LEAST_SHARE)]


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
