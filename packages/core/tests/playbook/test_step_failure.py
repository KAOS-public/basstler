"""
Tests for :mod:`basstler.playbook.step_failure`: the error a step run by a hook raised
instead of doing its work.
"""

from __future__ import annotations

import sys

import pytest

from basstler.playbook.step_failure import StepFailure

# %% catching a step's failure


def test_the_work_s_result_is_returned_when_it_succeeds():
    """
    Work that returns gives its result, not a failure.
    """
    assert StepFailure.caught("adding", sum, (1, 2)) == 3


@pytest.mark.parametrize(
    ("work", "error_type"),
    [(lambda: {}["record"], KeyError), (lambda: sys.exit(2), SystemExit)],
    ids=["raised", "process exit"],
)
def test_work_that_raises_or_ends_the_process_is_its_failure(work, error_type):
    """
    The hook keeps running: the error, or the process's exit, comes back as the failure.
    """
    failure = StepFailure.caught("reading the record", work)
    assert (failure.subject, type(failure.error)) == ("reading the record", error_type)


def test_a_failure_says_what_failed_with_what_error():
    """
    The description names the subject, the error's type and its message.
    """
    failure = StepFailure("RecordStep", LookupError("no record of the session"))
    assert failure.description == (
        "RecordStep raised LookupError: no record of the session"
    )
