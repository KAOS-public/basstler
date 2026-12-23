"""
Finds text read or written in the locale encoding, which on Windows is a code page that
cannot encode most of Unicode, and fixes it to UTF-8.
"""

from __future__ import annotations

import bz2
import gzip
import inspect
import io
import lzma
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import override

import libcst
from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.references import ReferenceTo
from basstler.code_modification.syntax import ConstantName, ExpressionSyntax
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CallLackingKeywordArgument,
    CodeFix,
    FixableChecker,
    KeywordArgumentFix,
)
from basstler.code_rules.subprocess_function import SubprocessFunction
from basstler.text_file import UTF_8

# %% what reads and writes text


class TextFunction(StrEnum):
    """
    The functions and methods that read or write text in the locale encoding unless
    given one.
    """

    READ_TEXT = "read_text"
    """
    :meth:`pathlib.Path.read_text`.
    """

    WRITE_TEXT = "write_text"
    """
    :meth:`pathlib.Path.write_text`.
    """

    OPEN = "open"
    """
    :func:`open` and :meth:`pathlib.Path.open`, unless they open the file in binary
    mode.
    """


class TextKeyword(StrEnum):
    """
    The keyword arguments that decide how a call reads and writes text.
    """

    ENCODING = "encoding"
    """
    The encoding text is read and written in.
    """

    MODE = "mode"
    """
    The mode :data:`TextFunction.OPEN` opens a file in.
    """

    TEXT = "text"
    """
    The :mod:`subprocess` switch decoding output in the locale encoding.
    """


class CompressedFileFunction(StrEnum):
    """
    The functions that open a compressed file, for bytes unless the mode asks for text.
    """

    GZIP = "gzip.open"
    """
    :func:`gzip.open`.
    """

    BZIP2 = "bz2.open"
    """
    :func:`bz2.open`.
    """

    LZMA = "lzma.open"
    """
    :func:`lzma.open`.
    """


class ModeLetter(StrEnum):
    """
    The letters in a file mode that decide between text and bytes.
    """

    BINARY = "b"
    """
    Opens the file for bytes.
    """

    TEXT = "t"
    """
    Opens the file for text.
    """

FILE_OPEN_KEYWORDS = frozenset(
    keyword
    for function in (io.open, gzip.open, bz2.open, lzma.open)
    for keyword in inspect.signature(function).parameters
)
"""
The keyword arguments the standard library's functions opening a file as text take,
which include every one of :meth:`pathlib.Path.open`.
"""


# %% the fix


class UTF8EncodingFix(KeywordArgumentFix):
    """
    Names UTF-8 as the encoding, in place of the :mod:`subprocess` text switch where the
    call has one.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            effect=BehaviourEffect.CHANGED,
            explanation="Text is read and written as UTF-8 instead of in the locale encoding; "
            "nothing changes where the locale encoding is UTF-8.",
        )

    @classproperty
    def keyword(cls) -> str:
        return TextKeyword.ENCODING

    @classproperty
    def value(cls) -> libcst.BaseExpression:
        return libcst.SimpleString(f'"{UTF_8}"')


# %% the patterns


class NonEncodingArgument(CodePattern):
    """
    An argument that is not the encoding.

        >>> NonEncodingArgument.sources_in(source="open(path, encoding='ascii')")
        ['path, ']
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(
            keyword=matchers.DoesNotMatch(matchers.Name(TextKeyword.ENCODING))
        )


class ConstantPositionalArgument(CodePattern):
    """
    A positional argument given a constant, as :meth:`pathlib.Path.open` is.

        >>> ConstantPositionalArgument.sources_in(source="opener.open('r', request, mode='w')")
        ["'r', "]
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(
            keyword=None,
            star="",
            value=matchers.MatchIfTrue(
                lambda value: ExpressionSyntax(expression=value).is_constant
            ),
        )


class SubprocessTextSwitch(CodePattern):
    """
    A call of a :mod:`subprocess` function that decodes its output in the locale
    encoding; the ``text=True`` argument is saved as :attr:`saved_switch_name`.

        >>> start = "import subprocess; subprocess.run(command, text=True"
        >>> SubprocessTextSwitch.sources_in(source=f"{start})")
        ['subprocess.run(command, text=True)']
        >>> SubprocessTextSwitch.sources_in(source=f"{start}, encoding='utf-8')")
        []
    """

    @classproperty
    def saved_switch_name(cls) -> str:
        """
        The name the ``text=True`` argument is saved under when the pattern matches.
        """
        return "switch"

    @classproperty
    def matcher(cls) -> matchers.Call:
        others = matchers.ZeroOrMore(NonEncodingArgument.matcher)
        switch = matchers.Arg(
            keyword=matchers.Name(TextKeyword.TEXT),
            value=matchers.Name(ConstantName.TRUE),
        )
        return matchers.Call(
            func=SubprocessFunction.matcher,
            args=[
                others,
                matchers.SaveMatchedNode(switch, cls.saved_switch_name),
                others,
            ],
        )


class BinaryModeArgument(CodePattern):
    """
    An argument that names a binary mode.

        >>> BinaryModeArgument.sources_in(source="open(path, 'rb'); open(path, 'r')")
        ["'rb'"]
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(
            value=matchers.MatchIfTrue(
                lambda value: (
                    ModeLetter.BINARY
                    in (ExpressionSyntax(expression=value).literal_text or "")
                )
            )
        )


class CompressedFileOpener(CodePattern):
    """
    One of :class:`CompressedFileFunction`, whichever way the file imports it.

        >>> CompressedFileOpener.sources_in(source="import gzip; gzip.open; path.open")
        ['gzip.open']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(
            *(
                ReferenceTo(qualified_name=function).matcher
                for function in CompressedFileFunction
            )
        )


class CompressedTextOpen(CodePattern):
    """
    A call of one of :class:`CompressedFileFunction` in text mode that names no
    encoding, by keyword or as its fourth argument.

        >>> CompressedTextOpen.sources_in(
        ...     source="import gzip; gzip.open(path, 'rt', 9); gzip.open(path)"
        ... )
        ["gzip.open(path, 'rt', 9)"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        text_mode = matchers.MatchIfTrue(
            lambda value: (
                ModeLetter.TEXT
                in (ExpressionSyntax(expression=value).literal_text or "")
            )
        )
        positional = matchers.Arg(keyword=None, star="")
        keyword = matchers.AllOf(
            NonEncodingArgument.matcher, matchers.Arg(keyword=matchers.Name())
        )
        by_keyword = matchers.Arg(
            keyword=matchers.Name(TextKeyword.MODE), value=text_mode
        )
        return matchers.OneOf(
            matchers.Call(
                func=CompressedFileOpener.matcher,
                args=[
                    positional,
                    matchers.Arg(keyword=None, value=text_mode),
                    matchers.AtMostN(positional, n=1),
                    matchers.ZeroOrMore(keyword),
                ],
            ),
            matchers.Call(
                func=CompressedFileOpener.matcher,
                args=[
                    matchers.ZeroOrMore(NonEncodingArgument.matcher),
                    by_keyword,
                    matchers.ZeroOrMore(keyword),
                ],
            ),
        )


class BinaryOpen(CodePattern):
    """
    A call of :func:`open` or :meth:`pathlib.Path.open` that names a binary mode: by
    keyword, as the second argument of the function or the first of the method.

        >>> BinaryOpen.sources_in(source="open(path, 'rb'); path.open(mode='wb'); path.open()")
        ["open(path, 'rb')", "path.open(mode='wb')"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        binary = BinaryModeArgument.matcher
        by_keyword = matchers.Arg(
            keyword=matchers.Name(TextKeyword.MODE), value=binary.value
        )
        function = matchers.Name(TextFunction.OPEN)
        method = matchers.Attribute(attr=matchers.Name(TextFunction.OPEN))
        return matchers.OneOf(
            matchers.Call(
                func=matchers.OneOf(function, method),
                args=[matchers.ZeroOrMore(), by_keyword, matchers.ZeroOrMore()],
            ),
            matchers.Call(
                func=function,
                args=[matchers.Arg(keyword=None), binary, matchers.ZeroOrMore()],
            ),
            matchers.Call(func=method, args=[binary, matchers.ZeroOrMore()]),
        )


class FileOpen(CodePattern):
    """
    A call of :func:`open`, or of a method named so that is given by position nothing
    but constants and by keyword nothing but :data:`FILE_OPEN_KEYWORDS`, unlike an
    opener handed a request; unless it names its encoding.

        >>> FileOpen.sources_in(source="open(path); path.open('w'); opener.open(request)")
        ['open(path)', "path.open('w')"]
        >>> FileOpen.sources_in(source="path.open(mode='w'); browser.open(tab='new')")
        ["path.open(mode='w')"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        keyword = matchers.Arg(
            keyword=matchers.Name(
                value=matchers.MatchIfTrue(
                    lambda name: name in FILE_OPEN_KEYWORDS - {TextKeyword.ENCODING}
                )
            )
        )
        unpacked_keywords = matchers.Arg(keyword=None, star="**")
        return matchers.OneOf(
            matchers.Call(
                func=matchers.Name(TextFunction.OPEN),
                args=[matchers.ZeroOrMore(NonEncodingArgument.matcher)],
            ),
            matchers.Call(
                func=matchers.Attribute(attr=matchers.Name(TextFunction.OPEN)),
                args=[
                    matchers.ZeroOrMore(
                        matchers.OneOf(
                            keyword,
                            ConstantPositionalArgument.matcher,
                            unpacked_keywords,
                        )
                    )
                ],
            ),
        )


class PathReadOrWrite(CodePattern):
    """
    A call of ``read_text`` or ``write_text`` that names no encoding.

        >>> source = "a.read_text(); a.write_text(text, encoding='utf-8')"
        >>> PathReadOrWrite.sources_in(source=source)
        ['a.read_text()']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        text_function = matchers.OneOf(
            matchers.Name(TextFunction.READ_TEXT),
            matchers.Name(TextFunction.WRITE_TEXT),
        )
        return matchers.Call(
            func=matchers.OneOf(text_function, matchers.Attribute(attr=text_function)),
            args=[matchers.ZeroOrMore(NonEncodingArgument.matcher)],
        )


class PositionalEncoding(CodePattern):
    """
    A call that passes its encoding by position: the fourth argument of :func:`open`,
    the third of :meth:`pathlib.Path.open`, the first of ``read_text`` and the second
    of ``write_text``.

        >>> source = "a.read_text('utf-8'); a.write_text('utf-8'); open(path, 'r', -1, 'utf-8')"
        >>> PositionalEncoding.sources_in(source=source)
        ["a.read_text('utf-8')", "open(path, 'r', -1, 'utf-8')"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(
            *(
                matchers.Call(
                    func=function,
                    args=[
                        *[matchers.Arg(keyword=None, star="")] * encoding_position,
                        matchers.ZeroOrMore(),
                    ],
                )
                for function, encoding_position in (
                    (matchers.Name(TextFunction.OPEN), 4),
                    (matchers.Attribute(attr=matchers.Name(TextFunction.OPEN)), 3),
                    (matchers.Attribute(attr=matchers.Name(TextFunction.READ_TEXT)), 1),
                    (
                        matchers.Attribute(attr=matchers.Name(TextFunction.WRITE_TEXT)),
                        2,
                    ),
                )
            )
        )


class LocaleTextCall(CodePattern):
    """
    A call that reads or writes text without naming its encoding.

        >>> LocaleTextCall.sources_in(source="open(path); a.read_text(); a.read_bytes()")
        ['open(path)', 'a.read_text()']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(
            SubprocessTextSwitch.matcher,
            FileOpen.matcher,
            CompressedTextOpen.matcher,
            PathReadOrWrite.matcher,
        )


# %% the check


@dataclass(frozen=True, kw_only=True)
class LocaleEncodingChecker(FixableChecker[CallLackingKeywordArgument]):
    """
    Finds calls reading or writing text without naming its encoding: file reads and
    writes, files opened in text mode, and :mod:`subprocess` calls decoding their output.
    """

    @classproperty
    def fix(cls) -> CodeFix[CallLackingKeywordArgument]:
        return UTF8EncodingFix()

    @classproperty
    def violation_description(cls) -> str:
        return (
            "reads or writes text in the locale encoding, which on Windows cannot "
            f'encode most of Unicode; pass {TextKeyword.ENCODING}="{UTF_8}"'
        )

    @override
    def specifications_of_module(
        self, *, module: PositionedModule
    ) -> Iterator[CallLackingKeywordArgument]:
        for occurrence in LocaleTextCall.found_in(module=module):
            call = libcst.ensure_type(occurrence.node, libcst.Call)
            if not self.lacks_encoding(call=call, module=module):
                continue
            captured = LocaleTextCall.captures(node=call, metadata=module.metadata)
            yield CallLackingKeywordArgument(
                location=occurrence.location,
                node=call,
                superseded_argument=captured.get(
                    SubprocessTextSwitch.saved_switch_name
                ),
            )

    @staticmethod
    def lacks_encoding(*, call: libcst.Call, module: PositionedModule) -> bool:
        """
        :param call: A :class:`LocaleTextCall` in *module*.
        :return: Whether it handles text, not bytes, and names no encoding by position.
        """
        if CompressedFileOpener.matches(node=call.func, metadata=module.metadata):
            return CompressedTextOpen.matches(node=call, metadata=module.metadata)
        return not (
            BinaryOpen.matches(node=call, metadata=module.metadata)
            or PositionalEncoding.matches(node=call, metadata=module.metadata)
        )
