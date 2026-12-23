"""
Tests for basstler.github.rest_models.CommitCheckRuns: which check runs of a commit
still count once a later run replaced a cancelled one.
"""

from __future__ import annotations

import pytest

from basstler.github.rest_models import CommitCheckRuns, RestCheckRun
from basstler.github.states import CheckOutcome

# %% the check runs of one commit

EARLIER_SUITE = 101
"""
The check suite of the run that started first.
"""

LATER_SUITE = 102
"""
The check suite of a run that started after it.
"""


def check_run(
    *, name: str, outcome: CheckOutcome, suite: int | None = EARLIER_SUITE
) -> RestCheckRun:
    """
    :param name: What the check calls itself.
    :param outcome: Where it stands.
    :param suite: The check suite holding it.
    :return: The check run.
    """
    return RestCheckRun(
        name=name, outcome=outcome, target_url="", check_suite_identifier=suite
    )


# %% a suite a later one replaced


@pytest.mark.parametrize("later_outcome", list(CheckOutcome))
def test_only_the_later_suite_counts_whatever_became_of_it(
    later_outcome: CheckOutcome,
):
    """
    A replaced suite says nothing, neither its cancelled check nor the one that failed
    for it; the later suite's checks stay, passed or not.
    """
    later = (
        check_run(name="lint", outcome=later_outcome, suite=LATER_SUITE),
        check_run(name="all passed", outcome=later_outcome, suite=LATER_SUITE),
    )
    runs = CommitCheckRuns(
        runs=(
            *later,
            check_run(name="lint", outcome=CheckOutcome.CANCELLED),
            check_run(name="all passed", outcome=CheckOutcome.FAILURE),
        )
    )

    assert runs.current == list(later)


def test_a_cancelled_matrix_is_replaced_by_the_jobs_it_expands_to():
    """
    A matrix cancelled before it was expanded is listed under its expression, which the
    later run never names.
    """
    later = (
        check_run(name="lint", outcome=CheckOutcome.SUCCESS, suite=LATER_SUITE),
        check_run(name="test on 3.13", outcome=CheckOutcome.SUCCESS, suite=LATER_SUITE),
    )
    runs = CommitCheckRuns(
        runs=(
            *later,
            check_run(name="lint", outcome=CheckOutcome.CANCELLED),
            check_run(
                name="test on ${{ matrix.python }}", outcome=CheckOutcome.CANCELLED
            ),
        )
    )

    assert runs.current == list(later)


# %% checks that keep counting


@pytest.mark.parametrize(
    "runs",
    [
        pytest.param(
            (check_run(name="lint", outcome=CheckOutcome.CANCELLED),),
            id="cancelled-and-never-run-again",
        ),
        pytest.param(
            (
                check_run(
                    name="lint", outcome=CheckOutcome.CANCELLED, suite=LATER_SUITE
                ),
                check_run(name="lint", outcome=CheckOutcome.SUCCESS),
            ),
            id="cancelled-after-the-run-that-passed",
        ),
        pytest.param(
            (
                check_run(name="docs", outcome=CheckOutcome.SUCCESS, suite=LATER_SUITE),
                check_run(name="lint", outcome=CheckOutcome.CANCELLED),
                check_run(name="docs", outcome=CheckOutcome.CANCELLED),
            ),
            id="later-suite-runs-only-one-of-the-cancelled-checks",
        ),
        pytest.param(
            (
                check_run(name="test", outcome=CheckOutcome.SUCCESS, suite=LATER_SUITE),
                check_run(name="test", outcome=CheckOutcome.FAILURE),
            ),
            id="failed-without-being-cancelled",
        ),
        pytest.param(
            (
                check_run(name="lint", outcome=CheckOutcome.SUCCESS, suite=LATER_SUITE),
                check_run(name="lint", outcome=CheckOutcome.CANCELLED),
                check_run(name="test", outcome=CheckOutcome.FAILURE),
            ),
            id="later-suite-does-not-repeat-the-check-that-failed",
        ),
        pytest.param(
            (
                check_run(name="lint", outcome=CheckOutcome.SUCCESS, suite=LATER_SUITE),
                check_run(name="lint", outcome=CheckOutcome.CANCELLED, suite=None),
            ),
            id="in-no-suite",
        ),
    ],
)
def test_checks_no_later_suite_replaced_all_count(runs: tuple[RestCheckRun, ...]):
    """
    A check is left out only when its suite was cancelled and run again as a whole.
    """
    assert CommitCheckRuns(runs=runs).current == list(runs)
