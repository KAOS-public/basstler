"""
Finds file URLs built by putting a path after ``file://``, which on Windows gives no valid
URL, and fixes them to :meth:`pathlib.PurePath.as_uri`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path, PurePath
from typing import override

import libcst
from libcst import matchers
from libcst.metadata import BaseAssignment

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.specification import Specification
from basstler.code_modification.symbolic_expression import SymbolicExpression
from basstler.code_modification.syntax import ExpressionSyntax
from basstler.code_rules.known_expressions import KnownExpressions, KnownPaths
from basstler.code_rules.plain_interpolation import PlainInterpolation
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CodeFix,
    FixableChecker,
    UnfixablePlace,
)

FILE_SCHEME = "file://"
"""
The text a file URL starts with.
"""


class FileSchemeText(StrEnum):
    """
    The texts a path is put after to make it a file URL.
    """

    SCHEME = FILE_SCHEME
    """
    The scheme alone, as a path that starts with a slash follows it.
    """

    SCHEME_AND_ROOT = f"{FILE_SCHEME}/"
    """
    The scheme and a slash, as a Windows path follows it.
    """


# %% the patterns


@dataclass(frozen=True, kw_only=True)
class AbsolutePathCall(CodePattern):
    """
    A call of the methods of a path that make it absolute.

        >>> AbsolutePathCall.sources_in(source="page.resolve(); page.absolute(); page.home()")
        ['page.resolve()', 'page.absolute()']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.Attribute(
                attr=matchers.OneOf(
                    matchers.Name(Path.resolve.__name__),
                    matchers.Name(Path.absolute.__name__),
                )
            )
        )


@dataclass(frozen=True, kw_only=True)
class PathAsText(CodePattern):
    """
    What may be a path turned into text; the path is saved as :attr:`saved_path_name`.

        >>> PathAsText.sources_in(source="str(path); path.as_posix(); quote(name)")
        ['str(path)', 'path.as_posix()']
    """

    @classproperty
    def saved_path_name(cls) -> str:
        """
        The name the path is saved under when the pattern matches.
        """
        return "path"

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        path = matchers.SaveMatchedNode(matchers.DoNotCare(), cls.saved_path_name)
        return matchers.OneOf(
            matchers.Call(
                func=matchers.Name(str.__name__),
                args=[matchers.Arg(value=path, keyword=None, star="")],
            ),
            matchers.Call(
                func=matchers.Attribute(
                    value=path, attr=matchers.Name(PurePath.as_posix.__name__)
                ),
                args=[],
            ),
        )


@dataclass(frozen=True, kw_only=True)
class PathAfterScheme(CodePattern):
    """
    A string built of a :class:`FileSchemeText` followed by nothing but one expression,
    which is saved as :attr:`saved_path_name`.

        >>> PathAfterScheme.sources_in(source="f'file://{path}'; f'file://{path}/page.html'")
        ["f'file://{path}'"]
        >>> PathAfterScheme.sources_in(source="'file://' + path; 'https://' + host")
        ["'file://' + path"]
    """

    @classproperty
    def saved_path_name(cls) -> str:
        """
        The name the expression is saved under when the pattern matches.
        """
        return "path"

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        path = matchers.SaveMatchedNode(matchers.DoNotCare(), cls.saved_path_name)
        return matchers.OneOf(
            matchers.FormattedString(
                parts=[
                    matchers.FormattedStringText(
                        value=matchers.MatchIfTrue(
                            lambda text: text in tuple(FileSchemeText)
                        )
                    ),
                    matchers.AllOf(
                        PlainInterpolation.matcher,
                        matchers.FormattedStringExpression(expression=path),
                    ),
                ]
            ),
            matchers.BinaryOperation(
                left=matchers.MatchIfTrue(
                    lambda expression: (
                        ExpressionSyntax(expression=expression).literal_text
                        in tuple(FileSchemeText)
                    )
                ),
                operator=matchers.Add(),
                right=path,
            ),
        )


@dataclass(frozen=True, kw_only=True)
class AddedHost(CodePattern):
    """
    What is added to :attr:`FileSchemeText.SCHEME` with nothing in it turned from a path
    into text, so that it may be a host as well as a path.

        >>> AddedHost.sources_in(source="'file://' + host; 'file://' + str(path)")
        ["'file://' + host"]
        >>> AddedHost.sources_in(source="'file:///' + path; 'https://' + host")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.BinaryOperation:
        return matchers.BinaryOperation(
            left=matchers.MatchIfTrue(
                lambda expression: (
                    ExpressionSyntax(expression=expression).literal_text
                    == FileSchemeText.SCHEME
                )
            ),
            operator=matchers.Add(),
            right=matchers.MatchIfTrue(
                lambda added: not matchers.findall(added, PathAsText.matcher)
            ),
        )


# %% the places


@dataclass(frozen=True, kw_only=True)
class AbsolutePaths(KnownExpressions):
    """
    The paths of a module that show themselves absolute.
    """

    @cached_property
    def paths(self) -> KnownPaths:
        """
        The paths of :attr:`module`, absolute or not.
        """
        return KnownPaths(module=self.module)

    @override
    def shows_kind(
        self, *, expression: libcst.BaseExpression, followed: frozenset[BaseAssignment]
    ) -> bool:
        if AbsolutePathCall.matches(node=expression):
            return self.paths.include(expression=expression)
        return isinstance(expression, libcst.BinaryOperation) and (
            isinstance(expression.operator, libcst.Divide)
            and self.include(expression=expression.left, followed=followed)
        )


@dataclass(frozen=True, kw_only=True)
class PathAfterFileScheme(Specification):
    """
    A string that is a :class:`FileSchemeText` followed by nothing but one path.
    """

    node: libcst.BaseExpression
    """
    The expression building the string.
    """

    path: libcst.BaseExpression | None
    """
    The path that follows, ``None`` where what follows does not show itself absolute.
    """


# %% the fix


@dataclass(frozen=True, kw_only=True)
class AsUriFix(CodeFix[PathAfterFileScheme]):
    """
    Replaces the string with a call of :meth:`pathlib.PurePath.as_uri` on its
    path.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            effect=BehaviourEffect.CHANGED,
            explanation="The URL percent-encodes characters such as spaces, and writes a Windows "
            "path as file:///C:/....",
        )

    def replacement(self, *, specification: PathAfterFileScheme) -> libcst.CSTNode:
        return SymbolicExpression(syntax_tree=specification.path).as_uri().syntax_tree


# %% the check


@dataclass(frozen=True, kw_only=True)
class FileUriChecker(FixableChecker[PathAfterFileScheme]):
    """
    Finds strings that put one path after a :class:`FileSchemeText`, leaving out
    f-strings concatenated with another literal, where no call can take their place.
    """

    @classproperty
    @override
    def required_texts(cls) -> tuple[str, ...]:
        """
        :attr:`CodeRuleChecker.required_texts`: the scheme.
        """
        return (FILE_SCHEME,)

    @classproperty
    def fix(cls) -> CodeFix[PathAfterFileScheme]:
        return AsUriFix()

    @classproperty
    def violation_description(cls) -> str:
        return (
            f"builds a file URL by putting a path after {FILE_SCHEME}, which gives no "
            f"valid URL for a Windows path; call {PurePath.as_uri.__name__}() on the "
            "path"
        )

    @override
    def specifications_of_module(
        self, *, module: PositionedModule
    ) -> Iterator[PathAfterFileScheme]:
        for place in self.places_in(module=module):
            if place.path is not None:
                yield place

    @override
    def unfixable_places(self, *, module: PositionedModule) -> Iterator[UnfixablePlace]:
        """
        :meth:`FixableChecker.unfixable_places`: strings of what may be a relative path,
        a path changed as text or plain text.
        """
        for place in self.places_in(module=module):
            if place.path is None:
                yield UnfixablePlace(
                    location=place.location,
                    reason=f"what follows {FILE_SCHEME} may be no absolute path",
                )

    @classmethod
    def places_in(cls, *, module: PositionedModule) -> Iterator[PathAfterFileScheme]:
        """
        :param module: A module to check.
        :return: Every place in it that breaks the rule, fixable or not.
        """
        concatenated = {
            part
            for node in module.positions
            if isinstance(node, libcst.ConcatenatedString)
            for part in (node.left, node.right)
        }
        absolute_paths = AbsolutePaths(module=module)
        for occurrence in PathAfterScheme.found_in(module=module):
            if occurrence.node in concatenated:
                continue
            following = PathAfterScheme.captures(node=occurrence.node)[
                PathAfterScheme.saved_path_name
            ]
            if AddedHost.matches(node=occurrence.node):
                continue
            as_text = PathAsText.captures(node=following)
            path = as_text[PathAsText.saved_path_name] if as_text else following
            is_text = as_text or isinstance(occurrence.node, libcst.FormattedString)
            is_absolute = is_text and absolute_paths.include(expression=path)
            yield PathAfterFileScheme(
                location=occurrence.location,
                node=occurrence.node,
                path=path if is_absolute else None,
            )
