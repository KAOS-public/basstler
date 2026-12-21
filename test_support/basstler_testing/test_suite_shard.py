"""
Tests for :mod:`basstler_testing.suite_shard`: splitting the suite between parallel runs.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

from pathlib import Path

import pytest

from .constants.environment import InterpreterVariable
from .constants.paths import RepositoryLocation, ShardSuite
from .dataset import suite_shard_holdings, suite_shard_imports
from .recorded_durations import RecordedDurations
from .suite_shard import SuiteShard, SuiteShardOption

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


# %% loading in every suite's environment


def test_the_plugin_loads_without_any_basstler_distribution():
    """
    Every suite loads the plugin in an environment of its own, and the build hook's
    holds no distribution but itself.
    """
    imported = subprocess.run(
        [sys.executable, "-m", suite_shard_imports.__name__],
        capture_output=True,
        check=True,
        encoding="utf-8",
        cwd=RepositoryLocation.ROOT.value,
    ).stdout

    assert json.loads(imported) == []


# %% shards that do not exist


@pytest.mark.parametrize("index", [-1, 4])
def test_a_shard_outside_the_count_is_refused(index):
    with pytest.raises(pytest.UsageError):
        SuiteShard(index=index, count=4)


def test_no_shards_are_refused():
    with pytest.raises(pytest.UsageError):
        SuiteShard(index=0, count=0)


# %% the status a shard exits with

ONE_PROCESS: tuple[str, ...] = ()
"""
The run's own process runs every test.
"""

TWO_WORKERS = ("-n", "2")
"""
Two xdist workers run the tests, as CI's ``-n auto`` does.
"""


def exit_statuses_of_shards(
    suite: ShardSuite, workers: tuple[str, ...], shard_count: int = 2
) -> list[int]:
    """
    :return: The status pytest exits with for each shard of *suite*, in shard order.
    """
    return [
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                str(suite.value),
                "-p",
                "basstler_testing.suite_shard",
                "-p",
                "no:cacheprovider",
                SuiteShardOption.INDEX,
                str(index),
                SuiteShardOption.COUNT,
                str(shard_count),
                *workers,
            ],
            cwd=RepositoryLocation.ROOT.value,
            capture_output=True,
            check=False,
        ).returncode
        for index in range(shard_count)
    ]


@pytest.mark.parametrize("workers", [ONE_PROCESS, TWO_WORKERS], ids=str)
def test_a_shard_left_empty_by_the_split_exits_as_a_pass(workers):
    """
    One of two shards holds the suite's only test and the other is left empty on
    purpose; neither is a failure.
    """
    assert exit_statuses_of_shards(ShardSuite.ONE_TEST, workers) == [
        pytest.ExitCode.OK,
        pytest.ExitCode.OK,
    ]


@pytest.mark.parametrize("workers", [ONE_PROCESS, TWO_WORKERS], ids=str)
def test_a_suite_with_no_tests_still_exits_as_nothing_collected(workers):
    """
    Nothing the split left out: no shard may turn the suite's emptiness into a pass.
    """
    assert exit_statuses_of_shards(ShardSuite.NO_TESTS, workers) == [
        pytest.ExitCode.NO_TESTS_COLLECTED,
        pytest.ExitCode.NO_TESTS_COLLECTED,
    ]


# %% balancing by recorded durations

LIGHT_SECONDS = 0.1
"""
How long each of the many quick tests took.
"""

HEAVY_SECONDS = 60.0
"""
How long each of the few slow tests took.
"""

HEAVY_TESTS = [f"tests/test_slow.py::test_case_{number}" for number in range(4)]
"""
Identifiers of as many slow tests as there are shards.
"""

HEAVY_SUITE_DURATIONS = RecordedDurations(
    {
        **{identifier: LIGHT_SECONDS for identifier in TEST_IDENTIFIERS},
        **{identifier: HEAVY_SECONDS for identifier in HEAVY_TESTS},
    }
)
"""
A suite of many quick tests and a few slow ones, which a split by count can leave
together in one shard.
"""


def balanced_shares(
    identifiers: list[str], durations: RecordedDurations
) -> list[frozenset[str]]:
    """
    :return: The tests each of four shards takes, in shard order.
    """
    return [
        SuiteShard(index=index, count=4).balanced_share(identifiers, durations)
        for index in range(4)
    ]


def test_every_test_runs_in_exactly_one_balanced_shard():
    identifiers = TEST_IDENTIFIERS + HEAVY_TESTS

    shares = balanced_shares(identifiers, HEAVY_SUITE_DURATIONS)

    assert sorted(identifier for share in shares for identifier in share) == sorted(
        identifiers
    )


def test_each_balanced_shard_takes_one_of_the_slow_tests():
    shares = balanced_shares(TEST_IDENTIFIERS + HEAVY_TESTS, HEAVY_SUITE_DURATIONS)

    assert [len(share & set(HEAVY_TESTS)) for share in shares] == [1, 1, 1, 1]


def test_the_balanced_shards_take_times_within_one_quick_test_of_each_other():
    shares = balanced_shares(TEST_IDENTIFIERS + HEAVY_TESTS, HEAVY_SUITE_DURATIONS)

    times = [
        sum(HEAVY_SUITE_DURATIONS.seconds_of(identifier) for identifier in share)
        for share in shares
    ]

    assert max(times) - min(times) == pytest.approx(0, abs=LIGHT_SECONDS)


def test_without_recorded_durations_the_shards_split_the_suite_by_count():
    shares = balanced_shares(TEST_IDENTIFIERS, RecordedDurations({}))

    assert [len(share) for share in shares] == [len(TEST_IDENTIFIERS) // 4] * 4


def test_tests_that_took_no_measurable_time_are_split_by_count():
    """
    A test weighing nothing never fills the shard taking it, so one shard would take
    them all.
    """
    instant = RecordedDurations({identifier: 0.0 for identifier in TEST_IDENTIFIERS})

    shares = balanced_shares(TEST_IDENTIFIERS, instant)

    assert [len(share) for share in shares] == [len(TEST_IDENTIFIERS) // 4] * 4


# %% recording and reading durations in a run


def collected_identifiers(suite: ShardSuite) -> list[str]:
    """
    :return: The node id of each test in *suite*, as pytest collects it.
    """
    listing = subprocess.run(
        [sys.executable, "-m", "pytest", str(suite.value), "--collect-only", "-q"],
        cwd=RepositoryLocation.ROOT.value,
        capture_output=True,
        check=True,
        encoding="utf-8",
    ).stdout
    return [line for line in listing.splitlines() if "::" in line]


def run_shard(suite: ShardSuite, index: int, shard_count: int, *options: str) -> int:
    """
    :return: The status pytest exits with running shard *index* of *suite*.
    """
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(suite.value),
            "-p",
            "basstler_testing.suite_shard",
            "-p",
            "no:cacheprovider",
            SuiteShardOption.INDEX,
            str(index),
            SuiteShardOption.COUNT,
            str(shard_count),
            *options,
        ],
        cwd=RepositoryLocation.ROOT.value,
        capture_output=True,
        check=False,
    ).returncode


@pytest.mark.parametrize("workers", [ONE_PROCESS, TWO_WORKERS], ids=str)
def test_a_run_records_the_duration_of_each_test_it_ran(workers, tmp_path: Path):
    record = tmp_path / "durations.json"

    run_shard(
        ShardSuite.TWO_TESTS,
        0,
        1,
        SuiteShardOption.RECORD_DURATIONS,
        str(record),
        *workers,
    )

    assert sorted(RecordedDurations.read(record).seconds) == sorted(
        collected_identifiers(ShardSuite.TWO_TESTS)
    )


def test_a_run_keeps_the_durations_already_recorded(tmp_path: Path):
    """
    Each suite of a shard runs in a pytest of its own, adding to one record.
    """
    record = tmp_path / "durations.json"
    earlier = RecordedDurations({"another/suite.py::test_case": 2.0})
    earlier.write(record)

    run_shard(
        ShardSuite.TWO_TESTS, 0, 1, SuiteShardOption.RECORD_DURATIONS, str(record)
    )

    assert set(earlier.seconds) < set(RecordedDurations.read(record).seconds)


@pytest.mark.parametrize("workers", [ONE_PROCESS, TWO_WORKERS], ids=str)
def test_shards_balanced_by_durations_each_run_one_of_two_equal_tests(
    workers, tmp_path: Path
):
    identifiers = collected_identifiers(ShardSuite.TWO_TESTS)
    durations = tmp_path / "durations.json"
    RecordedDurations({identifier: 1.0 for identifier in identifiers}).write(durations)
    records = [tmp_path / f"shard-{index}.json" for index in range(2)]

    for index, record in enumerate(records):
        run_shard(
            ShardSuite.TWO_TESTS,
            index,
            2,
            SuiteShardOption.DURATIONS,
            str(durations),
            SuiteShardOption.RECORD_DURATIONS,
            str(record),
            *workers,
        )

    assert [len(RecordedDurations.read(record).seconds) for record in records] == [1, 1]


def test_a_durations_file_that_does_not_exist_is_refused(tmp_path: Path):
    """
    Balancing by a file that is not there would silently split by count instead.
    """
    status = run_shard(
        ShardSuite.TWO_TESTS,
        0,
        2,
        SuiteShardOption.DURATIONS,
        str(tmp_path / "missing.json"),
    )

    assert status == pytest.ExitCode.USAGE_ERROR
