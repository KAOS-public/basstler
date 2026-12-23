"""
Tests for the ``basstler land`` commands: a checked batch lands, and nothing else does.
"""

from __future__ import annotations

import shlex
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.git.commit import GitCommit
from basstler.landing.check_step import StepResult
from basstler.landing.command_line import check_batch, finish_landing
from basstler.landing.exceptions import (
    DestinationNotLocalError,
    LandingRefusedError,
    RefusalReason,
)
from basstler.landing.exit_codes import LandingExitCode
from basstler.landing.locations import LandingStateLocation
from basstler.landing.record import BatchVerdict, LandingRecord

from .conftest import ExampleChange, ExampleHub

EXAMPLE_TESTS = shlex.join((Path(sys.executable).as_posix(), "check_modules.py"))
"""
The command running the example project's tests.
"""


@pytest.fixture
def checked_hub(example_hub: ExampleHub, monkeypatch: pytest.MonkeyPatch) -> ExampleHub:
    """
    :return: The example hub, with a passing batch of two pull requests checked.
    """
    monkeypatch.chdir(example_hub.checkout.project_root)
    example_hub.open_pull_request(number=1, change=ExampleChange.ADDS_NOTES)
    example_hub.open_pull_request(number=2, change=ExampleChange.ADDS_LICENCE)
    assert check_batch(1, 2, commands=(EXAMPLE_TESTS,)) is LandingExitCode.SUCCESS
    return example_hub


def record_file(hub: ExampleHub) -> Path:
    """
    :return: Where the last check is recorded.
    """
    return hub.checkout.git.repository_state_path(location=LandingStateLocation.RECORD)


# %% checking


def test_a_dropped_pull_request_gives_its_own_status(
    example_hub: ExampleHub, monkeypatch: pytest.MonkeyPatch
):
    """
    A caller tells a whole batch from one that lost a pull request.
    """
    monkeypatch.chdir(example_hub.checkout.project_root)
    example_hub.open_pull_request(number=1, change=ExampleChange.RENAMES_GREETING)
    example_hub.open_pull_request(number=2, change=ExampleChange.CALLS_BY_OLD_NAME)

    status = check_batch(1, 2, commands=(EXAMPLE_TESTS,))

    assert status is LandingExitCode.SOME_LEFT_OUT


def test_a_check_moves_nothing_in_the_repository(
    example_hub: ExampleHub, monkeypatch: pytest.MonkeyPatch
):
    """
    Checking a batch never merges it.
    """
    monkeypatch.chdir(example_hub.checkout.project_root)
    example_hub.open_pull_request(number=1, change=ExampleChange.ADDS_NOTES)
    before = example_hub.git.run("for-each-ref")

    check_batch(1, commands=(EXAMPLE_TESTS,))

    assert example_hub.git.run("for-each-ref") == before


# %% landing


def test_a_checked_batch_lands_as_the_tree_that_was_tested(checked_hub: ExampleHub):
    """
    The base branch ends at the very commit the tests ran on.
    """
    record = LandingRecord.read(path=record_file(checked_hub))

    finish_landing(destination=checked_hub.path)

    assert checked_hub.head_of_main() == record.result.object_hash
    assert checked_hub.git.tree_of(commit="refs/heads/main") == record.result_tree


def test_landing_is_refused_when_the_base_moved(checked_hub: ExampleHub):
    """
    The tests ran on a tree the base no longer leads to.
    """
    moved = checked_hub.move_main(change=ExampleChange.ADDS_COLOURS)

    with pytest.raises(LandingRefusedError) as refusal:
        finish_landing(destination=checked_hub.path)

    assert refusal.value.reasons == (RefusalReason.BASE_MOVED,)
    assert checked_hub.head_of_main() == moved


def test_landing_is_refused_when_a_head_moved(checked_hub: ExampleHub):
    """
    A commit pushed after the check was never tested.
    """
    base = checked_hub.head_of_main()
    checked_hub.open_pull_request(number=2, change=ExampleChange.ADDS_COLOURS)

    with pytest.raises(LandingRefusedError) as refusal:
        finish_landing(destination=checked_hub.path)

    assert refusal.value.reasons == (RefusalReason.HEAD_MOVED,)
    assert checked_hub.head_of_main() == base


@pytest.mark.parametrize(
    ("changed", "reasons"),
    [
        ({"steps": ()}, (RefusalReason.NO_STEP_PASSED,)),
        (
            {"steps": (StepResult(step="tests", exit_status=1, seconds=0.0),)},
            (RefusalReason.NO_STEP_PASSED,),
        ),
        ({"verdict": BatchVerdict.UNSTABLE}, (RefusalReason.NOT_PASSED,)),
        ({"result_tree": "0" * 40}, (RefusalReason.TREE_DIFFERS,)),
    ],
    ids=["no step ran", "a step failed", "not passed", "another tree"],
)
def test_landing_is_refused_for_a_result_that_proves_nothing(
    checked_hub: ExampleHub, changed: dict, reasons: tuple[RefusalReason, ...]
):
    """
    Only a passed check of the very tree that would land lets it land.
    """
    base = checked_hub.head_of_main()
    path = record_file(checked_hub)
    replace(LandingRecord.read(path=path), **changed).write(path=path)

    with pytest.raises(LandingRefusedError) as refusal:
        finish_landing(destination=checked_hub.path)

    assert refusal.value.reasons == reasons
    assert checked_hub.head_of_main() == base


def test_landing_is_refused_for_a_commit_that_was_not_checked(checked_hub: ExampleHub):
    """
    The commit pushed is the one whose tree was tested.
    """
    path = record_file(checked_hub)
    record = LandingRecord.read(path=path)
    replace(record, result=GitCommit(object_hash=record.landed[0].object_hash)).write(
        path=path
    )

    with pytest.raises(LandingRefusedError) as refusal:
        finish_landing(destination=checked_hub.path)

    assert refusal.value.reasons == (RefusalReason.TREE_DIFFERS,)


def test_only_a_bare_repository_on_this_machine_is_landed_in(checked_hub: ExampleHub):
    """
    The command never merges on GitHub, nor into a clone somebody works in.
    """
    for destination in (
        checked_hub.checkout.project_root,
        Path("https://github.com/KAOS-public/basstler"),
    ):
        with pytest.raises(DestinationNotLocalError):
            finish_landing(destination=destination)
