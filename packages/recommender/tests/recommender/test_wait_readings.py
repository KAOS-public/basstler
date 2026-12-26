"""
Tests of what the owner's sentences on what put off work waits for were read to mean.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.snoozed_work import (
    ReturnCondition,
    ReturnEvent,
    SnoozedWork,
    SnoozedWorks,
    WaitReading,
    WaitReadings,
)

from .ranked_work_builders import item_reference

# %% the answer and its reading

LIST_DAY = date(2030, 1, 21)
"""
The day the poster was put off.
"""

ANSWER = PageDocumentPath(
    collection=PageCollection.FEEDBACK, identifier="2030-01-21:poster:not_now"
)
"""
The answer that put it off.
"""

MENU_MERGED = ReturnCondition(
    event=ReturnEvent.MERGED, work=item_reference("menu"), pull_request_number=7
)
"""
What the sentence was read to mean.
"""


def put_off_as_read(
    folder: Path, *, read_sentence: str, returns_after: ReturnCondition | None
) -> SnoozedWork:
    """
    :param folder: An empty private folder.
    :param read_sentence: The sentence that was read.
    :param returns_after: What it was read to mean.
    :return: The poster, put off until the menu is there, as the day's list knows it.
    """
    SnoozedWorks(
        works=(
            SnoozedWork(
                work=item_reference("poster"),
                until=None,
                reason="",
                waits_for="the menu is there",
                put_off_on=LIST_DAY,
                page_answer=ANSWER,
            ),
        )
    ).write_to(folder=folder)
    WaitReadings(
        readings=(
            WaitReading(
                page_answer=ANSWER, sentence=read_sentence, returns_after=returns_after
            ),
        )
    ).write_to(folder=folder)
    [put_off] = OwnerKnowledge.read_from(folder=folder).snoozed.works
    return put_off


# %% what it does


@pytest.mark.parametrize(
    ("read_sentence", "returns_after"),
    [("the menu is there", MENU_MERGED), ("the menu is printed", None)],
    ids=["the sentence that was read", "a sentence written since"],
)
def test_a_reading_holds_for_the_sentence_that_was_read(
    tmp_path: Path, read_sentence: str, returns_after: ReturnCondition | None
) -> None:
    """
    Collecting the answers again writes the sentence anew, and its reading stays.
    """
    put_off = put_off_as_read(
        tmp_path, read_sentence=read_sentence, returns_after=MENU_MERGED
    )

    assert put_off.returns_after == returns_after


def test_a_sentence_that_describes_a_rule_leaves_the_return_to_that_rule(
    tmp_path: Path,
) -> None:
    """
    The work is not held by the answer, and nobody is asked what it waits for.
    """
    put_off = put_off_as_read(
        tmp_path, read_sentence="the menu is there", returns_after=None
    )

    assert not put_off.holds_on(day=LIST_DAY)
