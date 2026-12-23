"""
The plan splitting the single ``basstler`` package into a directory per distribution,
built from the tree it is applied to and read without importing any of it.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path

from basstler.code_modification.source_tree import SourceTree
from basstler.package_map import Distribution
from basstler.review_triage.locations import SinglePackageLocation
from basstler.locations import FileSuffix


class NamePrefix(StrEnum):
    """
    What the names of the workspace's distributions and test modules start with.
    """

    DISTRIBUTION = f"{Distribution.META_PACKAGE}-"
    """
    Starts every distribution's name but the meta-package's, which its directory leaves
    out.
    """

    TEST_MODULE = "test_"
    """
    Starts the name of a module holding tests.
    """


# %% the distributions the tree declares


@dataclass(frozen=True, kw_only=True)
class DeclaredDistributions:
    """
    The distribution each module of the package belongs to, as the tree's package map
    declares it.
    """

    distributions: Mapping[str, str]
    """
    The distribution's name, by the dotted name within the package of each module or
    subpackage it ships.
    """

    @classmethod
    def read(cls, *, tree: SourceTree) -> DeclaredDistributions:
        """
        :param tree: A tree holding :attr:`SinglePackageLocation.PACKAGE_MAP`.
        :return: The distributions its ``DistributionDeclaration`` calls declare.
        :raises KeyError: If the tree holds no package map.
        """
        module = ast.parse(tree.files[SinglePackageLocation.PACKAGE_MAP])
        names = {
            statement.targets[0].id: statement.value.value
            for node in ast.walk(module)
            if isinstance(node, ast.ClassDef) and node.name == "Distribution"
            for statement in node.body
            if isinstance(statement, ast.Assign)
            and isinstance(statement.value, ast.Constant)
        }
        distributions = {}
        for node in ast.walk(module):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "DistributionDeclaration"
            ):
                continue
            distribution = names[node.args[0].attr]
            modules = next(
                argument
                for argument in node.args
                if isinstance(argument, ast.Tuple)
                and all(isinstance(element, ast.Constant) for element in argument.elts)
            )
            for element in modules.elts:
                distributions[element.value] = distribution
        return cls(distributions=distributions)

    def distribution_of(self, *, module: tuple[str, ...]) -> str | None:
        """
        :param module: A dotted name within the package, split at its dots.
        :return: The distribution of the longest declared name *module* starts with,
            ``None`` when none is declared.
        """
        return next(
            (
                self.distributions[".".join(module[:length])]
                for length in range(len(module), 0, -1)
                if ".".join(module[:length]) in self.distributions
            ),
            None,
        )

    @property
    def directories(self) -> frozenset[str]:
        """
        The directory under :attr:`WorkspaceLocation.PACKAGES` of each distribution.
        """
        return frozenset(
            self.directory_name(distribution=distribution)
            for distribution in self.distributions.values()
        )

    @staticmethod
    def directory_name(*, distribution: str) -> str:
        """
        :param distribution: A distribution's name.
        :return: Its directory under :attr:`WorkspaceLocation.PACKAGES`.
        """
        return distribution.removeprefix(NamePrefix.DISTRIBUTION)

    def source_distribution(self, *, path: Path) -> str | None:
        """
        :param path: A file of the tree.
        :return: The distribution of the module or subpackage holding *path* under
            :attr:`SinglePackageLocation.SOURCE`, ``None`` for a file outside one.
        """
        if not path.is_relative_to(SinglePackageLocation.SOURCE):
            return None
        relative = path.relative_to(SinglePackageLocation.SOURCE)
        if len(relative.parts) == 1:
            return self.distribution_of(module=(relative.stem,))
        return self.distribution_of(module=relative.parent.parts)


# %% the templates


@dataclass(frozen=True, kw_only=True)
class TemplateReaders:
    """
    The distribution whose modules name each template of the tree.
    """

    tree: SourceTree
    """
    The single-package tree.
    """

    declared: DeclaredDistributions
    """
    The distribution of each of its modules.
    """

    def distribution_of(self, *, template: str) -> str | None:
        """
        :param template: A template's file name.
        :return: The one distribution whose modules name the template, through the
            class of :attr:`SinglePackageLocation.LOCATIONS` that holds it or as a
            string; ``None`` when no single one does.
        """
        holder = self.holding_classes.get(template)
        readers = self.name_readers.get(holder, frozenset()) if holder else frozenset()
        readers = readers or self.literal_readers.get(template, frozenset())
        return next(iter(readers)) if len(readers) == 1 else None

    @cached_property
    def holding_classes(self) -> dict[str, str]:
        """
        The class of :attr:`SinglePackageLocation.LOCATIONS` naming each template.
        """
        module = ast.parse(self.tree.files[SinglePackageLocation.LOCATIONS])
        return {
            constant.value: node.name
            for node in module.body
            if isinstance(node, ast.ClassDef)
            for constant in ast.walk(node)
            if isinstance(constant, ast.Constant)
            and isinstance(constant.value, str)
            and SinglePackageLocation.TEMPLATES / constant.value in self.tree.files
        }

    @cached_property
    def name_readers(self) -> dict[str, frozenset[str]]:
        """
        The distributions whose modules use each name.
        """
        return self.readers(
            word_of=lambda node: node.id if isinstance(node, ast.Name) else None
        )

    @cached_property
    def literal_readers(self) -> dict[str, frozenset[str]]:
        """
        The distributions whose modules hold each string.
        """
        return self.readers(
            word_of=lambda node: (
                node.value
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
                else None
            )
        )

    def readers(
        self, *, word_of: Callable[[ast.AST], str | None]
    ) -> dict[str, frozenset[str]]:
        """
        :param word_of: The word a syntax node holds, ``None`` for a node holding none.
        :return: The distributions whose modules, the locations module aside, hold
            each word.
        """
        readers: dict[str, set[str]] = {}
        for path, content in self.tree.files.items():
            distribution = self.declared.source_distribution(path=path)
            if (
                distribution is None
                or path.suffix != FileSuffix.PYTHON
                or path == SinglePackageLocation.LOCATIONS
            ):
                continue
            for node in ast.walk(ast.parse(content)):
                word = word_of(node)
                if word is not None:
                    readers.setdefault(word, set()).add(distribution)
        return {word: frozenset(found) for word, found in readers.items()}
