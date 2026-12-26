"""
Tests for what the owner answers on their own day: which document each button stores,
that a stored one can be taken back, and that an answer the day does not offer is
refused.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from basstler.plan_site.private_day.answer_desk import (
    AnswerDesk,
    PostedAnswer,
    StandingAnswer,
)
from basstler.plan_site.private_day.goal_question import (
    ANSWER_LABELS,
    QUESTION_WORDS,
    GoalQuestion,
)
from basstler.plan_site.private_day.offered_answers import OfferedAnswer, OfferedOption
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.private_place import PrivateDayFolder
from basstler.plan_site.private_day.private_task import PrivateTask
from basstler.plan_site.private_day.task_actions import ActionLabel, QuietLabel
from basstler.recommender.page_answers import (
    DecisionOption,
    GoalCannotBeMetOption,
    QuestionKind,
    StillWantedOption,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    AnswerNeed,
    FeedbackAction,
    FeedbackDocument,
    QuestionAnswerDocument,
)
from basstler.recommender.work_task import TaskKind

from .private_day_making import MONDAY, PrivateMorning

PRESSED_AT = datetime(MONDAY.year, MONDAY.month, MONDAY.day, 9, tzinfo=UTC)
"""
When the first button is pressed.
"""


class PassingClock:
    """
    A clock that is one minute later each time it is read.
    """

    def __init__(self) -> None:
        self.next_moment = PRESSED_AT

    def __call__(self) -> datetime:
        """
        :return: The next minute.
        """
        moment = self.next_moment
        self.next_moment = moment + timedelta(minutes=1)
        return moment


@pytest.fixture
def day(tmp_path: Path) -> PrivateDay:
    """
    An invented person's day, where their answers are kept.
    """
    return PrivateMorning.in_folder(folder=tmp_path).day_with_answers


@pytest.fixture
def place(tmp_path: Path, day: PrivateDay) -> PrivateDayFolder:
    """
    Their private folder, holding the day.
    """
    place = PrivateDayFolder(private_folder=tmp_path / "private")
    place.write_day(day=day)
    return place


@pytest.fixture
def desk(place: PrivateDayFolder) -> AnswerDesk:
    """
    What takes their answers.
    """
    return AnswerDesk(place=place, clock=PassingClock())


def answer_reading(task: PrivateTask, label: str) -> OfferedAnswer:
    """
    :param task: A task of a day.
    :param label: What one of its buttons reads.
    :return: The answer that button gives.
    """
    [answer] = [offered for offered in task.answers if offered.label == label]
    return answer


def question_of(day: PrivateDay) -> PrivateTask:
    """
    :param day: A day.
    :return: The task of it that only asks whether it is still wanted.
    """
    [asked] = [task for task in day.today if task.task_kind is TaskKind.ANSWER]
    return asked


# %% what each button stores


@pytest.mark.parametrize(
    ("label", "action"),
    [
        (QuietLabel.LATER, FeedbackAction.NOT_NOW),
        (QuietLabel.DONE, FeedbackAction.DONE),
    ],
)
def test_a_quiet_button_stores_the_button_the_other_page_has(
    day: PrivateDay,
    place: PrivateDayFolder,
    desk: AnswerDesk,
    label: QuietLabel,
    action: FeedbackAction,
):
    """
    Under one entry of the day's list.
    """
    task = day.today[0]
    answer = answer_reading(task, label)

    desk.take(posted=PostedAnswer(answer=answer.identifier))

    entry = PageDocumentPath.of_work(
        collection=PageCollection.RECOMMENDATIONS, work=task.work
    )
    assert place.read_answer(
        path=answer.path, kind=FeedbackDocument
    ) == FeedbackDocument(
        item=entry.identifier, day=MONDAY, action=action, at=PRESSED_AT
    )


@pytest.mark.parametrize(
    ("label", "option"),
    [
        (ActionLabel.KEEP, StillWantedOption.KEEP),
        (ActionLabel.CLOSE, StillWantedOption.DROP),
    ],
)
def test_an_option_of_a_question_stores_the_answer_to_it(
    day: PrivateDay,
    place: PrivateDayFolder,
    desk: AnswerDesk,
    label: ActionLabel,
    option: StillWantedOption,
):
    """
    Whether work is still wanted.
    """
    answer = answer_reading(question_of(day), label)

    desk.take(posted=PostedAnswer(answer=answer.identifier))

    assert place.read_answer(
        path=answer.path, kind=QuestionAnswerDocument
    ) == QuestionAnswerDocument(option=option, at=PRESSED_AT)


def test_the_line_says_what_became_of_the_task(day: PrivateDay, desk: AnswerDesk):
    """
    With the number of days that is set.
    """
    task = day.today[0]
    later, done = (answer_reading(task, label) for label in QuietLabel)

    assert desk.take(posted=PostedAnswer(answer=later.identifier)) == (
        f"Hidden for {day.snooze_days} days: {task.title}"
    )
    assert desk.take(posted=PostedAnswer(answer=done.identifier)) == (
        f"Done, off your list: {task.title}"
    )


# %% a question about a goal


def test_a_goal_nobody_decided_on_is_asked_about(day: PrivateDay):
    """
    The second course, in the few words there is room for.
    """
    asked = day.goal_question
    assert asked.title == "a second course"
    assert asked.text == QUESTION_WORDS[QuestionKind.DECISION]
    assert [answer.label for answer in asked.answers] == [
        ANSWER_LABELS[option] for option in DecisionOption
    ]


def test_a_goals_question_stores_the_answer_to_it(
    day: PrivateDay, place: PrivateDayFolder, desk: AnswerDesk
):
    """
    As the document of the question that is asked.
    """
    [yes, *_] = day.goal_question.answers

    assert desk.take(posted=PostedAnswer(answer=yes.identifier)) == (
        f"Saved: {day.goal_question.title}"
    )
    assert place.read_answer(
        path=yes.path, kind=QuestionAnswerDocument
    ) == QuestionAnswerDocument(option=DecisionOption.YES, at=PRESSED_AT)


@pytest.fixture
def giving_way(day: PrivateDay, place: PrivateDayFolder) -> dict[str, OfferedOption]:
    """
    Each answer to what gives way of a goal out of reach, which the day asks about.
    """
    path = PageDocumentPath(
        collection=PageCollection.QUESTION_ANSWERS, identifier="goal--exam"
    )
    answers = tuple(
        OfferedOption(
            path=path,
            label=ANSWER_LABELS[option],
            confirmation="Saved: the exam",
            option=option,
            needs=need,
        )
        for option, need in (
            (GoalCannotBeMetOption.LEAVE_OUT, AnswerNeed.SENTENCE),
            (GoalCannotBeMetOption.OTHER_DAY, AnswerNeed.DAY),
        )
    )
    question = GoalQuestion(title="the exam", text="What gives way?", answers=answers)
    place.write_day(day=replace(day, goal_question=question))
    return {answer.option: answer for answer in answers}


@pytest.mark.parametrize(
    ("option", "sentence", "chosen_day"),
    [
        (GoalCannotBeMetOption.LEAVE_OUT, "  ", None),
        (GoalCannotBeMetOption.OTHER_DAY, "soon", None),
        (GoalCannotBeMetOption.OTHER_DAY, None, MONDAY - timedelta(days=1)),
    ],
)
def test_an_answer_without_what_it_needs_is_refused(
    giving_way: dict[str, OfferedOption],
    desk: AnswerDesk,
    option: GoalCannotBeMetOption,
    sentence: str | None,
    chosen_day: date | None,
):
    """
    A sentence, or a day that is still to come.
    """
    posted = PostedAnswer(
        answer=giving_way[option].identifier, sentence=sentence, day=chosen_day
    )
    assert desk.take(posted=posted) is None
    assert desk.standing_answers == ()


def test_a_day_chosen_for_a_goal_is_stored_with_the_answer(
    giving_way: dict[str, OfferedOption], place: PrivateDayFolder, desk: AnswerDesk
):
    """
    The other answers to the same question do not stand.
    """
    chosen_day = MONDAY + timedelta(days=30)
    answer = giving_way[GoalCannotBeMetOption.OTHER_DAY]

    desk.take(posted=PostedAnswer(answer=answer.identifier, day=chosen_day))

    assert place.read_answer(
        path=answer.path, kind=QuestionAnswerDocument
    ) == QuestionAnswerDocument(
        option=GoalCannotBeMetOption.OTHER_DAY, day=chosen_day, at=PRESSED_AT
    )
    [standing] = desk.standing_answers
    assert standing.answer == answer.identifier


# %% taking one back


def test_an_answer_taken_back_stays_stored_as_undone(
    day: PrivateDay, place: PrivateDayFolder, desk: AnswerDesk
):
    """
    So that a later run learns of it.
    """
    answer = answer_reading(day.today[0], QuietLabel.LATER)
    desk.take(posted=PostedAnswer(answer=answer.identifier))

    desk.take(posted=PostedAnswer(answer=answer.identifier, undone=True))

    stored = place.read_answer(path=answer.path, kind=FeedbackDocument)
    assert stored.undone
    assert (stored.at, stored.changed_at) == (
        PRESSED_AT,
        PRESSED_AT + timedelta(minutes=1),
    )


def test_an_answer_given_again_after_undo_holds_again(
    day: PrivateDay, place: PrivateDayFolder, desk: AnswerDesk
):
    """
    It is the same document, changed.
    """
    posted = PostedAnswer(
        answer=answer_reading(day.today[0], QuietLabel.DONE).identifier
    )
    desk.take(posted=posted)
    desk.take(posted=PostedAnswer(answer=posted.answer, undone=True))

    desk.take(posted=posted)

    [standing] = desk.standing_answers
    assert standing.answer == posted.answer


def test_only_answers_that_hold_stand(day: PrivateDay, desk: AnswerDesk):
    """
    A page opened again shows the line of each.
    """
    first, second, *_ = (
        answer_reading(task, QuietLabel.LATER) for task in day.today[:2]
    )
    for answer in (first, second):
        desk.take(posted=PostedAnswer(answer=answer.identifier))
    desk.take(posted=PostedAnswer(answer=first.identifier, undone=True))

    assert desk.standing_answers == (
        StandingAnswer(answer=second.identifier, line=second.confirmation),
    )


def test_an_answer_given_again_keeps_the_time_it_was_first_given(
    day: PrivateDay, place: PrivateDayFolder, desk: AnswerDesk
):
    """
    And says when it changed, as the other page does.
    """
    answer = answer_reading(day.today[0], QuietLabel.DONE)
    desk.take(posted=PostedAnswer(answer=answer.identifier))

    desk.take(posted=PostedAnswer(answer=answer.identifier))

    stored = place.read_answer(path=answer.path, kind=FeedbackDocument)
    assert (stored.at, stored.changed_at) == (
        PRESSED_AT,
        PRESSED_AT + timedelta(minutes=1),
    )


# %% two tabs


@pytest.mark.parametrize(
    ("first_label", "last_label"),
    [
        (QuietLabel.LATER, QuietLabel.DONE),
        (QuietLabel.DONE, QuietLabel.LATER),
    ],
)
def test_a_task_answered_twice_holds_only_the_last_answer(
    day: PrivateDay,
    place: PrivateDayFolder,
    desk: AnswerDesk,
    first_label: QuietLabel,
    last_label: QuietLabel,
):
    """
    The earlier one, given in another tab, is stored as taken back.
    """
    first, last = (
        answer_reading(day.today[0], label) for label in (first_label, last_label)
    )
    desk.take(posted=PostedAnswer(answer=first.identifier))

    desk.take(posted=PostedAnswer(answer=last.identifier))

    [standing] = desk.standing_answers
    assert standing.answer == last.identifier
    assert place.read_answer(path=first.path, kind=FeedbackDocument).undone


def test_an_answered_question_that_is_put_off_after_all_is_only_put_off(
    day: PrivateDay, desk: AnswerDesk
):
    """
    Later is stored elsewhere than the answer to the question.
    """
    keep, later = (
        answer_reading(question_of(day), label)
        for label in (ActionLabel.KEEP, QuietLabel.LATER)
    )
    desk.take(posted=PostedAnswer(answer=keep.identifier))

    desk.take(posted=PostedAnswer(answer=later.identifier))

    [standing] = desk.standing_answers
    assert standing.answer == later.identifier


def test_undo_never_takes_back_the_answer_of_another_tab(
    day: PrivateDay, desk: AnswerDesk
):
    """
    Both answers to a question are stored in one document.
    """
    question = question_of(day)
    [keep, drop] = [
        answer for answer in question.answers if isinstance(answer, OfferedOption)
    ]
    for answer in (keep, drop):
        desk.take(posted=PostedAnswer(answer=answer.identifier))

    refused = desk.take(posted=PostedAnswer(answer=keep.identifier, undone=True))

    assert refused is None
    [standing] = desk.standing_answers
    assert standing.answer == drop.identifier


def test_an_answer_is_taken_back_only_once(
    day: PrivateDay, place: PrivateDayFolder, desk: AnswerDesk
):
    """
    A second Undo changes nothing.
    """
    answer = answer_reading(day.today[0], QuietLabel.LATER)
    undo = PostedAnswer(answer=answer.identifier, undone=True)
    desk.take(posted=PostedAnswer(answer=answer.identifier))
    desk.take(posted=undo)
    stored = place.read_answer(path=answer.path, kind=FeedbackDocument)

    assert desk.take(posted=undo) is None
    assert place.read_answer(path=answer.path, kind=FeedbackDocument) == stored


def test_answers_to_one_task_at_the_same_instant_are_all_taken(
    day: PrivateDay, desk: AnswerDesk
):
    """
    From four tabs pressing the same button again and again.
    """
    answer = answer_reading(day.today[0], QuietLabel.LATER)

    with ThreadPoolExecutor(max_workers=4) as tabs:
        lines = list(
            tabs.map(
                lambda _: desk.take(posted=PostedAnswer(answer=answer.identifier)),
                range(100),
            )
        )

    assert lines == [answer.confirmation] * 100


# %% refusing


def test_an_answer_the_day_does_not_offer_is_refused(
    place: PrivateDayFolder, desk: AnswerDesk
):
    """
    Nothing is stored.
    """
    path = PageDocumentPath(collection=PageCollection.FEEDBACK, identifier="made-up")

    assert desk.take(posted=PostedAnswer(answer=path.text)) is None
    assert place.read_answer(path=path, kind=FeedbackDocument) is None


def test_an_answer_never_given_cannot_be_taken_back(day: PrivateDay, desk: AnswerDesk):
    """
    There is nothing to undo.
    """
    answer = answer_reading(day.today[0], QuietLabel.LATER)

    assert desk.take(posted=PostedAnswer(answer=answer.identifier, undone=True)) is None


def test_a_folder_without_a_day_takes_no_answer(tmp_path: Path):
    """
    No morning ran yet.
    """
    desk = AnswerDesk(place=PrivateDayFolder(private_folder=tmp_path))

    assert desk.standing_answers == ()
    assert desk.take(posted=PostedAnswer(answer="feedback/x")) is None


# %% where nothing keeps them


def test_a_day_whose_answers_nothing_keeps_offers_none(tmp_path: Path):
    """
    So no page can show their buttons.
    """
    day = PrivateMorning.in_folder(folder=tmp_path).day

    tasks = (*day.today, *(task for area in day.other_tasks for task in area.tasks))
    assert [task.answers for task in tasks] == [()] * len(tasks)
    assert day.goal_question is None
