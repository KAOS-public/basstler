"""
The errors the shared test helpers raise.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest
from krrood.exceptions import DataclassException

from basstler.package_map import Distribution

# %% the suite's own environment


@dataclass(kw_only=True)
class IncompleteSuiteEnvironmentError(DataclassException, RuntimeError):
    """
    Raised when a stand-in for the package's environment would run an interpreter that
    lacks the full package, so a session start would install it into the suite's own
    environment while the suite runs.
    """

    interpreter: Path
    """
    The interpreter running the suite.
    """

    def error_message(self) -> str:
        return (
            f"{self.interpreter} has no {Distribution.META_PACKAGE} distribution "
            "installed, so a session start run against it would install it into the "
            "environment running this suite"
        )

    def suggest_correction(self) -> str:
        return (
            f"run the test in the tests of the {Distribution.META_PACKAGE} distribution, "
            "whose environment holds every distribution"
        )


# %% fixture plans


@dataclass(kw_only=True)
class UnknownFixtureItemError(DataclassException, KeyError):
    """
    Raised when a fixture plan's manifest holds no item of the id asked for.
    """

    plan_identifier: str
    """
    The fixture plan searched.
    """

    item_identifier: str
    """
    The id no item of it holds.
    """

    def error_message(self) -> str:
        return (
            f"no item {self.item_identifier!r} in fixture plan {self.plan_identifier!r}"
        )

    def suggest_correction(self) -> str:
        return "add the item to the fixture plan's manifest, or ask for one it holds"


# %% splitting the suite


@dataclass(kw_only=True)
class ShardOutOfRangeError(DataclassException, pytest.UsageError):
    """
    Raised when the suite is asked to run a shard it is not split into.
    """

    index: int
    """
    The shard asked for, counting from zero.
    """

    count: int
    """
    How many shards the suite is split into.
    """

    def error_message(self) -> str:
        return f"shard {self.index} is not one of the suite's {self.count} shards"

    def suggest_correction(self) -> str:
        return f"run a shard from 0 to {self.count - 1}"
