"""
The page of a row: what its first screen says, and which parts it sets apart.
"""

from __future__ import annotations

import json

import pytest
from cut_description import CutDescription, Judgement
from measure import MeasuredRow
from page import PartsPage
from samples import PageSample

from basstler.text_file import TextFile

LONGEST_FIRST_SCREEN = 40
"""
How many words a person reads in ten seconds, at 240 a minute.
"""


@pytest.fixture
def page() -> PartsPage:
    """
    :return: The page of the cut that is built.
    """
    return PartsPage(
        description=CutDescription.from_file(path=PageSample.CUT),
        row=MeasuredRow.from_json(
            data=json.loads(TextFile(path=PageSample.PARTS).read())
        ),
    )


def test_the_first_screen_is_read_in_ten_seconds(page: PartsPage) -> None:
    """
    The header holds no more words than fit in that time.
    """
    assert len(page.first_screen_words()) <= LONGEST_FIRST_SCREEN


def test_the_reader_may_stop_after_the_last_part_in_use(page: PartsPage) -> None:
    """
    The parts nothing uses yet come after the one the description names.
    """
    used = [part.described.name for part in page.parts if part.is_used]
    assert used[-1] == page.description.stop_after


def test_a_part_without_judgement_takes_a_minute(page: PartsPage) -> None:
    """
    Its size does not matter, because nobody has to weigh it.
    """
    minutes = {
        part.measured.minutes
        for part in page.parts
        if part.measured.judgement is Judgement.NONE
    }
    assert minutes == {1}
