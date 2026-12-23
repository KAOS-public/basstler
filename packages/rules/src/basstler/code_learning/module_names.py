"""
What the names of a module mean: what it imports them from, or that it binds them
itself.
"""

from __future__ import annotations

import builtins
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import libcst
from libcst.codemod import CodemodContext
from libcst.codemod.visitors import AddImportsVisitor
from libcst.helpers import get_full_name_for_node

from basstler.code_learning.shapes import SyntaxShape
from basstler.code_modification.actions import ModuleTransformation

BUILTIN_NAMES = frozenset(vars(builtins))
"""
The names every module can use without binding them.
"""

# %% imports


@dataclass(frozen=True, kw_only=True)
class ImportedName:
    """
    One name an import statement binds.
    """

    module: str
    """
    The dotted name of the module imported, or imported from.
    """

    member: str | None = None
    """
    What is imported from the module; ``None`` where the module itself is.
    """

    alias: str | None = None
    """
    The name given to it in the importing module, where that is another one.
    """

    @classmethod
    def all_in(cls, *, statement: libcst.CSTNode) -> list[ImportedName]:
        """
        :param statement: Any statement.
        :return: What it imports by name; nothing where it is no import.
        """
        if isinstance(statement, libcst.Import):
            return [
                cls(module=alias.evaluated_name, alias=alias.evaluated_alias)
                for alias in statement.names
            ]
        if not isinstance(statement, libcst.ImportFrom) or isinstance(
            statement.names, libcst.ImportStar
        ):
            return []
        module = "." * len(statement.relative) + (
            get_full_name_for_node(statement.module) if statement.module else ""
        )
        return [
            cls(module=module, member=alias.evaluated_name, alias=alias.evaluated_alias)
            for alias in statement.names
        ]

    @classmethod
    def from_statement(cls, *, source: str) -> ImportedName:
        """
        :param source: An import statement binding one name.
        :return: What it imports.
        """
        (statement,) = libcst.ensure_type(
            libcst.parse_statement(source), libcst.SimpleStatementLine
        ).body
        (imported,) = cls.all_in(statement=statement)
        return imported

    @property
    def bound_name(self) -> str:
        """
        The name the statement binds.
        """
        return self.alias or self.member or self.module.split(".")[0]

    @property
    def qualified_name(self) -> str:
        """
        The dotted name of what the bound name refers to.
        """
        if self.member is not None:
            return f"{self.module}.{self.member}"
        return self.module if self.alias else self.module.split(".")[0]

    @property
    def is_relative(self) -> bool:
        """
        Whether the module is named relative to the importing one.
        """
        return self.module.startswith(".")

    @property
    def statement(self) -> str:
        """
        The import statement.
        """
        renamed = f" as {self.alias}" if self.alias else ""
        if self.member is None:
            return f"import {self.module}{renamed}"
        return f"from {self.module} import {self.member}{renamed}"

    def is_provided_by(self, *, path: Path) -> bool:
        """
        :param path: A Python file.
        :return: Whether it is the module imported from, which cannot import itself.
        """
        module_path = Path(*self.module.split(".")).with_suffix(".py")
        return path.parts[-len(module_path.parts) :] == module_path.parts


@dataclass(frozen=True, kw_only=True)
class NamedImportsInsertion(ModuleTransformation):
    """
    Imports names in a module that lacks them, without importing them here.
    """

    imported: tuple[ImportedName, ...]
    """
    What to import.
    """

    def transform(self, *, module: libcst.Module) -> libcst.Module:
        if not self.imported:
            return module
        context = CodemodContext()
        for name in self.imported:
            AddImportsVisitor.add_needed_import(
                context, name.module, name.member, name.alias
            )
        return AddImportsVisitor(context).transform_module(module)


# %% the names of a module


@dataclass(frozen=True, kw_only=True)
class ModuleNames:
    """
    The names one module binds.
    """

    shape: SyntaxShape
    """
    The module.
    """

    path: Path = field(default=Path("module.py"))
    """
    The file it was read from.
    """

    @cached_property
    def imported(self) -> Mapping[str, ImportedName]:
        """
        What the module imports, wherever in it, by the name it is bound to.
        """
        return {
            imported.bound_name: imported
            for shape in self.shape.descendants()
            for imported in ImportedName.all_in(statement=shape.node)
        }

    @cached_property
    def assigned(self) -> frozenset[str]:
        """
        The names the module binds itself, wherever in it: its functions, classes,
        parameters and variables.
        """
        return frozenset(self.assigned_in(shapes=self.shape.descendants()))

    @staticmethod
    def assigned_in(*, shapes: Iterable[SyntaxShape]) -> set[str]:
        """
        :return: The names *shapes* bind other than by importing.
        """
        names: set[str] = set()
        for shape in shapes:
            if isinstance(
                shape.node, libcst.FunctionDef | libcst.ClassDef | libcst.Param
            ):
                names.add(shape.node.name.value)
            targets = (
                shape.fields.get(field_name)
                for field_name in ("target", "asname")
                if shape.kind is not libcst.ImportAlias
            )
            for target in targets:
                if isinstance(target, SyntaxShape):
                    names.update(
                        part.name for part in target.descendants() if part.name
                    )
        return names

    def qualified(self, *, shape: SyntaxShape) -> str | None:
        """
        :param shape: Code of the module.
        :return: The dotted name of what *shape* refers to through an import; ``None``
            where it is no name, or one the module does not import.
        """
        dotted = shape.dotted_name
        if dotted is None or dotted[0] not in self.imported:
            return None
        return ".".join((self.imported[dotted[0]].qualified_name, *dotted[1:]))
