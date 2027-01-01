"""
Tests for what the answers given on the hub page make of the private files: the same
reading that collects the other page's answers understands them.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from basstler.github.states import RestPullRequestState
from basstler.github.repository import Repository
from basstler.plan_site.private_day.answer_collection import AnswerCollection
from basstler.plan_site.private_day.answer_desk import AnswerDesk, PostedAnswer
from basstler.plan_site.private_day.goal_question import QUESTION_WORDS
from basstler.plan_site.private_day.kept_day import DayFiles, KeptDay
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.private_day.private_task import PrivateTask
from basstler.plan_site.private_day.task_actions import ActionLabel, QuietLabel
from basstler.plan_site.private_ranking_command import write_daily_list
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.goals import Goals, GoalState
from basstler.recommender.observations import Observations, ObservedWork
from basstler.recommender.page_answers import (
    DecisionOption,
    QuestionKind,
    WaitsForOption,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.private_files import AnsweredFiles
from basstler.recommender.private_inputs import (
    PreferenceDirection,
    Preferences,
    SetAsideReason,
)
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.shown_days import ShownDays
from basstler.recommender.snoozed_work import (
    ReturnCondition,
    ReturnEvent,
    SnoozedWork,
    SnoozedWorks,
)
from basstler.recommender.work_reference import WorkReferenceText
from basstler.recommender.work_task import TaskKind

from .private_day_making import MONDAY, PrivateMorning

PRESSED_AT = datetime(MONDAY.year, MONDAY.month, MONDAY.day, 9, tzinfo=UTC)
"""
When a button is pressed.
"""


class AnsweredMorning:
    """
    A morning whose day is kept in the private folder and answered there.
    """

    def __init__(self, *, morning: PrivateMorning) -> None:
        self.morning = morning
        self.place = PrivateDayFolder(private_folder=morning.private_folder)
        self.desk = AnswerDesk(place=self.place, clock=lambda: PRESSED_AT)

    def show(self) -> PrivateDay:
        """
        :return: The day, made and kept as the page is made.
        """
        files = DayFiles(
            daily_list=self.morning.daily_list,
            recommendations=self.morning.recommendations,
            private_folder=self.morning.private_folder,
            policy=self.morning.settings.policy,
            made_at=PRESSED_AT,
            export=self.place.read_documents(),
        )
        KeptDay(files=files).keep_in(place=self.place)
        return files.private_day

    def press(self, *, identifier: str, undone: bool = False) -> None:
        """
        :param identifier: An answer the day offers.
        :param undone: Whether it is taken back.
        """
        posted = PostedAnswer(answer=identifier, undone=undone)
        assert self.desk.take(posted=posted) is not None

    def see_open_pull_request(self, *, work: PrivateTask) -> None:
        """
        :param work: A task whose work gets an open pull request.
        """
        folder = self.morning.private_folder
        observations = Observations.read_from(folder=folder)
        observed = ObservedWork(
            work=work.work,
            pull_request=SeenPullRequest(
                repository=Repository(owner="owner", name="repo"),
                number=9,
                state=RestPullRequestState.OPEN,
                read_at=PRESSED_AT,
            ),
        )
        replace(observations, works=(*observations.works, observed)).write_to(
            folder=folder
        )

    def show_after_collecting(self) -> PrivateDay:
        """
        :return: The day of a new list, which knows the answers so far.
        """
        self.collect()
        write_daily_list(
            self.morning.settings,
            recommendations=self.morning.recommendations,
            output=self.morning.daily_list,
        )
        return self.show()

    def collect(self) -> AnsweredFiles:
        """
        :return: The private files with the answers so far.
        """
        AnswerCollection(
            private_folder=self.morning.private_folder,
            policy=self.morning.settings.policy,
            export=self.place.read_documents(),
            time_zone=ZoneInfo("UTC"),
            day=MONDAY,
        ).run()
        return AnsweredFiles.read_from(folder=self.morning.private_folder)


@pytest.fixture
def answered(tmp_path: Path) -> AnsweredMorning:
    """
    An invented person's morning.
    """
    return AnsweredMorning(morning=PrivateMorning.in_folder(folder=tmp_path))


def name_of(task: PrivateTask) -> str:
    """
    :param task: A task.
    :return: Its work's name in one letter case.
    """
    return WorkReferenceText().caseless_name_of(reference=task.work)


def identifier_of(task: PrivateTask, label: str) -> str:
    """
    :param task: A task.
    :param label: What one of its buttons reads.
    :return: The answer that button gives.
    """
    [answer] = [answer for answer in task.answers if answer.label == label]
    return answer.identifier


# %% the buttons of a task


@pytest.mark.parametrize(
    "task_among",
    [lambda day: day.today[0], lambda day: day.other_tasks[0].tasks[0]],
    ids=["today", "recommended"],
)
def test_a_task_put_off_stays_away_for_the_days_the_setting_says(
    answered: AnsweredMorning, task_among: Callable[[PrivateDay], PrivateTask]
):
    """
    Also one that is on no list of the day.
    """
    day = answered.show()
    task = task_among(day)
    answered.press(identifier=identifier_of(task, QuietLabel.LATER))

    [put_off] = [
        snoozed
        for snoozed in answered.collect().snoozed.works
        if snoozed.page_answer is not None
    ]
    assert put_off.work == task.work
    assert put_off.until == MONDAY + timedelta(days=day.snooze_days)


def test_an_answer_taken_back_after_it_was_collected_has_no_effect_any_more(
    answered: AnsweredMorning,
):
    """
    The files are as if it was never given.
    """
    task = answered.show().today[0]
    before = AnsweredFiles.read_from(folder=answered.morning.private_folder)
    answered.press(identifier=identifier_of(task, QuietLabel.LATER))
    assert answered.collect() != before

    answered.press(identifier=identifier_of(task, QuietLabel.LATER), undone=True)

    assert answered.collect() == before


def test_what_came_of_a_decision_counts_once_with_its_points(
    answered: AnsweredMorning,
):
    """
    From the next Refresh, as the line says; the work leaves the list.
    """
    task = answered.show().today[0]
    done = PostedAnswer(
        answer=identifier_of(task, QuietLabel.DONE), sentence="Four of the five."
    )
    assert answered.desk.take(posted=done) is not None

    day = answered.show_after_collecting()

    log = AnsweredFiles.read_from(folder=answered.morning.private_folder).work_log
    assert [
        (work.focus_area_name, work.points)
        for work in log.work_done
        if work.page_answer is not None
    ] == [("thesis", 1)]
    assert task.work not in {shown.work for shown in day.tasks}


# %% questions


@pytest.mark.parametrize(
    ("label", "set_aside", "still_open_on"),
    [
        (ActionLabel.KEEP, None, MONDAY),
        (ActionLabel.DROP, SetAsideReason.DEFERRED, None),
    ],
)
def test_an_answered_question_settles_whether_its_work_is_wanted(
    answered: AnsweredMorning,
    label: ActionLabel,
    set_aside: SetAsideReason | None,
    still_open_on: date | None,
):
    """
    Kept work is open on the day it was answered, dropped work is set aside.
    """
    asked = answered.show().today[-1]
    answered.press(identifier=identifier_of(asked, label))

    answered.collect()

    knowledge = OwnerKnowledge.read_from(folder=answered.morning.private_folder)
    correction = knowledge.correction_by_work_name[name_of(asked)]
    assert correction.still_open_on == still_open_on
    assert (
        None if correction.set_aside is None else correction.set_aside.reason
    ) is set_aside


def test_kept_work_is_not_asked_about_the_next_time(answered: AnsweredMorning):
    """
    It stays among the owner's work.
    """
    asked = answered.show().today[-1]
    answered.press(identifier=identifier_of(asked, ActionLabel.KEEP))

    day = answered.show_after_collecting()

    assert asked.work not in {
        task.work for task in day.today if task.task_kind is TaskKind.ANSWER
    }
    assert asked.title in {work.title for work in day.unjudged}


def test_dropped_work_is_offered_nowhere_any_more(answered: AnsweredMorning):
    """
    Neither as a task nor among the work nobody judged.
    """
    asked = answered.show().today[-1]
    answered.press(identifier=identifier_of(asked, ActionLabel.DROP))

    day = answered.show_after_collecting()

    assert asked.work not in {task.work for task in day.tasks}
    assert asked.title not in {work.title for work in day.unjudged}


@pytest.mark.parametrize(
    ("has_pull_request", "line_end"),
    [(False, ""), (True, " #9 stays open on GitHub.")],
)
def test_the_line_of_dropped_work_names_the_pull_request_that_stays_open(
    answered: AnsweredMorning, has_pull_request: bool, line_end: str
):
    """
    Only where there is one, as nothing is closed on GitHub.
    """
    asked = answered.show().today[-1]
    if has_pull_request:
        answered.see_open_pull_request(work=asked)
    [shown] = [task for task in answered.show().today if task.work == asked.work]

    [drop] = [answer for answer in shown.answers if answer.label == ActionLabel.DROP]

    assert drop.confirmation == (f"{shown.heading} Dropped from your list.{line_end}")


def test_a_goal_is_aimed_at_once_the_owner_says_so(answered: AnsweredMorning):
    """
    It is not asked about again.
    """
    [yes, *_] = answered.show().goal_question.answers
    assert yes.option == DecisionOption.YES
    answered.press(identifier=yes.identifier)

    answers = answered.collect().page_answers

    goals = Goals.read_from(folder=answered.morning.private_folder).decided_by(
        answers=answers
    )
    assert GoalState.UNDECIDED not in {goal.state for goal in goals.goals}
    assert answered.show().goal_question is None


# %% what work put off waits for

FIGURES = WorkReferenceText().read(value="owner/repo:thesis/figure-script", read=None)
"""
Work of the defence.
"""

COURSE_PAGE = ObservedWork(
    work=WorkReferenceText().read(value="owner/repo:teaching/course-page", read=None),
    title="Course page for next term",
    is_started=True,
    pull_request=SeenPullRequest(
        repository=Repository(owner="owner", name="repo"),
        number=41,
        state=RestPullRequestState.OPEN,
        read_at=PRESSED_AT,
    ),
)
"""
Work whose pull request waits for the owner's review, which nobody judged.
"""


@pytest.fixture
def putting_off(answered: AnsweredMorning) -> Callable[[str], PrivateDay]:
    """
    Puts the figures off until what a sentence says and makes the day again.
    """
    folder = answered.morning.private_folder

    def put_off_until(sentence: str) -> PrivateDay:
        """
        :param sentence: What the figures wait for, as the owner says it.
        :return: The day made after it.
        """
        observations = Observations.read_from(folder=folder)
        replace(observations, works=(*observations.works, COURSE_PAGE)).write_to(
            folder=folder
        )
        snoozed = SnoozedWorks.read_from(folder=folder)
        figures = SnoozedWork(
            work=FIGURES, until=None, reason="not now", waits_for=sentence
        )
        replace(snoozed, works=(*snoozed.works, figures)).write_to(folder=folder)
        return answered.show_after_collecting()

    return put_off_until


@pytest.mark.parametrize(
    ("sentence", "text", "options"),
    [
        (
            "When the course page for the term is in.",
            f"Do you mean \u201c{COURSE_PAGE.title}\u201d?",
            [WaitsForOption.YES, WaitsForOption.ANOTHER, WaitsForOption.DAY],
        ),
        (
            "My talk with the printer.",
            QUESTION_WORDS[QuestionKind.WAITS_FOR],
            [
                WaitsForOption.YES,
                WaitsForOption.LATER,
                WaitsForOption.ANOTHER,
                WaitsForOption.DAY,
            ],
        ),
    ],
)
def test_the_day_asks_first_what_work_put_off_waits_for(
    putting_off: Callable[[str], PrivateDay],
    answered: AnsweredMorning,
    sentence: str,
    text: str,
    options: list[WaitsForOption],
):
    """
    Also where the day asked about the undecided goal before, which changes no list yet.
    """
    assert answered.show().goal_question.title == "a second course"

    asked = putting_off(sentence).goal_question

    assert (asked.title, asked.text) == ("Draw every figure from its data", text)
    assert [answer.option for answer in asked.answers] == options


def test_what_the_owner_meant_says_what_waits_for_it(
    putting_off: Callable[[str], PrivateDay], answered: AnsweredMorning
):
    """
    Only once they said so; before that nobody knows whom it helps.
    """
    before = putting_off("When the course page for the term is in.")
    [yes, *_] = before.goal_question.answers
    answered.press(identifier=yes.identifier)

    after = answered.show_after_collecting()

    reason = "\u201cDraw every figure from its\u2026\u201d waits for it."
    assert reason not in {task.reason for task in before.tasks}
    [page] = [task for task in after.tasks if task.reason == reason]
    assert page.work == COURSE_PAGE.work
    assert yes.confirmation == (
        f"{before.goal_question.heading} It comes back once that is done."
    )


def test_work_put_off_for_each_other_comes_back_when_the_owner_says_so(
    putting_off: Callable[[str], PrivateDay], answered: AnsweredMorning
):
    """
    The day asks about one of the two, naming the other.
    """
    putting_off("When the course page for the term is in.")
    folder = answered.morning.private_folder
    snoozed = SnoozedWorks.read_from(folder=folder)
    figures = SnoozedWork(
        work=FIGURES,
        until=None,
        reason="not now",
        returns_after=ReturnCondition(work=COURSE_PAGE.work, event=ReturnEvent.DONE),
    )
    course_page = replace(
        figures,
        work=COURSE_PAGE.work,
        returns_after=ReturnCondition(work=figures.work, event=ReturnEvent.DONE),
    )
    replace(snoozed, works=(figures, course_page)).write_to(folder=folder)

    asked = answered.show_after_collecting().goal_question
    answered.press(identifier=asked.answers[0].identifier)
    after = answered.show_after_collecting()

    assert asked.text == (
        "It and \u201cDraw every figure from its data\u201d wait for each other. "
        "Bring it back?"
    )
    assert course_page.work_name in {
        WorkReferenceText().caseless_name_of(reference=task.work)
        for task in after.tasks
    }


# %% after a refresh


def test_an_answer_can_be_taken_back_after_the_day_was_made_anew(
    answered: AnsweredMorning,
):
    """
    Though the new day has no such task, also after a second refresh.
    """
    task = answered.show().today[0]
    later = identifier_of(task, QuietLabel.LATER)
    answered.press(identifier=later)
    for _ in range(2):
        day = answered.show_after_collecting()
        assert task.work not in {shown.work for shown in day.tasks}
        assert [standing.answer for standing in answered.desk.standing_answers] == [
            later
        ]

    answered.press(identifier=later, undone=True)

    assert answered.desk.standing_answers == ()
    day = answered.show_after_collecting()
    assert task.work in {shown.work for shown in day.tasks}


def test_a_page_from_before_a_refresh_can_still_change_its_answer(
    answered: AnsweredMorning,
):
    """
    Only the last answer about the task holds.
    """
    task = answered.show().today[0]
    later, done = (identifier_of(task, label) for label in QuietLabel)
    answered.press(identifier=later)
    answered.show_after_collecting()

    posted = PostedAnswer(answer=done, sentence="Four of the five.")
    assert answered.desk.take(posted=posted) is not None

    assert [standing.answer for standing in answered.desk.standing_answers] == [done]


def test_an_answer_the_new_day_still_offers_is_there_once(answered: AnsweredMorning):
    """
    The day was made anew without collecting it.
    """
    later = identifier_of(answered.show().today[0], QuietLabel.LATER)
    answered.press(identifier=later)

    answered.show()

    assert answered.place.read_day().answered_earlier == ()
    assert [standing.answer for standing in answered.desk.standing_answers] == [later]


def test_the_answers_of_the_day_before_are_gone(answered: AnsweredMorning):
    """
    They can be taken back until their day ends.
    """
    day = answered.show()
    answered.press(identifier=identifier_of(day.today[0], QuietLabel.LATER))
    answered.place.write_day(day=replace(day, day=MONDAY - timedelta(days=1)))

    answered.show_after_collecting()

    assert answered.desk.standing_answers == ()


# %% beside the other page


def test_answers_of_the_other_page_are_left_as_they_are(answered: AnsweredMorning):
    """
    That page takes a wish back by deleting it, and the hub page never had it.
    """
    folder = answered.morning.private_folder
    answered.show()
    wishes = Preferences.read_from(folder=folder)
    first, *others = wishes.preferences
    wish = PageDocumentPath(collection=PageCollection.PREFERENCES, identifier="wish")
    wishes = replace(wishes, preferences=(replace(first, page_answer=wish), *others))
    wishes.write_to(folder=folder)

    assert answered.collect().preferences == wishes


# %% what was shown


def test_the_work_of_the_day_is_noted_once_however_often_it_is_made(
    answered: AnsweredMorning,
):
    """
    So that what was passed over again and again can rest.
    """
    day = answered.show()
    answered.show()

    [shown] = ShownDays.read_from(folder=answered.morning.private_folder).days
    assert shown.day == MONDAY
    assert shown.works == tuple(task.work for task in day.today)
    assert len(shown.questions) == 1


def test_a_task_of_an_earlier_list_of_the_day_is_still_noted(
    answered: AnsweredMorning,
):
    """
    A Refresh can take finished work off the list, and its points count all the same.
    """
    answered.show()
    folder = answered.morning.private_folder
    days = ShownDays.read_from(folder=folder)
    [morning] = days.days
    [first, *_] = morning.tasks
    finished = replace(
        first, work=WorkReferenceText().read(value="owner/repo#70", read=None)
    )
    days.with_day(shown=replace(morning, tasks=(finished,))).write_to(folder=folder)
    answered.show()

    [shown] = ShownDays.read_from(folder=folder).days
    assert shown.tasks == (finished, *morning.tasks)
    assert len(morning.tasks) == len(morning.works) - 1


# %% more and less of an area


def wish_of(day: PrivateDay, direction: PreferenceDirection) -> str:
    """
    :param day: A day.
    :param direction: Whether more or less of the PhD is wanted.
    :return: The answer of that button.
    """
    [phd, *_] = day.list_reasons.areas
    [identifier] = [
        wish.identifier for wish in phd.wishes if wish.direction is direction
    ]
    return identifier


def thesis_wishes(answered: AnsweredMorning) -> list[PreferenceDirection]:
    """
    :param answered: A morning.
    :return: What is wanted of the thesis once its answers are collected.
    """
    folder = answered.morning.private_folder
    answered.collect()
    return [
        wish.direction
        for wish in OwnerKnowledge.read_from(folder=folder).preferences_on(day=MONDAY)
        if "thesis" in wish.focus_area_names
    ]


def test_a_new_less_ends_the_older_more_for_good(answered: AnsweredMorning):
    """
    The files hold a wish for more of the thesis that no button of this page gave; Undo
    removes the new wish and brings nothing back.
    """
    less = wish_of(answered.show(), PreferenceDirection.LESS)
    assert thesis_wishes(answered) == [PreferenceDirection.MORE]

    answered.press(identifier=less)
    assert thesis_wishes(answered) == [PreferenceDirection.LESS]

    answered.press(identifier=less, undone=True)
    assert thesis_wishes(answered) == []
    assert answered.desk.standing_answers == ()


# %% what the owner would change


def test_every_remark_of_a_day_is_kept_and_printed(
    answered: AnsweredMorning, capsys: pytest.CaptureFixture[str]
):
    """
    Any number of them, of which one can be taken back alone.
    """
    remark = answered.show().list_reasons.remark
    for number, words in enumerate(("Fewer reviews.", "A walk.", "Tea."), start=1):
        posted = PostedAnswer(
            answer=remark.numbered(number=number).identifier, sentence=words
        )
        assert answered.desk.take(posted=posted) is not None
    answered.press(identifier=remark.numbered(number=2).identifier, undone=True)
    capsys.readouterr()

    answered.collect()

    printed = capsys.readouterr().out
    assert "kept for you: \u201cFewer reviews.\u201d" in printed
    assert "kept for you: \u201cTea.\u201d" in printed
    assert "A walk." not in printed
