"""
The python code examples of a docstring, where they stand in it.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from enum import Enum, StrEnum

from basstler.class_property import classproperty
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
    Wildcard,
)
from basstler.review_triage.python_source import PythonSource

# %% finding the examples


class CodeDirective(StrEnum):
    """
    The reStructuredText directives showing code.
    """

    CODE_BLOCK = "code-block"
    """
    Sphinx's directive.
    """

    CODE = "code"
    """
    Docutils' own directive.
    """

    SOURCE_CODE = "sourcecode"
    """
    Sphinx's older name of the same directive.
    """


class ExampleGroup(StrEnum):
    """
    The parts of an example read back from its match.
    """

    INDENTATION = "indentation"
    """
    What the directive is indented by; its block is indented further.
    """

    CODE = "code"
    """
    The code, from the start of its first line to the end of its last.
    """


class DocstringPattern(Enum):
    """
    The parts of the pattern finding the python code examples of a docstring.
    """

    BLANKS = CharacterSet.any_of(Separator.SPACE_OR_TAB).zero_or_more()
    """
    Any spaces and tabs.
    """

    BLOCK_LINE_START = RegularExpression.sequence(
        Separator.LINE_BREAK,
        RegularExpression.backreference(group=ExampleGroup.INDENTATION),
        CharacterSet.any_of(Separator.SPACE_OR_TAB).one_or_more(),
    )
    """
    The line break before a line of the directive's block, and its indentation.
    """

    OPTION = RegularExpression.sequence(
        BLOCK_LINE_START,
        ":",
        CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-").one_or_more(),
        ":",
        Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.zero_or_more(),
    )
    """
    An option of the directive, such as ``:linenos:``.
    """

    BLANK_LINE = RegularExpression.sequence(Separator.LINE_BREAK, BLANKS)
    """
    A line holding no text.
    """

    CODE_LINE = RegularExpression.sequence(
        BLOCK_LINE_START,
        CharacterClass.NON_WHITESPACE,
        Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.zero_or_more(),
    )
    """
    A line of the block that holds text.
    """

    EXAMPLE = RegularExpression.sequence(
        Anchor.LINE_START,
        BLANKS.captured_as(group=ExampleGroup.INDENTATION),
        RegularExpression.literal(text=".. "),
        RegularExpression.either(*CodeDirective),
        "::",
        CharacterSet.any_of(Separator.SPACE_OR_TAB).one_or_more(),
        "python",
        RegularExpression.literal(text="3").optional(),
        BLANKS,
        OPTION.zero_or_more(),
        BLANK_LINE.zero_or_more(),
        RegularExpression.sequence(
            CODE_LINE,
            RegularExpression.sequence(
                BLANK_LINE.zero_or_more(), CODE_LINE
            ).zero_or_more(),
        ).captured_as(group=ExampleGroup.CODE),
    ).compiled()
    """
    A directive showing Python, up to the last line of its code.
    """


# %% a docstring split into prose and examples


@dataclass(frozen=True, kw_only=True)
class CodeExample:
    """
    The code of one python code block of a docstring.
    """

    source: PythonSource
    """
    The code, dedented.
    """

    lines_above: int
    """
    How many lines of the docstring come before the code.
    """


@dataclass(frozen=True, kw_only=True)
class SplitDocstring:
    """
    A docstring in its python code examples and the prose around them.
    """

    prose: str
    """
    The docstring with each example's code replaced by :attr:`example_placeholder`.
    """

    examples: tuple[CodeExample, ...]
    """
    Each python code block holding valid Python, in docstring order; the others stay in
    the prose.
    """

    @classproperty
    def example_placeholder(cls) -> str:
        """
        What stands for an example's code in the prose around it.
        """
        return "\0code example\0"

    @classmethod
    def from_text(cls, *, text: str) -> SplitDocstring:
        """
        :param text: The text of a documentation string.
        :return: It split into its python code examples and the prose around them.
        """
        prose: list[str] = []
        examples: list[CodeExample] = []
        prose_start = 0
        for match in DocstringPattern.EXAMPLE.value.finditer(text):
            code = match[ExampleGroup.CODE].removeprefix("\n")
            source = PythonSource.from_text(text=f"{textwrap.dedent(code)}\n")
            if not source.parses:
                continue
            code_end = match.end(ExampleGroup.CODE)
            code_start = code_end - len(code)
            prose += [text[prose_start:code_start], cls.example_placeholder]
            prose_start = code_end
            examples.append(
                CodeExample(source=source, lines_above=text.count("\n", 0, code_start))
            )
        prose.append(text[prose_start:])
        return cls(prose="".join(prose), examples=tuple(examples))
