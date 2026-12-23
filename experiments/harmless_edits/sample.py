"""
The pull requests of the experiment, as the draw records them, and the clones they are
read from.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange, FileChange
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

# %% where things are

EXPERIMENT_DIRECTORY = Path(__file__).resolve().parent
"""
The directory holding the experiment.
"""

DATA_DIRECTORY = EXPERIMENT_DIRECTORY / "data"
"""
The directory holding everything the experiment recorded.
"""


class PythonSuffix(StrEnum):
    """
    The file name suffixes counted as Python.
    """

    MODULE = ".py"
    """
    A module.
    """

    STUB = ".pyi"
    """
    A stub holding type hints only.
    """


# %% the drawn pull requests


class DrawnPullRequest(ValidatedJSONModel):
    """
    One merged pull request of the sample.
    """

    project: str
    """
    Its repository as ``owner/name``.
    """

    number: int
    """
    Its number in that repository.
    """

    base_commit: str
    """
    The commit its default branch was at right before it landed.
    """

    landed_commit: str
    """
    The commit it landed as.
    """

    is_read_twice: bool
    """
    Whether two readers mark it.
    """

    @property
    def identifier(self) -> str:
        """
        A name for it that is safe in a path.
        """
        return f"{self.project.replace('/', '__')}-{self.number}"

    def commits(self, clones: Path) -> CommitRange:
        """
        :param clones: The directory holding a clone of each project.
        :return: The change it made to its default branch.
        """
        clone = clones / self.project.replace("/", "__")
        return CommitRange(
            GitCommandRunner(clone), self.base_commit, self.landed_commit
        )


class Sample(ValidatedJSONModel):
    """
    Every pull request drawn.
    """

    pull_requests: tuple[DrawnPullRequest, ...]
    """
    The pull requests, in the order drawn.
    """

    @classmethod
    def drawn(cls) -> Sample:
        """
        :return: The recorded sample.
        """
        return cls.from_json(json.loads(TextFile(SAMPLE_PATH).read()))


SAMPLE_PATH = DATA_DIRECTORY / "sample.json"
"""
Where the draw records the sample.
"""


# %% kinds of files


@dataclass(frozen=True)
class ChangedPath:
    """
    The path of a changed file, sorted into Python or not and test or source.
    """

    path: PurePosixPath
    """
    The path in its repository.
    """

    @property
    def is_python(self) -> bool:
        """
        Whether it is a Python file.
        """
        return self.path.suffix in set(PythonSuffix)

    @property
    def is_test(self) -> bool:
        """
        Whether it lies in a directory for tests or is named as a test.
        """
        directories = {"test", "tests", "testing", "test_support", "test-data"}
        return (
            bool(directories.intersection(self.path.parts[:-1]))
            or self.path.name.startswith("test_")
            or self.path.stem.endswith("_test")
            or self.path.name == "conftest.py"
        )


def python_changed_lines(changes: tuple[FileChange, ...]) -> int:
    """
    :param changes: The files a pull request changes.
    :return: The lines it adds to and removes from Python files.
    """
    return sum(
        change.changed_lines for change in changes if ChangedPath(change.path).is_python
    )
