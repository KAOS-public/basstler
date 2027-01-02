"""
Tests for basstler.recommender.work_answer: the log of answers other programs write too,
and which work it puts off.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from basstler.github.pull_request_source import RepositoryListing
from basstler.github.repository import Repository
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.plan.dependencies import ItemReference
from basstler.recommender.day_refill import DayRefill
from basstler.recommender.exceptions import (
    AnswerLogUnreadable,
    MalformedWorkName,
    UnknownWork,
)
from basstler.recommender.listed_work import ListedWork
from basstler.recommender.locations import RecommenderPackageLocation
from basstler.recommender.ranking_origin import (
    RankedRepository,
    RankingOrigin,
    UnreadWork,
)
from basstler.recommender.work_answer import (
    AnswerLog,
    PutOff,
    PutOffUntilDay,
    PutOffUntilOver,
    TakenBack,
    WorkAnswer,
)
from basstler.recommender.work_name import KnownNames, WorkName
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% helpers


def noon(*, day: int) -> datetime:
    """
    :param day: A day of March 2030.
    :return: Its noon.
    """
    return datetime(2030, 3, day, 12, tzinfo=UTC)


def put_off(work: str, *, until: int, said_on: int = 1) -> PutOffUntilDay:
    """
    :param work: The name of some work.
    :param until: The day of March 2030 whose noon it is back at.
    :param said_on: The day of March 2030 this was said.
    :return: The answer.
    """
    return PutOffUntilDay(
        answer_id=uuid4(),
        work=work,
        answered_at=noon(day=said_on),
        back_at=noon(day=until),
    )


def put_off_until_over(work: str, awaited_work: str) -> PutOffUntilOver:
    """
    :param work: The name of some work.
    :param awaited_work: The name of the work it waits for.
    :return: The answer.
    """
    return PutOffUntilOver(
        answer_id=uuid4(),
        work=work,
        answered_at=noon(day=1),
        awaited_work=awaited_work,
    )


def taking_back(answer: PutOff) -> TakenBack:
    """
    :param answer: An earlier answer.
    :return: The answer taking it back.
    """
    return TakenBack(
        answer_id=uuid4(),
        work=answer.work,
        answered_at=noon(day=2),
        taken_back_id=answer.answer_id,
    )


def log_of(*answers: WorkAnswer) -> AnswerLog:
    """
    :param answers: Some answers, in the order they were added.
    :return: Their log.
    """
    return replace(AnswerLog.empty(), answers=answers)


def listed_work(*names: str, unread: tuple[UnreadWork, ...] = ()) -> ListedWork:
    """
    :param names: The name of each unfinished work.
    :param unread: What could not be read.
    :return: What a ranking of acme/widgets knows.
    """
    return ListedWork(
        unfinished=frozenset(WorkName().read(value=name) for name in names),
        origin=RankingOrigin(
            account_id=None,
            basstler_version="9.9.9",
            repositories=(
                RankedRepository(
                    repository="acme/widgets",
                    visibility=RepositoryVisibility.PUBLIC,
                    plan_ids=("faster",),
                ),
            ),
            unread=unread,
        ),
    )


def without_listing(listing: RepositoryListing) -> ListedWork:
    """
    :param listing: What of acme/widgets was not read whole.
    :return: What a ranking of it knows that holds no unfinished work.
    """
    return listed_work(
        unread=(
            UnreadWork(
                repository="acme/widgets",
                plan_id=None,
                reason="GitHub did not answer",
                listing=listing,
            ),
        )
    )


def names_put_off(
    log: AnswerLog, *, day: int = 3, listed: ListedWork | None = None
) -> list[str]:
    """
    :param log: A log.
    :param day: The day of March 2030 whose noon it is.
    :param listed: What the ranking knows.
    :return: The name of each work put off then.
    """
    holding = log.put_offs_holding(now=noon(day=day), listed=listed or listed_work())
    return [WorkName().write(owned=work) for work in holding]


# %% the shape other programs write


@pytest.fixture
def first_release_log() -> AnswerLog:
    """
    The log as the first release with one writes it.
    """
    return AnswerLog.from_file(path=DatasetLocation.ANSWER_LOG_VERSION_1.value)


def test_a_log_is_written_as_it_was_read(first_release_log: AnswerLog):
    """
    Nothing is lost, zones included, when an answer is added to another program's log.
    """
    written = TextFile(path=DatasetLocation.ANSWER_LOG_VERSION_1.value).read()

    assert first_release_log.to_json() == json.loads(written)


def test_the_first_release_s_log_holds_every_kind_of_answer(
    first_release_log: AnswerLog,
):
    """
    A kind added later gets a sample of its own.
    """
    assert [type(answer) for answer in first_release_log.answers] == [
        PutOffUntilDay,
        PutOffUntilOver,
        TakenBack,
    ]


def test_the_stored_schema_of_a_log_is_the_model_s():
    """
    Write the model's schema to the file again when a kind of answer was added.
    """
    stored = TextFile(path=RecommenderPackageLocation.ANSWER_LOG_SCHEMA.value).read()

    assert json.loads(stored) == AnswerLog.json_schema()


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b'{"schema_version": 1, "answers": [',
        b"\xff\xfe",
        b"[]",
        b"{}",
        b'{"answers": []}',
        b'{"schema_version": 2, "answers": []}',
        b'{"schema_version": 1.0, "answers": []}',
        b'{"schema_version": true, "answers": []}',
        b'{"schema_version": 1, "answers": [], "later": 1}',
        b'{"schema_version": 1, "answers": [{"kind": "of_a_later_release"}]}',
    ],
    ids=[
        "empty",
        "cut short",
        "no text",
        "a list",
        "another program's",
        "no version",
        "a newer version",
        "a version with a fraction",
        "a version that is no number",
        "a key it does not know",
        "a kind it does not know",
    ],
)
def test_a_file_that_is_no_log_is_refused_and_left_as_it_is(
    content: bytes, tmp_path: Path
):
    """
    It is never taken for an empty log, which the next answer would replace it by.
    """
    path = tmp_path / "answers.json"
    path.write_bytes(content)

    with pytest.raises(AnswerLogUnreadable) as refused:
        AnswerLog.from_file(path=path)

    assert refused.value.path == path
    assert path.read_bytes() == content


@pytest.mark.parametrize(
    ("field_name", "value"),
    [
        ("answered_at", "2030-03-04T08:15:00"),
        ("back_at", "2030-03-06"),
        ("work", "the big one"),
        ("work", 12),
    ],
    ids=["no zone", "a bare day", "a sentence", "a number"],
)
def test_an_answer_that_leaves_something_to_guess_is_refused(
    field_name: str, value: object, tmp_path: Path
):
    """
    Each value in place of a good one.
    """
    written = log_of(put_off("acme/widgets#1", until=5)).to_json()
    written["answers"][0][field_name] = value
    path = tmp_path / "answers.json"
    TextFile(path=path).write(text=json.dumps(written))

    with pytest.raises(AnswerLogUnreadable):
        AnswerLog.from_file(path=path)


# %% the name of some work


@pytest.mark.parametrize(
    "name",
    [
        "acme/widgets:faster/cache",
        "acme/widgets#12",
        "acme/widgets:faster/person/cache-reads",
        "acme/widgets:faster/person/cache:reads",
        "acme/widgets:faster/cache#2",
    ],
)
def test_a_work_s_name_is_written_as_it_was_read(name: str):
    """
    A plan item's and an issue's, and an item's without an id, which its branch names.
    """
    assert WorkName().write(owned=WorkName().read(value=name)) == name


@pytest.mark.parametrize(
    "name",
    [
        "",
        "cache",
        "faster/cache",
        "acme/widgets",
        "acme/widgets:faster",
        "acme/widgets:faster/*",
        "acme/widgets:/cache",
        "acme/widgets#",
        "acme/widgets#twelve",
        "acme/more/widgets#12",
        "acme/more/widgets:faster/cache",
        "widgets#12",
    ],
)
def test_a_text_that_names_no_single_work_is_refused(name: str):
    """
    A whole plan, a repository and a name without its repository among them.
    """
    with pytest.raises(MalformedWorkName) as refused:
        WorkName().read(value=name)

    assert refused.value.text == name


def test_a_ranking_s_item_without_an_id_is_known_by_its_branch():
    """
    Its branch's name holds the separators of a work's name.
    """
    name = "acme/widgets:faster/person/cache-reads"
    refill = DayRefill(rules=None, stacked_work=(), unfinished_work=(name,))

    listed = ListedWork.from_ranking(refill=refill, origin=listed_work().origin)

    assert listed.unfinished == {
        ItemReference(
            notes_repository=Repository.parse(text="acme/widgets"),
            plan_id="faster",
            item_identifier="person/cache-reads",
        )
    }


# %% names a person types


@pytest.mark.parametrize(
    ("typed", "closest"),
    [
        (
            "acme/widgets:faster/cache",
            ("acme/widgets:faster/cache-lookup", "acme/widgets#12"),
        ),
        ("cache-lookup", ("acme/widgets:faster/cache-lookup",)),
        ("12", ("acme/widgets#12",)),
        ("nothing of the kind", ()),
    ],
)
def test_a_name_nobody_knows_is_refused_with_the_closest_ones(
    typed: str, closest: tuple[str, ...]
):
    """
    A part of a name is never taken for the whole.
    """
    known = KnownNames(names=("acme/widgets:faster/cache-lookup", "acme/widgets#12"))

    with pytest.raises(UnknownWork) as refused:
        known.find(name=typed)

    assert refused.value.closest_names == closest


# %% which work is put off


def test_work_put_off_until_a_day_is_back_at_its_start():
    """
    In the person's zone, which is not that of the computer reading it.
    """
    zone = timezone(timedelta(hours=9))
    start_of_day = datetime(2030, 3, 5, tzinfo=zone)
    answer = PutOffUntilDay(
        answer_id=uuid4(),
        work="acme/widgets#1",
        answered_at=noon(day=1),
        back_at=start_of_day,
    )
    just_before = (start_of_day - timedelta(seconds=1)).astimezone(UTC)

    assert answer.holds(now=just_before, listed=listed_work())
    assert not answer.holds(now=start_of_day.astimezone(UTC), listed=listed_work())
    assert answer.end == "2030-03-05"


def test_the_latest_answer_about_some_work_decides():
    """
    By when it was given, as another program may add them in any order.
    """
    later = put_off("acme/widgets#1", until=3, said_on=2)
    earlier = put_off("acme/widgets#1", until=9, said_on=1)

    assert names_put_off(log_of(later, earlier), day=2) == ["acme/widgets#1"]
    assert names_put_off(log_of(later, earlier), day=4) == []


def test_taking_back_an_answer_leaves_the_one_before_it():
    """
    The first was never taken back, so it holds again.
    """
    first = put_off("acme/widgets#1", until=5, said_on=1)
    second = put_off("acme/widgets#1", until=9, said_on=2)
    log = log_of(first, second, taking_back(second))

    assert names_put_off(log, day=4) == ["acme/widgets#1"]
    assert names_put_off(log, day=6) == []
    assert names_put_off(log_of(*log.answers, taking_back(first)), day=4) == []


def test_taking_back_every_put_off_of_some_work_leaves_none_of_it():
    """
    Other work stays put off.
    """
    other = put_off("acme/widgets#13", until=6)
    log = log_of(
        put_off("acme/widgets#12", until=9, said_on=1),
        other,
        put_off("acme/widgets#12", until=8, said_on=2),
    )

    taken_back = log.taking_back_put_offs_of(
        work=WorkName.work_named(text="acme/widgets#12")
    )

    assert log_of(*log.answers, *taken_back).put_offs_not_taken_back == (other,)


def test_taking_back_an_answer_the_log_does_not_hold_changes_nothing():
    """
    Another program may have kept the two in different logs.
    """
    log = log_of(
        put_off("acme/widgets#1", until=5),
        taking_back(put_off("acme/widgets#1", until=5)),
    )

    assert names_put_off(log) == ["acme/widgets#1"]


@pytest.mark.parametrize(
    ("awaited", "listed", "is_put_off"),
    [
        ("acme/widgets:faster/cache", listed_work("acme/widgets:faster/cache"), True),
        ("acme/widgets:faster/cache", listed_work("Acme/Widgets:faster/cache"), True),
        ("acme/widgets:faster/cache", listed_work("acme/widgets:faster/sort"), False),
        ("acme/widgets#7", listed_work("acme/widgets#7"), True),
        ("acme/widgets#7", listed_work(), False),
        ("acme/private#7", listed_work(), True),
        (
            "acme/widgets:faster/cache",
            listed_work(
                unread=(
                    UnreadWork(
                        repository="acme/widgets",
                        plan_id="faster",
                        reason="it is not valid",
                    ),
                )
            ),
            True,
        ),
        (
            "acme/widgets#7",
            listed_work(
                unread=(
                    UnreadWork(
                        repository="acme/widgets",
                        plan_id=None,
                        reason="GitHub did not answer",
                    ),
                )
            ),
            True,
        ),
        ("acme/widgets#7", without_listing(RepositoryListing.ISSUES), True),
        ("acme/widgets#7", without_listing(RepositoryListing.PULL_REQUESTS), True),
        ("acme/widgets#7", without_listing(RepositoryListing.REVIEW_THREADS), False),
        (
            "acme/widgets#7",
            without_listing(RepositoryListing.UPSTREAM_PULL_REQUESTS),
            False,
        ),
    ],
    ids=[
        "an unfinished item",
        "in other letter case",
        "a finished item",
        "an open issue",
        "a closed issue",
        "a repository not ranked",
        "a plan not read",
        "nobody knows what of the repository was not read",
        "issues not read",
        "pull requests not read",
        "some review threads not read",
        "an upstream not read",
    ],
)
def test_work_waits_until_the_awaited_work_is_known_to_be_over(
    awaited: str, listed: ListedWork, is_put_off: bool
):
    """
    Work that was not read may still be open, so nothing comes back for it.
    """
    log = log_of(put_off_until_over("acme/widgets#1", awaited))

    assert names_put_off(log, listed=listed) == (["acme/widgets#1"] * is_put_off)


def test_the_sample_puts_off_one_work(first_release_log: AnswerLog):
    """
    The answer about the other was taken back.
    """
    [(work, answer)] = first_release_log.standing_put_offs.items()

    assert WorkName().write(owned=work) == "acme/parts#12"
    assert answer.answer_id == UUID("6f1d2c1e-3a44-4f0e-9d61-0c8f6b1d7a02")
    assert answer.end == "acme/widgets:faster-widgets/sort-widgets is over"
