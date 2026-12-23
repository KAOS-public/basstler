"""
The files of one version that declare what users rely on, read from git without checking
the version out or running any of it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commit_range import CommitRange
from basstler.github.release_decision.python_declarations import (
    SOURCE_DIRECTORY,
    ParsedModule,
    PythonDeclarations,
)

# %% which files


class ReadSuffix(StrEnum):
    """
    The suffixes of the files whose content is read.
    """

    PYTHON = ".py"
    """
    Python source.
    """

    SHELL = ".sh"
    """
    A shell script.
    """

    JSON = ".json"
    """
    JSON, such as the plugin's hook registrations.
    """

    YAML = ".yml"
    """
    YAML, such as a workflow.
    """

    TOML = ".toml"
    """
    TOML, such as a distribution's metadata.
    """

    EXAMPLE = ".example"
    """
    An example of a file users fill in.
    """


class TestDirectory(StrEnum):
    """
    The directories holding what only tests use.
    """

    TESTS = "tests"
    """
    The tests of a distribution.
    """

    TEST_SUPPORT = "test_support"
    """
    What the tests of several distributions share.
    """


# %% the files of one version


@dataclass(frozen=True, kw_only=True, eq=False)
class VersionFiles:
    """
    The files of one version outside its tests.
    """

    paths: frozenset[PurePosixPath]
    """
    Every file's path from the repository's root.
    """

    texts: dict[PurePosixPath, str]
    """
    The content of the files with a :class:`ReadSuffix`.
    """

    modules: dict[PurePosixPath, ParsedModule]
    """
    The importable modules among them.
    """

    @cached_property
    def python(self) -> PythonDeclarations:
        """
        What the importable modules declare.
        """
        return PythonDeclarations(
            modules=tuple(self.modules[path] for path in sorted(self.modules))
        )

    def texts_named(self, *, pattern: str) -> list[tuple[PurePosixPath, str]]:
        """
        :param pattern: A path pattern, as :meth:`pathlib.PurePath.match` reads it.
        :return: The path and content of every file matching it, in path order.
        """
        return [
            (path, text)
            for path, text in sorted(self.texts.items())
            if path.match(pattern)
        ]


# %% both versions of a change


@dataclass(frozen=True, kw_only=True, eq=False)
class ChangedVersions:
    """
    The two versions a change lies between, reading what they share once.
    """

    commits: CommitRange
    """
    The change.
    """

    @staticmethod
    def is_read(path: PurePosixPath) -> bool:
        """
        :param path: A file's path from the repository's root.
        :return: Whether its content can declare something users rely on.
        """
        return path.suffix in ReadSuffix and not set(path.parts) & set(TestDirectory)

    @staticmethod
    def is_module(path: PurePosixPath) -> bool:
        """
        :param path: A file's path from the repository's root.
        :return: Whether it holds a module users can import.
        """
        return path.suffix == ReadSuffix.PYTHON and SOURCE_DIRECTORY in path.parts

    @cached_property
    def changed_paths(self) -> frozenset[PurePosixPath]:
        """
        Where every changed file is in the head and was in the base.
        """
        return frozenset(
            path
            for change in self.commits.file_changes()
            for path in (change.path, change.previous_path)
            if path is not None
        )

    @cached_property
    def head(self) -> VersionFiles:
        """
        The version after the change.
        """
        return self.read_version(
            commit=self.commits.head_commit,
            paths=self.commits.head_tree.file_paths,
            shared=None,
        )

    @cached_property
    def base(self) -> VersionFiles:
        """
        The version before the change.
        """
        return self.read_version(
            commit=self.commits.base_commit,
            paths=self.commits.base_tree.file_paths,
            shared=self.head,
        )

    def read_version(
        self,
        *,
        commit: str,
        paths: frozenset[PurePosixPath],
        shared: VersionFiles | None,
    ) -> VersionFiles:
        """
        :param commit: The version's commit.
        :param paths: Every file of it.
        :param shared: A version already read, whose unchanged files are taken over.
        :return: The version's files.
        """
        texts: dict[PurePosixPath, str] = {}
        modules: dict[PurePosixPath, ParsedModule] = {}
        for path in sorted(filter(self.is_read, paths)):
            reused = (
                shared is not None
                and path not in self.changed_paths
                and path in shared.texts
            )
            texts[path] = (
                shared.texts[path]
                if reused
                else self.commits.git.run("show", f"{commit}:{path.as_posix()}")
            )
            if self.is_module(path):
                modules[path] = (
                    shared.modules[path]
                    if reused
                    else ParsedModule.parse(path=path, text=texts[path])
                )
        return VersionFiles(paths=paths, texts=texts, modules=modules)
