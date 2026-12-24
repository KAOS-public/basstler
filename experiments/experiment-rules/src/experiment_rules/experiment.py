"""
An experiment as it is committed in its folder.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from experiment_rules.log import ExperimentLog
from experiment_rules.plan import Plan
from experiment_rules.record import Problem, Record
from experiment_rules.repository import FileVersion, Repository
from experiment_rules.run import Run


class ExperimentFile(StrEnum):
    """
    The files and folders with a fixed name in an experiment's folder.
    """

    PLAN = "plan.yaml"
    LOG = "log.yaml"
    RESULTS = "results.json"
    RUNS = "runs"
    RUN_RECORD = "run.json"
    READ_ME = "README.md"


@dataclass(frozen=True)
class ReadRecord[RecordType: Record]:
    """
    What reading one file gave.
    """

    place: str
    """
    The file, seen from the experiment's folder.
    """

    record: RecordType | None
    """
    What it holds; ``None`` where the file is missing or malformed.
    """

    problems: tuple[Problem, ...]
    """
    What is missing or malformed.
    """

    @classmethod
    def from_file(
        cls, *, folder: Path, place: str, record_type: type[RecordType]
    ) -> ReadRecord[RecordType]:
        """
        :param folder: The experiment's folder.
        :param place: The file, seen from that folder.
        :param record_type: What the file should hold.
        """
        if not (folder / place).is_file():
            missing = record_type.shape_problems(data={}, place=place)
            return cls(place, None, (Problem(place, "is not committed"), *missing))
        data = cls.parsed(content=(folder / place).read_bytes(), place=place)
        problems = record_type.shape_problems(data=data, place=place)
        return cls(
            place, None if problems else record_type.from_data(data=data), problems
        )

    @staticmethod
    def parsed(*, content: bytes, place: str) -> Any:
        """
        :param content: The bytes of a file.
        :param place: The file, whose ending names its format.
        """
        is_json = place.endswith(".json")
        return json.loads(content) if is_json else yaml.safe_load(content)


@dataclass(frozen=True)
class Experiment:
    """
    The committed state of one experiment.
    """

    repository: Repository
    """
    The repository it lives in.
    """

    commit: str
    """
    The commit that is looked at.
    """

    folder: PurePosixPath
    """
    Its folder, seen from the repository's root.
    """

    copy: Path
    """
    A copy of that folder as committed.
    """

    @cached_property
    def plan(self) -> ReadRecord[Plan]:
        """
        Its plan.
        """
        return ReadRecord.from_file(
            folder=self.copy, place=ExperimentFile.PLAN, record_type=Plan
        )

    @cached_property
    def log(self) -> ReadRecord[ExperimentLog]:
        """
        What was written down after the plan.
        """
        return ReadRecord.from_file(
            folder=self.copy, place=ExperimentFile.LOG, record_type=ExperimentLog
        )

    @cached_property
    def runs(self) -> dict[str, ReadRecord[Run]]:
        """
        The record of each run, by the name of its folder.
        """
        folders = sorted((self.copy / ExperimentFile.RUNS).glob("*"))
        return {
            folder.name: ReadRecord.from_file(
                folder=self.copy,
                place=self.record_place(run=folder.name),
                record_type=Run,
            )
            for folder in folders
        }

    @cached_property
    def results(self) -> dict[str, Any] | None:
        """
        The results file's named parts, or ``None`` where it holds none.
        """
        location = self.copy / ExperimentFile.RESULTS
        content = json.loads(location.read_bytes()) if location.is_file() else None
        return content if isinstance(content, dict) else None

    @staticmethod
    def record_place(*, run: str) -> str:
        """
        :param run: The name of a run's folder.
        :return: Where its record is, seen from the experiment's folder.
        """
        return f"{ExperimentFile.RUNS}/{run}/{ExperimentFile.RUN_RECORD}"

    def is_left_out(self, *, run: Run) -> bool:
        """
        :param run: A run with a record.
        :return: Whether the log says that it does not count.
        """
        blocks = self.log.record.left_out if self.log.record else ()
        return any(run.key in block.run_keys for block in blocks)

    @cached_property
    def counted_runs(self) -> dict[str, Run]:
        """
        The complete records that count, by the name of the run's folder.
        """
        return {
            name: read.record
            for name, read in self.runs.items()
            if read.record and not self.is_left_out(run=read.record)
        }

    def versions(self, *, place: str) -> tuple[FileVersion, ...]:
        """
        :param place: A file or folder, seen from the experiment's folder.
        :return: Every committed version of the files there, the newest first.
        """
        return self.repository.versions(commit=self.commit, path=self.folder / place)
