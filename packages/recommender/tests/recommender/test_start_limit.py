"""
Tests for basstler.recommender.start_limit: the past played again under a rule that lets
new work begin only when there is room.
"""

from __future__ import annotations

from datetime import timedelta

from basstler.recommender.start_limit import ReplayedPast, StartLimit

from .work_past_builders import past, piece


def test_without_a_limit_everything_happens_as_it_did():
    """
    One hundred places are more than the two pieces need.
    """
    work = past(
        piece(name="first", written=0, started=1, ended=4),
        piece(name="second", written=1, started=2),
    )
    assert StartLimit(most_open=100).replay(past=work) == ReplayedPast(
        half_finished_count=1,
        finished_count=1,
        closed_count=0,
        never_begun_count=0,
    )


def test_a_piece_waits_for_room_and_then_takes_as_long_as_it_did():
    """
    The second piece took three days, so begun on day four it is done on day seven.
    """
    pieces = (
        piece(name="first", written=0, started=1, ended=4),
        piece(name="second", written=1, started=2, ended=5),
    )
    limit = StartLimit(most_open=1)
    in_time = limit.replay(past=past(*pieces, looked=8))
    too_late = limit.replay(past=past(*pieces, looked=6))
    assert (in_time.finished_count, in_time.half_finished_count) == (2, 0)
    assert (too_late.finished_count, too_late.half_finished_count) == (1, 1)


def test_work_that_never_ends_keeps_its_place():
    """
    The piece behind it never begins, though it was finished in the real past.
    """
    replayed = StartLimit(most_open=1).replay(
        past=past(
            piece(name="stuck", written=0, started=1),
            piece(name="behind", written=1, started=2, ended=3),
        )
    )
    assert (replayed.finished_count, replayed.never_begun_count) == (0, 1)


def test_closing_stuck_work_with_a_verdict_makes_room():
    """
    The stuck piece is closed on day 31, and the one behind it takes its place.
    """
    replayed = StartLimit(most_open=1, closed_after=timedelta(days=30)).replay(
        past=past(
            piece(name="stuck", written=0, started=1),
            piece(name="behind", written=1, started=2, ended=3),
        )
    )
    assert replayed == ReplayedPast(
        half_finished_count=0,
        finished_count=1,
        closed_count=1,
        never_begun_count=0,
    )


def test_work_underway_when_the_record_begins_is_never_held_back():
    """
    One new piece for each one that ended keeps their number for good.
    """
    work = past(
        piece(name="old", written=0, started=0, ended=5),
        piece(name="older", written=0, started=0),
        piece(name="new", written=1, started=1, ended=2),
    )
    limit = StartLimit.one_for_each_ended(past=work)
    assert limit.most_open == 2
    assert limit.replay(past=work) == ReplayedPast(
        half_finished_count=1,
        finished_count=2,
        closed_count=0,
        never_begun_count=0,
    )
