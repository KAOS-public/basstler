"""
Tests for how long the short texts written for a piece of work may be.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from basstler.recommender.exceptions import ShortTextOverLimit
from basstler.recommender.short_texts import FoldedTaskLimits, ShortText, ShortTexts

from basstler_testing.constants.paths import DailyListDataset


@pytest.fixture
def texts() -> ShortTexts:
    """
    The dataset's short texts.
    """
    return ShortTexts.read_from(folder=DailyListDataset.PRIVATE_FOLDER.value)


@pytest.fixture
def chapter(texts: ShortTexts) -> ShortText:
    """
    The one written for the evaluation chapter.
    """
    [written] = texts.texts
    return written


def with_words(written: ShortText, title: int, reason: int) -> ShortTexts:
    """
    :param written: A short text.
    :param title: How many words its title gets.
    :param reason: How many its reason gets.
    :return: The file holding it.
    """
    changed = replace(
        written,
        title=" ".join(["bread"] * title),
        reason=" ".join(["soup"] * reason),
    )
    return ShortTexts(texts=(changed,))


# %% how long one may be


def test_a_text_as_long_as_the_limits_allow_is_read(chapter: ShortText, tmp_path: Path):
    """
    Eight words of reason, and as many of title as are left beside them.
    """
    limits = FoldedTaskLimits()
    written = with_words(
        chapter,
        title=limits.most_written_words - limits.most_reason_words,
        reason=limits.most_reason_words,
    )
    written.write_to(folder=tmp_path)
    assert ShortTexts.read_from(folder=tmp_path) == written


def test_a_reason_over_its_limit_is_refused(chapter: ShortText, tmp_path: Path):
    """
    Naming the work and the reason.
    """
    limits = FoldedTaskLimits()
    written = with_words(chapter, title=1, reason=limits.most_reason_words + 1)
    written.write_to(folder=tmp_path)
    with pytest.raises(ShortTextOverLimit) as refused:
        ShortTexts.read_from(folder=tmp_path)

    [too_long] = written.texts
    assert refused.value == ShortTextOverLimit(
        work_name=chapter.written_name,
        text=too_long.reason,
        most_words=limits.most_reason_words,
    )


def test_a_title_and_reason_over_their_limit_are_refused(
    chapter: ShortText, tmp_path: Path
):
    """
    Though the reason alone is short enough.
    """
    limits = FoldedTaskLimits()
    written = with_words(chapter, title=limits.most_written_words, reason=1)
    written.write_to(folder=tmp_path)
    with pytest.raises(ShortTextOverLimit) as refused:
        ShortTexts.read_from(folder=tmp_path)

    assert refused.value.most_words == limits.most_written_words
