"""
What one run of an experiment stores.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

from experiment_rules.file_content import JSONContent
from experiment_rules.plan import RunKey, SavedFileKind
from experiment_rules.record import Problem, Record, Text


class SavedFile(Record):
    """
    One file a run saved.
    """

    path: Text
    """
    Where it is, seen from the run's folder.
    """

    sha256: Text
    """
    The SHA-256 hash of its bytes, in hexadecimal digits.
    """

    def problems(self, *, run_folder: Path, place: str) -> Iterable[Problem]:
        """
        :param run_folder: The folder of the run.
        :param place: The run's record.
        :return: Why the file is not the one the run saved.
        """
        location = (run_folder / self.path).resolve()
        if not location.is_relative_to(run_folder.resolve()):
            yield Problem(place, f"names {self.path}, outside the run's folder")
        elif not location.is_file():
            yield Problem(place, f"names {self.path}, which is not committed")
        elif hashlib.sha256(location.read_bytes()).hexdigest() != self.sha256:
            yield Problem(place, f"has another hash than {self.path}")

    def is_empty(self, *, run_folder: Path) -> bool:
        """
        :param run_folder: The folder of the run, which holds the file.
        :return: Whether nothing is in the file, as after a crash.
        """
        return not (run_folder / self.path).read_bytes().strip()


class Decision(Record, config={"extra": "ignore"}):
    """
    One line of a decisions file; a line may hold more than these parts.
    """

    decision: Text
    """
    What was decided.
    """

    because: Text
    """
    The rule, note or earlier case behind it.
    """


class Run(Record, config={"extra": "ignore"}):
    """
    The record of one run; it may hold more than these parts.
    """

    code_commit: Text
    """
    The full id of the git commit whose code ran.
    """

    solution: Text
    """
    The id of the solution that ran.
    """

    case: Text
    """
    The case it ran on.
    """

    seed: int
    """
    The random seed, or the number of the repeat.
    """

    cost: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    """
    What it cost, in the unit of the plan's cost limit.
    """

    outcome: dict[str, Any]
    """
    What came out, as named values; empty only if the run does not count.
    """

    files: dict[Text, SavedFile]
    """
    The files it saved (path, sha256), by what they hold, of further kinds too.
    """

    @property
    def key(self) -> RunKey:
        """
        What tells it from the other runs.
        """
        return RunKey(solution=self.solution, case=self.case, seed=self.seed)

    def decision_problems(self, *, run_folder: Path, place: str) -> Iterable[Problem]:
        """
        :param run_folder: The folder of the run.
        :param place: The run's record.
        :return: The decisions that do not say what is behind them.
        """
        decisions = self.files[SavedFileKind.DECISIONS]
        content = (run_folder / decisions.path).read_bytes()
        for number, line in enumerate(content.splitlines(), start=1):
            decision = f"{place}, decision {number}"
            parsed = JSONContent.parse(content=line, place=decision)
            yield from parsed.problems or Decision.shape_problems(
                data=parsed.value, place=decision
            )
