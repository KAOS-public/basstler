"""
Tests for :mod:`basstler_testing.suite_shard`: splitting the suite between parallel
runs.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from basstler_testing.constants.environment import InterpreterVariable
from basstler_testing.constants.paths import RepositoryLocation, ShardSuite
from basstler_testing.dataset import suite_shard_holdings
from basstler_testing.suite_shard import SuiteShard, SuiteShardOption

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
    """
    Every test runs in exactly one shard.
    """
    shards = [SuiteShard(index=index, count=4) for index in range(4)]

    holders = [
        sum(shard.holds(test_identifier=identifier) for shard in shards)
        for identifier in TEST_IDENTIFIERS
    ]

    assert set(holders) == {1}


def test_the_whole_suite_is_one_shard():
    """
    The whole suite is one shard.
    """
    shard = SuiteShard(index=0, count=1)

    assert all(
        shard.holds(test_identifier=identifier) for identifier in TEST_IDENTIFIERS
    )


def test_a_test_falls_in_the_same_shard_in_every_process():
    """
    Every xdist worker of every shard collects the suite again, and they all have to
    agree, though each process hashes strings with a seed of its own.
    """
    shard = SuiteShard(index=1, count=4)
    held_here = [
        shard.holds(test_identifier=identifier) for identifier in TEST_IDENTIFIERS
    ]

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
    """
    The shards take shares of the suite near an even split.
    """
    shards = [SuiteShard(index=index, count=4) for index in range(4)]

    sizes = [
        sum(shard.holds(test_identifier=identifier) for identifier in TEST_IDENTIFIERS)
        for shard in shards
    ]

    even_share = len(TEST_IDENTIFIERS) // len(shards)
    assert all(abs(size - even_share) < even_share // 4 for size in sizes)


# %% shards that do not exist


@pytest.mark.parametrize("index", [-1, 4])
def test_a_shard_outside_the_count_is_refused(index):
    """
    A shard outside the count is refused.
    """
    with pytest.raises(pytest.UsageError):
        SuiteShard(index=index, count=4)


def test_no_shards_are_refused():
    """
    No shards are refused.
    """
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


def runs_of_shards(
    suite: ShardSuite, workers: tuple[str, ...], shard_count: int = 2
) -> list[subprocess.CompletedProcess[str]]:
    """
    :return: The finished pytest run of each shard of *suite*, in shard order, naming
        every test that passed.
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
                "-rp",
                SuiteShardOption.INDEX,
                str(index),
                SuiteShardOption.COUNT,
                str(shard_count),
                *workers,
            ],
            cwd=RepositoryLocation.ROOT.value,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        for index in range(shard_count)
    ]


def exit_statuses_of_shards(suite: ShardSuite, workers: tuple[str, ...]) -> list[int]:
    """
    :return: The status pytest exits with for each of two shards of *suite*, in shard
        order.
    """
    return [run.returncode for run in runs_of_shards(suite, workers)]


def passed_tests_in(run: subprocess.CompletedProcess[str]) -> set[str]:
    """
    :return: The lines naming the tests that passed in *run*.
    """
    return {line for line in run.stdout.splitlines() if line.startswith("PASSED")}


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


# %% tests that share something costly to prepare


@pytest.mark.parametrize(
    "suite",
    [ShardSuite.ONE_GROUP, ShardSuite.ONE_GROUP_BY_KEYWORD],
    ids=["positional", "keyword"],
)
@pytest.mark.parametrize("workers", [ONE_PROCESS, TWO_WORKERS], ids=str)
def test_one_shard_runs_every_test_of_a_group(workers, suite):
    """
    What the group's tests share is then prepared on one runner only.
    """
    (whole_suite,) = runs_of_shards(suite, workers, shard_count=1)

    shares = [
        passed_tests_in(run) for run in runs_of_shards(suite, workers, shard_count=4)
    ]

    assert len(passed_tests_in(whole_suite)) == 8
    assert [share for share in shares if share] == [passed_tests_in(whole_suite)]
