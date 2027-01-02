"""
Tests for basstler.plan_site.answered_day: the day without the work its owner put off,
and ``basstler recommender next --answers-folder``, which prints it.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.answered_day import AnsweredDay
from basstler.plan_site.recommendations import Recommendations
from basstler.plan_site.recommender_command import recommender_app
from basstler.recommender.answered_day_list import (
    AnsweredDayList,
    PutOffTask,
    UnfilledDay,
)
from basstler.recommender.day_refill import StackedWork
from basstler.recommender.exceptions import AnswerLogUnreadable
from basstler.recommender.locations import RecommenderUserLocation
from basstler.recommender.work_answer import (
    AnswerLog,
    PutOffUntilDay,
    PutOffUntilOver,
    WorkAnswer,
)
from basstler.text_file import TextFile

from basstler_testing.constants.site import SiteRepository
from basstler_testing.fixture_plans import PLAN_UNDER_TEST_ID
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .test_recommendations import ranking_of_new_items

# %% answers about the day


def work_named(identifier: str) -> str:
    """
    :param identifier: The id of an item of the plan under test.
    :return: The name of its work.
    """
    return f"{SiteRepository.NOTES.value}:{PLAN_UNDER_TEST_ID}/{identifier}"


def tomorrow() -> datetime:
    """
    :return: A moment after every read of a test.
    """
    return datetime.now(UTC) + timedelta(days=1)


def put_off(work: str, *, back_at: datetime | None = None) -> PutOffUntilDay:
    """
    :param work: The name of some work.
    :param back_at: When it is back, :func:`tomorrow` by default.
    :return: The answer, given now.
    """
    return PutOffUntilDay(
        answer_id=uuid4(),
        work=work,
        answered_at=datetime.now(UTC),
        back_at=back_at or tomorrow(),
    )


def log_of(*answers: WorkAnswer) -> AnswerLog:
    """
    :param answers: Some answers.
    :return: Their log.
    """
    return replace(AnswerLog.empty(), answers=answers)


@pytest.fixture
def ranking(
    tmp_path: Path, pull_request_source: RecordedPullRequestSource
) -> Recommendations:
    """
    A ranking whose diverse day holds the items ``third``, ``first`` and ``fifth``, in
    this order.
    """
    return ranking_of_new_items(tmp_path, pull_request_source)


@pytest.fixture
def ranking_file(ranking: Recommendations, tmp_path: Path) -> Path:
    """
    The file holding :func:`ranking`.
    """
    return tmp_path / "site" / SiteFile.RECOMMENDATIONS


def answered(ranking: Recommendations, *answers: WorkAnswer) -> AnsweredDayList:
    """
    :param ranking: A ranking.
    :param answers: What its owner answered.
    :return: Its day, read now.
    """
    return AnsweredDay(
        recommendations=ranking, answer_log=log_of(*answers), read_at=datetime.now(UTC)
    ).day_list


def titles(day_list: AnsweredDayList) -> list[str]:
    """
    :param day_list: A day.
    :return: The title of each of its tasks, in their order.
    """
    return [task.title for task in day_list.tasks]


# %% the day


def test_the_next_task_takes_the_place_of_one_put_off(ranking: Recommendations):
    """
    By the rules that filled the day; the task is listed nowhere but as put off.
    """
    answer = put_off(work_named("first"))

    day_list = answered(ranking, answer)

    assert titles(day_list) == ["THIRD", "SECOND", "FIFTH"]
    assert [task.title for task in day_list.next_tasks] == ["FOURTH"]
    assert day_list.put_off == (
        PutOffTask(title="FIRST", repository=SiteRepository.NOTES.value, answer=answer),
    )
    assert day_list.unfilled_because is None


def test_work_is_back_on_the_day_it_was_put_off_until(ranking: Recommendations):
    """
    The answer stays in the log and changes nothing.
    """
    day_list = answered(
        ranking, put_off(work_named("first"), back_at=datetime.now(UTC))
    )

    assert titles(day_list) == ["THIRD", "FIRST", "FIFTH"]
    assert day_list.put_off == ()


@pytest.mark.parametrize(
    ("awaited", "expected"),
    [
        ("second", ["THIRD", "SECOND", "FIFTH"]),
        ("finished-before", ["THIRD", "FIRST", "FIFTH"]),
    ],
    ids=["unfinished", "no longer in the plan"],
)
def test_work_is_back_once_the_awaited_work_is_over(
    awaited: str, expected: list[str], ranking: Recommendations
):
    """
    The item ``first`` waits for each.
    """
    answer = PutOffUntilOver(
        answer_id=uuid4(),
        work=work_named("first"),
        answered_at=datetime.now(UTC),
        awaited_work=work_named(awaited),
    )

    assert titles(answered(ranking, answer)) == expected


def test_work_put_off_outside_the_day_leaves_only_the_list_after_it(
    ranking: Recommendations,
):
    """
    The day itself stays as it was published.
    """
    day_list = answered(ranking, put_off(work_named("second")))

    assert titles(day_list) == ["THIRD", "FIRST", "FIFTH"]
    assert [task.title for task in day_list.next_tasks] == ["FOURTH"]


def test_an_answer_about_work_that_vanished_changes_nothing(ranking: Recommendations):
    """
    It is not shown as put off either, as it would not be listed.
    """
    day_list = answered(ranking, put_off(work_named("gone")))

    assert titles(day_list) == ["THIRD", "FIRST", "FIFTH"]
    assert day_list.put_off == ()


@pytest.mark.parametrize(
    "reason",
    [UnfilledDay.RULES_NOT_PUBLISHED, UnfilledDay.POLICY_NOT_PUBLISHED],
)
def test_a_place_that_cannot_be_filled_stays_empty_and_says_why(
    reason: UnfilledDay, ranking: Recommendations
):
    """
    The rest of the day stays, and the next task is listed after it.
    """
    lacking = replace(
        ranking,
        refill=None
        if reason is UnfilledDay.RULES_NOT_PUBLISHED
        else replace(ranking.refill, rules=None),
    )

    day_list = answered(lacking, put_off(work_named("first")))

    assert titles(day_list) == ["THIRD", "FIFTH"]
    assert day_list.unfilled_because == reason
    assert reason in day_list.text
    assert answered(lacking).unfilled_because is None


def test_a_task_on_work_put_off_leaves_a_day_that_cannot_be_filled(
    ranking: Recommendations,
):
    """
    A day never takes a stacked pull request before the one under it.
    """
    lacking = replace(
        ranking,
        refill=replace(
            ranking.refill,
            rules=None,
            stacked_work=(
                StackedWork(
                    work=work_named("fifth"), stacked_on=(work_named("third"),)
                ),
            ),
        ),
    )

    assert titles(answered(lacking, put_off(work_named("third")))) == ["FIRST"]


# %% the command


def folder_of_answers(directory: Path, log: AnswerLog) -> Path:
    """
    :param directory: A directory.
    :param log: A log of answers.
    :return: The directory, which holds the log now.
    """
    path = directory / RecommenderUserLocation.ANSWER_LOG
    TextFile(path=path).write(text=json.dumps(log.to_json()))
    return directory


def printed_by_next(
    ranking_file: Path, capsys: pytest.CaptureFixture[str], *options: str
) -> str:
    """
    :param ranking_file: The ranking's file.
    :param capsys: Captures what is printed.
    :param options: Further options of the command.
    :return: What ``basstler recommender next`` prints.
    """
    recommender_app(
        ["next", "--ranking", ranking_file.as_posix(), *options],
        result_action="return_value",
    )
    return capsys.readouterr().out


@pytest.mark.parametrize("form", [(), ("--json",)], ids=["text", "JSON"])
def test_without_answers_the_day_is_printed_byte_for_byte_as_before(
    form: tuple[str, ...],
    ranking: Recommendations,
    ranking_file: Path,
    capsys: pytest.CaptureFixture[str],
):
    """
    As the day's own list writes it, which no answer touches.
    """
    day_list = ranking.day_list_of(day=ranking.diverse_day)
    expected = json.dumps(day_list.to_json(), indent=2) if form else day_list.text

    assert printed_by_next(ranking_file, capsys, *form) == f"{expected}\n"


def test_the_day_says_what_is_put_off_and_until_when(
    ranking_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    On a line of its own after the tasks, and as JSON in full.
    """
    back_at = tomorrow().replace(hour=0, minute=0, second=0, microsecond=0)
    log = log_of(put_off(work_named("first"), back_at=back_at + timedelta(days=1)))
    options = ("--answers-folder", folder_of_answers(tmp_path, log).as_posix())

    text = printed_by_next(ranking_file, capsys, *options)
    written = json.loads(printed_by_next(ranking_file, capsys, *options, "--json"))

    until = f"{back_at + timedelta(days=1):%Y-%m-%d}"
    assert text.splitlines()[-1] == f"Put off until {until}: FIRST (owner/notes)"
    assert [task["title"] for task in written["tasks"]] == ["THIRD", "SECOND", "FIFTH"]
    assert [task["answer"] for task in written["put_off"]] == log.to_json()["answers"]


def test_a_file_of_answers_that_is_none_is_refused(
    ranking_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    Rather than printing a day that forgets what was put off.
    """
    answers = tmp_path / RecommenderUserLocation.ANSWER_LOG
    TextFile(path=answers).write(text="[]")

    with pytest.raises(AnswerLogUnreadable) as refused:
        printed_by_next(ranking_file, capsys, "--answers-folder", tmp_path.as_posix())

    assert refused.value.path == answers


def test_a_folder_without_a_log_leaves_the_day_as_it_is(
    ranking_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    Its owner gave no answer yet.
    """
    options = ("--answers-folder", tmp_path.as_posix(), "--json")

    assert printed_by_next(ranking_file, capsys, *options) == printed_by_next(
        ranking_file, capsys, "--json"
    )


def test_a_ranking_of_an_item_without_an_id_is_read_beside_a_log(
    ranking: Recommendations,
    ranking_file: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    """
    Its branch names it, which holds the separators of a work's name.
    """
    unnamed = work_named("person/cache:reads")
    first, *others = ranking.tasks
    renamed = replace(
        ranking,
        tasks=(replace(first, work=unnamed), *others),
        refill=replace(
            ranking.refill, unfinished_work=(*ranking.refill.unfinished_work, unnamed)
        ),
    )
    TextFile(path=ranking_file).write(text=json.dumps(renamed.to_json()))
    folder = folder_of_answers(tmp_path, log_of(put_off(unnamed)))

    written = json.loads(
        printed_by_next(
            ranking_file, capsys, "--answers-folder", folder.as_posix(), "--json"
        )
    )

    assert [task["answer"]["work"] for task in written["put_off"]] == [unnamed]
