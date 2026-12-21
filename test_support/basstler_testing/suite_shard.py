"""
The part of the suite one of several parallel runs takes, so a slow runner can run the
suite as several jobs at once. Loaded as a pytest plugin (``-p``), it adds the options,
leaves out the tests another shard holds and records how long each test took.
"""

from __future__ import annotations

import zlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

import pytest
import xdist

from basstler_testing.recorded_durations import RecordedDurations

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
    A record of the seconds each test took, which the shards split the suite by so each
    takes about as long.
    """

    RECORD_DURATIONS = "--record-test-durations"
    """
    A record to add the seconds each test this run ran took to.
    """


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

    def __post_init__(self) -> None:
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
        return cls(
            index=config.getoption(SuiteShardOption.INDEX),
            count=config.getoption(SuiteShardOption.COUNT),
        )

    def holds(self, test_identifier: str) -> bool:
        """
        :param test_identifier: A test's node id.
        :return: Whether the test falls in this shard, the same in every process.
        """
        return zlib.crc32(test_identifier.encode("utf-8")) % self.count == self.index

    def balanced_share(
        self, identifiers: Sequence[str], durations: RecordedDurations
    ) -> frozenset[str]:
        """
        :param identifiers: The node ids of every test of the suite.
        :param durations: The seconds each test took.
        :return: The tests this shard takes when the slowest go first, each to the
            shard that so far takes the least time; the same in every process.
        """
        times = [0.0] * self.count
        shares: list[set[str]] = [set() for _ in range(self.count)]
        for weight, identifier in sorted(
            (
                (durations.seconds_of(identifier), identifier)
                for identifier in identifiers
            ),
            key=lambda test: (-test[0], test[1]),
        ):
            least = times.index(min(times))
            times[least] += weight
            shares[least].add(identifier)
        return frozenset(shares[self.index])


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
        help="Split the suite so each shard takes about as long, by this record of "
        "the seconds each test took.",
    )
    parser.addoption(
        SuiteShardOption.RECORD_DURATIONS,
        type=Path,
        default=None,
        help="Add the seconds each test this run ran took to this record.",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """
    Leave out every test the run's shard does not hold.

    :param config: The run's configuration.
    :param items: The collected tests, narrowed in place.
    """
    shard = SuiteShard.from_options(config)
    durations_path = config.getoption(SuiteShardOption.DURATIONS)
    if durations_path is None:
        held_identifiers = {item.nodeid for item in items if shard.holds(item.nodeid)}
    else:
        if not durations_path.is_file():
            raise pytest.UsageError(
                f"{SuiteShardOption.DURATIONS} {durations_path} does not exist"
            )
        held_identifiers = shard.balanced_share(
            [item.nodeid for item in items], RecordedDurations.read(durations_path)
        )
    held = [item for item in items if item.nodeid in held_identifiers]
    left_out = [item for item in items if item.nodeid not in held_identifiers]
    if left_out:
        config.hook.pytest_deselected(items=left_out)
        items[:] = held
        config.stash[LEFT_OUT_TESTS] = len(left_out)


# %% the status of a shard the split emptied

LEFT_OUT_TESTS = pytest.StashKey[int]()
"""
How many tests this process's shard left out, which is what makes an empty shard a
pass.
"""

WORKER_OUTPUT_KEY = "suite_shard_left_out_tests"
"""
The key a worker reports :data:`LEFT_OUT_TESTS` under to the run controlling it.
"""


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    """
    Exit as a pass when the split left this run's shard empty on purpose, while a suite
    with no tests at all keeps the status for nothing collected.

    :param session: The run's session, whose exit status is changed in place.
    """
    config = session.config
    left_out = config.stash.get(LEFT_OUT_TESTS, 0)
    if xdist.is_xdist_worker(session):
        config.workeroutput[WORKER_OUTPUT_KEY] = left_out
        return
    if session.exitstatus == pytest.ExitCode.NO_TESTS_COLLECTED and left_out:
        session.exitstatus = pytest.ExitCode.OK


def pytest_testnodedown(node: object, error: object) -> None:
    """
    Take what a finished worker left out, as the controlling run cannot collect.

    :param node: The finished worker, which reports :data:`WORKER_OUTPUT_KEY`.
    :param error: Why the worker died, none when it finished.
    """
    if error is not None:
        return
    config = node.config
    config.stash[LEFT_OUT_TESTS] = config.stash.get(LEFT_OUT_TESTS, 0) + (
        node.workeroutput.get(WORKER_OUTPUT_KEY, 0)
    )


# %% the seconds each test took


def pytest_sessionstart(session: pytest.Session) -> None:
    """
    Record the seconds each test takes when the run asks for it, in the process that
    reports every test.

    :param session: The run's session.
    """
    config = session.config
    if config.getoption(SuiteShardOption.RECORD_DURATIONS) is None:
        return
    if xdist.is_xdist_worker(session):
        return
    config.pluginmanager.register(DurationRecorder(config), DurationRecorder.__name__)


@dataclass
class DurationRecorder:
    """
    Adds up the seconds each test took and writes them to the run's record at its end.
    """

    config: pytest.Config
    """
    The run's configuration, naming the record.
    """

    seconds: dict[str, float] = field(default_factory=dict)
    """
    The seconds each test took so far, by node id.
    """

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """
        Add the time of one phase of a test.

        :param report: The report of the phase.
        """
        self.seconds[report.nodeid] = self.seconds.get(report.nodeid, 0.0) + (
            report.duration
        )

    def pytest_sessionfinish(self) -> None:
        """
        Add what this run recorded to the record it names.
        """
        path = self.config.getoption(SuiteShardOption.RECORD_DURATIONS)
        earlier = (
            RecordedDurations.read(path) if path.is_file() else RecordedDurations({})
        )
        rounded = {
            identifier: round(seconds, 2)
            for identifier, seconds in self.seconds.items()
        }
        earlier.merged_with(RecordedDurations(rounded)).write(path)
