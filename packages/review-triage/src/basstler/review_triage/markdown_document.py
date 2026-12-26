"""
The python code blocks of a Markdown document, where they stand in it.
"""

from __future__ import annotations

from enum import Enum, StrEnum

from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
    Wildcard,
)


class CodeBlockGroup(StrEnum):
    """
    The parts of a code block read back from its match.
    """

    FENCE = "fence"
    """
    The backticks opening the block, which close it again.
    """

    CODE = "code"
    """
    The code between the fences.
    """


class MarkdownPattern(Enum):
    """
    The parts of the patterns finding the python code blocks of a Markdown document.
    """

    BLANKS = CharacterSet.any_of(Separator.SPACE_OR_TAB)
    """
    A space or a tab.
    """

    REST_OF_LINE = RegularExpression.sequence(
        Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.zero_or_more(), Separator.LINE_BREAK
    )
    """
    What is left of a line, up to and including its line break.
    """

    CELL_OPTIONS = RegularExpression.either(
        RegularExpression.sequence(
            ":",
            CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-").one_or_more(),
            ":",
            REST_OF_LINE,
        ).one_or_more(),
        RegularExpression.sequence(
            "---",
            BLANKS.zero_or_more(),
            Separator.LINE_BREAK,
            Wildcard.ANY_CHARACTER.zero_or_more(shortest=True),
            Anchor.LINE_START,
            "---",
            BLANKS.zero_or_more(),
            Separator.LINE_BREAK,
        ),
    )
    """
    The options of a MyST notebook cell: one ``:name:`` line each, or a YAML block
    between ``---`` lines.
    """

    PYTHON_CELL_OPENING = RegularExpression.sequence(
        "{code-cell}",
        BLANKS.one_or_more(),
        RegularExpression.literal(text="i").optional(),
        "python",
        RegularExpression.literal(text="3").optional(),
        Anchor.WORD_BOUNDARY,
        REST_OF_LINE,
        CELL_OPTIONS.optional(),
    )
    """
    What follows the fence of a MyST notebook cell running Python, up to its code.
    """

    CODE_BLOCK = RegularExpression.sequence(
        Anchor.LINE_START,
        RegularExpression.sequence(
            "```", RegularExpression.literal(text="`").zero_or_more()
        ).captured_as(group=CodeBlockGroup.FENCE),
        RegularExpression.either(
            RegularExpression.sequence("python", REST_OF_LINE), PYTHON_CELL_OPENING
        ),
        Wildcard.ANY_CHARACTER.zero_or_more(shortest=True).captured_as(
            group=CodeBlockGroup.CODE
        ),
        Anchor.LINE_START,
        RegularExpression.backreference(group=CodeBlockGroup.FENCE),
        BLANKS.zero_or_more(),
        Anchor.LINE_END,
    ).compiled()
    """
    A fenced code block tagged ``python``, or a MyST notebook cell running Python after
    its options, up to the fence closing it.
    """
