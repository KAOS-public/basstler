"""
Tests for which pull requests below it a stacked one needs.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.unstack.python_uses import Use, UseKind

from .opened_stack import OpenedStack, SampleBranch

# %% needing nothing


def test_a_change_using_only_the_default_branch_stands_alone(opened_stack: OpenedStack):
    """
    Both below it are left out.
    """
    change = opened_stack.open(
        SampleBranch.CATALOGUE, SampleBranch.DIMMED_LAMP, SampleBranch.NEEDING_NOTHING
    )

    needed = opened_stack.needed_by(change=change)

    assert needed.stands_alone
    assert needed.placement.kept == ()


def test_what_a_branch_merged_from_the_default_one_is_not_its_own_change(
    opened_stack: OpenedStack,
):
    """
    The branch below it has not merged the default one yet.
    """
    opened_stack.open(SampleBranch.CATALOGUE, SampleBranch.NEEDING_NOTHING)

    change = opened_stack.merge_default_branch(gaining=SampleBranch.DIMMED_LAMP)

    assert change.own_change.paths == {PurePosixPath("src/library/door.py")}
    assert opened_stack.needed_by(change=change).stands_alone


# %% needing some


@pytest.mark.parametrize(
    "branch",
    [
        SampleBranch.READING_THE_CATALOGUE,
        SampleBranch.TAKING_THE_FIXTURE,
        SampleBranch.CHANGING_THE_CATALOGUE,
    ],
)
def test_only_the_pull_request_bringing_what_is_used_is_needed(
    opened_stack: OpenedStack, branch: SampleBranch
):
    """
    Whether git finds it or a missing name does, the one between is left out.
    """
    change = opened_stack.open(SampleBranch.CATALOGUE, SampleBranch.DIMMED_LAMP, branch)

    needed = opened_stack.needed_by(change=change)

    assert not needed.stands_alone
    assert needed.placement.kept == (change.below[0],)
    assert not needed.collides


def test_a_name_only_a_lower_pull_request_brings_is_missing(opened_stack: OpenedStack):
    """
    Git applies the change alone, and the fixture it takes is what is named.
    """
    change = opened_stack.open(SampleBranch.CATALOGUE, SampleBranch.TAKING_THE_FIXTURE)

    (lack,) = opened_stack.needed_by(change=change).alone.missing

    assert lack.use == Use(kind=UseKind.FIXTURE, identifier="full_catalogue")
    assert lack.paths == (PurePosixPath("tests/test_desk.py"),)


def test_a_parameter_a_base_class_declares_is_not_missing(opened_stack: OpenedStack):
    """
    Inherited members count as declared.
    """
    change = opened_stack.open(
        SampleBranch.CATALOGUE, SampleBranch.READING_THE_CATALOGUE
    )

    assert opened_stack.needed_by(change=change).placement.missing == ()


# %% the default branch moved


def test_a_change_the_default_branch_moved_away_from_collides(
    opened_stack: OpenedStack,
):
    """
    Nothing below can bring back what the default branch removed.
    """
    change = opened_stack.open(SampleBranch.CATALOGUE, SampleBranch.DIMMED_LAMP)
    opened_stack.checkout.run_git("checkout", "--quiet", SampleBranch.MAIN)
    opened_stack.checkout.run_git("rm", "--quiet", "src/library/lamp.py")
    opened_stack.checkout.run_git("commit", "--quiet", "--message", "remove the lamp")

    needed = opened_stack.needed_by(change=change)

    assert needed.collides
    assert needed.placement.conflict.paths == (PurePosixPath("src/library/lamp.py"),)


# %% what a branch holds of those below


def test_a_lower_change_is_taken_as_the_upper_branch_holds_it(
    opened_stack: OpenedStack,
):
    """
    A lower branch that moved on does not count against the upper one.
    """
    change = opened_stack.open(SampleBranch.CATALOGUE, SampleBranch.DIMMED_LAMP)
    held_commit = change.below[0].own_change.head_commit
    opened_stack.checkout.run_git("checkout", "--quiet", SampleBranch.CATALOGUE)
    moved_commit = opened_stack.write(branch=SampleBranch.NEEDING_NOTHING)
    lower, upper = opened_stack.pull_requests
    opened_stack.pull_requests = [
        type(lower)(
            number=lower.number,
            web_url=lower.web_url,
            head=opened_stack.end_at(branch=SampleBranch.CATALOGUE),
            base=lower.base,
            title=lower.title,
            state=lower.state,
            merged_at=None,
        ),
        upper,
    ]

    now = opened_stack.stacks.change_of(pull_request=upper)
    held = opened_stack.stacks.held_change_of(
        pull_request=upper, head_commit=upper.head.commit
    )

    assert now.below[0].own_change.head_commit == moved_commit
    assert held.below[0].own_change.head_commit == held_commit
