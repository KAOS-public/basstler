"""
Tests for the pair of what a comparison's base and its head hold.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

import pytest

from basstler.git.base_and_head import BaseAndHead

# %% the pair


@pytest.fixture
def names() -> BaseAndHead[str]:
    """
    :return: Two different sides, so that one taken for the other shows.
    """
    return BaseAndHead(base="main", head="feature")


def test_the_sides_are_read_base_first(names: BaseAndHead[str]):
    """
    The sides are read base first.
    """
    assert names.base != names.head

    assert tuple(names) == (names.base, names.head)


def test_each_side_is_derived_from_the_same_side(names: BaseAndHead[str]):
    """
    Deriving a pair keeps what came from the base at the base.
    """
    lengths = names.apply_to_each(function=len)

    assert lengths == BaseAndHead(base=len(names.base), head=len(names.head))
    assert lengths.base != lengths.head


def test_equal_pairs_are_one_key(names: BaseAndHead[str]):
    """
    A pair is found in a dictionary under an equal one, not under the swapped one.
    """
    places = {names: "a comparison"}

    assert places.get(BaseAndHead(base=names.base, head=names.head)) == places[names]
    assert BaseAndHead(base=names.head, head=names.base) not in places


# %% subclasses for one type


@dataclass(kw_only=True)
class PairOfOneType(BaseAndHead[int]):
    """
    A pair whose sides are bound to one type.
    """


def test_a_subclass_binding_the_type_has_fields_of_that_type():
    """
    The fields of a subclass have the type it binds, which those of the pair itself
    leave open.
    """
    (side,) = BaseAndHead.__parameters__
    assert [field.type for field in fields(BaseAndHead)] == [side.__name__] * 2

    assert [field.type for field in fields(PairOfOneType)] == [int, int]
