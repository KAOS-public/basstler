"""
Finds the text a path reads and writes itself, which a text file reads and writes as
UTF-8.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import override

import libcst
from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.specification import Specification
from basstler.code_modification.symbolic_expression import SymbolicExpression
from basstler.code_modification.syntax import ConstantName, ExpressionSyntax
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CodeFix,
    FixableChecker,
    UnfixablePlace,
)
from basstler.code_rules.known_expressions import KnownPaths
from basstler.code_rules.locale_encoding import TextFunction, TextKeyword
from basstler.text_file import UTF_8, TextFile

# %% the fix


@dataclass(frozen=True, kw_only=True)
class TextFileFix(CodeFix[Specification]):
    """
    Reads and writes through a :class:`~basstler.text_file.TextFile` of the path.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            effect=BehaviourEffect.CHANGED,
            explanation="Text is read and written as UTF-8 instead of in the locale encoding, and "
            "text is written with its line endings as given instead of translated to "
            "the platform's; nothing changes where the locale encoding is UTF-8 and "
            "the platform ends lines in a line feed.",
        )

    def required_imports(self, *, specification: Specification) -> tuple[type, ...]:
        """
        :meth:`CodeFix.required_imports`: :class:`TextFile`.
        """
        return (TextFile,)

    def replacement(self, *, specification: Specification) -> libcst.BaseExpression:
        call = libcst.ensure_type(specification.node, libcst.Call)
        path_method = libcst.ensure_type(call.func, libcst.Attribute)
        text_file = SymbolicExpression.naming(named=TextFile)(path=path_method.value)
        if path_method.attr.value == TextFunction.READ_TEXT:
            return text_file.read().syntax_tree
        return text_file.write(text=call.args[0].value).syntax_tree

    @staticmethod
    def sole_parameter(*, function: Callable[..., object]) -> str:
        """
        :param function: A callable taking one keyword-only argument.
        :return: That argument's name.
        """
        (name,) = (
            parameter.name
            for parameter in inspect.signature(function).parameters.values()
            if parameter.kind is inspect.Parameter.KEYWORD_ONLY
        )
        return name


# %% the pattern


@dataclass(frozen=True, kw_only=True)
class UTF8EncodingArgument(CodePattern):
    """
    The argument that names UTF-8 as the encoding, by keyword or by position.

        >>> source = "read(encoding='utf-8'); read('utf-8'); read(encoding='ascii')"
        >>> UTF8EncodingArgument.sources_in(source=source)
        ["encoding='utf-8'", "'utf-8'"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        utf_8 = matchers.MatchIfTrue(
            lambda value: ExpressionSyntax(expression=value).literal_text == UTF_8
        )
        return matchers.OneOf(
            matchers.Arg(keyword=matchers.Name(TextKeyword.ENCODING), value=utf_8),
            matchers.Arg(keyword=None, star="", value=utf_8),
        )


@dataclass(frozen=True, kw_only=True)
class TextFileCall(CodePattern):
    """
    A read, or a write of one text, of a path, with no encoding or UTF-8 and nothing
    else a text file lacks.

        >>> source = "a.read_text(); a.read_text(encoding=None); a.read_text(errors='ignore')"
        >>> TextFileCall.sources_in(source=source)
        ['a.read_text()', 'a.read_text(encoding=None)']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        no_encoding = matchers.Arg(
            keyword=matchers.Name(TextKeyword.ENCODING),
            value=matchers.Name(ConstantName.NONE),
        )
        encoding = matchers.ZeroOrOne(
            matchers.OneOf(UTF8EncodingArgument.matcher, no_encoding)
        )
        return matchers.OneOf(
            matchers.Call(
                func=matchers.Attribute(attr=matchers.Name(TextFunction.READ_TEXT)),
                args=[encoding],
            ),
            matchers.Call(
                func=matchers.Attribute(attr=matchers.Name(TextFunction.WRITE_TEXT)),
                args=[matchers.Arg(keyword=None, star=""), encoding],
            ),
        )


# %% the check


@dataclass(frozen=True, kw_only=True)
class TextFileChecker(FixableChecker[Specification]):
    """
    Finds calls of a path's ``read_text`` and ``write_text`` that name no encoding or
    UTF-8 and pass nothing else a text file lacks.
    """

    @classproperty
    def fix(cls) -> CodeFix[Specification]:
        return TextFileFix()

    @classproperty
    def violation_description(cls) -> str:
        return (
            f"reads or writes text through the path; use "
            f'{TextFile.__name__} for {TextKeyword.ENCODING}="{UTF_8}"'
        )

    @override
    def specifications_of_module(
        self, *, module: PositionedModule
    ) -> Iterator[Specification]:
        paths = KnownPaths(module=module)
        for occurrence in TextFileCall.found_in(module=module):
            if paths.include(expression=occurrence.node.func.value):
                yield Specification(location=occurrence.location, node=occurrence.node)

    @override
    def unfixable_places(self, *, module: PositionedModule) -> Iterator[UnfixablePlace]:
        """
        :meth:`FixableChecker.unfixable_places`: calls of a method of what may be no
        path.
        """
        paths = KnownPaths(module=module)
        for occurrence in TextFileCall.found_in(module=module):
            if not paths.include(expression=occurrence.node.func.value):
                yield UnfixablePlace(
                    location=occurrence.location,
                    reason="it may be the method of another object than a path",
                )
