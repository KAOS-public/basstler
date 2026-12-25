"""
Every known way to be fooled, as a small project: each test gets its right label or none
is claimed.
"""

from __future__ import annotations

import pytest

from basstler.own_tests.returned_values import ValuesOutcome
from basstler.own_tests.verdict import Label
from .conftest import SAMPLES


@pytest.mark.parametrize(
    "sample", sorted(path.name for path in SAMPLES.iterdir() if path.is_dir())
)
def test_no_sample_is_told_wrongly(sample, compare_sample, allowed_labels):
    result = compare_sample(sample, seconds_per_test=4)
    found = {test.test.qualified_name: test.verdict for test in result.tests}
    allowed = allowed_labels(sample)
    assert found.keys() == allowed.keys()
    wrong = {
        name: verdict
        for name, verdict in found.items()
        if verdict.label not in [Label(label) for label in allowed[name]]
    }
    assert wrong == {}


@pytest.mark.parametrize(
    "sample",
    sorted(path.parent.name for path in SAMPLES.glob("*/expected_values.json")),
)
def test_values_are_told_apart_or_not_known(sample, compare_sample, allowed_labels):
    result = compare_sample(sample, seconds_per_test=4, records_values=True)
    found = {one.function: one for one in result.values}
    allowed = allowed_labels(sample, file_name="expected_values.json")
    assert found.keys() == allowed.keys()
    wrong = {
        name: values
        for name, values in found.items()
        if values.outcome not in [ValuesOutcome(one) for one in allowed[name]]
    }
    assert wrong == {}
