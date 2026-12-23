"""
One commit of a repository, as the rules that read all of it at once see it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.code_catalogue.catalogue import CommitCatalogue, CommitCatalogueReader
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    ClassDefinition,
    FunctionDefinition,
)
from basstler.code_catalogue.references import DefinitionPlace
from basstler.cross_file_rules.code_bodies import CodeBody
from basstler.cross_file_rules.hierarchy import ClassHierarchy
from basstler.git.commands import GitCommandRunner

TEST_DIRECTORIES = frozenset({"tests", "test", "test_support"})
"""
The names of the directories holding only tests and what they share.
"""


@dataclass(frozen=True)
class RepositoryCode:
    """
    The definitions of one commit with the code they were read from.
    """

    reader: CommitCatalogueReader
    """
    What reads the commit.
    """

    left_out: tuple[PurePosixPath, ...] = ()
    """
    The directories whose code is no part of the repository's own, such as samples the
    tests read.
    """

    @classmethod
    def at_revision(
        cls, checkout: Path, revision: str, left_out: tuple[PurePosixPath, ...] = ()
    ) -> RepositoryCode:
        """
        :param checkout: The checkout holding the commit.
        :param revision: The commit, by any name git resolves.
        :param left_out: As :attr:`left_out`.
        :return: Its code.
        """
        return cls(
            CommitCatalogueReader.at_revision(GitCommandRunner(checkout), revision),
            left_out,
        )

    def is_own_file(self, file: PurePosixPath) -> bool:
        """
        :param file: A file of the commit.
        :return: Whether it is in none of the directories left out.
        """
        return self.left_out_set.isdisjoint(file.parents)

    @cached_property
    def left_out_set(self) -> frozenset[PurePosixPath]:
        """
        :attr:`left_out`, to look a directory up in.
        """
        return frozenset(self.left_out)

    @cached_property
    def catalogue(self) -> CommitCatalogue:
        """
        The commit's definitions.
        """
        return self.reader.catalogue()

    @cached_property
    def functions(self) -> tuple[FunctionDefinition, ...]:
        """
        The commit's functions and methods.
        """
        return tuple(
            one
            for one in self.catalogue.definitions
            if isinstance(one, FunctionDefinition) and self.is_own_file(one.file)
        )

    @cached_property
    def classes(self) -> tuple[ClassDefinition, ...]:
        """
        The commit's classes.
        """
        return tuple(
            one
            for one in self.catalogue.definitions
            if isinstance(one, ClassDefinition) and self.is_own_file(one.file)
        )

    @cached_property
    def by_place(self) -> Mapping[DefinitionPlace, AnyDefinition]:
        """
        Every definition by its name and file, the last of a name holding.
        """
        return {one.place: one for one in self.catalogue.definitions}

    @cached_property
    def hierarchy(self) -> ClassHierarchy:
        """
        What the commit's classes inherit.
        """
        return ClassHierarchy(self.classes, self.functions)

    @cached_property
    def bodies(self) -> tuple[CodeBody, ...]:
        """
        Every body of every file that parses.
        """
        return tuple(
            body
            for file, module in self.reader.modules.items()
            if self.is_own_file(file)
            for body in CodeBody.all_in(module)
        )

    def lines(self, definition: AnyDefinition) -> tuple[str, ...]:
        """
        :param definition: A definition of the commit.
        :return: Its source, line by line.
        """
        source = self.reader.sources[definition.file].text.splitlines()
        return tuple(source[definition.lines.first - 1 : definition.lines.last])

    @staticmethod
    def is_test_file(file: PurePosixPath) -> bool:
        """
        :param file: A file of the commit.
        :return: Whether it holds only tests or what they share.
        """
        return (
            not TEST_DIRECTORIES.isdisjoint(file.parts)
            or file.name.startswith("test_")
            or file.name == "conftest.py"
        )
