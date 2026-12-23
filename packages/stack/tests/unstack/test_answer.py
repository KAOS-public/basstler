"""
Tests for the answer given for a stacked pull request, and for the order of those ready.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from basstler.unstack.answer import LandingOrder, Standing, UnstackAnswer
from basstler.unstack.proof import ProofResult

from .opened_stack import OpenedStack, SampleBranch


@pytest.fixture
def passing_proof() -> ProofResult:
    """
    :return: Checks and tests that pass, one of which notices when the change is missing.
    """
    return ProofResult(
        failed_checks=(),
        test_count=1,
        failed_tests={},
        unstarted_suites=(),
        changes_code=True,
        own_test_paths=(),
        noticing_tests=("test_lamp",),
    )


@pytest.fixture
def ready_answer(opened_stack: OpenedStack) -> UnstackAnswer:
    """
    :param opened_stack: A scratch repository.
    :return: The answer for a change needing nothing below it.
    """
    change = opened_stack.open(SampleBranch.CATALOGUE, SampleBranch.NEEDING_NOTHING)
    return opened_stack.search.answer(change=change)


# %% the standing


def test_a_change_is_proven_only_by_its_proof(
    ready_answer: UnstackAnswer, passing_proof: ProofResult
):
    """
    That it applies and misses nothing is said apart.
    """
    failing_proof = replace(passing_proof, failed_checks=("FORMATTING",))

    assert [
        ready_answer.standing,
        replace(ready_answer, proof=passing_proof).standing,
        replace(ready_answer, proof=failing_proof).standing,
    ] == [Standing.UNTESTED, Standing.PROVEN, Standing.NOT_PROVEN]


# %% the order


def test_those_not_proven_are_not_in_the_order(
    ready_answer: UnstackAnswer, passing_proof: ProofResult
):
    """
    Nobody is asked to read a change known to fail.
    """
    failing = replace(
        ready_answer, proof=replace(passing_proof, failed_checks=("FORMATTING",))
    )

    order = LandingOrder.of_answers(
        target=ready_answer.needed.alone.target, answers=[failing]
    )

    assert order.answers == ()
    assert order.commit == order.target


def test_a_change_in_the_way_of_an_earlier_one_is_left_out(opened_stack: OpenedStack):
    """
    Both can go alone, the shorter one goes first, and the longer one waits for a redo.
    """
    shorter = opened_stack.open(SampleBranch.CATALOGUE, SampleBranch.DIMMED_LAMP)
    longer = opened_stack.open(
        SampleBranch.BRIGHTENED_LAMP, base=SampleBranch.CATALOGUE
    )
    answers = [opened_stack.search.answer(change=one) for one in (longer, shorter)]

    order = LandingOrder.of_answers(
        target=opened_stack.stacks.default_branch_commit, answers=answers
    )

    assert [one.change.number for one in order.answers] == [
        shorter.number,
        longer.number,
    ]
    assert [bool(one.conflicting_paths) for one in order.applied] == [False, True]
    assert order.commit == order.applied[0].commit
