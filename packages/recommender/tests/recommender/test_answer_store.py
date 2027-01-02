"""
Tests for basstler.recommender.answer_store: the file of answers several programs add
to.
"""

from __future__ import annotations

import stat
import sys
from datetime import UTC, datetime, timedelta
from multiprocessing import get_context
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from basstler.environment import UserDirectoryVariable
from basstler.recommender.answer_store import AnswerStore
from basstler.recommender.exceptions import AnswerLogUnreadable
from basstler.recommender.work_answer import AnswerLog, PutOffUntilDay
from basstler.text_file import TextFile

# %% helpers


def put_off(answer_id: UUID) -> PutOffUntilDay:
    """
    :param answer_id: The id of the answer.
    :return: An answer putting some work off for a day.
    """
    now = datetime.now(UTC)
    return PutOffUntilDay(
        answer_id=answer_id,
        work="acme/widgets#12",
        answered_at=now,
        back_at=now + timedelta(days=1),
    )


def add_one_by_one(folder: Path, answer_ids: tuple[UUID, ...]) -> None:
    """
    :param folder: The folder of a store.
    :param answer_ids: The ids of the answers to add to it, each on its own.
    """
    for answer_id in answer_ids:
        AnswerStore(folder=folder).add(answers=(put_off(answer_id),))


@pytest.fixture
def store(tmp_path: Path) -> AnswerStore:
    """
    A store whose folder does not exist yet.
    """
    return AnswerStore(folder=tmp_path / "answers" / "mine")


# %% the store


def test_a_store_without_a_file_holds_no_answers_and_writes_nothing(store: AnswerStore):
    """
    Reading is no reason to make a folder.
    """
    assert store.read() == AnswerLog.empty()
    assert not store.folder.exists()


def test_an_answer_is_kept_after_those_the_file_holds(store: AnswerStore):
    """
    In the order they were added, unchanged.
    """
    first, second = put_off(uuid4()), put_off(uuid4())

    store.add(answers=(first,))
    store.add(answers=(second,))

    assert store.read().answers == (first, second)


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows keeps no such permissions of a file"
)
def test_nobody_but_their_owner_may_read_the_answers(store: AnswerStore):
    """
    Not even the names of the files in a folder the store made.
    """
    store.add(answers=(put_off(uuid4()),))

    assert stat.S_IMODE(store.folder.stat().st_mode) == stat.S_IRWXU
    assert stat.S_IMODE(store.log_path.stat().st_mode) == stat.S_IRUSR | stat.S_IWUSR


def test_programs_adding_at_once_lose_no_answer(store: AnswerStore):
    """
    Each reads the file again once it is its turn.
    """
    shares = [tuple(uuid4() for _ in range(15)) for _ in range(4)]
    processes = [
        get_context("spawn").Process(target=add_one_by_one, args=(store.folder, share))
        for share in shares
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join()

    assert [process.exitcode for process in processes] == [0, 0, 0, 0]
    kept = [answer.answer_id for answer in store.read().answers]
    assert len(kept) == 60
    assert set(kept) == {answer_id for share in shares for answer_id in share}


@pytest.mark.parametrize("text", ["", '{"schema_version": 1, "answ', "[]"])
def test_a_file_that_is_no_log_is_never_written_over(store: AnswerStore, text: str):
    """
    A new answer is refused rather than starting the log anew.
    """
    store.folder.mkdir(parents=True)
    TextFile(path=store.log_path).write(text=text)

    with pytest.raises(AnswerLogUnreadable) as refused:
        store.add(answers=(put_off(uuid4()),))

    assert refused.value.path == store.log_path
    assert TextFile(path=store.log_path).read() == text


def test_a_person_s_store_lies_in_their_configuration_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Which a checkout of a project usually does not hold.
    """
    monkeypatch.setenv(
        UserDirectoryVariable.CONFIGURATION_HOME.variable, (tmp_path / "own").as_posix()
    )

    store = AnswerStore.from_current_user()

    assert store.log_path.relative_to(tmp_path / "own").as_posix() == (
        "basstler/recommender/answers.json"
    )
