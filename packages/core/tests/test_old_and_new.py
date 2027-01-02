"""
Tests for the pair of what something was before a change and what it is after it.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace

import pytest

from basstler.old_and_new import OldAndNew
from basstler.pair import Pair

# %% the pair


@pytest.fixture
def names() -> OldAndNew[str]:
    """
    :return: Two different sides, so that one taken for the other shows.
    """
    return OldAndNew(old="size", new="inner_diameter")


def test_the_sides_are_read_old_first(names: OldAndNew[str]):
    """
    The sides are read old first.
    """
    assert names.old != names.new

    assert tuple(names) == (names.old, names.new)


def test_each_side_is_derived_from_the_same_side(names: OldAndNew[str]):
    """
    Deriving a pair keeps what came from the old side at the old side.
    """
    lengths = names.apply_to_each(function=len)

    assert lengths == OldAndNew(old=len(names.old), new=len(names.new))
    assert lengths.old != lengths.new


def test_what_stays_unchanged_is_on_both_sides(names: OldAndNew[str]):
    """
    What a change leaves as it was is on both sides of its pair.
    """
    unchanged = OldAndNew.from_unchanged(side=names.old)

    assert unchanged == replace(names, new=names.old)


def test_equal_pairs_are_one_key(names: OldAndNew[str]):
    """
    A pair is found in a dictionary under an equal one, not under the swapped one.
    """
    places = {names: "a pipe"}

    assert places.get(OldAndNew(old=names.old, new=names.new)) == places[names]
    assert OldAndNew(old=names.new, new=names.old) not in places


# %% subclasses for one type


@dataclass(kw_only=True)
class PairOfOneType(OldAndNew[int]):
    """
    A pair whose sides are bound to one type.
    """


def test_a_subclass_binding_the_type_has_fields_of_that_type():
    """
    The fields of a subclass have the type it binds, which those of the pair itself
    leave open.
    """
    (side,) = Pair.__parameters__
    assert [field.type for field in fields(OldAndNew)] == [side.__name__] * 2

    assert [field.type for field in fields(PairOfOneType)] == [int, int]
