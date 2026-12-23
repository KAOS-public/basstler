"""
Finds text read or written in another encoding than UTF-8, above all the locale encoding,
which on Windows is a code page that cannot encode most of Unicode, and fixes it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from encodings import normalize_encoding
from encodings.aliases import aliases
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
    UnfixablePlace,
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
            "nothing changes where that is UTF-8.",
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
            func=SubprocessFunction.matcher,
            args=[
                others,
                matchers.SaveMatchedNode(switch, cls.saved_switch_name),
                others,
            ],
        )


class SubprocessErrorHandling(CodePattern):
    """
    A call of a :mod:`subprocess` function that decodes its output in the locale
    encoding because it says what to do with text that encoding cannot hold.

        >>> start = "import subprocess; subprocess.run(command, errors='replace'"
        >>> SubprocessErrorHandling.sources_in(source=f"{start})")
        ["subprocess.run(command, errors='replace')"]
        >>> SubprocessErrorHandling.sources_in(source=f"{start}, encoding='utf-8')")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        others = matchers.ZeroOrMore(NonEncodingArgument.matcher)
        return matchers.Call(
            func=SubprocessFunction.matcher,
            args=[
                others,
                matchers.Arg(
                    keyword=matchers.Name(TextKeyword.ERRORS),
                    value=matchers.DoesNotMatch(matchers.Name(ConstantName.NONE)),
                ),
                others,
            ],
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
            cls.call_naming(function=SubprocessFunction.matcher, encoding=named),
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


class UnpackedArgument(CodePattern):
    """
    An argument that unpacks others.

        >>> UnpackedArgument.sources_in(source="open(path, *arguments, **options)")
        ['*arguments, ', '**options']
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(star=matchers.DoesNotMatch(""))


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


class OpenFunctionCall(CodePattern):
    """
    A call of the function :func:`open`, also by its name in :mod:`io`.

        >>> OpenFunctionCall.sources_in(source="import io; open(a); io.open(a); path.open()")
        ['open(a)', 'io.open(a)']
    """

    @classproperty
    def reference_through_io(cls) -> matchers.MatchMetadataIfTrue:
        """
        The matcher of the function called by its name in :mod:`io`.
        """
        return ReferenceTo(qualified_name=f"io.{TextFunction.OPEN}").matcher

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.OneOf(
                matchers.Name(TextFunction.OPEN), cls.reference_through_io
            )
        )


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
                metadata=matchers.DoesNotMatch(OpenFunctionCall.reference_through_io),
            )
        )


class BinaryOpen(CodePattern):
    """
    A call of :func:`open` or :meth:`pathlib.Path.open` that names a binary mode: by
    keyword, as the second argument of the function or the first of the method.

        >>> BinaryOpen.sources_in(source="open(path, 'rb'); path.open(mode='wb'); path.open()")
        ["open(path, 'rb')", "path.open(mode='wb')"]
        >>> BinaryOpen.sources_in(source="import io; io.open('b'); io.open(path, 'rb')")
        ["io.open(path, 'rb')"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        binary = BinaryModeArgument.matcher
        by_keyword = matchers.Arg(
            keyword=matchers.Name(TextKeyword.MODE), value=binary.value
        )
        function = OpenFunctionCall.matcher.func
        method = OpenMethodCall.matcher.func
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
        for call in self.calls_in(module=module):
            if self.reason_to_leave(call=call) is None:
                yield call

    @override
    def unfixable_places(self, *, module: PositionedModule) -> Iterator[UnfixablePlace]:
        """
        :meth:`FixableChecker.unfixable_places`: calls UTF-8 may be wrong for.
        """
        for call in self.calls_in(module=module):
            reason = self.reason_to_leave(call=call)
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

    @staticmethod
    def reason_to_leave(*, call: CallLackingKeywordArgument) -> ReasonToLeave | None:
        """
        :param call: A call that breaks the rule.
        :return: Why the fix leaves it, ``None`` where it does not.
        """
        superseded = call.superseded_argument
        if superseded is not None and OtherEncoding.is_other_encoding(superseded.value):
            return ReasonToLeave.NAMED_ENCODING
        if any(UnpackedArgument.matches(node=argument) for argument in call.node.args):
            return ReasonToLeave.UNPACKED_ARGUMENTS
        return None

    @staticmethod
    def lacks_encoding(*, call: libcst.Call, module: PositionedModule) -> bool:
        """
        :param call: A :class:`LocaleTextCall` in *module*.
        :return: Whether it handles text, not bytes, and names neither UTF-8 nor an
            encoding by position.
        """
        if CompressedFileOpener.matches(node=call.func, metadata=module.metadata):
            return CompressedTextOpen.matches(
                node=call, metadata=module.metadata
            ) or OtherEncoding.matches(node=call, metadata=module.metadata)
        return not (
            BinaryOpen.matches(node=call, metadata=module.metadata)
            or PositionalEncoding.matches(node=call, metadata=module.metadata)
        )
