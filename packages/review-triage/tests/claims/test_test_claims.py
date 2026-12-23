"""
Tests of how a failure on the base's code is read.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from basstler.claims.document import TestClaimKind
from basstler.claims.suite_run import Failure, TestEnding
from basstler.claims.test_claims import AbsenceText, BaseFailure

# %% a failure


@pytest.fixture
def assertion_failure() -> Failure:
    """
    An assertion of a test that did not hold.
    """
    return Failure(
        phase="call",
        exception=AssertionError.__name__,
        message="assert 4 == 2",
        is_own_expectation=True,
        is_raised_in_test=True,
        missing_name=None,
        test_line=1,
        test_path="tests/test_prices.py",
        raised_in="tests/test_prices.py::test_discount",
    )


def kind_of(failure: Failure) -> TestClaimKind:
    """
    :return: What a test failing this way on the base shows.
    """
    ending = TestEnding(outcome="failed", seconds=0.0, failure=failure)
    return BaseFailure(ending=ending).kind


# %% what it shows


def test_a_failed_assertion_shows_a_fix(assertion_failure: Failure) -> None:
    """
    The test reached its own check on the base.
    """
    assert kind_of(assertion_failure) is TestClaimKind.FIXED


def test_an_error_of_the_tested_code_shows_a_crash(assertion_failure: Failure) -> None:
    """
    The test never reached its check, and nothing was missing.
    """
    crash = replace(
        assertion_failure,
        exception=IndexError.__name__,
        is_own_expectation=False,
        is_raised_in_test=False,
    )
    assert kind_of(crash) is TestClaimKind.CRASHED_BEFORE


def test_a_missing_name_shows_something_new(assertion_failure: Failure) -> None:
    """
    What the test needs does not exist on the base.
    """
    missing = replace(assertion_failure, missing_name="prices.is_large")
    assert kind_of(missing) is TestClaimKind.NEW


def test_an_attribute_of_nothing_is_no_missing_name(assertion_failure: Failure) -> None:
    """
    An attribute read from ``None`` is a wrong value, not an absent name.
    """
    crash = replace(
        assertion_failure,
        exception=AttributeError.__name__,
        message="'NoneType' object has no attribute 'price'",
        missing_name="price",
        is_own_expectation=False,
        is_raised_in_test=False,
    )
    assert kind_of(crash) is TestClaimKind.CRASHED_BEFORE


def test_an_assertion_about_a_command_that_is_not_there_shows_something_new(
    assertion_failure: Failure,
) -> None:
    """
    The assertion only compares what a program without the command said.
    """
    unknown = replace(
        assertion_failure, message=f'{AbsenceText.COMMAND} "claims". assert 1 == 0'
    )
    assert kind_of(unknown) is TestClaimKind.NEW


def test_an_assertion_naming_a_missing_file_is_still_a_fix(
    assertion_failure: Failure,
) -> None:
    """
    The words appear in the compared value, not as the reason of the failure.
    """
    named = replace(assertion_failure, message=f"assert '{AbsenceText.FILE}' == ''")
    assert kind_of(named) is TestClaimKind.FIXED


def test_a_test_not_found_on_the_base_shows_something_new() -> None:
    """
    A test without a run on the base proves no fix.
    """
    assert BaseFailure(ending=None).kind is TestClaimKind.NEW
