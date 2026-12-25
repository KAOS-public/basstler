"""
Every known way to be fooled, as a small project: each test gets its right label or none
is claimed.
"""

from __future__ import annotations

import pytest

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
