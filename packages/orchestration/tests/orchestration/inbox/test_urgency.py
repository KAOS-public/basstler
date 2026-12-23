"""
Tests for :mod:`basstler.orchestration.inbox.urgency`: the order questions are asked in.
"""

from __future__ import annotations

import dataclasses
from datetime import date

import pytest

from basstler.orchestration.inbox.board_rows import AnswerOption, ItemKind
from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.matter import Asked, Matter, MatterRow
from basstler.orchestration.inbox.row_reading import BoardHeading
from basstler.orchestration.inbox.urgency import UrgencyRule
from basstler.orchestration.inbox.work import WorkPiece

TODAY = date(2026, 12, 23)
"""
The day the order is made on.
"""

REVIEW = Matter(
    kind=ItemKind.REVIEW,
    title="Review the reader",
    asked=Asked(day=TODAY),
    changed_lines=250,
    held=frozenset({WorkPiece(address="reader", title="Review the reader")}),
)
"""
A review of ten minutes, asked today, that holds up only itself.
"""


def held_pieces(*, count: int) -> frozenset[WorkPiece]:
    """
    :param count: How many pieces of work to hold up.
    :return: That many different pieces.
    """
    return frozenset(
        WorkPiece(address=f"piece-{number}", title="A piece") for number in range(count)
    )


# %% what makes a matter urgent


def test_urgency_is_the_work_held_and_the_wait_over_the_time_an_answer_takes():
    """
    Twelve things, a week's wait and ten minutes give twelve times two over ten.
    """
    matter = dataclasses.replace(
        REVIEW, held=held_pieces(count=12), asked=Asked(day=date(2026, 12, 16))
    )

    assert UrgencyRule().urgency(matter=matter, today=TODAY) == pytest.approx(2.4)


@pytest.mark.parametrize(
    "more_urgent",
    [
        dataclasses.replace(REVIEW, held=held_pieces(count=2)),
        dataclasses.replace(REVIEW, asked=Asked(day=date(2026, 12, 22))),
        dataclasses.replace(REVIEW, changed_lines=249),
    ],
    ids=["holds more", "waits longer", "is shorter"],
)
def test_a_matter_that_differs_in_one_thing_alone_comes_first(more_urgent: Matter):
    """
    Each part of the rule decides the order when the others are equal.
    """
    assert UrgencyRule().ordered(matters=(REVIEW, more_urgent), today=TODAY) == (
        more_urgent,
        REVIEW,
    )


def test_a_question_takes_the_time_its_words_and_its_trial_take():
    """
    Four hundred words and a trial of five minutes take seven minutes.
    """
    question = Matter(
        kind=ItemKind.DECISION,
        title="word " * 100,
        note="word " * 200,
        rows=(
            MatterRow(
                board=BoardHeading(name="words", title="Words"),
                identifier="words",
                title="word " * 100,
                note="word " * 200,
                options=(AnswerOption(text="word " * 100),),
            ),
        ),
        trial_minutes=5,
    )

    assert UrgencyRule().minutes_to_answer(matter=question) == pytest.approx(7)


# %% a number that is missing


def test_a_review_of_unknown_length_takes_the_assumed_time():
    """
    A review whose size no board gives still has a place in the order.
    """
    review = dataclasses.replace(REVIEW, changed_lines=None)

    assert UrgencyRule(assumed_review_minutes=20).minutes_to_answer(
        matter=review
    ) == pytest.approx(20)


def test_a_matter_nothing_is_known_of_counts_as_new_and_holding_only_itself():
    """
    What is not known neither raises nor lowers a matter.
    """
    unknown = dataclasses.replace(REVIEW, asked=None, held=None)

    assert UrgencyRule().urgency(matter=unknown, today=TODAY) == pytest.approx(
        UrgencyRule().urgency(matter=REVIEW, today=TODAY)
    )


# %% the assumed reading speed


@pytest.mark.parametrize("changed_lines_per_minute", [10, 60])
def test_the_first_three_do_not_depend_on_the_assumed_reading_speed(
    sample_inbox: Inbox, changed_lines_per_minute: float
):
    """
    Reading reviews much slower or faster leaves the sample's first three as they are.
    """
    rule = UrgencyRule(changed_lines_per_minute=changed_lines_per_minute)

    ordered = rule.ordered(matters=sample_inbox.matters, today=TODAY)

    assert ordered[:3] == sample_inbox.matters[:3]
