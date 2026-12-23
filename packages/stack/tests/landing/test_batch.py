"""
Tests for merging pull requests onto a base one after another.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.git.remote import Remote
from basstler.landing.batch import BatchMerger

from .conftest import BASE_BRANCH, ExampleChange, ExampleHub


@pytest.fixture
def merger(example_hub: ExampleHub) -> BatchMerger:
    """
    :return: What merges the example hub's pull requests.
    """
    return BatchMerger(
        remote=Remote(git=example_hub.checkout.git, location="origin"),
        base_branch_name=BASE_BRANCH,
    )


def test_the_batch_holds_every_pull_request_in_order(
    example_hub: ExampleHub, merger: BatchMerger
):
    """
    Each merge has the one before it as its first parent and the head as its second.
    """
    notes = example_hub.open_pull_request(number=1, change=ExampleChange.ADDS_NOTES)
    licence = example_hub.open_pull_request(number=2, change=ExampleChange.ADDS_LICENCE)
    base = merger.fetch_base()

    batch = merger.merge(
        base=base,
        heads=[merger.fetch_head(pull_request_number=number) for number in (1, 2)],
    )

    first, second = (member.merge.object_hash for member in batch.members)
    git = example_hub.checkout.git
    assert git.parents_of(commit=first) == (base.object_hash, notes.object_hash)
    assert git.parents_of(commit=second) == (first, licence.object_hash)
    assert batch.result.object_hash == second


def test_a_conflicting_pull_request_is_left_out_and_the_next_one_merged(
    example_hub: ExampleHub, merger: BatchMerger
):
    """
    A conflict stops only the pull request that has it.
    """
    for number, change in (
        (1, ExampleChange.RENAMES_GREETING),
        (2, ExampleChange.REWORDS_GREETING),
        (3, ExampleChange.ADDS_NOTES),
    ):
        example_hub.open_pull_request(number=number, change=change)

    batch = merger.merge(
        base=merger.fetch_base(),
        heads=[merger.fetch_head(pull_request_number=number) for number in (1, 2, 3)],
    )

    assert [member.head.pull_request_number for member in batch.members] == [1, 3]
    (conflict,) = batch.conflicting
    assert conflict.head.pull_request_number == 2
    assert conflict.conflicted_paths == (PurePosixPath("greeting.py"),)


def test_merging_moves_no_branch(example_hub: ExampleHub, merger: BatchMerger):
    """
    A check leaves the clone and the repository it reads as they were.
    """
    example_hub.open_pull_request(number=1, change=ExampleChange.ADDS_NOTES)
    before = example_hub.git.run("for-each-ref")

    merger.merge(
        base=merger.fetch_base(), heads=[merger.fetch_head(pull_request_number=1)]
    )

    assert example_hub.git.run("for-each-ref") == before
    assert example_hub.checkout.git.run("for-each-ref", "refs/heads") == ""
