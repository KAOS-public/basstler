"""
Covers which work is chosen to start, and what is said of the rest.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.plan.collision_forecast.change_forecast import (
    ChangeForecast,
    WorkDescription,
)
from basstler.plan.collision_forecast.start_set import StartSetChooser

MODEL = PurePosixPath("plan/model.py")
PAGE = PurePosixPath("site/page.py")
HOOK = PurePosixPath("hooks/start.sh")


def certain_change(*paths: PurePosixPath, label: str) -> ChangeForecast:
    """
    :param paths: Files.
    :param label: How the work is named.
    :return: The forecast of work that changes exactly those files.
    """
    return ChangeForecast(
        work=WorkDescription(label=label, plan_identifier="plan", text=""),
        likelihoods=dict.fromkeys(paths, 1.0),
    )


def test_the_risk_joins_the_risks_of_the_shared_files():
    """
    Two even chances of meeting make three in four; a file of one side adds none.
    """
    first = ChangeForecast(
        work=WorkDescription(label="first", plan_identifier="plan", text=""),
        likelihoods={MODEL: 0.5, PAGE: 1.0, HOOK: 1.0},
    )
    second = ChangeForecast(
        work=WorkDescription(label="second", plan_identifier="plan", text=""),
        likelihoods={MODEL: 1.0, PAGE: 0.5},
    )

    assert first.collision_risk(other=second) == pytest.approx(0.75)


def test_the_most_work_is_chosen_even_without_the_most_wanted():
    """
    Two items that fit together win over one that blocks both.
    """
    wide = certain_change(MODEL, PAGE, label="wide")
    model = certain_change(MODEL, label="model")
    page = certain_change(PAGE, label="page")

    start_set = StartSetChooser().choose(
        candidates=[wide, model, page], running=[], count=5
    )

    assert start_set.chosen == (model, page)
    assert [collision.candidate for collision in start_set.left_out] == [wide]


def test_running_work_keeps_colliding_work_waiting():
    """
    An item colliding with running work is left out, naming that work and the file.
    """
    running = certain_change(MODEL, label="running")
    model = certain_change(MODEL, label="model")
    page = certain_change(PAGE, label="page")

    start_set = StartSetChooser().choose(
        candidates=[model, page], running=[running], count=5
    )

    assert start_set.chosen == (page,)
    (collision,) = start_set.left_out
    assert collision.obstacle == running
    assert collision.shared_paths == (MODEL,)


def test_no_more_than_the_count_is_chosen_and_the_rest_is_told_apart():
    """
    An item left out for lack of workers is not reported as colliding.
    """
    model = certain_change(MODEL, label="model")
    page = certain_change(PAGE, label="page")

    start_set = StartSetChooser().choose(candidates=[model, page], running=[], count=1)

    assert start_set.chosen == (model,)
    assert start_set.left_out == ()
    assert start_set.not_needed == (page,)


def test_nothing_is_chosen_for_no_worker():
    """
    A count of zero starts nothing.
    """
    start_set = StartSetChooser().choose(
        candidates=[certain_change(MODEL, label="model")], running=[], count=0
    )

    assert start_set.chosen == ()
