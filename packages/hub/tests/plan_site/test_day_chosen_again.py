"""
Tests for the owner's day chosen again after an answer about a task: a place given up is
filled, the rest stays, and an answer taken back gives the same day as before.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import replace
from datetime import timedelta
from itertools import count
from pathlib import Path

import pytest

from basstler.directory_tree import DirectoryTree
from basstler.plan_site.locations import PrivateFolderLocation
from basstler.plan_site.private_day.answer_desk import AnswerDesk, PostedAnswer
from basstler.plan_site.private_day.day_chooser import (
    RefreshedDay,
    RefreshedDayChooser,
    RefreshMoment,
)
from basstler.plan_site.private_day.task_actions import (
    ActionLabel,
    QuestionToAnswer,
    QuietLabel,
)
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.private_files import AnsweredFiles
from basstler.recommender.shown_days import ShownDays
from basstler.text_file import TextFile

from .private_day_making import MONDAY, REFRESHED_AT, RefreshedMorning


@pytest.fixture
def refreshed(tmp_path: Path) -> RefreshedMorning:
    """
    A morning with more useful tasks than its list of two has places.
    """
    return RefreshedMorning.in_folder(folder=tmp_path)


# %% the free place


@pytest.mark.parametrize("label", [QuietLabel.LATER, QuietLabel.DONE])
def test_an_answered_task_gives_its_place_to_another(
    refreshed: RefreshedMorning, label: QuietLabel
):
    """
    The others stay as they are, and what comes in stands after them.
    """
    before = refreshed.names
    first, *others = refreshed.day.today

    refreshed.press(task=first, label=label)

    *kept, new = refreshed.day.today
    assert kept == others
    assert new.written_name not in before
    assert refreshed.day.free_place_text is None


@pytest.mark.parametrize("label", [ActionLabel.KEEP, ActionLabel.DROP])
def test_an_answered_question_gives_way_to_another(
    refreshed: RefreshedMorning, label: ActionLabel
):
    """
    About other work nobody judged; the tasks stay.
    """
    *tasks, question = refreshed.day.today

    refreshed.press(task=question, label=label)

    *kept, new = refreshed.day.today
    assert kept == tasks
    assert isinstance(new.action, QuestionToAnswer)
    assert new.work != question.work


def test_once_no_useful_task_is_left_the_page_says_so(refreshed: RefreshedMorning):
    """
    Every task is put off, one after the other.
    """
    while refreshed.day.other_task_count:
        refreshed.press(task=refreshed.day.today[0], label=QuietLabel.LATER)
    refreshed.press(task=refreshed.day.today[0], label=QuietLabel.LATER)

    assert refreshed.day.free_place_text == (
        "Nothing takes the free place: no other useful task is ready."
    )


def test_the_points_follow_the_day_shown(refreshed: RefreshedMorning):
    """
    What was done counts as done, not as listed.
    """
    before = refreshed.day
    done, *_ = before.today

    refreshed.press(task=done, label=QuietLabel.DONE)

    assert refreshed.day.done_points == before.done_points + 1
    assert refreshed.day.points + refreshed.day.done_points <= before.most_points


# %% undo


def test_undo_gives_back_the_day_as_it_was_before_each_press(
    refreshed: RefreshedMorning,
):
    """
    Also of a task that came in after the first press.
    """
    first_day = refreshed.day_without_answers_given
    first = first_day.today[0]
    refreshed.press(task=first, label=QuietLabel.LATER)
    second_day = refreshed.day_without_answers_given
    came_in = second_day.today[-1]
    refreshed.press(task=came_in, label=QuietLabel.LATER)
    assert came_in.written_name not in refreshed.names

    refreshed.press(task=came_in, label=QuietLabel.LATER, undone=True)
    assert refreshed.day_without_answers_given == second_day
    refreshed.press(task=first, label=QuietLabel.LATER, undone=True)
    assert refreshed.day_without_answers_given == first_day


def test_undo_of_the_first_of_two_answers_leaves_the_second(
    refreshed: RefreshedMorning,
):
    """
    The day is that of the second answer alone.
    """
    first, second, *_ = refreshed.day.today
    refreshed.press(task=second, label=QuietLabel.LATER)
    of_second_alone = refreshed.names
    refreshed.press(task=second, label=QuietLabel.LATER, undone=True)
    refreshed.press(task=first, label=QuietLabel.LATER)
    refreshed.press(task=second, label=QuietLabel.LATER)

    refreshed.press(task=first, label=QuietLabel.LATER, undone=True)

    assert refreshed.names == of_second_alone


def test_undo_of_an_answer_from_before_the_refresh_brings_its_task_back(
    refreshed: RefreshedMorning,
):
    """
    After the tasks the Refresh chose.
    """
    first = refreshed.day.today[0]
    AnswerDesk(place=refreshed.place, clock=lambda: REFRESHED_AT).take(
        posted=PostedAnswer(answer=first.answers[0].identifier)
    )
    files = AnsweredFiles.read_from(folder=refreshed.morning.private_folder)
    refreshed.collection.answers_into(files=files).files.write_changed(
        folder=refreshed.morning.private_folder, earlier=files
    )
    refreshed.refresh()
    chosen = refreshed.names
    assert first.written_name not in chosen
    refreshed.press(task=refreshed.day.today[0], label=QuietLabel.LATER)

    refreshed.press(task=first, label=first.answers[0].label, undone=True)

    assert first.written_name in {task.written_name for task in refreshed.day.tasks}


# %% what a choice leaves alone


def test_the_private_files_wait_for_the_refresh(refreshed: RefreshedMorning):
    """
    Choosing collects the answers into a copy.
    """
    folder = refreshed.morning.private_folder
    before = AnsweredFiles.read_from(folder=folder)

    refreshed.press(task=refreshed.day.today[0], label=QuietLabel.LATER)

    assert AnsweredFiles.read_from(folder=folder) == before


def test_what_came_in_is_noted_as_shown(refreshed: RefreshedMorning):
    """
    Beside what the Refresh had shown.
    """
    before = [task.work for task in refreshed.day.today]
    refreshed.press(task=refreshed.day.today[0], label=QuietLabel.LATER)

    [shown] = [
        day
        for day in ShownDays.read_from(folder=refreshed.morning.private_folder).days
        if day.day == MONDAY
    ]
    assert list(shown.works) == [*before, refreshed.day.today[-1].work]


# %% several at once


def test_two_presses_at_once_give_the_day_of_both(refreshed: RefreshedMorning):
    """
    Whichever of the two choices ends last.
    """
    first, second, *_ = refreshed.day.today
    refreshed.store(task=first, label=QuietLabel.LATER)
    refreshed.store(task=second, label=QuietLabel.LATER)
    chooser = RefreshedDayChooser(place=refreshed.place)

    with ThreadPoolExecutor() as pool:
        choices = [pool.submit(chooser.choose) for _ in range(2)]

    assert [choice.result() for choice in choices] == [True, True]
    assert {first.written_name, second.written_name}.isdisjoint(refreshed.names)


def test_a_day_is_not_chosen_before_a_refresh(refreshed: RefreshedMorning):
    """
    A folder an earlier release refreshed holds nothing to choose from.
    """
    before = refreshed.day
    DirectoryTree(
        root=refreshed.morning.private_folder / PrivateFolderLocation.REFRESHED_DAY
    ).remove()

    assert not RefreshedDayChooser(place=refreshed.place).choose()
    assert refreshed.day == before


def test_a_day_a_refresh_brought_meanwhile_stays(
    refreshed: RefreshedMorning, monkeypatch: pytest.MonkeyPatch
):
    """
    The day chosen from what the Refresh before it left is thrown away.
    """
    before = refreshed.day
    refreshed.store(task=before.today[0], label=QuietLabel.LATER)
    moments = (
        RefreshMoment(made_at=REFRESHED_AT + timedelta(hours=hours))
        for hours in count()
    )
    monkeypatch.setattr(RefreshedDay, "moment", property(lambda _: next(moments)))

    assert not RefreshedDayChooser(place=refreshed.place).choose()
    assert refreshed.day == before


def test_a_choice_waits_for_a_refresh_that_writes_its_day(refreshed: RefreshedMorning):
    """
    Else the day it chose before could take the place of the new one.
    """
    refreshed.store(task=refreshed.day.today[0], label=QuietLabel.LATER)
    chooser = RefreshedDayChooser(place=refreshed.place)
    tomorrow = replace(refreshed.day, day=MONDAY + timedelta(days=1))

    with ThreadPoolExecutor() as pool:
        with refreshed.place.changing():
            choice = pool.submit(chooser.choose)
            _, unfinished = wait([choice], timeout=0.5)
            refreshed.place.write_day(day=tomorrow)
        is_chosen = choice.result()

    assert unfinished == {choice}
    assert not is_chosen
    assert refreshed.day == tomorrow


def test_what_another_writer_has_not_finished_is_not_kept(
    refreshed: RefreshedMorning, monkeypatch: pytest.MonkeyPatch
):
    """
    It may be gone before it is copied; the files it writes are kept.
    """
    shown_file = refreshed.morning.private_folder / PrivateInputFile.SHOWN
    with monkeypatch.context() as stopped:
        stopped.setattr(os, "replace", lambda *_: None)
        TextFile(path=shown_file).write_whole(text="")
    [unfinished] = refreshed.morning.private_folder.glob(f".{shown_file.name}.*")

    refreshed.refresh()

    kept = RefreshedDay.of_place(place=refreshed.place).place.private_folder
    assert not (kept / unfinished.name).exists()
    assert (kept / shown_file.name).exists()
