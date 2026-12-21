"""
One Python file of a commit as the module it is known as.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.module_paths import ModulePath
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.resolution import ModuleScopes
from basstler.code_catalogue.scopes import (
    LocalPath,
    ReadingContext,
    Scope,
    ScopeReader,
)


@dataclass(frozen=True)
class SourceModule:
    """
    A Python file with the path it is known by and the names it binds.
    """

    source: ParsedSource
    """
    The file's content, which must parse.
    """

    file: PurePosixPath
    """
    Where the file is, from the commit's root.
    """

    path: ModulePath
    """
    The dotted path it is known by.
    """

    @cached_property
    def scope_reader(self) -> ScopeReader:
        """
        What reads the names each part of the file binds.
        """
        return ScopeReader(self.source)

    @cached_property
    def scopes(self) -> ModuleScopes:
        """
        The names the file binds at its top level and in each of its classes.
        """
        return ModuleScopes(
            self.path.name,
            self.file,
            self.scope_reader.module_scope(),
            dict(self.class_scopes(self.source.tree.body, ReadingContext())),
        )

    def class_scopes(
        self, statements: list[ast.stmt], context: ReadingContext
    ) -> Iterator[tuple[LocalPath, Scope]]:
        """
        :param statements: The body of a module or class.
        :param context: The place it is.
        :return: The names each class in it binds, by where the class is, but for the
            classes in a function.
        """
        for node in self.scope_reader.own_statements(statements):
            if isinstance(node, ast.ClassDef):
                path = context.member_path(node.name)
                scope = self.scope_reader.class_scope(node, path)
                yield path, scope
                yield from self.class_scopes(node.body, context.body(path, scope))
