"""
Tests for which pull requests below a stacked one it needs by name.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from basstler.unstack.named_needs import NamedNeedSearch
from basstler.unstack.python_uses import Use, UseKind
from basstler.unstack.used_names import FileUsesReader

from .opened_stack import OpenedStack, SampleBranch


def test_a_name_newly_used_is_a_need_of_the_one_bringing_it(
    opened_stack: OpenedStack,
):
    """
    A test taking a fixture needs the one adding the fixture, not the one between.
    """
    change = opened_stack.open(
        SampleBranch.CATALOGUE,
        SampleBranch.DIMMED_LAMP,
        SampleBranch.TAKING_THE_FIXTURE,
    )

    (need,) = NamedNeedSearch(
        change=change, reader=FileUsesReader(git=opened_stack.checkout.git)
    ).needs

    assert need.change == change.below[0]
    assert [lack.use for lack in need.uses] == [
        Use(kind=UseKind.FIXTURE, identifier="full_catalogue")
    ]


def test_changing_a_file_is_a_need_of_the_one_adding_it(opened_stack: OpenedStack):
    """
    There is nothing to change without it.
    """
    change = opened_stack.open(
        SampleBranch.CATALOGUE,
        SampleBranch.DIMMED_LAMP,
        SampleBranch.CHANGING_THE_CATALOGUE,
    )

    (need,) = NamedNeedSearch(
        change=change, reader=FileUsesReader(git=opened_stack.checkout.git)
    ).needs

    assert need.change == change.below[0]
    assert need.changed_paths == (PurePosixPath("src/library/catalogue.py"),)


def test_changing_the_same_place_of_a_file_is_no_need_by_name(
    opened_stack: OpenedStack,
):
    """
    Git refuses to put it down alone, although it uses nothing the lower one brings.
    """
    change = opened_stack.open(SampleBranch.DIMMED_LAMP, SampleBranch.BRIGHTENED_LAMP)

    search = NamedNeedSearch(
        change=change, reader=FileUsesReader(git=opened_stack.checkout.git)
    )

    assert opened_stack.needed_by(change=change).placement.kept == change.below
    assert search.needs == ()
