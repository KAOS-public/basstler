"""
Finds paths turned into text with :class:`str`, an f-string field or
:func:`os.path.relpath`, which write ``\\`` on Windows, and fixes them to
:meth:`pathlib.PurePath.as_posix`.
"""

from __future__ import annotations

import os
import pathlib
from abc import ABC, abstractmethod
from collections.abc import Container, Iterator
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
from basstler.code_modification.subclass_names import SubclassNameFinder, SubclassNames
from basstler.code_modification.syntax import BodySyntax
from basstler.code_modification.symbolic_expression import SymbolicExpression
from basstler.code_rules.folder_list_value import FolderListTextFinder
from basstler.code_rules.plain_interpolation import PlainInterpolation
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CodeFix,
    FixableChecker,
)
from basstler.environment import EnvironmentVariable
from basstler.locations import PathEnumeration

RELATIVE_PATH_FUNCTION = f"{os.__name__}.path.{os.path.relpath.__name__}"
"""
The full name of the function computing a relative path as text.
"""

PATH_CLASSES = frozenset({Path.__name__, PurePath.__name__})
"""
The :mod:`pathlib` classes whose call gives a path.
"""

PATH_CONSTRUCTORS = PATH_CLASSES | {
    f"{Path.__name__}.{Path.cwd.__name__}",
    f"{Path.__name__}.{Path.home.__name__}",
}
"""
What :mod:`pathlib` offers to make a path from no other path.
"""

PATH_METHODS = frozenset(
    {
        PurePath.joinpath.__name__,
        PurePath.relative_to.__name__,
        PurePath.with_name.__name__,
        PurePath.with_segments.__name__,
        PurePath.with_stem.__name__,
        PurePath.with_suffix.__name__,
        Path.absolute.__name__,
        Path.expanduser.__name__,
        Path.readlink.__name__,
        Path.rename.__name__,
        Path.replace.__name__,
        Path.resolve.__name__,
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
        cls, *, expression: libcst.BaseExpression, enumeration_names: Container[str]
    ) -> bool:
        """
        :param expression: An expression of a module.
        :param enumeration_names: The names the module binds to a
            :class:`~basstler.locations.PathEnumeration` subclass.
        :return: Whether *expression* has this shape.
        """

    @classmethod
    def describes(
        cls, *, expression: libcst.BaseExpression, enumeration_names: Container[str]
    ) -> bool:
        """
        :return: Whether *expression* has any of the shapes, as :meth:`applies` tells.

        >>> def gives_path(source: str) -> bool:
        ...     expression = libcst.parse_expression(source)
        ...     return PathExpression.describes(
        ...         expression=expression, enumeration_names=frozenset({"Location"})
        ...     )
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
        cls, *, expression: libcst.BaseExpression, enumeration_names: Container[str]
    ) -> bool:
        return (
            isinstance(expression, libcst.Attribute)
            and expression.attr.value != PARENT_ATTRIBUTE
            and get_full_name_for_node(expression.value) in enumeration_names
        )


class ConstructedPath(PathExpression):
    """
    A call of one of :data:`PATH_CONSTRUCTORS`.
    """

    @classmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: Container[str]
    ) -> bool:
        return isinstance(expression, libcst.Call) and get_full_name_for_node(
            expression.func
        ) in {
            *PATH_CONSTRUCTORS,
            *(f"{pathlib.__name__}.{name}" for name in PATH_CONSTRUCTORS),
        }


class JoinedPath(PathExpression):
    """
    A path with ``/`` and more after it.
    """

    @classmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: Container[str]
    ) -> bool:
        return (
            isinstance(expression, libcst.BinaryOperation)
            and isinstance(expression.operator, libcst.Divide)
            and PathExpression.describes(
                expression=expression.left, enumeration_names=enumeration_names
            )
        )


class ParentOfPath(PathExpression):
    """
    The parent of a path.
    """

    @classmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: Container[str]
    ) -> bool:
        return (
            isinstance(expression, libcst.Attribute)
            and expression.attr.value == PARENT_ATTRIBUTE
            and PathExpression.describes(
                expression=expression.value, enumeration_names=enumeration_names
            )
        )


class DerivedPath(PathExpression):
    """
    A call of one of :data:`PATH_METHODS` on a path.
    """

    @classmethod
    def applies(
        cls, *, expression: libcst.BaseExpression, enumeration_names: Container[str]
    ) -> bool:
        return (
            isinstance(expression, libcst.Call)
            and isinstance(expression.func, libcst.Attribute)
            and expression.func.attr.value in PATH_METHODS
            and PathExpression.describes(
                expression=expression.func.value, enumeration_names=enumeration_names
            )
        )


# %% the patterns


@dataclass(frozen=True, kw_only=True)
class StringConversion(CodePattern):
    """
    A call of :class:`str` on one value.

        >>> StringConversion.sources_in(source="str(path); str(data, 'ascii'); str(*parts)")
        ['str(path)']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.Name(str.__name__),
            args=[matchers.Arg(keyword=None, star="")],
        )


@dataclass(frozen=True, kw_only=True)
class RelativePathCall(CodePattern):
    """
    A call of :func:`os.path.relpath`.

        >>> RelativePathCall.sources_in(source="os.path.relpath(page, root); relpath(page)")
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


@dataclass(frozen=True, kw_only=True)
class WrappedRelativePath(CodePattern):
    """
    A :mod:`pathlib` class called on the text :func:`os.path.relpath` returns.

        >>> WrappedRelativePath.sources_in(source="Path(os.path.relpath(page)); Path(page)")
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


@dataclass(frozen=True, kw_only=True)
class PathText(Specification, ABC):
    """
    A place turning a path into text; each subclass is one way to.
    """

    @classmethod
    @abstractmethod
    def found_in(
        cls, *, module: PositionedModule, enumeration_names: Container[str]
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


@dataclass(frozen=True, kw_only=True)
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
        cls, *, module: PositionedModule, enumeration_names: Container[str]
    ) -> Iterator[ConvertedPath]:
        for node in StringConversion.nodes_in(module=module):
            conversion = libcst.ensure_type(node, libcst.Call)
            if PathExpression.describes(
                expression=conversion.args[0].value, enumeration_names=enumeration_names
            ):
                yield cls(location=module.positions[node], node=conversion)

    @property
    def posix_text(self) -> libcst.BaseExpression:
        return (
            SymbolicExpression(syntax_tree=self.node.args[0].value)
            .as_posix()
            .syntax_tree
        )


@dataclass(frozen=True, kw_only=True)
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
        cls, *, module: PositionedModule, enumeration_names: Container[str]
    ) -> Iterator[InterpolatedPath]:
        for node in PlainInterpolation.nodes_in(module=module):
            interpolation = libcst.ensure_type(node, libcst.FormattedStringExpression)
            if PathExpression.describes(
                expression=interpolation.expression, enumeration_names=enumeration_names
            ):
                yield cls(location=module.positions[node], node=interpolation)

    @property
    def posix_text(self) -> libcst.FormattedStringExpression:
        path = SymbolicExpression(syntax_tree=self.node.expression)
        return self.node.with_changes(expression=path.as_posix().syntax_tree)


@dataclass(frozen=True, kw_only=True)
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
        cls, *, module: PositionedModule, enumeration_names: Container[str]
    ) -> Iterator[RelativePathText]:
        if os.path.relpath.__name__ not in module.module.code:
            return
        wrapped = {
            libcst.ensure_type(occurrence.node, libcst.Call).args[0].value
            for occurrence in WrappedRelativePath.found_in(module=module)
        }
        for occurrence in RelativePathCall.found_in(module=module):
            if occurrence.node not in wrapped:
                yield cls(
                    location=occurrence.location,
                    node=libcst.ensure_type(occurrence.node, libcst.Call),
                )

    @property
    def required_imports(self) -> tuple[type, ...]:
        """
        :attr:`PathText.required_imports`: :class:`~pathlib.Path`.
        """
        return (Path,)

    @property
    def posix_text(self) -> libcst.BaseExpression:
        return SymbolicExpression.naming(named=Path)(self.node).as_posix().syntax_tree


# %% the fix


@dataclass(frozen=True, kw_only=True)
class AsPosixFix(CodeFix[PathText]):
    """
    Turns the path into text with :meth:`pathlib.PurePath.as_posix`.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            effect=BehaviourEffect.CHANGED,
            explanation="The text separates the parts of a Windows path with / instead of \\; "
            "nothing changes on POSIX.",
        )

    def required_imports(self, *, specification: PathText) -> tuple[type, ...]:
        """
        :meth:`CodeFix.required_imports`: what the path text's replacement needs.
        """
        return specification.required_imports

    def replacement(self, *, specification: PathText) -> libcst.CSTNode:
        return specification.posix_text


# %% the check


@dataclass(frozen=True, kw_only=True)
class PosixPathTextChecker(FixableChecker[PathText]):
    """
    Finds paths turned into text other than by :meth:`pathlib.PurePath.as_posix`, where
    the path is one the module's own code shows is a path and its text is not given to a
    variable listing folders.
    """

    enumerations: SubclassNameFinder = field(
        default_factory=lambda: SubclassNameFinder(base_class=PathEnumeration),
        compare=False,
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
            f"call {PurePath.as_posix.__name__}() on the path, or "
            f"{os.__name__}.{os.fspath.__name__}() where its text is given to "
            f"{' or '.join(sorted(EnvironmentVariable.holding_folder_lists))}"
        )

    @override
    def specifications_of_module(
        self, *, module: PositionedModule
    ) -> Iterator[PathText]:
        enumeration_names = SubclassNames(
            finder=self.enumerations,
            statements=BodySyntax(body=module.module).statements,
        )
        folder_list_texts = frozenset(FolderListTextFinder(module=module).text_nodes())
        for way in concrete_subclasses(PathText):
            for path_text in way.found_in(
                module=module, enumeration_names=enumeration_names
            ):
                if path_text.node not in folder_list_texts:
                    yield path_text
