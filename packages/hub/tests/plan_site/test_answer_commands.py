"""
Tests for basstler.plan_site.answer_commands: ``basstler recommender put-off`` and
``undo``, and ``next``, which reads what they keep.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from cyclopts.exceptions import CycloptsError

from basstler.environment import UserDirectoryVariable
from basstler.git.commands import GitCommandRunner
from basstler.git_subcommand import GitSubcommand
from basstler.plan_site.__main__ import SiteFile
from basstler.plan_site.answer_commands import recommender_app
from basstler.plan_site.exceptions import AnswerFolderRefused
from basstler.plan_site.recommendations import Recommendations
from basstler.recommender.answer_store import AnswerStore
from basstler.recommender.exceptions import (
    AnswerLogUnreadable,
    EndNotAhead,
    NotPutOff,
    UnknownWork,
)
from basstler.recommender.work_answer import PutOffUntilDay, PutOffUntilOver
from basstler.recommender.work_name import WorkName
from basstler.text_file import TextFile

from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .test_answered_day import work_named
from .test_recommendations import item_identifiers, ranking_of_new_items

# %% running the commands


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AnswerStore:
    """
    The store the commands use when no folder is named.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, (tmp_path / "own").as_posix()
    )
    return AnswerStore.from_current_user()


@pytest.fixture
def ranking_option(
    tmp_path: Path, store: AnswerStore, pull_request_source: RecordedPullRequestSource
) -> tuple[str, str]:
    """
    The option naming a ranking whose diverse day holds the items ``third``, ``first``
    and ``fifth``, in this order.
    """
    ranking_of_new_items(tmp_path, pull_request_source)
    path = tmp_path / "site" / SiteFile.RECOMMENDATIONS
    return ("--ranking", path.as_posix())


def run(*arguments: str) -> None:
    """
    :param arguments: What follows ``basstler recommender``.
    """
    recommender_app(
        arguments,
        exit_on_error=False,
        print_error=False,
        result_action="return_value",
    )


def next_week() -> date:
    """
    :return: A day ahead of every read of a test.
    """
    return datetime.now().astimezone().date() + timedelta(days=7)


# %% putting off


def test_work_is_put_off_until_the_start_of_a_day(
    ranking_option: tuple[str, str],
    store: AnswerStore,
    capsys: pytest.CaptureFixture[str],
):
    """
    Of this computer's zone, and the command says so.
    """
    day = next_week()

    run("put-off", work_named("first"), "--until", f"{day}", *ranking_option)

    printed = capsys.readouterr().out
    (answer,) = store.read().answers
    assert isinstance(answer, PutOffUntilDay)
    assert answer.back_at == datetime.combine(day, time()).astimezone()
    assert printed == f"Put off until {day}: {work_named('first')}\n"


def test_work_is_put_off_until_other_work_is_over(
    ranking_option: tuple[str, str],
    store: AnswerStore,
    capsys: pytest.CaptureFixture[str],
):
    """
    The other work is named, and need not be on the day.
    """
    awaited = work_named("fourth")

    run("put-off", work_named("first"), "--until-over", awaited, *ranking_option)

    printed = capsys.readouterr().out
    (answer,) = store.read().answers
    assert isinstance(answer, PutOffUntilOver)
    assert f"{answer.awaited_work.text}" == awaited
    assert printed == f"Put off until {awaited} is over: {work_named('first')}\n"


@pytest.mark.parametrize(
    "arguments",
    [
        ("firts", "--until", "2999-01-01"),
        (work_named("first"), "--until-over", "fourht"),
    ],
    ids=["the work put off", "the work awaited"],
)
def test_work_the_list_does_not_know_is_refused(
    arguments: tuple[str, ...], ranking_option: tuple[str, str], store: AnswerStore
):
    """
    And nothing is kept.
    """
    with pytest.raises(UnknownWork):
        run("put-off", *arguments, *ranking_option)

    assert not store.log_path.exists()


@pytest.mark.parametrize(
    "end",
    [
        ("--until", f"{datetime.now().astimezone().date()}"),
        ("--until", f"{date.min}"),
        ("--until", f"{date.max}"),
        ("--until-over", work_named("first")),
    ],
    ids=["today", "the first day there is", "the last day there is", "itself"],
)
def test_an_end_that_is_not_ahead_is_refused(
    end: tuple[str, str], ranking_option: tuple[str, str], store: AnswerStore
):
    """
    The work would be back at once, or never.
    """
    with pytest.raises(EndNotAhead):
        run("put-off", work_named("first"), *end, *ranking_option)

    assert not store.log_path.exists()


@pytest.mark.parametrize(
    "ends",
    [(), ("--until", "2999-01-01", "--until-over", work_named("fourth"))],
    ids=["none", "both"],
)
def test_exactly_one_end_is_given(
    ends: tuple[str, ...], ranking_option: tuple[str, str], store: AnswerStore
):
    """
    Nothing is guessed.
    """
    with pytest.raises(CycloptsError):
        run("put-off", work_named("first"), *ends, *ranking_option)

    assert not store.log_path.exists()


def test_an_item_without_an_id_is_put_off_by_the_name_of_its_branch(
    ranking_option: tuple[str, str], store: AnswerStore
):
    """
    Which holds the separators of a work's name.
    """
    unnamed = work_named("person/cache:reads")
    path = Path(ranking_option[1])
    ranking = Recommendations.from_file(path=path)
    known = (*ranking.refill.unfinished_work, unnamed)
    renamed = replace(ranking, refill=replace(ranking.refill, unfinished_work=known))
    TextFile(path=path).write(text=json.dumps(renamed.to_json()))

    run("put-off", unnamed, "--until", f"{next_week()}", *ranking_option)
    run("undo", unnamed)

    assert [WorkName().write(owned=answer.work) for answer in store.read().answers] == [
        unnamed,
        unnamed,
    ]


# %% the folder


def test_answers_are_kept_in_the_folder_named(
    ranking_option: tuple[str, str],
    store: AnswerStore,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    """
    And in no other.

    Every command names it with the same option.
    """
    folder = tmp_path / "elsewhere"
    options = ("--until", f"{next_week()}", "--answers-folder", folder.as_posix())

    run("put-off", work_named("first"), *options, *ranking_option)
    run("next", "--answers-folder", folder.as_posix(), *ranking_option)
    last_line = capsys.readouterr().out.splitlines()[-1]
    run("undo", work_named("first"), "--answers-folder", folder.as_posix())

    assert last_line == f"Put off until {next_week()}: FIRST (owner/notes)"
    assert len(AnswerStore(folder=folder).read().answers) == 2
    assert not store.log_path.exists()


def test_a_folder_others_may_read_is_refused_before_anything_is_written(
    ranking_option: tuple[str, str], tmp_path: Path
):
    """
    Here a checkout of which nobody can say who reads it.
    """
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    GitCommandRunner(working_directory=checkout).run(GitSubcommand.INITIALIZE)
    folder = checkout / "answers"
    options = ("--until", f"{next_week()}", "--answers-folder", folder.as_posix())

    with pytest.raises(AnswerFolderRefused):
        run("put-off", work_named("first"), *options, *ranking_option)

    assert not folder.exists()


def test_a_log_that_leads_into_a_checkout_is_refused_and_left_as_it_is(
    ranking_option: tuple[str, str], store: AnswerStore, tmp_path: Path
):
    """
    The folder itself lies outside any.
    """
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    GitCommandRunner(working_directory=checkout).run(GitSubcommand.INITIALIZE)
    store.folder.mkdir(parents=True)
    store.log_path.symlink_to(checkout / "answers.json")

    with pytest.raises(AnswerFolderRefused) as refused:
        run(
            "put-off", work_named("first"), "--until", f"{next_week()}", *ranking_option
        )

    assert refused.value.folder == checkout.resolve()
    assert not store.log_path.exists()


# %% undoing


def test_undoing_brings_back_work_put_off_more_than_once(
    ranking_option: tuple[str, str],
    store: AnswerStore,
    capsys: pytest.CaptureFixture[str],
):
    """
    The earlier answers stay in the log.
    """
    for days in (0, 1):
        until = f"{next_week() + timedelta(days=days)}"
        run("put-off", work_named("first"), "--until", until, *ranking_option)
    given = store.read().answers
    capsys.readouterr()

    run("undo", work_named("first"))

    log = store.read()
    assert log.standing_put_offs == {}
    assert log.answers[:2] == given
    assert capsys.readouterr().out == f"Back on the list: {work_named('first')}\n"


def test_work_that_is_not_put_off_cannot_be_undone(
    ranking_option: tuple[str, str], store: AnswerStore
):
    """
    The refusal names the work put off by a name like it.
    """
    until = ("--until", f"{next_week()}")
    run("put-off", work_named("first"), *until, *ranking_option)

    with pytest.raises(NotPutOff) as refused:
        run("undo", "first")

    assert refused.value.closest_names == (work_named("first"),)
    assert len(store.read().answers) == 1


# %% who reads the answers


def test_the_next_tasks_leave_out_what_was_put_off_until_it_is_undone(
    ranking_option: tuple[str, str], capsys: pytest.CaptureFixture[str]
):
    """
    Without naming the log, and the day is then printed as it was.
    """
    run("next", *ranking_option)
    before = capsys.readouterr().out

    run("put-off", work_named("first"), "--until", f"{next_week()}", *ranking_option)
    capsys.readouterr()
    run("next", *ranking_option)
    while_put_off = capsys.readouterr().out
    run("undo", work_named("first"))
    capsys.readouterr()
    run("next", *ranking_option)

    last_line = f"Put off until {next_week()}: FIRST (owner/notes)"
    assert while_put_off.splitlines()[-1] == last_line
    assert capsys.readouterr().out == before


def test_a_site_build_reads_no_answers(
    tmp_path: Path, store: AnswerStore, pull_request_source: RecordedPullRequestSource
):
    """
    Not even a log that ``next`` refuses changes what is published.
    """
    store.folder.mkdir(parents=True)
    TextFile(path=store.log_path).write(text="no log")

    ranking = ranking_of_new_items(tmp_path, pull_request_source)

    ranking_file = (tmp_path / "site" / SiteFile.RECOMMENDATIONS).as_posix()
    assert item_identifiers(ranking.diverse_day) == ["third", "first", "fifth"]
    with pytest.raises(AnswerLogUnreadable):
        run("next", "--ranking", ranking_file)
