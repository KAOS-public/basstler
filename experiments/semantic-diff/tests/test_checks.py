"""
Tests of how the checks are counted.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.text_file import TextFile

from check_planted import CheckedEdit, FoundAction
from count_checks import ActionVerdict, CheckCounts, Proportion
from draw_checks import DrawnAction
from semantic_diff.action import Effect

CHECKS = Path(__file__).resolve().parents[1] / "data" / "checks"
"""
The recorded checks.
"""

# %% actions read by a person


@pytest.fixture(scope="module")
def counts() -> CheckCounts:
    """
    :return: The recorded checks.
    """
    return CheckCounts.read_from(CHECKS)


def test_every_drawn_action_has_one_verdict(counts: CheckCounts) -> None:
    """
    The verdicts are about the drawn actions, in their order.
    """
    drawn = [
        DrawnAction.from_json(one)
        for one in json.loads(TextFile(CHECKS / "drawn_actions.json").read())
    ]
    assert [(one.identifier, one.index) for one in counts.actions] == [
        (one.identifier, one.index) for one in drawn
    ]


def test_every_drawn_pull_request_was_read(counts: CheckCounts) -> None:
    """
    The records of renames are about the drawn pull requests, in their order.
    """
    drawn = json.loads(TextFile(CHECKS / "drawn_pull_requests.json").read())
    assert [one.identifier for one in counts.pull_requests] == drawn


@pytest.mark.parametrize(
    ("verdict", "is_wrong"),
    [
        (ActionVerdict.RIGHT, False),
        (ActionVerdict.RIGHT_IN_ORDER, False),
        (ActionVerdict.WRONG_CHANGE, True),
        (ActionVerdict.WRONG_BEHAVIOUR, True),
    ],
)
def test_a_wrong_statement_of_either_kind_counts(
    verdict: ActionVerdict, is_wrong: bool, counts: CheckCounts
) -> None:
    """
    An action wrong about behaviour alone is a wrong action.
    """
    one = replace(counts.actions[0], verdict=verdict)
    assert replace(counts, actions=(one,)).wrong == Proportion(int(is_wrong), 1)


def test_the_interval_is_that_of_wilson() -> None:
    """
    None of ten leaves up to 27.75% possible.
    """
    assert Proportion(0, 10).interval == pytest.approx((0, 0.2775), abs=1e-4)


# %% planted edits


@pytest.mark.parametrize(
    ("effects", "left_line_count", "is_called_harmless"),
    [
        ((Effect.KEEPS, Effect.KEEPS), 0, True),
        ((Effect.KEEPS, Effect.UNKNOWN), 0, False),
        ((Effect.KEEPS, Effect.CHANGES), 0, False),
        ((Effect.KEEPS,), 1, False),
    ],
)
def test_an_edit_is_called_harmless_only_when_nothing_is_open(
    effects: tuple[Effect, ...], left_line_count: int, is_called_harmless: bool
) -> None:
    """
    One line left, or one action not said to keep behaviour, is enough to warn.
    """
    actions = tuple(FoundAction("", effect, "") for effect in effects)
    edit = CheckedEdit("", "", True, "", actions, left_line_count)
    assert edit.is_called_harmless is is_called_harmless
