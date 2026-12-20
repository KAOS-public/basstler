"""
The part of the suite one of several parallel runs takes, so a slow runner can run the
suite as several jobs at once. Loaded as a pytest plugin (``-p``), it adds the options,
leaves out the tests another shard holds, and records how long each test took.
"""

from __future__ import annotations

import heapq
import json
import zlib
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import Path

import pytest
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile
from xdist import is_xdist_worker

MINIMUM_RECORDED_SECONDS = 0.1
"""
The shortest duration recorded; a shorter test is left to its hashed shard.
"""

RECORDED_DECIMAL_PLACES = 2
"""
The precision a recorded duration is stored at, in decimal places of a second.
"""

# %% the options choosing a shard


class SuiteShardOption(StrEnum):
    """
    The command line options of :class:`SuiteShard`.
    """

    INDEX = "--shard-index"
    """
    Which shard this run takes, counting from zero.
    """

    COUNT = "--shard-count"
    """
    How many shards the suite is split into.
    """

    DURATIONS = "--shard-durations"
    """
    A directory of measured durations, whose tests the shards share out by duration.
    """

    STORE_DURATIONS = "--store-shard-durations"
    """
    A file this run adds the duration of each test it ran to.
    """


# %% measured durations


class MeasuredDurations(ValidatedJSONModel):
    """
    How long each test took when last run, setup and teardown included.
    """

    seconds_by_test: dict[str, float] = field(default_factory=dict)
    """
    The seconds each test took, by its node id.
    """

    @classmethod
    def read(cls, path: Path) -> MeasuredDurations:
        """
        :param path: A file :meth:`write` wrote.
        :return: The durations it holds.
        """
        return cls.from_json(json.loads(TextFile(path).read()))

    @classmethod
    def read_directory(cls, directory: Path) -> MeasuredDurations:
        """
        :param directory: A directory of files :meth:`write` wrote, one for each shard.
        :return: The durations they hold together.
        """
        return cls(
            {
                test_identifier: seconds
                for path in sorted(directory.glob("*.json"))
                for test_identifier, seconds in cls.read(path).seconds_by_test.items()
            }
        )

    def write(self, path: Path) -> None:
        """
        :param path: The file to write the durations to, one test a line.
        """
        TextFile(path).write(json.dumps(self.to_json(), indent=1, sort_keys=True))

    def shard_indices(self, shard_count: int) -> dict[str, int]:
        """
        :param shard_count: How many shards the suite is split into.
        :return: The shard each measured test falls in, so that the shards' measured
            seconds come out as near equal as the longest test first allows.
        """
        loads = [(0.0, index) for index in range(shard_count)]
        indices = {}
        longest_first = sorted(
            self.seconds_by_test.items(), key=lambda entry: (-entry[1], entry[0])
        )
        for test_identifier, seconds in longest_first:
            load, index = heapq.heappop(loads)
            indices[test_identifier] = index
            heapq.heappush(loads, (load + seconds, index))
        return indices


# %% the shard


@dataclass(frozen=True)
class SuiteShard:
    """
    One of :attr:`count` shards of the suite; every test falls in exactly one.
    """

    index: int
    """
    Which shard this is, counting from zero.
    """

    count: int
    """
    How many shards the suite is split into.
    """

    measured_durations: MeasuredDurations = field(default_factory=MeasuredDurations)
    """
    The durations the shards share their measured tests out by; a test they do not
    name falls in a shard its node id's hash picks.
    """

    def __post_init__(self) -> None:
        """
        :raises pytest.UsageError: If no shard of :attr:`count` has :attr:`index`.
        """
        if not 0 <= self.index < self.count:
            raise pytest.UsageError(
                f"{SuiteShardOption.INDEX} {self.index} is not a shard of "
                f"{SuiteShardOption.COUNT} {self.count}"
            )

    @classmethod
    def from_options(cls, config: pytest.Config) -> SuiteShard:
        """
        :param config: The run's configuration.
        :return: The shard its options choose, the whole suite when they choose none.
        """
        durations_directory = config.getoption(SuiteShardOption.DURATIONS)
        return cls(
            index=config.getoption(SuiteShardOption.INDEX),
            count=config.getoption(SuiteShardOption.COUNT),
            measured_durations=MeasuredDurations.read_directory(durations_directory)
            if durations_directory
            else MeasuredDurations(),
        )

    @cached_property
    def measured_shard_indices(self) -> dict[str, int]:
        """
        The shard each measured test falls in.
        """
        return self.measured_durations.shard_indices(self.count)

    def holds(self, test_identifier: str) -> bool:
        """
        :param test_identifier: A test's node id.
        :return: Whether the test falls in this shard, the same in every process.
        """
        measured_index = self.measured_shard_indices.get(test_identifier)
        if measured_index is not None:
            return measured_index == self.index
        return zlib.crc32(test_identifier.encode("utf-8")) % self.count == self.index


# %% recording durations


@dataclass
class DurationRecording:
    """
    The durations of the tests a run has finished so far, added to :attr:`path` when
    the run ends.
    """

    path: Path
    """
    The file of durations this run adds to.
    """

    seconds_by_test: dict[str, float] = field(default_factory=dict)
    """
    The seconds each finished test took so far, by its node id.
    """

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """
        Add the seconds of one phase of a test.

        :param report: The phase's report.
        """
        self.seconds_by_test[report.nodeid] = (
            self.seconds_by_test.get(report.nodeid, 0.0) + report.duration
        )

    def pytest_sessionfinish(self) -> None:
        """
        Add the durations of this run's tests lasting at least
        :data:`MINIMUM_RECORDED_SECONDS` to the file, replacing earlier ones of the
        same tests.
        """
        earlier = (
            MeasuredDurations.read(self.path).seconds_by_test
            if self.path.exists()
            else {}
        )
        recorded = {
            test_identifier: round(seconds, RECORDED_DECIMAL_PLACES)
            for test_identifier, seconds in self.seconds_by_test.items()
            if seconds >= MINIMUM_RECORDED_SECONDS
        }
        MeasuredDurations({**earlier, **recorded}).write(self.path)


# %% the shard of the suite this run takes


def pytest_addoption(parser: pytest.Parser) -> None:
    """
    Declare the options choosing the :class:`SuiteShard` a run takes.

    :param parser: The run's option parser.
    """
    parser.addoption(
        SuiteShardOption.INDEX,
        type=int,
        default=0,
        help="Run only the shard of the suite with this index, counting from zero.",
    )
    parser.addoption(
        SuiteShardOption.COUNT,
        type=int,
        default=1,
        help="Split the suite into this many shards.",
    )
    parser.addoption(
        SuiteShardOption.DURATIONS,
        type=Path,
        default=None,
        help="Share the tests out by the durations measured in this directory.",
    )
    parser.addoption(
        SuiteShardOption.STORE_DURATIONS,
        type=Path,
        default=None,
        help="Add the duration of each test run to this file.",
    )


def pytest_sessionstart(session: pytest.Session) -> None:
    """
    Record the run's durations where its options ask, in the process reporting every
    test's result.

    :param session: The run.
    """
    path = session.config.getoption(SuiteShardOption.STORE_DURATIONS)
    if path is None or is_xdist_worker(session):
        return
    session.config.pluginmanager.register(DurationRecording(path))


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """
    Leave out every test the run's shard does not hold.

    :param config: The run's configuration.
    :param items: The collected tests, narrowed in place.
    """
    shard = SuiteShard.from_options(config)
    held = [item for item in items if shard.holds(item.nodeid)]
    left_out = [item for item in items if not shard.holds(item.nodeid)]
    if left_out:
        config.hook.pytest_deselected(items=left_out)
        items[:] = held
