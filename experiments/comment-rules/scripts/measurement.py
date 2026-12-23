"""
What the measurements of the rules read and write: projects, findings, samples and
verdicts.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Self

from basstler.code_rules.rules.code_quality import CodeQualityRules
from basstler.code_rules.source_checker import SurveyedChecker
from basstler.json_model import ValidatedJSONModel
from basstler.locations import PathEnumeration
from basstler.text_file import TextFile

# %% the files


class ExperimentFile(PathEnumeration):
    """
    The files of the experiment.
    """

    DIRECTORY = Path(__file__).resolve().parent.parent
    """
    The experiment's directory.
    """

    DATA = DIRECTORY / "data"
    """
    Every number's source.
    """

    PROMPTS = DIRECTORY / "prompts"
    """
    What the readers and writers are told.
    """

    PROJECTS = DATA / "projects.json"
    """
    The projects read.
    """

    COUNTS = DATA / "counts.jsonl"
    """
    How much of each project was read.
    """

    FINDINGS = DATA / "findings.jsonl"
    """
    Every finding in every project.
    """

    SAMPLES = DATA / "samples.jsonl"
    """
    The findings drawn, with the code shown to the readers.
    """

    VERDICTS = DATA / "verdicts.jsonl"
    """
    What each reader says of each finding drawn.
    """


# %% records kept one a line


class Record(ValidatedJSONModel):
    """
    A line of a data file.
    """

    @classmethod
    def read_all(cls, *, path: Path) -> list[Self]:
        """
        :param path: A file with one JSON object a line, or none yet.
        :return: The records in it.
        """
        if not path.exists():
            return []
        return [
            cls.from_json(data=json.loads(line))
            for line in TextFile(path=path).read().splitlines()
        ]

    @staticmethod
    def write_all(*, records: Iterable[Record], path: Path) -> None:
        """
        :param records: What the file holds from now on.
        """
        lines = [json.dumps(record.to_json(), ensure_ascii=False) for record in records]
        TextFile(path=path).write(text="".join(f"{line}\n" for line in lines))


# %% what is read


class Project(ValidatedJSONModel):
    """
    A project at one commit.
    """

    name: str
    """
    What it is called here.
    """

    address: str
    """
    Where it is cloned from.
    """

    commit: str
    """
    The commit read.
    """

    left_out: str | None = None
    """
    The start of the paths not counted, whose code breaks rules on purpose.
    """


class ProjectList(ValidatedJSONModel):
    """
    The projects measured.
    """

    projects: tuple[Project, ...]
    """
    Each project.
    """

    @classmethod
    def from_file(cls) -> ProjectList:
        """
        :return: The projects of :attr:`ExperimentFile.PROJECTS`.
        """
        return cls.from_json(
            data=json.loads(TextFile(path=ExperimentFile.PROJECTS).read())
        )


class ProjectCount(Record):
    """
    How much of a project was read.
    """

    project_name: str
    """
    Its name.
    """

    files: int
    """
    How many Python files.
    """

    lines: int
    """
    How many lines they have.
    """

    unparsed_files: int
    """
    How many files are not valid Python.
    """


# %% what is found


class Finding(Record):
    """
    One place a checker reports.
    """

    project_name: str
    """
    The project it is in.
    """

    rule: str
    """
    The rule it breaks.
    """

    path: str
    """
    Its file, from the project's root.
    """

    first_line: int
    """
    Its first line.
    """

    last_line: int
    """
    Its last line.
    """

    description: str
    """
    What the checker says.
    """


class DrawnFinding(Record):
    """
    A finding as the readers see it.
    """

    identifier: str
    """
    The rule, the draw and the place in it.
    """

    finding: Finding
    """
    The finding.
    """

    code: str
    """
    The code around it, and the classes the finding names.
    """


class Verdict(Record):
    """
    What one reader says of one finding.
    """

    identifier: str
    """
    :attr:`DrawnFinding.identifier`.
    """

    reader: str
    """
    Who read it.
    """

    accept: bool
    """
    Whether the finding is right and the code better once changed.
    """

    reason: str
    """
    Why, in a few words.
    """


# %% the rules


def measured_checkers() -> dict[str, tuple[SurveyedChecker, str]]:
    """
    :return: Each checker measured with its rule's text, by the rule's name.
    """
    return {
        rule.checker.rule_name: (rule.checker, rule.statement)
        for section in CodeQualityRules.descendants
        for rule in section
        if isinstance(rule.checker, SurveyedChecker)
    }
