"""
An experiment as it is committed in its folder.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePosixPath

from experiment_rules.file_content import JSONContent, parse_yaml
from experiment_rules.log import ExperimentLog, LeftOutRuns
from experiment_rules.plan import Plan
from experiment_rules.record import Problem, Record
from experiment_rules.repository import FileVersion, Repository, literal_pathspec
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

    further_parts: tuple[str, ...] = ()
    """
    The names in the file that no rule asks for.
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
            absent = Problem(place, "is not committed, or is only a link")
            return cls(place, None, (absent, *missing))
        content = (folder / place).read_bytes()
        if place.endswith(".json"):
            parsed = JSONContent.parse(content=content, place=place)
            if parsed.problems:
                return cls(place, None, parsed.problems)
            data = parsed.value
        else:
            data = parse_yaml(content=content, place=place)
        problems = record_type.shape_problems(data=data, place=place)
        if problems:
            return cls(place, None, problems)
        return cls(
            place,
            record_type.from_data(data=data),
            (),
            record_type.further_parts(data=data),
        )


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
        entries = sorted((self.copy / ExperimentFile.RUNS).glob("*"))
        folders = [entry for entry in entries if entry.is_dir()]
        return {
            folder.name: ReadRecord.from_file(
                folder=self.copy,
                place=self.record_place(run=folder.name),
                record_type=Run,
            )
            for folder in folders
        }

    @cached_property
    def results(self) -> JSONContent:
        """
        The results file's named parts.
        """
        place = ExperimentFile.RESULTS
        location = self.copy / place
        if not location.is_file():
            absent = Problem(place, "is not committed, or is only a link")
            return JSONContent(None, (absent,))
        parsed = JSONContent.parse(content=location.read_bytes(), place=place)
        if parsed.problems or isinstance(parsed.value, dict):
            return parsed
        return JSONContent(None, (Problem(place, "has no named parts"),))

    @staticmethod
    def record_place(*, run: str) -> str:
        """
        :param run: The name of a run's folder.
        :return: Where its record is, seen from the experiment's folder.
        """
        return f"{ExperimentFile.RUNS}/{run}/{ExperimentFile.RUN_RECORD}"

    @property
    def left_out(self) -> tuple[LeftOutRuns, ...]:
        """
        The runs that do not count, as the log gives them.
        """
        return self.log.record.left_out if self.log.record else ()

    @cached_property
    def counted_runs(self) -> dict[str, Run]:
        """
        The complete records that count, by the name of the run's folder.
        """
        return {
            name: read.record
            for name, read in self.runs.items()
            if read.record
            and not any(
                block.includes(run=read.record, folder_name=name)
                for block in self.left_out
            )
        }

    def versions(self, *, place: str) -> tuple[FileVersion, ...]:
        """
        :param place: A file or folder, seen from the experiment's folder.
        :return: Every committed version of the files there, the newest first.
        """
        return self.repository.versions(
            commit=self.commit, pathspec=literal_pathspec(path=self.folder / place)
        )
