"""
The sample project the suites of the code catalogue and of its questions read.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

from .constants.paths import CodeCatalogueSample


class SampleFile(StrEnum):
    """
    The files of the sample project the tests name.
    """

    PACKAGE = "src/shapes/__init__.py"
    AREAS = "src/shapes/areas.py"
    COLOURS = "src/shapes/colours.py"
    UNPARSABLE = "src/shapes/unparsable.py"
    SCRIPT = "tools/report.py"

    @property
    def path(self) -> PurePosixPath:
        """
        The file, from the project's root.
        """
        return PurePosixPath(self)


@dataclass(frozen=True)
class SampleCommits:
    """
    The two versions of the sample project, committed one after the other.
    """

    git: GitCommandRunner
    """
    The checkout holding both.
    """

    base: str
    """
    The commit of the base version.
    """

    head: str
    """
    The commit of the head version.
    """

    @classmethod
    def create(cls, directory: Path) -> SampleCommits:
        """
        :param directory: An empty directory.
        :return: Both versions, committed in a repository made there.
        """
        git = GitCommandRunner(directory)
        git.run("init", "--quiet")
        git.run("config", "user.name", "Test Author")
        git.run("config", "user.email", "author@example.com")
        base = git.commit_files(None, cls.files(CodeCatalogueSample.BASE_TREE), "Base")
        head = git.commit_files(base, cls.files(CodeCatalogueSample.HEAD_TREE), "Head")
        return cls(git, base, head)

    @staticmethod
    def files(tree: Path) -> dict[str, str]:
        """
        :param tree: One version of the project.
        :return: The text of each of its files, the module that does not parse among
            them.
        """
        return {
            file.relative_to(tree).as_posix(): TextFile(file).read().rstrip("\n")
            for file in tree.rglob("*")
            if file.is_file() and "__pycache__" not in file.parts
        } | {
            SampleFile.UNPARSABLE: TextFile(CodeCatalogueSample.UNPARSABLE)
            .read()
            .rstrip("\n")
        }
