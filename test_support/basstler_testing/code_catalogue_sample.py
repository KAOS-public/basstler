"""
The sample project the suites of the code catalogue and of its questions read.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.code_catalogue.catalogue import CommitCatalogue, CommitCatalogueReader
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
    PROJECT = "pyproject.toml"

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
        git = cls.empty_repository(directory)
        base = git.commit_files(None, cls.files(CodeCatalogueSample.BASE_TREE), "Base")
        head_files = cls.files(CodeCatalogueSample.HEAD_TREE)
        head_files[SampleFile.UNPARSABLE] += "\n# edited"
        head = git.commit_files(base, head_files, "Head")
        return cls(git, base, head)

    @staticmethod
    def empty_repository(directory: Path) -> GitCommandRunner:
        """
        :param directory: An empty directory.
        :return: The checkout of a repository made there, able to commit.
        """
        git = GitCommandRunner(directory)
        git.run("init", "--quiet")
        git.run("config", "user.name", "Test Author")
        git.run("config", "user.email", "author@example.com")
        return git

    @classmethod
    def catalogue_of(cls, directory: Path, tree: Path) -> CommitCatalogue:
        """
        :param directory: An empty directory.
        :param tree: A project's files, each named with a further ``.txt``.
        :return: The catalogue of a commit of them, made in a repository there.
        """
        return cls.reader_of(directory, tree).catalogue()

    @classmethod
    def reader_of(cls, directory: Path, tree: Path) -> CommitCatalogueReader:
        """
        :param directory: An empty directory.
        :param tree: A project's files, each named with a further ``.txt``.
        :return: The reader of a commit of them, made in a repository there.
        """
        git = cls.empty_repository(directory)
        commit = git.commit_files(None, cls.snippets_in(tree), "Files")
        return CommitCatalogueReader.at_revision(git, commit)

    @classmethod
    def snippets_in(cls, tree: Path) -> dict[str, str]:
        """
        :param tree: A project's files, each named with a further ``.txt``.
        :return: The text of each, by its path in the project.
        """
        return {
            path.removesuffix(".txt"): text for path, text in cls.files_in(tree).items()
        }

    @classmethod
    def files(cls, tree: Path) -> dict[str, str]:
        """
        :param tree: One version of the project.
        :return: The text of each of its files, the module that does not parse among
            them.
        """
        return cls.files_in(tree) | {
            SampleFile.UNPARSABLE: TextFile(CodeCatalogueSample.UNPARSABLE)
            .read()
            .rstrip("\n")
        }

    @staticmethod
    def files_in(tree: Path) -> dict[str, str]:
        """
        :param tree: A directory.
        :return: The text of each file in it, by its path from the directory.
        """
        return {
            file.relative_to(tree).as_posix(): TextFile(file).read().rstrip("\n")
            for file in tree.rglob("*")
            if file.is_file() and "__pycache__" not in file.parts
        }
