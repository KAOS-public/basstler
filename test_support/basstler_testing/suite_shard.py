"""
The part of the suite one of several parallel runs takes, so a slow runner can run the
suite as several jobs at once. Loaded as a pytest plugin (``-p``), it adds the options
and leaves out the tests another shard holds.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from enum import StrEnum

import pytest
import xdist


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


# %% the shard

GROUP_MARKER = "xdist_group"
"""
The mark of pytest-xdist naming the group of a test, whose tests share something costly
to prepare.
"""


@dataclass(frozen=True, kw_only=True)
class SuiteShard:
    """
    One of :attr:`count` shards of the suite; every test falls in exactly one, and a
    group's tests all in the same.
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
    def from_options(cls, *, config: pytest.Config) -> SuiteShard:
        """
        :param config: The run's configuration.
        :return: The shard its options choose, the whole suite when they choose none.
        """
        return cls(
            index=config.getoption(SuiteShardOption.INDEX),
            count=config.getoption(SuiteShardOption.COUNT),
        )

    def holds(self, *, test_identifier: str) -> bool:
        """
        :param test_identifier: A test's node id, or the name of its group.
        :return: Whether the test falls in this shard, the same in every process.
        """
        return zlib.crc32(test_identifier.encode("utf-8")) % self.count == self.index

    def holds_item(self, *, item: pytest.Item) -> bool:
        """
        :param item: A collected test.
        :return: Whether it, or the group it is marked with, falls in this shard.
        """
        group = item.get_closest_marker(GROUP_MARKER)
        if group is None:
            return self.holds(test_identifier=item.nodeid)
        (group_name,) = (*group.args, *group.kwargs.values())
        return self.holds(test_identifier=group_name)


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


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """
    Leave out every test the run's shard does not hold.

    :param config: The run's configuration.
    :param items: The collected tests, narrowed in place.
    """
    shard = SuiteShard.from_options(config=config)
    held = [item for item in items if shard.holds_item(item=item)]
    left_out = [item for item in items if not shard.holds_item(item=item)]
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
