"""
Tests of how the measured pull requests are added up.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from basstler.text_file import TextFile

from measure import MeasuredPullRequest
from semantic_diff.action import Effect
from summarise import MeasuredSample, SizeClass, Summary

DATA = Path(__file__).resolve().parents[1] / "data"
"""
The recorded data.
"""

# %% the recorded summary


@pytest.fixture(scope="module")
def summary() -> Summary:
    """
    :return: The summary of the recorded measurements.
    """
    return Summary(
        MeasuredSample(tuple(MeasuredPullRequest.all_in(DATA / "measurements")))
    )


def test_recorded_summary_is_what_the_measurements_give(summary: Summary) -> None:
    """
    Nobody changed the summary by hand, and the same measurements give the same numbers.
    """
    recorded = json.loads(TextFile(DATA / "summary.json").read())
    assert json.loads(json.dumps(summary.record)) == recorded


def test_effects_share_every_explained_line(summary: Summary) -> None:
    """
    Each explained line belongs to the effect of exactly one action.
    """
    every = summary.sample.pull_requests
    explained = sum(one.changed_line_count - one.left_line_count for one in every)
    assert sum(summary.lines_by_effect[effect] for effect in Effect) == explained


# %% sizes


@pytest.mark.parametrize(
    ("line_count", "size_class"),
    [
        (0, SizeClass.SMALL),
        (30, SizeClass.SMALL),
        (31, SizeClass.MIDDLE),
        (300, SizeClass.MIDDLE),
        (301, SizeClass.LARGE),
    ],
)
def test_size_class(line_count: int, size_class: SizeClass) -> None:
    """
    The limits belong to the smaller size.
    """
    assert SizeClass.of_line_count(line_count) is size_class
