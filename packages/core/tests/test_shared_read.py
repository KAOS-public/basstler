"""
Tests for :mod:`basstler.shared_read`: one read, however many ask for its answer.
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Event

import pytest

from basstler.interruption import InterruptibleThreads
from basstler.shared_read import SharedRead

# %% reads to share

ANSWER_TIMEOUT_SECONDS = 10
"""
How long a test waits for an answer that must come.
"""


@dataclass(frozen=True, kw_only=True)
class RecordedRead(SharedRead[str]):
    """
    A read that records each time it is made and answers once it is released.
    """

    subject: str
    """
    What is read.
    """

    subjects_read: list[str] = field(default_factory=list, compare=False)
    """
    The subject of each read made.
    """

    release: Event = field(default_factory=Event, compare=False)
    """
    What the read waits for before it answers.
    """

    def read(self) -> str:
        self.subjects_read.append(self.subject)
        self.release.wait()
        return self.subject.upper()


@dataclass(frozen=True, kw_only=True)
class OtherRead(RecordedRead):
    """
    Another kind of read of the same subject.
    """


@dataclass(frozen=True, kw_only=True)
class RefusedRead(RecordedRead):
    """
    A read that fails.
    """

    def read(self) -> str:
        """
        :meth:`RecordedRead.read`, failing once it is released.
        """
        super().read()
        raise LookupError(self.subject)


@dataclass(frozen=True, kw_only=True)
class ReadOfARead(SharedRead[str]):
    """
    A read that asks for another one's answer.
    """

    inner: SharedRead[str]
    """
    The read it asks.
    """

    def read(self) -> str:
        return f"read {self.inner.answer()}"


@pytest.fixture(autouse=True)
def no_read_made_yet(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Start every test as a process that read nothing.
    """
    monkeypatch.setattr(SharedRead, "answers", {})


@pytest.fixture
def executor() -> Iterator[ThreadPoolExecutor]:
    """
    :return: The threads a test asks for answers on.
    """
    with ThreadPoolExecutor() as threads:
        yield threads


# %% one read for everyone


def test_everyone_asking_at_the_same_time_gets_one_read(executor: ThreadPoolExecutor):
    """
    Equal reads are one, also while the first is still being made.
    """
    subjects_read: list[str] = []
    release = Event()
    reads = [
        RecordedRead(subject="notes", subjects_read=subjects_read, release=release)
        for _ in range(3)
    ]

    answers = [executor.submit(read.answer) for read in reads]
    release.set()

    assert [answer.result(ANSWER_TIMEOUT_SECONDS) for answer in answers] == (
        ["NOTES"] * len(reads)
    )
    assert subjects_read == ["notes"]


def test_reads_of_different_things_are_made_side_by_side(executor: ThreadPoolExecutor):
    """
    One that hangs keeps no other from answering, of another subject or kind.
    """
    hanging = RecordedRead(subject="notes")
    hanging_answer = executor.submit(hanging.answer)
    others = [RecordedRead(subject="site"), OtherRead(subject="notes")]
    for other in others:
        other.release.set()

    answers = [
        executor.submit(other.answer).result(ANSWER_TIMEOUT_SECONDS) for other in others
    ]

    assert answers == ["SITE", "NOTES"]
    assert not hanging_answer.done()
    hanging.release.set()


def test_everyone_asking_gets_the_error_of_one_read():
    """
    A read that failed is not made again.
    """
    refused = RefusedRead(subject="notes")
    refused.release.set()

    for _ in range(2):
        with pytest.raises(LookupError, match="notes"):
            refused.answer()

    assert refused.subjects_read == ["notes"]


def test_a_read_can_ask_for_another_one(executor: ThreadPoolExecutor):
    """
    Neither waits for the other's lock.
    """
    inner = RecordedRead(subject="notes")
    inner.release.set()

    answer = executor.submit(ReadOfARead(inner=inner).answer)

    assert answer.result(ANSWER_TIMEOUT_SECONDS) == "read NOTES"


def test_an_interrupted_process_tells_the_read_it_waits_for(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The read runs on a thread, which the interruption does not reach.
    """
    interrupted = Event()
    monkeypatch.setattr(InterruptibleThreads, "interrupted", interrupted)

    def interrupt(answer: Future[str]) -> str:
        """
        Interrupt the wait for *answer*.
        """
        raise KeyboardInterrupt

    monkeypatch.setattr(Future, "result", interrupt)
    read = RecordedRead(subject="notes")
    read.release.set()

    with pytest.raises(KeyboardInterrupt):
        read.answer()

    assert interrupted.is_set()
