"""
Finds paths turned into text with :class:`str`, an f-string field or
:func:`os.path.relpath`, which write ``\\`` on Windows, and fixes them to
:meth:`pathlib.PurePath.as_posix`.
"""

from __future__ import annotations

import os
import pathlib
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from typing import override

import libcst
from krrood.patterns.specificity_ranking import SpecificityRule, concrete_subclasses
from libcst import matchers
from libcst.helpers import get_full_name_for_node

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.specification import Specification
from basstler.code_modification.subclass_names import SubclassNameFinder
from basstler.code_modification.symbolic_expression import SymbolicExpression
from basstler.code_rules.plain_interpolation import PlainInterpolation
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CodeFix,
    FixableChecker,
)
from basstler.locations import PathEnumeration

RELATIVE_PATH_FUNCTION = f"{os.__name__}.path.{os.path.relpath.__name__}"
"""
The full name of the function computing a relative path as text.
"""

PATH_CLASSES = frozenset({Path.__name__, PurePath.__name__})
"""
The :mod:`pathlib` classes whose call gives a path.
"""

PATH_METHODS = frozenset(
    {
        PurePath.with_name.__name__,
        PurePath.with_suffix.__name__,
        PurePath.relative_to.__name__,
        Path.resolve.__name__,
        Path.absolute.__name__,
    }
)
"""
The methods of a path that return a path.
"""

PARENT_ATTRIBUTE = "parent"
"""
The attribute of a path holding the path of its directory.
"""

# %% the expressions giving a path


class PathExpression(SpecificityRule, ABC):
    """
    A shape of expression that certainly gives a path; each subclass is one shape.
    """

    @classmethod
    @abstractmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: frozenset[str]
    ) -> bool:
        """
        :param expression: An expression of a module.
        :param enumeration_names: The names the module binds to a
            :class:`~basstler.locations.PathEnumeration` subclass.
        :return: Whether *expression* has this shape.
        """

    @classmethod
    def describes(
        cls, expression: libcst.BaseExpression, enumeration_names: frozenset[str]
    ) -> bool:
        """
        :return: Whether *expression* has any of the shapes, as :meth:`applies` tells.

        >>> def gives_path(source: str) -> bool:
        ...     expression = libcst.parse_expression(source)
        ...     return PathExpression.describes(expression, frozenset({"Location"}))
        >>> [gives_path(source) for source in ("Location.NOTES", "Path(name) / name",
        ...     "Location.NOTES.parent", "Path(name).resolve()")]
        [True, True, True, True]
        >>> [gives_path(source) for source in ("name", "name / name", "Location")]
        [False, False, False]
        """
        shape = cls.most_applicable(
            expression=expression, enumeration_names=enumeration_names
        )
        return shape is not None


class EnumeratedPath(PathExpression):
    """
    A member of a path enumeration.
    """

    @classmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: frozenset[str]
    ) -> bool:
        return (
            isinstance(expression, libcst.Attribute)
            and expression.attr.value != PARENT_ATTRIBUTE
            and get_full_name_for_node(expression.value) in enumeration_names
        )


class ConstructedPath(PathExpression):
    """
    A call of a :mod:`pathlib` class.
    """

    @classmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: frozenset[str]
    ) -> bool:
        return isinstance(expression, libcst.Call) and get_full_name_for_node(
            expression.func
        ) in {
            *PATH_CLASSES,
            *(f"{pathlib.__name__}.{name}" for name in PATH_CLASSES),
        }


class JoinedPath(PathExpression):
    """
    A path with ``/`` and more after it.
    """

    @classmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: frozenset[str]
    ) -> bool:
        return (
            isinstance(expression, libcst.BinaryOperation)
            and isinstance(expression.operator, libcst.Divide)
            and PathExpression.describes(expression.left, enumeration_names)
        )


class ParentOfPath(PathExpression):
    """
    The parent of a path.
    """

    @classmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: frozenset[str]
    ) -> bool:
        return (
            isinstance(expression, libcst.Attribute)
            and expression.attr.value == PARENT_ATTRIBUTE
            and PathExpression.describes(expression.value, enumeration_names)
        )


class DerivedPath(PathExpression):
    """
    A call of one of :data:`PATH_METHODS` on a path.
    """

    @classmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: frozenset[str]
    ) -> bool:
        return (
            isinstance(expression, libcst.Call)
            and isinstance(expression.func, libcst.Attribute)
            and expression.func.attr.value in PATH_METHODS
            and PathExpression.describes(expression.func.value, enumeration_names)
        )


# %% the patterns


class StringConversion(CodePattern):
    """
    A call of :class:`str` on one value.

        >>> StringConversion.sources_in("str(path); str(data, 'ascii'); str(*parts)")
        ['str(path)']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.Name(str.__name__),
            args=[matchers.Arg(keyword=None, star="")],
        )


class RelativePathCall(CodePattern):
    """
    A call of :func:`os.path.relpath`.

        >>> RelativePathCall.sources_in("os.path.relpath(page, root); relpath(page)")
        ['os.path.relpath(page, root)']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.MatchIfTrue(
                lambda function: (
                    get_full_name_for_node(function) == RELATIVE_PATH_FUNCTION
                )
            )
        )


class WrappedRelativePath(CodePattern):
    """
    A :mod:`pathlib` class called on the text :func:`os.path.relpath` returns.

        >>> WrappedRelativePath.sources_in("Path(os.path.relpath(page)); Path(page)")
        ['Path(os.path.relpath(page))']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.MatchIfTrue(
                lambda function: get_full_name_for_node(function) in PATH_CLASSES
            ),
            args=[matchers.Arg(value=RelativePathCall.matcher)],
        )


# %% the places


@dataclass(frozen=True)
class PathText(Specification, ABC):
    """
    A place turning a path into text; each subclass is one way to.
    """

    @classmethod
    @abstractmethod
    def found_in(
        cls, module: PositionedModule, enumeration_names: frozenset[str]
    ) -> Iterator[PathText]:
        """
        :param enumeration_names: The names *module* binds to a
            :class:`~basstler.locations.PathEnumeration` subclass.
        :return: Every place in *module* turning a path into text this way.
        """

    @property
    def required_imports(self) -> tuple[type, ...]:
        """
        The classes :attr:`posix_text` needs imported.
        """
        return ()

    @property
    @abstractmethod
    def posix_text(self) -> libcst.CSTNode:
        """
        The code taking the place of :attr:`node` that gives the path as POSIX text.
        """


@dataclass(frozen=True)
class ConvertedPath(PathText):
    """
    A path passed to :class:`str`.
    """

    node: libcst.Call
    """
    The call of :class:`str`.
    """

    @classmethod
    def found_in(
        cls, module: PositionedModule, enumeration_names: frozenset[str]
    ) -> Iterator[ConvertedPath]:
        for occurrence in StringConversion.found_in(module):
            conversion = libcst.ensure_type(occurrence.node, libcst.Call)
            if PathExpression.describes(conversion.args[0].value, enumeration_names):
                yield cls(occurrence.location, conversion)

    @property
    def posix_text(self) -> libcst.BaseExpression:
        return SymbolicExpression(self.node.args[0].value).as_posix().syntax_tree


@dataclass(frozen=True)
class InterpolatedPath(PathText):
    """
    A path interpolated in an f-string field.
    """

    node: libcst.FormattedStringExpression
    """
    The field.
    """

    @classmethod
    def found_in(
        cls, module: PositionedModule, enumeration_names: frozenset[str]
    ) -> Iterator[InterpolatedPath]:
        for occurrence in PlainInterpolation.found_in(module):
            interpolation = libcst.ensure_type(
                occurrence.node, libcst.FormattedStringExpression
            )
            if PathExpression.describes(interpolation.expression, enumeration_names):
                yield cls(occurrence.location, interpolation)

    @property
    def posix_text(self) -> libcst.FormattedStringExpression:
        path = SymbolicExpression(self.node.expression)
        return self.node.with_changes(expression=path.as_posix().syntax_tree)


@dataclass(frozen=True)
class RelativePathText(PathText):
    """
    A relative path computed by :func:`os.path.relpath`, which returns text, and not
    turned back into a path.
    """

    node: libcst.Call
    """
    The call of :func:`os.path.relpath`.
    """

    @classmethod
    def found_in(
        cls, module: PositionedModule, enumeration_names: frozenset[str]
    ) -> Iterator[RelativePathText]:
        wrapped = {
            libcst.ensure_type(occurrence.node, libcst.Call).args[0].value
            for occurrence in WrappedRelativePath.found_in(module)
        }
        for occurrence in RelativePathCall.found_in(module):
            if occurrence.node not in wrapped:
                yield cls(
                    occurrence.location,
                    libcst.ensure_type(occurrence.node, libcst.Call),
                )

    @property
    def required_imports(self) -> tuple[type, ...]:
        return (Path,)

    @property
    def posix_text(self) -> libcst.BaseExpression:
        return SymbolicExpression.naming(Path)(self.node).as_posix().syntax_tree


# %% the fix


class AsPosixFix(CodeFix[PathText]):
    """
    Turns the path into text with :meth:`pathlib.PurePath.as_posix`.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            BehaviourEffect.CHANGED,
            "The text separates the parts of a Windows path with / instead of \\; "
            "nothing changes on POSIX.",
        )

    def required_imports(self, specification: PathText) -> tuple[type, ...]:
        return specification.required_imports

    def replacement(self, specification: PathText) -> libcst.CSTNode:
        return specification.posix_text


# %% the check


@dataclass(frozen=True)
class PosixPathTextChecker(FixableChecker[PathText]):
    """
    Finds paths turned into text other than by :meth:`pathlib.PurePath.as_posix`, where
    the path is one the module's own code shows is a path.
    """

    enumerations: SubclassNameFinder = field(
        default_factory=lambda: SubclassNameFinder(PathEnumeration), compare=False
    )
    """
    Finds the path enumeration classes each module binds, reading each module it imports
    from once however many files are checked.
    """

    @classproperty
    def fix(cls) -> CodeFix[PathText]:
        return AsPosixFix()

    @classproperty
    def violation_description(cls) -> str:
        return (
            "turns a path into text that separates its parts with \\ on Windows; "
            f"call {PurePath.as_posix.__name__}() on the path"
        )

    @override
    def specifications_of_module(self, module: PositionedModule) -> Iterator[PathText]:
        enumeration_names = self.enumerations.names_in(module.module)
        for way in concrete_subclasses(PathText):
            yield from way.found_in(module, enumeration_names)
