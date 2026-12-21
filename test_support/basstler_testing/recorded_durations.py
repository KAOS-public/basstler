"""
The seconds each test took, which the suite's shards balance their shares by.

Usage, to join the records of several shards into one:
    python -m basstler_testing.recorded_durations <joined.json> <shard.json>...

.. note:: Imports only the standard library, since every suite's environment loads it,
    the build hook's among them, which holds no other distribution.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

QUICK_TEST_SECONDS = 0.1
"""
Under these seconds a test is quick: the joined record leaves it out, and it weighs this
much, as does a test with no record.
"""


@dataclass(frozen=True)
class RecordedDurations:
    """
    The seconds each test took to set up, run and tear down, by node id.
    """

    seconds: dict[str, float]
    """
    The seconds each test took, by its node id.
    """

    @classmethod
    def read(cls, path: Path) -> RecordedDurations:
        """
        :return: The record :meth:`write` wrote at *path*.
        """
        return cls(**json.loads(path.read_bytes()))

    def write(self, path: Path) -> None:
        """
        Write the record to *path*, its tests in name order.
        """
        content = json.dumps(asdict(self), indent=2, sort_keys=True) + "\n"
        path.write_bytes(content.encode("utf-8"))

    def merged_with(self, other: RecordedDurations) -> RecordedDurations:
        """
        :param other: A later record.
        :return: Both records, *other*'s duration of a test replacing this one's.
        """
        return RecordedDurations({**self.seconds, **other.seconds})

    def slow_tests(self) -> RecordedDurations:
        """
        :return: The record without its quick tests.
        """
        return RecordedDurations(
            {
                identifier: seconds
                for identifier, seconds in self.seconds.items()
                if seconds >= QUICK_TEST_SECONDS
            }
        )

    def seconds_of(self, identifier: str) -> float:
        """
        :param identifier: A test's node id.
        :return: Its recorded seconds, :data:`QUICK_TEST_SECONDS` for a quicker test and
            for one with no record.
        """
        return max(self.seconds.get(identifier, 0.0), QUICK_TEST_SECONDS)


def join_records() -> None:
    """
    Write the slow tests of the records named on the command line to the first path it
    names.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("joined", type=Path, help="The record to write.")
    parser.add_argument("records", type=Path, nargs="+", help="The records to join.")
    arguments = parser.parse_args()
    joined = RecordedDurations({})
    for record in arguments.records:
        joined = joined.merged_with(RecordedDurations.read(record))
    joined.slow_tests().write(arguments.joined)


if __name__ == "__main__":
    join_records()
