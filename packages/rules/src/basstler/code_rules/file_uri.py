"""
Finds file URLs built by putting a path after ``file://``, which on Windows gives no valid
URL, and fixes them to :meth:`pathlib.PurePath.as_uri`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePath
from typing import override

import libcst
from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.specification import Specification
from basstler.code_modification.symbolic_expression import SymbolicExpression
from basstler.code_modification.syntax import ExpressionSyntax
from basstler.code_rules.plain_interpolation import PlainInterpolation
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CodeFix,
    FixableChecker,
    UnfixablePlace,
)
from basstler.code_rules.posix_path_text import PATH_CLASSES, PATH_METHODS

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


class PlainPath(CodePattern):
    """
    An expression that is a path wherever it follows :data:`FILE_SCHEME`: a name, an
    attribute, an element, paths joined with ``/``, or a call giving a path.

        >>> PlainPath.matches(node=libcst.parse_expression("(root / name).resolve()"))
        True
        >>> PlainPath.matches(node=libcst.parse_expression("quote(root.as_posix())"))
        False
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        path_class = matchers.OneOf(*map(matchers.Name, sorted(PATH_CLASSES)))
        path_method = matchers.OneOf(*map(matchers.Name, sorted(PATH_METHODS)))
        return matchers.OneOf(
            matchers.Name(),
            matchers.Attribute(),
            matchers.Subscript(),
            matchers.BinaryOperation(operator=matchers.Divide()),
            matchers.Call(func=path_class),
            matchers.Call(func=matchers.Attribute(attr=path_class)),
            matchers.Call(func=matchers.Attribute(attr=path_method)),
        )


class PathAsText(CodePattern):
    """
    A path turned into text; the path is saved as :attr:`saved_path_name`.

        >>> PathAsText.sources_in(source="str(path); path.as_posix(); str(quote(name))")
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
        plain_path = matchers.SaveMatchedNode(PlainPath.matcher, cls.saved_path_name)
        any_path = matchers.SaveMatchedNode(matchers.DoNotCare(), cls.saved_path_name)
        return matchers.OneOf(
            matchers.Call(
                func=matchers.Name(str.__name__),
                args=[matchers.Arg(value=plain_path, keyword=None, star="")],
            ),
            matchers.Call(
                func=matchers.Attribute(
                    value=any_path, attr=matchers.Name(PurePath.as_posix.__name__)
                ),
                args=[],
            ),
        )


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


# %% the places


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
    The path that follows, ``None`` where what follows is not plainly one.
    """


# %% the fix


class AsUriFix(CodeFix[PathAfterFileScheme]):
    """
    Replaces the string with a call of :meth:`pathlib.PurePath.as_uri` on its
    path.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            effect=BehaviourEffect.CHANGED,
            explanation="The URL percent-encodes characters such as spaces, writes a Windows path "
            "as file:///C:/..., and raises ValueError for a relative path; the "
            "interpolated value must be a path, not a string.",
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
        :meth:`FixableChecker.unfixable_places`: strings whose path was changed as text.
        """
        for place in self.places_in(module=module):
            if place.path is None:
                yield UnfixablePlace(
                    location=place.location,
                    reason=f"what follows {FILE_SCHEME} is not plainly a path",
                )

    @staticmethod
    def places_in(*, module: PositionedModule) -> Iterator[PathAfterFileScheme]:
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
        for occurrence in PathAfterScheme.found_in(module=module):
            if occurrence.node in concatenated:
                continue
            following = PathAfterScheme.captures(node=occurrence.node)[
                PathAfterScheme.saved_path_name
            ]
            as_text = PathAsText.captures(node=following)
            plain_path = following if PlainPath.matches(node=following) else None
            yield PathAfterFileScheme(
                location=occurrence.location,
                node=occurrence.node,
                path=plain_path
                if as_text is None
                else as_text[PathAsText.saved_path_name],
            )
