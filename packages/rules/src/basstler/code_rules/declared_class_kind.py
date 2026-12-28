"""
Finds classes that are declared neither as a dataclass nor as an interface or a mixin.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum, StrEnum
from pathlib import Path
from typing import override

import pydantic
from krrood.patterns.interface import Interface
from krrood.patterns.mixin import Mixin
from pydantic.dataclasses import is_pydantic_dataclass

from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.code_rules.imported_module import ImportedModule
from basstler.code_rules.positional_parameters import (
    ClassDefinition,
    DataclassSyntax,
    SourceClasses,
)

# %% pydantic models


class PydanticAttribute(StrEnum):
    """
    The class attributes pydantic reads.
    """

    CONFIGURATION = "__pydantic_config__"
    """
    The settings of a pydantic dataclass, or of a base making its subclasses one.
    """

    @classmethod
    def makes_model(cls, *, candidate: type) -> bool:
        """
        :param candidate: A class.
        :return: Whether pydantic validates it, or the subclasses it is the base of.
        """
        return (
            issubclass(candidate, pydantic.BaseModel)
            or is_pydantic_dataclass(candidate)
            or any(cls.CONFIGURATION in vars(base) for base in candidate.__mro__)
        )


# %% the check


@dataclass(frozen=True, kw_only=True)
class DeclaredClassKindChecker(CodeRuleChecker):
    """
    Finds every class that neither has a dataclass decorator nor names
    :class:`~krrood.patterns.interface.Interface` or
    :class:`~krrood.patterns.mixin.Mixin` among its own bases, enums and pydantic models
    aside.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        imported = ImportedModule(path=path)
        for definition in SourceClasses(path=path).definitions():
            if self.may_have_declared_kind(definition=definition, imported=imported):
                continue
            node = definition.node
            yield CodeRuleViolation(
                path=path,
                first_line=node.lineno,
                last_line=self.last_base_line(node=node),
                description=f"class {node.name} is neither a dataclass nor an interface "
                f"or mixin; decorate it with `@{DataclassSyntax.DECORATOR}`, or name "
                f"`{Interface.__name__}` or `{Mixin.__name__}` among its bases",
            )

    def may_have_declared_kind(
        self, *, definition: ClassDefinition, imported: ImportedModule
    ) -> bool:
        """
        :param definition: A class definition.
        :param imported: The module defining the class, imported only where no
            decorator tells.
        :return: Whether the class is a dataclass, an interface, a mixin, an enum or a
            pydantic model, which cannot be ruled out for one with bases that cannot be
            imported.
        """
        if DataclassSyntax.decorator_of_class(node=definition.node) is not None:
            return True
        cls = imported.class_named(scope=definition.scope)
        if cls is None:
            return bool(definition.node.bases or definition.node.decorator_list)
        return (
            Interface in cls.__bases__
            or Mixin in cls.__bases__
            or issubclass(cls, Enum)
            or PydanticAttribute.makes_model(candidate=cls)
        )

    @staticmethod
    def last_base_line(*, node: ast.ClassDef) -> int:
        """
        :return: The line the last base or class keyword ends on, the line of the name
            when there is none.
        """
        return max(
            (part.end_lineno for part in (*node.bases, *node.keywords)),
            default=node.lineno,
        )
