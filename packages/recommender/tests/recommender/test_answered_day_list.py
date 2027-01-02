"""
Tests for basstler.recommender.answered_day_list: the shape of a day that leaves out
what its owner put off, and what a terminal prints of it.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from basstler.recommender.answered_day_list import (
    AnsweredDayList,
    PutOffTask,
    UnfilledDay,
)
from basstler.recommender.day_list import DayList, EmptyQueue
from basstler.recommender.locations import RecommenderPackageLocation
from basstler.recommender.work_answer import AnswerLog
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation


def first_release_day() -> DayList:
    """
    :return: A day as the first release with this shape wrote it.
    """
    return DayList.from_json(
        data=json.loads(TextFile(path=DatasetLocation.DAY_LIST_VERSION_1.value).read())
    )


def test_the_stored_schema_of_an_answered_day_is_the_model_s():
    """
    Write the model's schema to the file again when a field was added.
    """
    stored = TextFile(
        path=RecommenderPackageLocation.ANSWERED_DAY_LIST_SCHEMA.value
    ).read()

    assert json.loads(stored) == AnsweredDayList.json_schema()


def test_an_answered_day_holds_the_day_s_own_fields_unchanged():
    """
    So a program that reads a day reads this one too.
    """
    day_list = first_release_day()

    answered = AnsweredDayList.from_day_list(
        day_list=day_list, put_off=(), unfilled_because=None
    )

    assert answered.to_json() == {
        **day_list.to_json(),
        "put_off": [],
        "unfilled_because": None,
    }
    assert answered.text == day_list.text


def test_a_terminal_is_told_what_is_put_off_and_why_its_place_is_empty():
    """
    Before what to fix about the policy, without a character that does not print.
    """
    log = AnswerLog.from_file(path=DatasetLocation.ANSWER_LOG_VERSION_1.value)
    until_a_day, until_over, _ = log.answers
    day_list = first_release_day()

    answered = AnsweredDayList.from_day_list(
        day_list=day_list,
        put_off=(
            PutOffTask(
                title="Cache\x1b[2J", repository="acme/widgets", answer=until_a_day
            ),
            PutOffTask(title="A lost part", repository="acme/parts", answer=until_over),
        ),
        unfilled_because=UnfilledDay.RULES_NOT_PUBLISHED,
    )

    *before, cache, part, unfilled, finding = answered.text.split("\n")
    assert [*before, finding] == day_list.text.split("\n")
    assert cache.startswith("Put off until 2030-03-06: Cache")
    assert cache.isprintable()
    assert part == (
        "Put off until acme/widgets:faster-widgets/sort-widgets is over: "
        "A lost part (acme/parts)"
    )
    assert unfilled == UnfilledDay.RULES_NOT_PUBLISHED


@pytest.mark.parametrize(
    ("holds_next_tasks", "expected"),
    [(False, EmptyQueue.EVERYTHING_PUT_OFF), (True, EmptyQueue.NO_SLOT_FILLED)],
)
def test_a_day_whose_every_task_is_put_off_does_not_say_nothing_needs_its_owner(
    holds_next_tasks: bool, expected: EmptyQueue
):
    """
    Nor does it blame its owner for tasks the day has no slot for.
    """
    until_a_day, *_ = AnswerLog.from_file(
        path=DatasetLocation.ANSWER_LOG_VERSION_1.value
    ).answers
    day_list = first_release_day()
    emptied = replace(
        day_list, tasks=(), next_tasks=day_list.tasks if holds_next_tasks else ()
    )

    answered = AnsweredDayList.from_day_list(
        day_list=emptied,
        put_off=(
            PutOffTask(title="Cache", repository="acme/widgets", answer=until_a_day),
        ),
        unfilled_because=None,
    )

    said = [line for line in answered.text.split("\n") if line in list(EmptyQueue)]
    assert said == [expected]
