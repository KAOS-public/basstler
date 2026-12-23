"""
Tests for checking a batch: what lands, what is dropped, and what is never blamed.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from basstler.git.commit import GitCommit
from basstler.git.remote import Remote
from basstler.landing.batch import BatchMerger
from basstler.landing.batch_check import BatchCheck
from basstler.landing.check_step import CheckStep, GivenCommands, StepChoice
from basstler.landing.culprit_search import ScratchCheckout
from basstler.landing.record import BatchVerdict, LandingRecord
from basstler.program_call import ProgramCall

from .conftest import BASE_BRANCH, ExampleChange, ExampleHub

EXAMPLE_TESTS = GivenCommands(
    calls=(ProgramCall(program=sys.executable, arguments=("check_modules.py",)),)
)
"""
The example project's own tests.
"""

HARMLESS = (
    ExampleChange.ADDS_NOTES,
    ExampleChange.ADDS_LICENCE,
    ExampleChange.ADDS_COLOURS,
)
"""
The changes that never fail.
"""

# %% stand-in steps


@dataclass(frozen=True, kw_only=True)
class StepFailingOnce(CheckStep):
    """
    A step whose first run fails and every later one passes.
    """

    runs: list[Path] = field(default_factory=list)
    """
    The checkout of each run.
    """

    @property
    def name(self) -> str:
        return "fails once"

    def applies_in(self, *, checkout: Path) -> bool:
        return True

    def exit_status_in(self, *, checkout: Path) -> int:
        self.runs.append(checkout)
        return int(len(self.runs) == 1)


@dataclass(frozen=True, kw_only=True)
class StepRefusingFile(CheckStep):
    """
    A step that fails on a checkout holding one file.
    """

    file_name: str
    """
    The file.
    """

    @property
    def name(self) -> str:
        return f"no {self.file_name}"

    def applies_in(self, *, checkout: Path) -> bool:
        return True

    def exit_status_in(self, *, checkout: Path) -> int:
        return int((checkout / self.file_name).exists())


@dataclass(frozen=True, kw_only=True)
class ChosenSteps(StepChoice):
    """
    The same steps for every batch.
    """

    steps: tuple[CheckStep, ...]
    """
    The steps.
    """

    def steps_for(self, *, checkout: Path, base: GitCommit) -> tuple[CheckStep, ...]:
        return self.steps


# %% checking


def check_batch(
    hub: ExampleHub,
    directory: Path,
    changes: tuple[ExampleChange, ...],
    step_choice: StepChoice = EXAMPLE_TESTS,
) -> LandingRecord:
    """
    :return: The check of one pull request for each of *changes*, numbered from one.
    """
    for number, change in enumerate(changes, start=1):
        hub.open_pull_request(number=number, change=change)
    git = hub.checkout.git
    return BatchCheck(
        merger=BatchMerger(
            remote=Remote(git=git, location="origin"), base_branch_name=BASE_BRANCH
        ),
        step_choice=step_choice,
        checkout=ScratchCheckout.create(source=git, directory=directory / "scratch"),
    ).run(pull_request_numbers=range(1, len(changes) + 1))


def landed_numbers(record: LandingRecord) -> list[int]:
    """
    :return: The numbers of the pull requests that may land.
    """
    return [head.pull_request_number for head in record.landed]


def test_harmless_pull_requests_are_tested_once_together(
    example_hub: ExampleHub, tmp_path: Path
):
    """
    A passing batch needs one run, whose tree is the one recorded.
    """
    record = check_batch(example_hub, tmp_path, HARMLESS)

    assert record.verdict is BatchVerdict.PASSED
    assert landed_numbers(record) == [1, 2, 3]
    assert len(record.steps) == 1
    assert record.result_tree == example_hub.checkout.git.tree_of(
        commit=record.result.object_hash
    )


@pytest.mark.parametrize("position", range(4))
def test_the_pull_request_failing_with_an_earlier_one_is_dropped(
    example_hub: ExampleHub, tmp_path: Path, position: int
):
    """
    Wherever the caller by the old name stands after the rename, it alone is dropped.
    """
    others = [ExampleChange.RENAMES_GREETING, *HARMLESS]
    changes = [
        *others[: position + 1],
        ExampleChange.CALLS_BY_OLD_NAME,
        *others[position + 1 :],
    ]
    culprit = changes.index(ExampleChange.CALLS_BY_OLD_NAME) + 1

    record = check_batch(example_hub, tmp_path, tuple(changes))

    assert record.verdict is BatchVerdict.PASSED
    (dropped,) = record.dropped
    assert dropped.head.pull_request_number == culprit
    assert dropped.merged_before == tuple(range(1, culprit))
    assert landed_numbers(record) == [
        number for number in range(1, len(changes) + 1) if number != culprit
    ]


def test_a_pull_request_failing_alone_is_dropped_from_the_front(
    example_hub: ExampleHub, tmp_path: Path
):
    """
    The first of a batch is blamed only once the base alone was seen to pass.
    """
    record = check_batch(example_hub, tmp_path, (ExampleChange.BREAKS_MAIN, *HARMLESS))

    (dropped,) = record.dropped
    assert dropped.head.pull_request_number == 1
    assert dropped.probes[-1].member_count == 0
    assert landed_numbers(record) == [2, 3, 4]


def test_two_culprits_are_both_dropped(example_hub: ExampleHub, tmp_path: Path):
    """
    The rest is tested again as a whole, which finds a second culprit.
    """
    record = check_batch(
        example_hub,
        tmp_path,
        (
            ExampleChange.RENAMES_GREETING,
            ExampleChange.BREAKS_MAIN,
            ExampleChange.ADDS_NOTES,
            ExampleChange.CALLS_BY_OLD_NAME,
        ),
    )

    assert record.verdict is BatchVerdict.PASSED
    assert {dropped.head.pull_request_number for dropped in record.dropped} == {2, 4}
    assert landed_numbers(record) == [1, 3]


def test_each_culprit_is_named_with_the_steps_it_fails(
    example_hub: ExampleHub, tmp_path: Path
):
    """
    What another pull request of the same batch breaks is not laid at its door.
    """
    notes, licence = (
        StepRefusingFile(file_name="notes.py"),
        StepRefusingFile(file_name="licence.py"),
    )

    record = check_batch(
        example_hub, tmp_path, HARMLESS, ChosenSteps(steps=(notes, licence))
    )

    assert [
        [result.step for result in dropped.failed_steps] for dropped in record.dropped
    ] == [[notes.name], [licence.name]]


def test_a_failing_base_blames_no_pull_request(example_hub: ExampleHub, tmp_path: Path):
    """
    Tests that fail without any pull request say nothing about one.
    """
    example_hub.move_main(change=ExampleChange.BREAKS_MAIN)

    record = check_batch(example_hub, tmp_path, HARMLESS)

    assert record.verdict is BatchVerdict.BASE_FAILS
    assert record.dropped == ()


def test_a_step_that_passes_when_run_again_blames_no_pull_request(
    example_hub: ExampleHub, tmp_path: Path
):
    """
    A test failing now and then would otherwise put the blame on the last pull request.
    """
    record = check_batch(
        example_hub, tmp_path, HARMLESS, ChosenSteps(steps=(StepFailingOnce(),))
    )

    assert record.verdict is BatchVerdict.UNSTABLE
    assert record.dropped == ()


def test_a_check_that_ran_no_step_does_not_pass(
    example_hub: ExampleHub, tmp_path: Path
):
    """
    No failed step among none proves nothing.
    """
    record = check_batch(example_hub, tmp_path, HARMLESS, ChosenSteps(steps=()))

    assert record.verdict is BatchVerdict.NO_STEP_RAN


def test_a_batch_whose_every_pull_request_fails_has_nothing_to_land(
    example_hub: ExampleHub, tmp_path: Path
):
    """
    The base alone is never landed as a batch.
    """
    record = check_batch(example_hub, tmp_path, (ExampleChange.BREAKS_MAIN,))

    assert record.verdict is BatchVerdict.NOTHING_TO_LAND
    assert landed_numbers(record) == []


def test_a_record_reads_back_as_it_was_written(example_hub: ExampleHub, tmp_path: Path):
    """
    Landing decides from the file alone.
    """
    record = check_batch(
        example_hub,
        tmp_path,
        (
            ExampleChange.RENAMES_GREETING,
            ExampleChange.REWORDS_GREETING,
            ExampleChange.CALLS_BY_OLD_NAME,
        ),
    )
    path = tmp_path / "record.json"

    record.write(path=path)

    assert LandingRecord.read(path=path) == record
