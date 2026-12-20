"""
Tests for :mod:`basstler_testing.suite_shard`: splitting the suite between parallel
runs.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from basstler.locations import WorkspaceLocation

from . import suite_shard
from .constants.environment import InterpreterVariable, SearchPathVariable
from .constants.paths import RepositoryLocation
from .dataset import suite_shard_holdings, suite_shard_recorded_tests
from .suite_shard import MeasuredDurations, SuiteShard, SuiteShardOption

TEST_IDENTIFIERS = [
    f"tests/test_module_{number}.py::test_case" for number in range(400)
]
"""
Identifiers of as many tests as a small suite has.
"""

SUITE_SHARD_HOLDINGS_MODULE = suite_shard_holdings.__name__
"""
The module printing which identifiers the second of four shards holds.
"""

# %% splitting


def test_every_test_runs_in_exactly_one_shard():
    shards = [SuiteShard(index=index, count=4) for index in range(4)]

    holders = [
        sum(shard.holds(identifier) for shard in shards)
        for identifier in TEST_IDENTIFIERS
    ]

    assert set(holders) == {1}


def test_the_whole_suite_is_one_shard():
    shard = SuiteShard(index=0, count=1)

    assert all(shard.holds(identifier) for identifier in TEST_IDENTIFIERS)


def test_a_test_falls_in_the_same_shard_in_every_process():
    """
    Every xdist worker of every shard collects the suite again, and they all have to
    agree, though each process hashes strings with a seed of its own.
    """
    shard = SuiteShard(index=1, count=4)
    held_here = [shard.holds(identifier) for identifier in TEST_IDENTIFIERS]

    held_in_another_process = subprocess.run(
        [sys.executable, "-m", SUITE_SHARD_HOLDINGS_MODULE],
        input=json.dumps(TEST_IDENTIFIERS),
        capture_output=True,
        check=True,
        encoding="utf-8",
        cwd=RepositoryLocation.ROOT.value,
        env={**os.environ, InterpreterVariable.HASH_SEED: "1"},
    ).stdout

    assert json.loads(held_in_another_process) == held_here


def test_the_shards_take_shares_of_the_suite_near_an_even_split():
    shards = [SuiteShard(index=index, count=4) for index in range(4)]

    sizes = [
        sum(shard.holds(identifier) for identifier in TEST_IDENTIFIERS)
        for shard in shards
    ]

    even_share = len(TEST_IDENTIFIERS) // len(shards)
    assert all(abs(size - even_share) < even_share // 4 for size in sizes)


# %% shards that do not exist


@pytest.mark.parametrize("index", [-1, 4])
def test_a_shard_outside_the_count_is_refused(index):
    with pytest.raises(pytest.UsageError):
        SuiteShard(index=index, count=4)


def test_no_shards_are_refused():
    with pytest.raises(pytest.UsageError):
        SuiteShard(index=0, count=0)


# %% balancing by measured durations

MEASURED_SECONDS = {
    f"tests/test_measured.py::test_lasting_{seconds}": float(seconds)
    for seconds in range(1, 9)
}
"""
Tests whose durations were measured, lasting one to eight seconds.
"""


def measured_shards(count: int) -> list[SuiteShard]:
    """
    :param count: How many shards to split the suite into.
    :return: Every shard, sharing out :data:`MEASURED_SECONDS` by duration.
    """
    durations = MeasuredDurations(seconds_by_test=MEASURED_SECONDS)
    return [
        SuiteShard(index=index, count=count, measured_durations=durations)
        for index in range(count)
    ]


def test_measured_tests_split_into_shards_of_equal_seconds():
    """
    Shards holding equal measured seconds finish together.
    """
    shards = measured_shards(2)

    seconds_held = [
        sum(
            seconds
            for identifier, seconds in MEASURED_SECONDS.items()
            if shard.holds(identifier)
        )
        for shard in shards
    ]

    assert seconds_held == [sum(MEASURED_SECONDS.values()) / 2] * 2


def test_every_test_runs_in_exactly_one_shard_whether_measured_or_not():
    """
    A shard leaving out a test it does not hold never leaves it out of the suite.
    """
    shards = measured_shards(4)

    holders = [
        sum(shard.holds(identifier) for shard in shards)
        for identifier in [*MEASURED_SECONDS, *TEST_IDENTIFIERS]
    ]

    assert set(holders) == {1}


def test_a_test_without_a_measured_duration_falls_in_its_hashed_shard():
    """
    A test added since the durations were measured still runs, in the shard its hash
    picks.
    """
    measured = measured_shards(4)
    hashed = [SuiteShard(index=index, count=4) for index in range(4)]

    assert [
        [shard.holds(identifier) for shard in measured]
        for identifier in TEST_IDENTIFIERS
    ] == [
        [shard.holds(identifier) for shard in hashed] for identifier in TEST_IDENTIFIERS
    ]


def test_durations_written_for_each_shard_are_read_back_together(tmp_path):
    """
    Every shard of a run measures its own tests, so the shards balance by all of them.
    """
    first, second = list(MEASURED_SECONDS.items())[:2]
    MeasuredDurations(dict([first])).write(tmp_path / "shard-1.json")
    MeasuredDurations(dict([second])).write(tmp_path / "shard-2.json")

    assert MeasuredDurations.read_directory(tmp_path) == MeasuredDurations(
        dict([first, second])
    )


# %% recording durations


def record_durations(durations_file: Path, *options: str) -> None:
    """
    Run :mod:`.dataset.suite_shard_recorded_tests`, recording its durations.

    :param durations_file: The file the run adds the durations to.
    :param options: More options for the run.
    """
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            suite_shard_recorded_tests.__file__,
            "-p",
            suite_shard.__name__,
            "-p",
            "no:cacheprovider",
            SuiteShardOption.STORE_DURATIONS,
            str(durations_file),
            *options,
        ],
        capture_output=True,
        check=True,
        encoding="utf-8",
        cwd=RepositoryLocation.ROOT.value,
        env={
            **os.environ,
            SearchPathVariable.IMPORT_PATH: str(
                RepositoryLocation.ROOT / WorkspaceLocation.TEST_SUPPORT
            ),
        },
    )


def recorded_test_identifiers() -> set[str]:
    """
    :return: The node id of each test in :mod:`.dataset.suite_shard_recorded_tests`
        lasting long enough to be recorded.
    """
    module_path = (
        Path(suite_shard_recorded_tests.__file__)
        .relative_to(RepositoryLocation.ROOT)
        .as_posix()
    )
    return {
        f"{module_path}::{test.__name__}"
        for test in suite_shard_recorded_tests.LONG_ENOUGH_TESTS
    }


def test_a_run_records_the_duration_of_each_test_lasting_the_minimum(tmp_path):
    """
    The durations the shards balance by come from the runs themselves; a shorter test
    is left to the hash, which spreads such tests evenly by count.
    """
    durations_file = tmp_path / "durations.json"

    record_durations(durations_file)

    assert (
        set(MeasuredDurations.read(durations_file).seconds_by_test)
        == recorded_test_identifiers()
    )


def test_a_run_on_parallel_workers_records_each_test_once_for_all(tmp_path):
    """
    Only the process receiving every worker's results writes the file.
    """
    durations_file = tmp_path / "durations.json"

    record_durations(durations_file, "-n", "2")

    assert (
        set(MeasuredDurations.read(durations_file).seconds_by_test)
        == recorded_test_identifiers()
    )


def test_a_run_keeps_the_durations_an_earlier_run_recorded(tmp_path):
    """
    Each distribution's tests run as a run of their own, adding to the same file.
    """
    durations_file = tmp_path / "durations.json"
    MeasuredDurations(MEASURED_SECONDS).write(durations_file)

    record_durations(durations_file)

    assert set(MeasuredDurations.read(durations_file).seconds_by_test) == {
        *MEASURED_SECONDS,
        *recorded_test_identifiers(),
    }
