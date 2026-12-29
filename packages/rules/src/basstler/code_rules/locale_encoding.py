"""
Finds text read or written in another encoding than UTF-8, above all the locale encoding,
which on Windows is a code page that cannot encode most of Unicode, and fixes it.
"""

from __future__ import annotations

import builtins
import io
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from encodings import normalize_encoding
from encodings.aliases import aliases
from enum import StrEnum
from typing import override
import webbrowser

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
    UnfixablePlace,
)
from basstler.code_rules.known_expressions import KnownPaths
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

    UNIVERSAL_NEWLINES = "universal_newlines"
    """
    The older name of :attr:`TEXT`.
    """

    ERRORS = "errors"
    """
    What to do with text the encoding cannot hold; a :mod:`subprocess` function given it
    decodes its output as with :attr:`TEXT`.
    """

    BUFFERING = "buffering"
    """
    How much of a file :data:`TextFunction.OPEN` reads ahead.
    """

    NEWLINE = "newline"
    """
    How :data:`TextFunction.OPEN` reads and writes the ends of lines.
    """


NAMES_OF_UTF_8 = frozenset({"utf_8", "utf_8_sig"})
"""
The names Python resolves the other names of UTF-8 to, and of UTF-8 behind the mark some
files start with.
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


class OutputDecodingFunction(StrEnum):
    """
    The functions of :mod:`subprocess` that decode a command's output where asked to.
    """

    RUN = "subprocess.run"
    """
    :func:`subprocess.run`.
    """

    POPEN = "subprocess.Popen"
    """
    :class:`subprocess.Popen`.
    """

    CALL = "subprocess.call"
    """
    :func:`subprocess.call`.
    """

    CHECK_CALL = "subprocess.check_call"
    """
    :func:`subprocess.check_call`.
    """

    CHECK_OUTPUT = "subprocess.check_output"
    """
    :func:`subprocess.check_output`.
    """

    GETOUTPUT = "subprocess.getoutput"
    """
    :func:`subprocess.getoutput`.
    """

    GETSTATUSOUTPUT = "subprocess.getstatusoutput"
    """
    :func:`subprocess.getstatusoutput`.
    """


OPEN_IN_BROWSER = f"{webbrowser.__name__}.{webbrowser.open.__name__}"
"""
The full name of the function that opens a page in the browser, and no file.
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

    @property
    def matcher(self) -> matchers.MatchIfTrue:
        """
        The matcher of a mode written out that holds the letter.
        """
        return matchers.MatchIfTrue(
            lambda value: (
                self in (ExpressionSyntax(expression=value).literal_text or "")
            )
        )


# %% the fix


@dataclass(frozen=True, kw_only=True)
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
            "nothing changes where that is UTF-8.",
        )

    @classproperty
    def keyword(cls) -> str:
        return TextKeyword.ENCODING

    @classproperty
    def value(cls) -> libcst.BaseExpression:
        return libcst.SimpleString(f'"{UTF_8}"')


# %% the patterns


@dataclass(frozen=True, kw_only=True)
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


@dataclass(frozen=True, kw_only=True)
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


@dataclass(frozen=True, kw_only=True)
class OutputDecoder(CodePattern):
    """
    One of :class:`OutputDecodingFunction`, whichever way the file imports it, or a
    call of one, but no method of what it returns.

        >>> source = "import subprocess; subprocess.run(command).stdout.decode()"
        >>> OutputDecoder.sources_in(source=source)
        ['subprocess.run(command)', 'subprocess.run']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(
            *(
                ReferenceTo(qualified_name=function).exact_matcher
                for function in OutputDecodingFunction
            )
        )


@dataclass(frozen=True, kw_only=True)
class SubprocessTextSwitch(CodePattern):
    """
    A call of a :mod:`subprocess` function that decodes its output in the locale
    encoding; the ``text=True`` argument, or the same under its older name, is saved as
    :attr:`saved_switch_name`.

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
            keyword=matchers.OneOf(
                matchers.Name(TextKeyword.TEXT),
                matchers.Name(TextKeyword.UNIVERSAL_NEWLINES),
            ),
            value=matchers.Name(ConstantName.TRUE),
        )
        return matchers.Call(
            func=OutputDecoder.matcher,
            args=[
                others,
                matchers.SaveMatchedNode(switch, cls.saved_switch_name),
                others,
            ],
        )


@dataclass(frozen=True, kw_only=True)
class SubprocessErrorHandling(CodePattern):
    """
    A call of a :mod:`subprocess` function that decodes its output in the locale
    encoding because it says what to do with text that encoding cannot hold; the
    argument saying so is saved as :attr:`saved_errors_name`.

        >>> start = "import subprocess; subprocess.run(command, errors='replace'"
        >>> SubprocessErrorHandling.sources_in(source=f"{start})")
        ["subprocess.run(command, errors='replace')"]
        >>> SubprocessErrorHandling.sources_in(source=f"{start}, encoding='utf-8')")
        []
    """

    @classproperty
    def saved_errors_name(cls) -> str:
        """
        The name the argument is saved under when the pattern matches.
        """
        return "errors"

    @classproperty
    def matcher(cls) -> matchers.Call:
        others = matchers.ZeroOrMore(NonEncodingArgument.matcher)
        handling = matchers.Arg(
            keyword=matchers.Name(TextKeyword.ERRORS),
            value=matchers.DoesNotMatch(matchers.Name(ConstantName.NONE)),
        )
        return matchers.Call(
            func=OutputDecoder.matcher,
            args=[
                others,
                matchers.SaveMatchedNode(handling, cls.saved_errors_name),
                others,
            ],
        )


@dataclass(frozen=True, kw_only=True)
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
                ReferenceTo(qualified_name=function).exact_matcher
                for function in CompressedFileFunction
            )
        )


@dataclass(frozen=True, kw_only=True)
class OtherEncoding(CodePattern):
    """
    A call that names an encoding other than UTF-8, or that names :data:`None` for a
    file, which is the locale encoding; the argument is saved as
    :attr:`saved_encoding_name`.

        >>> source = "open(path, encoding='ascii'); a.read_text(encoding=None)"
        >>> OtherEncoding.sources_in(source=source)
        ["open(path, encoding='ascii')", 'a.read_text(encoding=None)']
        >>> OtherEncoding.sources_in(source="open(path, encoding='UTF8'); open(path, encoding=a)")
        []
    """

    @classproperty
    def saved_encoding_name(cls) -> str:
        """
        The name the argument is saved under when the pattern matches.
        """
        return "encoding"

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        function_name = matchers.OneOf(*map(matchers.Name, TextFunction))
        file_function = matchers.OneOf(
            function_name,
            matchers.Attribute(attr=function_name),
            CompressedFileOpener.matcher,
        )
        named = matchers.MatchIfTrue(cls.is_other_encoding)
        return matchers.OneOf(
            cls.call_naming(
                function=file_function,
                encoding=matchers.OneOf(named, matchers.Name(ConstantName.NONE)),
            ),
            cls.call_naming(function=OutputDecoder.matcher, encoding=named),
        )

    @classmethod
    def call_naming(
        cls,
        *,
        function: matchers.BaseMatcherNode,
        encoding: matchers.BaseMatcherNode,
    ) -> matchers.Call:
        """
        :return: The matcher of a call of *function* that is given *encoding*.
        """
        argument = matchers.Arg(
            keyword=matchers.Name(TextKeyword.ENCODING), value=encoding
        )
        return matchers.Call(
            func=function,
            args=[
                matchers.ZeroOrMore(),
                matchers.SaveMatchedNode(argument, cls.saved_encoding_name),
                matchers.ZeroOrMore(),
            ],
        )

    @staticmethod
    def is_other_encoding(value: libcst.BaseExpression) -> bool:
        """
        :param value: The value given as an encoding.
        :return: Whether it is the name of an encoding other than UTF-8.
        """
        name = ExpressionSyntax(expression=value).literal_text
        if name is None:
            return False
        normalized_name = normalize_encoding(name).lower()
        return aliases.get(normalized_name, normalized_name) not in NAMES_OF_UTF_8


@dataclass(frozen=True, kw_only=True)
class UnpackedArgument(CodePattern):
    """
    An argument that unpacks others.

        >>> UnpackedArgument.sources_in(source="open(path, *arguments, **options)")
        ['*arguments, ', '**options']
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(star=matchers.DoesNotMatch(""))


@dataclass(frozen=True, kw_only=True)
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
        text_mode = ModeLetter.TEXT.matcher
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


@dataclass(frozen=True, kw_only=True)
class OpenFunctionCall(CodePattern):
    """
    A call of the function :func:`open`, also by its name in :mod:`io` or :mod:`builtins`.

        >>> source = "import io; open(a); io.open(a); path.open(); open(b).read()"
        >>> OpenFunctionCall.sources_in(source=source)
        ['open(a)', 'io.open(a)', 'open(b)']
    """

    @classproperty
    def certain_reference(cls) -> matchers.OneOf:
        """
        The matcher of a name of the function itself, not of another one named so.
        """
        return cls.named_as(
            reference=matchers.OneOf(
                *(
                    ReferenceTo(qualified_name=name).sole_matcher
                    for name in cls.qualified_names
                )
            )
        )

    @classproperty
    def qualified_names(cls) -> tuple[str, ...]:
        """
        The full names of the function.
        """
        return tuple(
            f"{module.__name__}.{TextFunction.OPEN}" for module in (builtins, io)
        )

    @classproperty
    def full_name(cls) -> matchers.OneOf:
        """
        The matcher of one of :attr:`qualified_names`, which the methods of what the
        function returns have too.
        """
        return matchers.OneOf(
            *(
                ReferenceTo(qualified_name=name).exact_matcher
                for name in cls.qualified_names
            )
        )

    @staticmethod
    def named_as(*, reference: matchers.OneOf) -> matchers.OneOf:
        """
        :param reference: The matcher of what the name refers to.
        :return: The matcher of such a name or member of a module, but of no method of
            what the function returns.
        """
        return matchers.OneOf(
            matchers.Name(metadata=reference),
            matchers.Attribute(
                value=matchers.Name(),
                attr=matchers.Name(TextFunction.OPEN),
                metadata=reference,
            ),
        )

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.OneOf(
                matchers.Name(TextFunction.OPEN),
                cls.named_as(reference=cls.full_name),
            )
        )


@dataclass(frozen=True, kw_only=True)
class OpenMethodCall(CodePattern):
    """
    A call of a method named as :meth:`pathlib.Path.open` is.

        >>> OpenMethodCall.sources_in(source="import io; open(a); io.open(a); path.open()")
        ['path.open()']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.Attribute(
                attr=matchers.Name(TextFunction.OPEN),
                metadata=matchers.DoesNotMatch(
                    matchers.OneOf(
                        OpenFunctionCall.full_name,
                        CompressedFileOpener.matcher,
                        ReferenceTo(qualified_name=OPEN_IN_BROWSER).exact_matcher,
                    )
                ),
            )
        )


@dataclass(frozen=True, kw_only=True)
class OpenInMode:
    """
    A call of :func:`open`, :meth:`pathlib.Path.open` or one of
    :class:`CompressedFileFunction` that is given a mode: by keyword, as the second
    argument of a function or as the first of the method.
    """

    mode: matchers.BaseMatcherNode
    """
    The matcher of the mode.
    """

    @property
    def matcher(self) -> matchers.OneOf:
        """
        The matcher of the call.
        """
        by_keyword = matchers.Arg(
            keyword=matchers.Name(TextKeyword.MODE), value=self.mode
        )
        by_position = matchers.Arg(keyword=None, star="", value=self.mode)
        function = matchers.OneOf(
            OpenFunctionCall.matcher.func, CompressedFileOpener.matcher
        )
        method = OpenMethodCall.matcher.func
        return matchers.OneOf(
            matchers.Call(
                func=matchers.OneOf(function, method),
                args=[matchers.ZeroOrMore(), by_keyword, matchers.ZeroOrMore()],
            ),
            matchers.Call(
                func=function,
                args=[
                    matchers.Arg(keyword=None, star=""),
                    by_position,
                    matchers.ZeroOrMore(),
                ],
            ),
            matchers.Call(func=method, args=[by_position, matchers.ZeroOrMore()]),
        )


@dataclass(frozen=True, kw_only=True)
class BinaryOpen(CodePattern):
    """
    A call that opens a file in a binary mode it writes out.

        >>> BinaryOpen.sources_in(source="open(path, 'rb'); path.open(mode='wb'); path.open()")
        ["open(path, 'rb')", "path.open(mode='wb')"]
        >>> BinaryOpen.sources_in(source="import io; io.open('b'); io.open(path, 'rb')")
        ["io.open(path, 'rb')"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return OpenInMode(mode=ModeLetter.BINARY.matcher).matcher


@dataclass(frozen=True, kw_only=True)
class TextOpen(CodePattern):
    """
    A call that opens a file in a mode that asks for text by its letter.

        >>> TextOpen.sources_in(source="open(path, 'rt'); path.open('r'); open(path, mode)")
        ["open(path, 'rt')"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return OpenInMode(mode=ModeLetter.TEXT.matcher).matcher


@dataclass(frozen=True, kw_only=True)
class ComputedModeOpen(CodePattern):
    """
    A call that opens a file in a mode the code computes, which may be a binary one.

        >>> ComputedModeOpen.sources_in(source="open(path, mode); open(path, 'r'); open(path)")
        ['open(path, mode)']
        >>> ComputedModeOpen.sources_in(source="path.open('r' if text else 'rb')")
        ["path.open('r' if text else 'rb')"]
        >>> source = "import io as i; from io import open as o; i.open(path, mode); o(path, mode)"
        >>> ComputedModeOpen.sources_in(source=source)
        ['i.open(path, mode)', 'o(path, mode)']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        computed = matchers.MatchIfTrue(
            lambda value: ExpressionSyntax(expression=value).literal_text is None
        )
        return OpenInMode(mode=computed).matcher


@dataclass(frozen=True, kw_only=True)
class FileOpen(CodePattern):
    """
    A call of :func:`open`, or of a method named so that is given nothing but constants
    and keyword arguments of :meth:`pathlib.Path.open`, unlike an opener handed a
    request; unless it names its encoding.

        >>> FileOpen.sources_in(source="open(path); path.open('w'); opener.open(request)")
        ['open(path)', "path.open('w')"]
        >>> FileOpen.sources_in(source="path.open(mode='w'); requests.open(head='topic')")
        ["path.open(mode='w')"]
        >>> FileOpen.sources_in(source="import io; io.open(file=path, closefd=True)")
        ['io.open(file=path, closefd=True)']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        keyword = matchers.Arg(
            keyword=matchers.OneOf(
                matchers.Name(TextKeyword.MODE),
                matchers.Name(TextKeyword.BUFFERING),
                matchers.Name(TextKeyword.ERRORS),
                matchers.Name(TextKeyword.NEWLINE),
            )
        )
        unpacked_keywords = matchers.Arg(keyword=None, star="**")
        return matchers.OneOf(
            matchers.Call(
                func=OpenFunctionCall.matcher.func,
                args=[matchers.ZeroOrMore(NonEncodingArgument.matcher)],
            ),
            matchers.Call(
                func=OpenMethodCall.matcher.func,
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


@dataclass(frozen=True, kw_only=True)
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


@dataclass(frozen=True, kw_only=True)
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
                    (OpenFunctionCall.matcher.func, 4),
                    (OpenMethodCall.matcher.func, 3),
                    (matchers.Attribute(attr=matchers.Name(TextFunction.READ_TEXT)), 1),
                    (
                        matchers.Attribute(attr=matchers.Name(TextFunction.WRITE_TEXT)),
                        2,
                    ),
                )
            )
        )


@dataclass(frozen=True, kw_only=True)
class TextFunctionReference(CodePattern):
    """
    A name of a function that certainly takes an encoding.

        >>> source = "import subprocess, os; open; os.open; path.open; subprocess.run"
        >>> TextFunctionReference.sources_in(source=source)
        ['open', 'subprocess.run']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(
            OpenFunctionCall.certain_reference,
            *(
                ReferenceTo(qualified_name=function).sole_matcher
                for function in (*CompressedFileFunction, *OutputDecodingFunction)
            ),
        )


@dataclass(frozen=True, kw_only=True)
class LocaleTextCall(CodePattern):
    """
    A call that reads or writes text without naming UTF-8 as its encoding.

        >>> LocaleTextCall.sources_in(source="open(path); a.read_text(); a.read_bytes()")
        ['open(path)', 'a.read_text()']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(
            SubprocessTextSwitch.matcher,
            SubprocessErrorHandling.matcher,
            OtherEncoding.matcher,
            FileOpen.matcher,
            CompressedTextOpen.matcher,
            PathReadOrWrite.matcher,
        )


# %% what the fix leaves


class ReasonToLeave(StrEnum):
    """
    Why a call is not given UTF-8 as its encoding, as one clause.
    """

    NAMED_ENCODING = "the text may well be in the encoding named"
    """
    The call names another encoding, which naming UTF-8 does not change the text to.
    """

    OTHER_FUNCTION = (
        "it may call another function or method of that name, which takes no encoding"
    )
    """
    The file does not show that the call is one of :func:`open` or of a path.
    """

    STAR_IMPORT = (
        "the star import may give the name to another function, which takes no encoding"
    )
    """
    The file imports every name of a module, which hides what a name stands for.
    """

    COMPUTED_MODE = "the mode may be a binary one, which takes no encoding"
    """
    The call opens a file in a mode that is not written out.
    """

    COMPUTED_ERROR_HANDLING = "the output is bytes where errors is None"
    """
    The call decodes output only if what it computes for :attr:`TextKeyword.ERRORS` is
    not :data:`None`.
    """

    UNPACKED_ARGUMENTS = "the arguments it unpacks may hold an encoding already"
    """
    The call unpacks arguments, and fails when they and a keyword name the encoding.
    """


# %% the check


@dataclass(frozen=True, kw_only=True)
class LocaleEncodingChecker(FixableChecker[CallLackingKeywordArgument]):
    """
    Finds calls reading or writing text without naming UTF-8 as its encoding: file reads and
    writes, files opened in text mode, and :mod:`subprocess` calls decoding their output.
    """

    @classproperty
    @override
    def required_texts(cls) -> tuple[str, ...]:
        """
        :attr:`CodeRuleChecker.required_texts`: the names of the functions
        and of the :mod:`subprocess` module.
        """
        return (*TextFunction, subprocess.__name__)

    @classproperty
    def fix(cls) -> CodeFix[CallLackingKeywordArgument]:
        return UTF8EncodingFix()

    @classproperty
    def violation_description(cls) -> str:
        return (
            "reads or writes text in the locale encoding, which on Windows cannot "
            "encode most of Unicode, or in another that is not UTF-8; "
            f'pass {TextKeyword.ENCODING}="{UTF_8}"'
        )

    @override
    def specifications_of_module(
        self, *, module: PositionedModule
    ) -> Iterator[CallLackingKeywordArgument]:
        paths = KnownPaths(module=module)
        for call in self.calls_in(module=module):
            if self.reason_to_leave(call=call, paths=paths) is None:
                yield call

    @override
    def unfixable_places(self, *, module: PositionedModule) -> Iterator[UnfixablePlace]:
        """
        :meth:`FixableChecker.unfixable_places`: calls UTF-8 may be wrong for.
        """
        paths = KnownPaths(module=module)
        for call in self.calls_in(module=module):
            reason = self.reason_to_leave(call=call, paths=paths)
            if reason is not None:
                yield UnfixablePlace(location=call.location, reason=reason)

    @classmethod
    def calls_in(
        cls, *, module: PositionedModule
    ) -> Iterator[CallLackingKeywordArgument]:
        """
        :param module: A module to check.
        :return: Every call in it that breaks the rule, fixable or not.
        """
        for occurrence in LocaleTextCall.found_in(module=module):
            call = libcst.ensure_type(occurrence.node, libcst.Call)
            if not cls.lacks_encoding(call=call, module=module):
                continue
            captured = LocaleTextCall.captures(node=call, metadata=module.metadata)
            yield CallLackingKeywordArgument(
                location=occurrence.location,
                node=call,
                superseded_argument=captured.get(
                    SubprocessTextSwitch.saved_switch_name,
                    captured.get(OtherEncoding.saved_encoding_name),
                ),
            )

    @classmethod
    def reason_to_leave(
        cls, *, call: CallLackingKeywordArgument, paths: KnownPaths
    ) -> ReasonToLeave | None:
        """
        :param call: A call that breaks the rule.
        :param paths: The paths of the module holding it.
        :return: Why the fix leaves it, ``None`` where it does not.
        """
        metadata = paths.module.metadata
        superseded = call.superseded_argument
        if superseded and OtherEncoding.is_other_encoding(superseded.value):
            return ReasonToLeave.NAMED_ENCODING
        if not cls.takes_encoding(function=call.node.func, paths=paths):
            return (
                ReasonToLeave.STAR_IMPORT
                if paths.untraced_bindings.any_name
                else ReasonToLeave.OTHER_FUNCTION
            )
        if ComputedModeOpen.matches(node=call.node, metadata=metadata):
            return ReasonToLeave.COMPUTED_MODE
        if superseded is None:
            handling = SubprocessErrorHandling.captures(
                node=call.node, metadata=metadata
            )
            if handling is not None and not (
                ExpressionSyntax(
                    expression=handling[SubprocessErrorHandling.saved_errors_name].value
                ).literal_text
            ):
                return ReasonToLeave.COMPUTED_ERROR_HANDLING
        if any(UnpackedArgument.matches(node=argument) for argument in call.node.args):
            return ReasonToLeave.UNPACKED_ARGUMENTS
        return None

    @staticmethod
    def takes_encoding(*, function: libcst.BaseExpression, paths: KnownPaths) -> bool:
        """
        :param function: What a :class:`LocaleTextCall` calls.
        :param paths: The paths of the module holding it.
        :return: Whether it is certainly a function, or a method of a path, that takes
            an encoding.
        """
        if TextFunctionReference.matches(node=function, metadata=paths.module.metadata):
            return not paths.untraced_bindings.may_bind(reference=function)
        return isinstance(function, libcst.Attribute) and paths.include(
            expression=function.value
        )

    @staticmethod
    def lacks_encoding(*, call: libcst.Call, module: PositionedModule) -> bool:
        """
        :param call: A :class:`LocaleTextCall` in *module*.
        :return: Whether it handles text, not bytes, and names neither UTF-8 nor an
            encoding by position.
        """
        if CompressedFileOpener.matches(node=call.func, metadata=module.metadata):
            return CompressedTextOpen.matches(node=call, metadata=module.metadata) or (
                OtherEncoding.matches(node=call, metadata=module.metadata)
                and TextOpen.matches(node=call, metadata=module.metadata)
            )
        return not (
            BinaryOpen.matches(node=call, metadata=module.metadata)
            or PositionalEncoding.matches(node=call, metadata=module.metadata)
        )
