"""
What a probed run is told, and the files it writes.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path


class ProbeFile(StrEnum):
    """
    The files of a run's directory; those starting with a dot are suffixes.
    """

    SETTINGS = "settings.json"
    OUTCOMES = "outcomes.jsonl"
    CALLS = ".calls.jsonl"
    CURRENT_TEST = ".current-test"
    REPLAY = "replay.json"
    MADE_UP = "made-up.json"


ENVIRONMENT_FILE = "behaviour-diff-run"
"""
The file at the root of an environment naming the directory of the run using it now. A test
may clear the environment variables of a program it starts, but not this.
"""


@dataclass(frozen=True)
class RecordingLimits:
    """
    How much of what runs is recorded.
    """

    calls_for_each_test: int = 25
    """
    How many calls of one function are recorded for one test.
    """

    calls_for_each_process: int = 600
    """
    How many calls of one function one process records.
    """

    records_values: bool = True
    """
    Whether arguments, results and effects are recorded, rather than only that a call was
    made and which lines it ran.
    """

    seconds_for_each_file: float | None = None
    """
    How long one process runs the tests of one file before it leaves out the rest of them,
    ``None`` for no limit.
    """


@dataclass(frozen=True)
class ProbeSettings:
    """
    What the processes of one run record.
    """

    root: str
    """
    The checkout the run's code is in.
    """

    functions: dict[str, str]
    """
    The name each recorded function is reported by, by its file within the checkout and its
    qualified name.
    """

    limits: RecordingLimits = field(default_factory=RecordingLimits)
    """
    How much is recorded.
    """

    tests: list[str] | None = None
    """
    The tests that run, in their order, ``None`` for every one collected.
    """

    def write(self, directory: Path) -> None:
        """
        :param directory: The run's directory.
        """
        (directory / ProbeFile.SETTINGS).write_text(
            json.dumps(asdict(self)), encoding="utf-8"
        )

    @classmethod
    def read(cls, directory: Path) -> ProbeSettings:
        """
        :param directory: The run's directory.
        :return: What it was told.
        """
        text = (directory / ProbeFile.SETTINGS).read_text(encoding="utf-8")
        values = json.loads(text)
        limits = RecordingLimits(**values.pop("limits"))
        return cls(**values, limits=limits)
