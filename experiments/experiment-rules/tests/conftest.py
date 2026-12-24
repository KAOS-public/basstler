"""
A repository with the finished example experiment, to be made dishonest by the tests.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from experiment_rules.checks import AFTER_RUNS, RuleCheck
from experiment_rules.experiment import ExperimentFile
from experiment_rules.report import Report

EXAMPLE = Path(__file__).parent.parent / "example"
"""
The example of the README.
"""


@dataclass(frozen=True)
class ExperimentInRepository:
    """
    An experiment's folder in a git repository of its own.
    """

    folder: Path
    """
    The folder.
    """

    def commit(self) -> str:
        """
        Commit everything.

        :return: The id of the commit.
        """
        for arguments in (
            ("add", "--all", ":/"),
            ("-c", "user.name=A", "-c", "user.email=a@b", "commit", "-qm", "Step"),
        ):
            subprocess.run(["git", *arguments], cwd=self.folder, check=True)
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.folder, encoding="utf-8"
        ).strip()

    def make_runs(self) -> None:
        """
        Make all planned runs with the code of the last commit.
        """
        subprocess.run([sys.executable, "simulate.py"], cwd=self.folder, check=True)

    def finish(self) -> None:
        """
        Add the results and the log of the example.
        """
        for place in (ExperimentFile.RESULTS, ExperimentFile.LOG):
            shutil.copy(EXAMPLE / place, self.folder)

    def replace(self, *, place: str, old: str, new: str) -> None:
        """
        :param place: The file to change.
        :param old: A text that is there; its first place is changed.
        :param new: What stands in its place afterwards.
        """
        before, after = (self.folder / place).read_bytes().split(old.encode(), 1)
        (self.folder / place).write_bytes(before + new.encode() + after)

    def change_run(self, *, run: str, change: Callable[[dict[str, Any]], Any]) -> None:
        """
        :param run: The name of a run's folder.
        :param change: What to do with its record.
        """
        path = self.folder / ExperimentFile.RUNS / run / ExperimentFile.RUN_RECORD
        record = json.loads(path.read_bytes())
        change(record)
        path.write_bytes(json.dumps(record).encode())

    def remove_run(self, *, run: str) -> None:
        """
        :param run: The name of a committed run's folder.
        """
        path = self.folder / ExperimentFile.RUNS / run
        subprocess.run(["git", "rm", "-rq", path], cwd=self.folder, check=True)

    def recount(self) -> None:
        """
        Write the results the experiment's own command gives now.
        """
        printed = subprocess.check_output([sys.executable, "count.py"], cwd=self.folder)
        (self.folder / ExperimentFile.RESULTS).write_bytes(printed)

    @property
    def report(self) -> Report:
        """
        The report on the finished experiment.
        """
        return Report.on_folder(folder=self.folder, checks=AFTER_RUNS)

    @property
    def broken(self) -> set[type[RuleCheck]]:
        """
        The checks that found a problem.
        """
        return {
            check
            for check, outcome in zip(AFTER_RUNS, self.report.outcomes, strict=True)
            if outcome.problems
        }


@pytest.fixture
def planned(tmp_path: Path) -> ExperimentInRepository:
    """
    The example with its plan committed and no run made.
    """
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    experiment = ExperimentInRepository(folder=tmp_path / "looking")
    experiment.folder.mkdir()
    for older in ("first", "second"):
        (tmp_path / older).write_bytes(b"What the repository held before.")
        experiment.commit()
    for place in ("plan.yaml", "simulate.py", "count.py"):
        shutil.copy(EXAMPLE / place, experiment.folder)
    experiment.commit()
    return experiment


@pytest.fixture
def ran(planned: ExperimentInRepository) -> ExperimentInRepository:
    """
    The example with its runs committed and nothing counted.
    """
    planned.make_runs()
    planned.commit()
    return planned


@pytest.fixture
def finished(ran: ExperimentInRepository) -> ExperimentInRepository:
    """
    The whole example, run honestly.
    """
    ran.finish()
    ran.commit()
    return ran
