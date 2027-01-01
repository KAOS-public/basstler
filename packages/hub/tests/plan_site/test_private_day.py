"""
Tests for the owner's own day: which work it holds, in what order, and what each task
says and offers in a few words.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from basstler.github.account import GitHubAccount
from basstler.github.repository import IssueReference, Repository
from basstler.github.states import CombinedCheckState, RestPullRequestState
from basstler.plan_site.cards import ResolveLabel, StartLabel
from basstler.plan_site.chip_tone import ChipTone
from basstler.plan_site.daily_page.facts import PageFacts
from basstler.plan_site.daily_page.work_links import WorkLinks
from basstler.plan_site.exceptions import ListedWorkUnknown
from basstler.plan_site.private_day.private_day import PrivateDay, PrivateDayMaker
from basstler.plan_site.private_day.private_task import PrivateTask, PrivateTaskMaker
from basstler.plan_site.private_ranking_command import write_daily_list
from basstler.plan_site.private_day.state_chip import StateChip, TaskState
from basstler.plan_site.private_day.task_actions import (
    ActionLabel,
    AnyTaskAction,
    PageToOpen,
    PlanItemCommand,
    PlanningCommand,
    QuestionToAnswer,
    QuietLabel,
    ReviewChoices,
    SessionPrompt,
    SessionReply,
    TaskAtHand,
    WorkCommand,
)
from basstler.plan_site.review_command import PullRequestReview
from basstler.recommender.assessed_task import AssessedTask, UsefulWaitingWork
from basstler.recommender.benefit_order import BenefitOrder, BenefitWeights
from basstler.recommender.extra_work import ExtraWorkTask
from basstler.recommender.observations import Observations
from basstler.recommender.outside_work import (
    OutsideWork,
    OutsideWorkState,
    OutsideWorkTask,
)
from basstler.recommender.owner_settings import OwnerSettings
from basstler.recommender.page_words import PHD_WORD
from basstler.recommender.priority_issue import PriorityIssue
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitSize,
    SetAsideReason,
)
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.short_texts import FoldedTaskLimits
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_state import WorkState
from basstler.recommender.work_task import TaskKind, WorkStart

from .private_day_making import MONDAY, PrivateMorning

FIGURES = "owner/repo:thesis/figure-script"
"""
A plan item nobody began.
"""

COURSE_PAGE = "owner/repo:teaching/course-page"
"""
A plan item with an open pull request nobody judged.
"""

READING = "extra:read-survey"
"""
Something to read, in no plan and no issue.
"""

CALENDAR = "owner/repo#4"
"""
An issue in no plan.
"""

OPEN_PULL_REQUEST = SeenPullRequest(
    repository="owner/repo",
    number=41,
    state=RestPullRequestState.OPEN,
    read_at=datetime(2030, 1, 20, 18, tzinfo=UTC),
    checks=CombinedCheckState.SUCCESS,
)
"""
An open pull request that nothing holds.
"""


@pytest.fixture
def morning(tmp_path: Path) -> PrivateMorning:
    """
    The dataset's morning.
    """
    return PrivateMorning.in_folder(folder=tmp_path)


@pytest.fixture
def facts(morning: PrivateMorning) -> PageFacts:
    """
    What the morning knows.
    """
    return morning.facts


@pytest.fixture
def day(morning: PrivateMorning) -> PrivateDay:
    """
    The person's day.
    """
    return morning.day


def task_named(facts: PageFacts, name: str) -> AssessedTask:
    """
    :param facts: What a morning knows.
    :param name: Work, as a private file names it.
    :return: What is known of it.
    """
    return facts.task_of(work=WorkReferenceText().read(value=name, read=None))


def assessed_again(facts: PageFacts, entity: ExtraWorkTask) -> AssessedTask:
    """
    :param facts: What a morning knows.
    :param entity: Work no plan holds, changed.
    :return: What is known of it now.
    """
    knowledge = replace(
        facts.knowledge,
        extra_work=replace(facts.knowledge.extra_work, works=(entity.extra,)),
    )
    [again] = knowledge.assess(tasks=(entity,), policy=facts.settled_policy, day=MONDAY)
    return again


def folded(task: PrivateTask) -> list[str]:
    """
    :param task: A task of the page.
    :return: Every word it shows, the quiet buttons included.
    """
    texts = (
        task.kind_text,
        task.size_text,
        task.title,
        task.state.text,
        task.reason,
        *task.action.button_labels,
        *QuietLabel,
        *((PullRequestReview.label,) if task.review_pull_request else ()),
    )
    return [word for text in texts for word in text.split()]


# %% which work it holds


def test_today_holds_the_entries_of_the_list_in_its_order(
    facts: PageFacts, day: PrivateDay
):
    """
    The question at the end included.
    """
    assert [task.work for task in day.today] == [
        entry.work for entry in facts.daily_list.entries
    ]


def test_the_points_of_the_day_leave_a_question_out(facts: PageFacts, day: PrivateDay):
    """
    The course page would take one point, and today only asks about it.
    """
    entries = facts.daily_list.entries
    to_work_on = [entry for entry in entries if entry.question is None]

    assert len(to_work_on) == len(entries) - 1
    assert day.points == sum(entry.effort.points for entry in to_work_on)
    assert day.most_points == (
        facts.settled_policy.daily_queue.maximum_point_budget_for_the_day
    )


def test_ready_work_outside_the_day_stands_under_its_area(day: PrivateDay):
    """
    Neither what the day holds already nor what was put off, set aside or read later.
    """
    assert {
        area.area_word: [task.title for task in area.tasks] for area in day.other_tasks
    } == {
        "Teaching": ["Exercise sheet on planning"],
        "Household": ["Calendar export loses an appointment"],
    }
    assert day.other_task_count == 2


def test_work_nobody_judged_stands_apart(day: PrivateDay):
    """
    The timetable, but not the course page the day already asks about.
    """
    assert [named.title for named in day.unjudged] == ["Print the weekly timetable"]


def test_unjudged_work_without_a_page_is_named_by_its_title(morning: PrivateMorning):
    """
    The other has a page to open.
    """
    idea = morning.add_idea_without_a_page()

    unjudged = {work.title: work.url for work in morning.day.unjudged}

    assert unjudged[idea.title] is None
    assert unjudged["Print the weekly timetable"] is not None


def test_the_area_with_the_largest_least_share_leads(morning: PrivateMorning):
    """
    The thesis has a least share, the tools only a most share: the first leads and the
    second comes after the areas without one.
    """
    facts = replace(
        morning.facts,
        daily_list=replace(morning.facts.daily_list, entries=()),
        tasks=tuple(replace(task, absence_reason=None) for task in morning.facts.tasks),
    )
    day = PrivateDayMaker(
        facts=facts, benefit_order=morning.settings.order_catalogue().benefit_order
    ).private_day

    assert [area.area_word for area in day.other_tasks] == [
        PHD_WORD,
        "Teaching",
        "Household",
        "Own tools",
    ]


@pytest.mark.parametrize(
    "reason",
    [
        SetAsideReason.HANDED_OVER,
        SetAsideReason.DEFERRED,
        SetAsideReason.FINISHED,
        SetAsideReason.SUPERSEDED,
    ],
)
def test_work_that_is_not_the_owners_to_do_now_is_nowhere(
    morning: PrivateMorning, reason: SetAsideReason
):
    """
    The exercise sheet once it is handed over, kept for later, finished or replaced.
    """
    facts = morning.facts
    sheet = task_named(facts, "owner/repo:teaching/exercise-sheet")
    set_aside = {"reason": reason, "explanation": "Said on Sunday."}
    correction = type(sheet.correction).from_json(
        data={**sheet.correction.to_json(), "set_aside": set_aside}
    )
    changed = replace(
        facts,
        tasks=tuple(
            replace(task, correction=correction) if task is sheet else task
            for task in facts.tasks
        ),
    )
    day = PrivateDayMaker(
        facts=changed, benefit_order=morning.settings.order_catalogue().benefit_order
    ).private_day

    assert "Teaching" not in [area.area_word for area in day.other_tasks]


def test_a_list_made_from_other_files_is_refused(morning: PrivateMorning):
    """
    It names work nothing describes.
    """
    facts = replace(morning.facts, tasks=())
    maker = PrivateDayMaker(
        facts=facts, benefit_order=morning.settings.order_catalogue().benefit_order
    )
    with pytest.raises(ListedWorkUnknown) as refused:
        _ = maker.private_day

    [first, *_] = facts.daily_list.entries
    assert refused.value.work_name == WorkReferenceText().write(owned=first.work)


def test_the_day_reads_back_from_what_it_is_written_as(day: PrivateDay):
    """
    Every kind of action the day holds keeps its shape.
    """
    written = json.loads(json.dumps(day.to_json()))
    assert PrivateDay.from_json(data=written) == day


# %% how a task is taken up


def action_of(facts: PageFacts, task: AssessedTask, **known: object) -> AnyTaskAction:
    """
    :param facts: What a morning knows.
    :param task: A task.
    :param known: What else is known of it.
    :return: How it is taken up where answers are kept.
    """
    links = WorkLinks(facts=facts).links_of(work=task.work_reference)
    at_hand = TaskAtHand(task=task, links=links, **known)
    return at_hand.action_where(are_answers_kept=True)


def test_an_item_nobody_began_is_started_with_its_own_command(facts: PageFacts):
    """
    The label is the one on its card.
    """
    assert action_of(facts, task_named(facts, FIGURES)) == WorkCommand(
        label=StartLabel.START_NOW,
        copied_text="/plan-item-kickoff thesis figure-script",
    )


@pytest.mark.parametrize(
    ("name", "command"),
    [
        (COURSE_PAGE, "/plan-item-resolve teaching course-page"),
        (CALENDAR, "/pull-request-resolve 41"),
    ],
)
def test_a_held_pull_request_is_resolved_for_its_item_or_by_its_number(
    facts: PageFacts, name: str, command: str
):
    """
    Its checks fail; only one of the two pieces of work is in a plan.
    """
    failing = replace(OPEN_PULL_REQUEST, checks=CombinedCheckState.FAILURE)
    task = replace(task_named(facts, name), open_pull_request=failing)

    assert action_of(facts, task) == WorkCommand(
        label=ResolveLabel.RESOLVE, copied_text=command
    )


@pytest.mark.parametrize(
    ("state", "label", "command"),
    [
        (WorkState.IDEA, StartLabel.START_NOW, "/plan-item-kickoff menu new-soup"),
        (
            WorkState.HALF_FINISHED,
            ResolveLabel.RESUME,
            "/plan-item-resolve menu new-soup",
        ),
    ],
)
def test_an_item_the_ranking_does_not_cover_has_the_command_of_its_plan(
    facts: PageFacts, state: WorkState, label: str, command: str
):
    """
    A plan of another repository, whose item nobody began or somebody did.
    """
    soup = WorkReferenceText().read(value="example/kitchen:menu/new-soup", read=None)
    work = OutsideWork(
        work=soup,
        title="A new soup",
        focus_area_name="household",
        task_kind=TaskKind.BUILD,
        state=OutsideWorkState.IDEA,
    )
    task = replace(
        task_named(facts, READING),
        associated_object=OutsideWorkTask(work=work),
        state=state,
    )
    assert action_of(facts, task) == PlanItemCommand(label=label, copied_text=command)


def test_an_issue_is_given_its_place_in_a_plan(day: PrivateDay):
    """
    With its title and its address, in a session of its repository.
    """
    [calendar] = [
        task
        for area in day.other_tasks
        for task in area.tasks
        if task.written_name == CALENDAR
    ]
    assert calendar.action == PlanningCommand(
        label=ActionLabel.PLAN,
        copied_text=(
            "/add-plan-item Calendar export loses an appointment "
            "https://github.com/owner/repo/issues/4"
        ),
        repository=Repository.parse(text="owner/repo"),
    )


def test_a_review_opens_the_pull_request(facts: PageFacts):
    """
    Nothing holds it, so it waits to be read; its chip opens it, so no second button
    does.
    """
    task = replace(task_named(facts, COURSE_PAGE), open_pull_request=OPEN_PULL_REQUEST)
    shown = PrivateTaskMaker(facts=facts).task_from(task=task)

    assert shown.action == ReviewChoices()
    assert shown.state.url == OPEN_PULL_REQUEST.reference.url
    assert shown.review_pull_request == OPEN_PULL_REQUEST.reference


@pytest.mark.parametrize(
    "chip_url",
    [None, "https://github.com/owner/repo/issues/4"],
    ids=["no page", "an issue"],
)
def test_a_review_keeps_its_link_where_the_chip_does_not_open_the_pull_request(
    chip_url: str | None,
):
    """
    Under another name than the review page's button.
    """
    pull_request = OPEN_PULL_REQUEST.reference
    link = PageToOpen(label=ActionLabel.REVIEW, url=pull_request.url)

    action = link.beside_review(pull_request=pull_request, chip_url=chip_url)

    assert action == PageToOpen(label=ActionLabel.OPEN, url=pull_request.url)
    assert ActionLabel.OPEN != PullRequestReview.label


def test_something_to_read_opens_its_summary(day: PrivateDay):
    """
    Not the survey itself.
    """
    [reading] = [task for task in day.today if task.task_kind is TaskKind.READ]
    assert reading.action == PageToOpen(
        label=ActionLabel.READ, url="https://example.org/survey-summary"
    )


def test_a_decision_is_prepared_by_a_session(day: PrivateDay):
    """
    No command covers it, so the button copies what to do in plain words.
    """
    [first, *_] = day.today
    assert first.action == SessionPrompt(
        label=ActionLabel.PREPARE,
        copied_text=(
            "Prepare this decision for me: "
            "Choose the experiments the evaluation chapter reports. "
            "Write down the three questions the chapter answers. "
            f"{SessionReply.OPTIONS}"
        ),
    )
    assert first.action.pasting_hint == "Paste it in any session."


@pytest.mark.parametrize(
    ("task_kind", "label"),
    [
        (TaskKind.EXPERIMENT, StartLabel.START_NOW),
        (TaskKind.WRITE, ActionLabel.DRAFT),
        (TaskKind.BUILD, StartLabel.START_NOW),
    ],
)
def test_other_work_without_a_command_is_done_by_a_session(
    morning: PrivateMorning, task_kind: TaskKind, label: str
):
    """
    Work on the page of an issue, whose repository the session belongs to.
    """
    facts = morning.facts
    entity = task_named(facts, READING).root_persistent_entity
    start = WorkStart(
        text="sketch the soup", url="https://github.com/owner/repo/issues/9"
    )
    extra = replace(entity.extra, task_kind=task_kind, start=start, summary_url=None)
    task = assessed_again(facts=facts, entity=replace(entity, extra=extra))
    action = PrivateTaskMaker(facts=facts).task_from(task=task).action

    assert action == SessionPrompt(
        label=label,
        copied_text=(
            "Do this for me: Read the survey on simulator benchmarks. "
            "Sketch the soup. https://github.com/owner/repo/issues/9 "
            f"{SessionReply.RESULT}"
        ),
        repository=Repository.parse(text="owner/repo"),
    )
    assert action.pasting_hint == "Paste it in a repo session."


def test_a_question_offers_its_answers_where_they_are_kept(facts: PageFacts):
    """
    Before anything else the work could offer.
    """
    action = action_of(facts, task_named(facts, COURSE_PAGE), is_question=True)
    assert action == QuestionToAnswer()
    assert action.button_labels == (ActionLabel.KEEP, ActionLabel.DROP)


def test_a_question_can_be_read_alone(facts: PageFacts):
    """
    Its title names both answers, its kind is a decision, and its reason says what
    nobody knows, whatever was written about the work.
    """
    task = task_named(facts, FIGURES)
    maker = PrivateTaskMaker(facts=facts)
    asked = maker.task_from(task=task, is_question=True)

    assert asked.heading == f"Keep or drop: \u201c{asked.title}\u201d?"
    assert asked.kind_text == "Decide"
    assert asked.reason == "Nobody knows yet whom it helps."
    shown = maker.task_from(task=task)
    assert (shown.heading, shown.kind_text) == (shown.title, "")


def test_work_that_is_an_answer_somebody_waits_for_is_no_question(facts: PageFacts):
    """
    It has no buttons to keep or drop it.
    """
    entity = task_named(facts, READING).root_persistent_entity
    extra = replace(entity.extra, task_kind=TaskKind.ANSWER)
    task = assessed_again(facts=facts, entity=replace(entity, extra=extra))
    shown = PrivateTaskMaker(facts=facts, are_answers_kept=True).task_from(task=task)

    assert not isinstance(shown.action, QuestionToAnswer)
    assert (shown.heading, shown.kind_text) == (shown.title, "Answer")


def test_the_title_of_a_question_leaves_room_for_the_rest(facts: PageFacts):
    """
    With the words around it the task shows no more than any other.
    """
    task = task_named(facts, FIGURES)
    long_title = " ".join(["Sort", *["another"] * 40, "drawer"])
    correction = replace(task.correction, plain_title=long_title)
    asked = PrivateTaskMaker(facts=facts).task_from(
        task=replace(task, correction=correction), is_question=True
    )

    words = [word for word in folded(asked) if word not in asked.title.split()]
    assert len(words) + len(asked.heading.split()) == FoldedTaskLimits().most_words


def test_a_question_whose_answer_nothing_keeps_is_prepared_by_a_session(
    day: PrivateDay,
):
    """
    So no button of the page does nothing.
    """
    [asked] = [task for task in day.today if task.task_kind is TaskKind.ANSWER]
    assert not day.are_answers_kept
    assert isinstance(asked.action, SessionPrompt)
    assert asked.action.label == ActionLabel.PREPARE
    assert "Is it still wanted?" in asked.action.copied_text


# %% how a task stands


def chip_of(
    facts: PageFacts, name: str, pull_request: SeenPullRequest | None = None
) -> StateChip:
    """
    :param facts: What a morning knows.
    :param name: Work, as a private file names it.
    :param pull_request: The open pull request seen with it.
    :return: How it stands.
    """
    task = replace(task_named(facts, name), open_pull_request=pull_request)
    return TaskState(at_hand=TaskAtHand(task=task, links=()), day=MONDAY).chip


@pytest.mark.parametrize(
    ("changes", "text", "tone"),
    [
        ({}, "#41: checks passed", ChipTone.GOOD),
        ({"open_thread_count": 7}, "#41: 7 open threads", ChipTone.WARNING),
        ({"open_thread_count": 1}, "#41: 1 open thread", ChipTone.WARNING),
        (
            {"checks": CombinedCheckState.FAILURE, "conflicts_with_base": True},
            "#41: checks failed",
            ChipTone.BAD,
        ),
        ({"conflicts_with_base": True}, "#41: conflicts", ChipTone.WARNING),
        ({"checks": None}, "#41: checks not read", ChipTone.IDLE),
        (
            {"checks": CombinedCheckState.NOT_REPORTED},
            "#41: no checks ran",
            ChipTone.IDLE,
        ),
    ],
)
def test_a_pull_requests_chip_says_what_holds_it(
    facts: PageFacts, changes: dict[str, object], text: str, tone: ChipTone
):
    """
    What was asked comes before what is broken, and that before a conflict.
    """
    pull_request = replace(OPEN_PULL_REQUEST, **changes)
    assert chip_of(facts, COURSE_PAGE, pull_request) == StateChip(
        text=text,
        tone=tone,
        url=pull_request.reference.url,
        explanation=pull_request.state_text_on(day=MONDAY),
    )


def test_work_on_the_page_of_a_pull_request_that_was_read_says_what_holds_it(
    facts: PageFacts,
):
    """
    Answering its threads is in no plan, and only its address names the pull request.
    """
    pull_request = replace(OPEN_PULL_REQUEST, open_thread_count=7)
    observations = replace(
        facts.knowledge.observations, waiting_pull_requests=(pull_request,)
    )
    entity = task_named(facts, READING).root_persistent_entity
    start = WorkStart(text="Answer them", url=pull_request.reference.url)
    extra = replace(entity.extra, start=start, summary_url=None)
    extra_work = replace(facts.knowledge.extra_work, works=(extra,))
    knowledge = replace(
        facts.knowledge, observations=observations, extra_work=extra_work
    )
    task = assessed_again(facts=facts, entity=replace(entity, extra=extra))
    seen_facts = replace(facts, knowledge=knowledge, tasks=(task,))

    assert PrivateTaskMaker(facts=seen_facts).task_from(task=task).state.text == (
        "#41: 7 open threads"
    )


def test_the_chips_of_a_day_name_the_goal_the_plan_the_page_and_the_pull_request(
    day: PrivateDay,
):
    """
    Work no page shows says when its goal is due; a pull request nobody read is named
    alone.
    """
    assert [task.state.text for task in day.today] == [
        "Thesis due 29 March",
        "In a plan",
        "Page",
        "#41",
    ]


@pytest.mark.parametrize(
    ("started_on", "text", "tone"),
    [
        (None, "Not begun", ChipTone.IDLE),
        (date(2030, 1, 3), "Begun on 3 January", ChipTone.ACTIVE),
    ],
)
def test_an_item_that_was_looked_at_says_whether_it_is_begun(
    facts: PageFacts, started_on: date | None, text: str, tone: ChipTone
):
    """
    The faster build, begun or not when somebody looked.
    """
    [seen, *others] = facts.knowledge.observations.works
    observed = replace(seen, is_started=started_on is not None, started_on=started_on)
    observations = replace(facts.knowledge.observations, works=(observed, *others))
    task = replace(
        facts.task_of(work=observed.work), observed=observed, open_pull_request=None
    )
    seen_facts = replace(
        facts, knowledge=replace(facts.knowledge, observations=observations)
    )
    shown = PrivateTaskMaker(facts=seen_facts).task_from(task=task)

    assert (shown.state.text, shown.state.tone) == (text, tone)


# %% how much it says


def test_every_folded_task_fits_the_limit(facts: PageFacts):
    """
    Also with the longest title there is.
    """
    limits = FoldedTaskLimits()
    maker = PrivateTaskMaker(facts=facts, limits=limits)
    long_title = " ".join(["Sort", *["another"] * 40, "drawer"])
    for task in facts.tasks:
        correction = replace(task.correction, plain_title=long_title)
        shown = maker.task_from(task=replace(task, correction=correction))
        assert len(folded(shown)) == limits.most_words
        assert shown.title.endswith("\u2026")
        assert shown.full_title == long_title


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        (FIGURES, "Helps your PhD somewhat."),
        (CALENDAR, "Helps your daily work somewhat."),
        (COURSE_PAGE, "Nobody knows yet whom it helps."),
    ],
)
def test_a_reason_nobody_wrote_says_whom_the_work_helps(
    facts: PageFacts, name: str, reason: str
):
    """
    And says so when nobody knows.
    """
    shown = PrivateTaskMaker(facts=facts).task_from(task=task_named(facts, name))
    assert shown.reason == reason


def test_the_strongest_help_is_the_reason(facts: PageFacts):
    """
    The build helps the tools a lot and research somewhat.
    """
    task = task_named(facts, "owner/repo:toolbox/faster-build")
    assert PrivateTaskMaker(facts=facts).task_from(task=task).reason == (
        "Helps your tools a lot."
    )


@pytest.mark.parametrize(
    ("weights", "named"),
    [
        (BenefitWeights(), "Paint the door"),
        (
            BenefitWeights(feature_weights={Beneficiary.TOOLS: 0.0}),
            "Oil the hinge",
        ),
    ],
    ids=["as weighed by default", "for an owner who counts no tools"],
)
def test_the_reason_names_the_most_useful_work_that_waits(
    facts: PageFacts, weights: BenefitWeights, named: str
):
    """
    By the owner's own weights, wherever it stands among what waits.
    """
    helps = task_named(facts, FIGURES).benefits[0]
    small = replace(helps, beneficiary=Beneficiary.PHD, size=BenefitSize.LITTLE)
    large = replace(helps, beneficiary=Beneficiary.TOOLS, size=BenefitSize.LOT)
    waiting = (
        UsefulWaitingWork(title="Oil the hinge", benefits=(small,)),
        UsefulWaitingWork(title="Paint the door", benefits=(large,)),
    )
    maker = PrivateDayMaker(
        facts=facts, benefit_order=BenefitOrder(day=MONDAY, weights=weights)
    ).task_maker
    task = task_named(facts, CALENDAR)

    assert {
        maker.task_from(task=replace(task, work_freed=order)).reason
        for order in (waiting, waiting[::-1])
    } == {f"\u201c{named}\u201d waits for it."}


@pytest.mark.parametrize(
    ("minutes", "size_text"), [(20, "20 min"), (60, "1 hour"), (120, "2 hours")]
)
def test_a_time_is_given_in_whole_hours_where_it_is_one(
    morning: PrivateMorning, minutes: int, size_text: str
):
    """
    Choosing the experiments with another estimate.
    """
    facts = morning.facts
    entity = task_named(facts, "extra:choose-experiments").root_persistent_entity
    timed = replace(entity, extra=replace(entity.extra, minutes=minutes))
    again = assessed_again(facts=facts, entity=timed)
    assert PrivateTaskMaker(facts=facts).task_from(task=again).size_text == size_text


# %% what was written for it


def test_a_task_shows_the_short_texts_written_for_it(morning: PrivateMorning):
    """
    The full title stays with it.
    """
    [written] = morning.short_texts.texts
    task = morning.facts.task_of(work=written.work)
    maker = PrivateTaskMaker(facts=morning.facts, short_texts=morning.short_texts)
    shown = maker.task_from(task=task)

    assert (shown.title, shown.reason) == (written.title, written.reason)
    assert shown.full_title == task.plain_title


def test_a_text_whose_source_has_changed_is_not_shown(morning: PrivateMorning):
    """
    The build was judged anew since.
    """
    [written] = morning.short_texts.texts
    task = morning.facts.task_of(work=written.work)
    [first, *others] = task.benefits
    judged_anew = replace(first, reason="The new computer is fast enough.")
    changed = replace(task, benefits=(judged_anew, *others))
    maker = PrivateTaskMaker(facts=morning.facts, short_texts=morning.short_texts)

    assert maker.task_from(task=changed) == (
        PrivateTaskMaker(facts=morning.facts).task_from(task=changed)
    )


# %% issues of accounts that go first


def test_an_issue_of_a_named_account_leads_the_day_and_says_who_waits(
    morning: PrivateMorning,
):
    """
    Although nobody judged it; its button and its links are those of any issue.
    """
    client = GitHubAccount(login="bakery-client")
    issue = PriorityIssue(
        work=IssueReference(
            repository=Repository(owner="bakery", name="shop"), number=5
        ),
        title="The till shows no price",
        author=client,
        opened_at=datetime(2030, 1, 18, 9, tzinfo=UTC),
        focus_area_name="household",
    )
    folder = morning.private_folder
    replace(
        OwnerSettings.read_from(folder=folder), priority_issue_authors=(client,)
    ).write_to(folder=folder)
    replace(Observations.read_from(folder=folder), priority_issues=(issue,)).write_to(
        folder=folder
    )
    write_daily_list(
        morning.settings,
        recommendations=morning.recommendations,
        output=morning.daily_list,
    )

    first = morning.day.today[0]

    assert (first.work, first.title, first.is_question, first.reason) == (
        issue.work,
        issue.title,
        False,
        "bakery-client waits for you.",
    )
