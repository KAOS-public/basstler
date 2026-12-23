"""
Tests for enumerations whose members are instances of a dataclass they mix in.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from basstler.dataclass_instance_enumeration import DataclassInstanceEnum
from basstler.exceptions import MemberValueNotAnInstanceError

# %% the dataclass the members are instances of


@dataclass(frozen=True)
class Point:
    """
    A point in the plane.
    """

    horizontal: int
    """
    Its distance from the vertical axis.
    """

    vertical: int
    """
    Its distance from the horizontal axis.
    """


class LandmarkPoint(Point, DataclassInstanceEnum):
    """
    The points the tests name.
    """

    ORIGIN = Point(0, 0)
    """
    Where the axes cross.
    """


# %% members


def test_a_member_holds_the_fields_of_the_instance_written_for_it():
    """
    A member reads its fields as the instance written for it holds them.
    """
    assert (LandmarkPoint.ORIGIN.horizontal, LandmarkPoint.ORIGIN.vertical) == (
        LandmarkPoint.ORIGIN.value.horizontal,
        LandmarkPoint.ORIGIN.value.vertical,
    )


def test_a_member_equals_and_hashes_as_an_equal_instance():
    """
    A member and an equal plain instance are one key.
    """
    assert {LandmarkPoint.ORIGIN: "member"}[Point(0, 0)] == "member"


def test_a_member_written_as_something_else_is_refused():
    """
    An enumeration whose member is no instance of the mixed-in dataclass is refused.
    """
    with pytest.raises(MemberValueNotAnInstanceError):

        class MisspelledPoint(Point, DataclassInstanceEnum):
            """
            A point written as its name.
            """

            ORIGIN = "origin"
