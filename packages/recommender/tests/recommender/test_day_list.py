"""
Tests for :mod:`basstler.recommender.day_list`: the shape other programs read, and what
a terminal prints of it.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone, UTC
from enum import StrEnum
from typing import Any

import pydantic
import pytest

from basstler.github.repository_visibility import RepositoryVisibility
from basstler.plan.model import ItemStatus
from basstler.plan.work_classification import WorkKind
from basstler.recommender.day_list import DayList, EmptyQueue
from basstler.recommender.locations import RecommenderPackageLocation
from basstler.recommender.work_task import OwnerStep
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation


@pytest.fixture
def written() -> dict[str, Any]:
    """
    A day as the first release with this shape wrote it, every field filled.
    """
    return json.loads(TextFile(path=DatasetLocation.DAY_LIST_VERSION_1.value).read())


@pytest.fixture
def day_list(written: dict[str, Any]) -> DayList:
    """
    The day of :func:`written`.
    """
    return DayList.from_json(data=written)


# %% the shape other programs read


def still_holds(now: Any, before: Any) -> bool:
    """
    :param now: What is written today.
    :param before: What was written before.
    :return: Whether every value of *before* is where it was; an object may hold more.
    """
    if isinstance(before, dict):
        return isinstance(now, dict) and all(
            key in now and still_holds(now[key], value) for key, value in before.items()
        )
    if isinstance(before, list):
        return len(now) == len(before) and all(map(still_holds, now, before))
    return now == before


def test_the_stored_schema_is_the_model_s():
    """
    Write the model's schema to the file again when a field was added.
    """
    stored = TextFile(path=RecommenderPackageLocation.DAY_LIST_SCHEMA.value).read()

    assert json.loads(stored) == DayList.json_schema()


def test_the_schema_requires_every_field():
    """
    All are always written, so a reader need not ask whether one is there.
    """
    schema = DayList.json_schema()

    for described in (schema, *schema["$defs"].values()):
        properties = described.get("properties", {})
        assert set(described.get("required", [])) == set(properties)


@pytest.mark.parametrize(
    ("field_name", "values"),
    [
        ("kind", WorkKind),
        ("owner_step", OwnerStep),
        ("visibility", RepositoryVisibility),
        ("state", [ItemStatus.NOT_STARTED, ItemStatus.IN_PROGRESS]),
    ],
)
def test_the_schema_lists_the_values_of_a_fixed_set(
    field_name: str, values: Iterable[StrEnum]
):
    """
    The size buckets are the policy's own, so they are no fixed set.
    """
    schema = DayList.json_schema()
    [described] = [
        model["properties"][field_name]
        for model in schema["$defs"].values()
        if field_name in model.get("properties", {})
    ]
    [listed] = [
        choice["enum"]
        for choice in (
            described,
            *(
                schema["$defs"][choice["$ref"].rpartition("/")[2]]
                for choice in (described, *described.get("anyOf", []))
                if "$ref" in choice
            ),
        )
        if "enum" in choice
    ]

    assert listed == [value.value for value in values]


def test_every_field_ever_written_is_still_written(
    day_list: DayList, written: dict[str, Any]
):
    """
    A field removed or changed breaks readers, so it needs a new version and sample.
    """
    assert still_holds(day_list.to_json(), written)


@pytest.mark.parametrize(
    ("change", "keeps_the_version"),
    [
        (lambda day: {**day, "added": 1}, True),
        (lambda day: {key: day[key] for key in day if key != "tasks"}, False),
        (lambda day: {**day, "waiting_count": "six"}, False),
    ],
    ids=["added", "removed", "changed"],
)
def test_only_a_new_field_keeps_the_version(
    change: Any, keeps_the_version: bool, written: dict[str, Any]
):
    """
    As :func:`test_every_field_ever_written_is_still_written` judges the model.
    """
    assert still_holds(change(written), written) is keeps_the_version


def test_a_day_of_another_version_is_not_read(written: dict[str, Any]):
    """
    Rather than read in part.
    """
    written["schema_version"] += 1

    with pytest.raises(pydantic.ValidationError):
        DayList.from_json(data=written)


def test_a_time_without_its_zone_is_not_read(written: dict[str, Any]):
    """
    The day it falls on would be a guess.
    """
    written["ranked_at"] = "2030-03-04T07:30:00"

    with pytest.raises(pydantic.ValidationError):
        DayList.from_json(data=written)


# %% what the list works out


def test_the_day_is_the_one_where_it_was_ranked(day_list: DayList):
    """
    One moment is two days in two zones.
    """
    moment = datetime(2030, 3, 4, 23, 30, tzinfo=timezone(timedelta(hours=-5)))
    assert moment.astimezone(UTC).date() == date(2030, 3, 5)

    assert dataclasses.replace(day_list, ranked_at=moment).day == date(2030, 3, 4)


def test_work_that_is_not_sized_adds_no_points(day_list: DayList):
    """
    Nor is it shown as worth none.
    """
    [unsized] = day_list.next_tasks
    assert unsized.points is None

    longer = dataclasses.replace(day_list, tasks=(*day_list.tasks, unsized))

    assert longer.listed_points == day_list.listed_points


# %% what a terminal prints


def test_the_terminal_shows_the_day_and_what_was_not_read(day_list: DayList):
    """
    The tasks ranked after the day's, and what is wrong with a task, are for other
    programs.
    """
    first, held_back = day_list.tasks
    [unread] = day_list.origin.unread
    *_, about_the_policy = day_list.findings

    assert day_list.text.split("\n") == [
        "Ranked 2030-03-04 07:30 UTC. Tasks for the day: 2, 3 of 8 points.",
        day_list.policy_notice,
        unread.notice,
        f"1. {first.title} (acme/widgets)",
        f"   {first.reasons[0].text}",
        f"   {first.offer.command}",
        f"2. {held_back.title} (acme/widgets)",
        f"   {held_back.reasons[0].text}",
        f"   {held_back.offer.label}: {held_back.offer.held_back_because[0]}",
        about_the_policy.message,
    ]


@pytest.mark.parametrize("lists_next_tasks", [True, False])
def test_an_empty_day_says_whether_anything_is_ranked(
    lists_next_tasks: bool, day_list: DayList
):
    """
    Other work is ranked when tasks follow the day's.
    """
    empty = dataclasses.replace(
        day_list,
        tasks=(),
        next_tasks=day_list.next_tasks if lists_next_tasks else (),
    )
    said = (
        EmptyQueue.NO_SLOT_FILLED if lists_next_tasks else EmptyQueue.NOTHING_NEEDS_YOU
    )

    assert said in empty.text.split("\n")
