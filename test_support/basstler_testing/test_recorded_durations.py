"""
Tests for :mod:`basstler_testing.recorded_durations`: the seconds each test took.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from .constants.paths import RepositoryLocation
from .recorded_durations import RecordedDurations

RECORDED_DURATIONS_MODULE = "basstler_testing.recorded_durations"
"""
The module joining the records of several shards.
"""


def test_a_written_record_reads_back_the_same(tmp_path: Path):
    durations = RecordedDurations({"suite.py::test_case": 1.5})
    durations.write(tmp_path / "durations.json")

    assert RecordedDurations.read(tmp_path / "durations.json") == durations


def test_a_later_record_of_a_test_replaces_the_earlier_one():
    earlier = RecordedDurations(
        {"suite.py::test_kept": 1.0, "suite.py::test_rerun": 2.0}
    )
    later = RecordedDurations({"suite.py::test_rerun": 3.0})

    assert earlier.merged_with(later) == RecordedDurations(
        {"suite.py::test_kept": 1.0, "suite.py::test_rerun": 3.0}
    )


def test_the_command_joins_the_records_of_the_shards_into_one(tmp_path: Path):
    shards = [
        RecordedDurations({"suite.py::test_first": 1.0}),
        RecordedDurations({"suite.py::test_second": 2.0}),
    ]
    inputs = [tmp_path / f"shard-{index}.json" for index in range(len(shards))]
    for shard, path in zip(shards, inputs, strict=True):
        shard.write(path)
    joined = tmp_path / "joined.json"

    subprocess.run(
        [
            sys.executable,
            "-m",
            RECORDED_DURATIONS_MODULE,
            str(joined),
            *map(str, inputs),
        ],
        cwd=RepositoryLocation.ROOT.value,
        check=True,
    )

    assert RecordedDurations.read(joined) == shards[0].merged_with(shards[1])


@pytest.mark.parametrize(
    "record",
    [
        RepositoryLocation.LINUX_TEST_DURATIONS,
        RepositoryLocation.WINDOWS_TEST_DURATIONS,
    ],
    ids=lambda record: record.name,
)
def test_the_committed_durations_of_each_runner_read(record: RepositoryLocation):
    """
    A shard refuses to start when the record it balances by does not read.
    """
    assert isinstance(RecordedDurations.read(record.value), RecordedDurations)
