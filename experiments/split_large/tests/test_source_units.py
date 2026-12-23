"""
Cutting a module into units that together hold every line once.
"""

from __future__ import annotations

import pytest
from samples import GreetingSample
from source_units import SourceUnits


def test_a_module_s_units_are_named_by_what_they_define() -> None:
    """
    The imports, the section headers, a class and each of its members, and the
    functions are units of their own, in the module's order.
    """
    units = SourceUnits(text=GreetingSample.HEAD.text, is_python=True).units()
    assert [unit.name for unit in units] == [
        "<documentation>",
        "<imports>",
        "# %% how a sentence ends",
        "Ending",
        "Ending.PLAIN",
        "Ending.LOUD",
        "# %% what is said",
        "greeting",
        "farewell",
    ]


@pytest.mark.parametrize("is_python", [True, False])
@pytest.mark.parametrize("sample", list(GreetingSample))
def test_units_hold_every_line_once(sample: GreetingSample, is_python: bool) -> None:
    """
    The units' lines, one after the other, are the file.
    """
    if sample == GreetingSample.CUT and is_python:
        pytest.skip("not a module")
    units = SourceUnits(text=sample.text, is_python=is_python).units()
    assert [line for unit in units for line in unit.lines] == sample.text.splitlines()
