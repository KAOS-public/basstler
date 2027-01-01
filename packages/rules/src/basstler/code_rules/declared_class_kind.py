"""
Finds classes that are declared neither as a dataclass nor as an interface or a mixin.
"""

from __future__ import annotations

import ast
from abc import ABC
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Generic, override

from krrood.patterns.interface import Interface
from krrood.patterns.mixin import Mixin

from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.code_rules.imported_module import ImportedModule, InstalledCode
from basstler.code_rules.positional_parameters import (
    ClassDefinition,
    DataclassSyntax,
    EnumMixinCandidate,
    SourceClasses,
)
from basstler.code_rules.ruff_rules import CheckedModules

# %% dataclasses


class DataclassAttribute(StrEnum):
    """
    The class attributes that making a class a dataclass sets.
    """

    FIELDS = "__dataclass_fields__"
    """
    The fields of the dataclass.
    """

    @classmethod
    def marks_class(cls, *, candidate: type) -> bool:
        """
        :param candidate: A class.
        :return: Whether it was made a dataclass itself, by a decorator or by its base,
            and does not only inherit from one.
        """
        return cls.FIELDS in vars(candidate)


# %% the check


@dataclass(frozen=True, kw_only=True)
class DeclaredClassKindChecker(CodeRuleChecker):
    """
    Finds every class outside the project's tests that is neither made a dataclass
    itself nor names an interface or mixin marker among its own bases, classes with a
    base the project does not control and mixins of enums aside.
    """

    modules: CheckedModules = CheckedModules.OUTSIDE_TESTS
    """
    The modules whose classes the rule covers.
    """

    installed_code: InstalledCode = field(default_factory=InstalledCode)
    """
    The code the project does not control.
    """

    kind_markers: tuple[type, ...] = (Interface, Mixin)
    """
    The bases that declare a class naming them an interface or a mixin.
    """

    neutral_bases: tuple[type, ...] = (object, ABC, Generic)
    """
    The installed bases that leave a class free to be of any declared kind.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        if not self.modules.includes(path=path):
            return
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
        :return: Whether the class is a dataclass, an interface or a mixin, has a base
            the project does not control or is mixed in by an enum, which cannot be
            ruled out for one with bases that cannot be imported.
        """
        if DataclassSyntax.decorator_of_class(node=definition.node) is not None:
            return True
        cls = imported.class_named(scope=definition.scope)
        if cls is None:
            return bool(definition.node.bases or definition.node.decorator_list)
        return (
            any(marker in cls.__bases__ for marker in self.kind_markers)
            or DataclassAttribute.marks_class(candidate=cls)
            or self.has_installed_base(cls=cls)
            or EnumMixinCandidate(cls=cls, imported=imported).is_used
        )

    def has_installed_base(self, *, cls: type) -> bool:
        """
        :param cls: A class of the project.
        :return: Whether it inherits, at any depth, from an installed class besides the
            :attr:`kind_markers` and :attr:`neutral_bases`.
        """
        return any(
            self.installed_code.contains(cls=base)
            for base in cls.__mro__[1:]
            if base not in self.kind_markers and base not in self.neutral_bases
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
