"""
Tests for which open pull request builds on which.
"""

from __future__ import annotations

import pytest

from basstler_testing.fork_checkout import UPSTREAM_BASE

from .opened_pile import OpenedPile


def own_file(*names: str) -> dict[str, str]:
    """
    :param names: File names.
    :return: A text of its own for each.
    """
    return {name: f"what only {name} says\n" for name in names}


# %% the chains


def test_a_chain_is_followed_to_its_end(opened_pile):
    """
    The nearest comes first and the one that waits for nothing last.
    """
    opened_pile.write(branch="engine", start=UPSTREAM_BASE, files=own_file("engine"))
    opened_pile.write(branch="wheels", start="engine", files=own_file("wheels"))
    opened_pile.write(branch="paint", start="wheels", files=own_file("paint"))
    engine = opened_pile.add_pull_request(branch="engine")
    wheels = opened_pile.add_pull_request(branch="wheels", base="engine")
    paint = opened_pile.add_pull_request(branch="paint", base="wheels")

    pile = opened_pile.pile

    assert pile.ancestors_of(pull_request=paint) == (wheels, engine)
    assert pile.ancestors_of(pull_request=engine) == ()


def test_commits_tell_a_parent_the_base_does_not(opened_pile):
    """
    A pull request holding another one's commits builds on it, wherever it is opened.
    """
    opened_pile.write(branch="engine", start=UPSTREAM_BASE, files=own_file("engine"))
    opened_pile.write(branch="wheels", start="engine", files=own_file("wheels"))
    engine = opened_pile.add_pull_request(branch="engine")
    wheels = opened_pile.add_pull_request(branch="wheels")

    assert opened_pile.pile.parent_of(pull_request=wheels) == engine


# %% collections


@pytest.fixture
def collected(opened_pile: OpenedPile) -> OpenedPile:
    """
    :return: Two pull requests, and a third that merges both and adds nothing.
    """
    for name in ("engine", "wheels"):
        opened_pile.write(branch=name, start=UPSTREAM_BASE, files=own_file(name))
        opened_pile.add_pull_request(branch=name)
    opened_pile.checkout.run_git("branch", "car", "engine")
    opened_pile.merge(branch="car", others=["wheels"])
    return opened_pile


def test_a_pull_request_merging_others_collects_them(collected):
    """
    Each of those is found in it, and it waits for none of them.
    """
    engine, wheels = collected.pull_requests
    car = collected.add_pull_request(branch="car")

    pile = collected.pile

    assert pile.collections == {engine.number: car, wheels.number: car}
    assert pile.ancestors_of(pull_request=car) == ()


def test_the_smallest_of_several_collections_is_named(collected):
    """
    One that brings in a third chain holds the first two as well.
    """
    collected.write(branch="radio", start=UPSTREAM_BASE, files=own_file("radio"))
    collected.add_pull_request(branch="radio")
    collected.checkout.run_git("branch", "convoy", "car")
    collected.merge(branch="convoy", others=["radio"])
    convoy = collected.add_pull_request(branch="convoy")
    car = collected.add_pull_request(branch="car")

    engine, wheels, radio, *_ = collected.pull_requests
    collections = collected.pile.collections

    assert {collections[one.number] for one in (engine, wheels)} == {car}
    assert {collections[one.number] for one in (radio, car)} == {convoy}


def test_what_builds_on_a_collection_collects_nothing_itself(collected):
    """
    The members are named with the pull request that first brought them together.
    """
    car = collected.add_pull_request(branch="car")
    collected.write(branch="radio", start="car", files=own_file("radio"))
    collected.add_pull_request(branch="radio", base="car")

    assert set(collected.pile.collections.values()) == {car}


def test_a_pull_request_adding_much_of_its_own_collects_nothing(collected):
    """
    One that builds on two others is not merely their collection.
    """
    collected.write(branch="car", start="car", files=own_file("paint", "radio"))
    car = collected.add_pull_request(branch="car")
    engine, *_ = collected.pull_requests

    assert collected.pile.collections == {}
    assert collected.pile.parent_of(pull_request=car) == engine


def test_an_experiment_collects_nothing(collected):
    """
    Nothing lands with a pull request that is not to be merged.
    """
    collected.add_pull_request(branch="car", description="A trial, never merged.")

    assert collected.pile.collections == {}


# %% what a description says


@pytest.mark.parametrize(
    ("description", "refusal"),
    [
        (None, None),
        ("Adds a radio.", None),
        ("**Do not merge** yet.", "**Do not merge** yet."),
        ("Adds a radio.\n\nIt never merges.", "It never merges."),
        ("Gathers four.\n\nNot for merging directly.", "Not for merging directly."),
        ("## Notes\nThe base is never merged here.", None),
    ],
)
def test_only_an_introduction_refuses_the_merge(opened_pile, description, refusal):
    """
    A phrase below a heading is about something else.
    """
    opened_pile.write(branch="radio", start=UPSTREAM_BASE, files=own_file("radio"))

    opened = opened_pile.add_pull_request(branch="radio", description=description)

    assert opened.refusal_to_merge == refusal
