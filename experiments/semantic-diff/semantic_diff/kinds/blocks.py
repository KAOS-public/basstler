"""
Statements put into a ``with``, ``if``, loop or ``try``, or taken out of one.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from copy import copy

from basstler.class_property import classproperty

from semantic_diff.action import (
    Action,
    Effect,
    Judgement,
    Recognition,
    Transition,
    counted,
    quoted,
)
from semantic_diff.alignment import AlignedBlock
from semantic_diff.code_base import BlockPlace, CodeBase
from semantic_diff.source_file import CharacterEdit, SourceFile, code_of

BLOCK_NODES = (
    ast.With,
    ast.AsyncWith,
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
)
"""
The statements that can be put around others.
"""

CONDITIONAL_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While)
"""
Those that decide whether and how often the statements in them run.
"""

BODY_MARK = "BODY_OF_THE_BLOCK"
"""
What stands for the statements while the block around them is written.
"""

INDENTATION = 4
"""
How far the statements in a new block are indented.
"""


def block_around(statement: ast.stmt) -> tuple[str, str]:
    """
    :param statement: A statement holding others in its body.
    :return: Its lines before the body and those after it, not indented.
    """
    hollow = copy(statement)
    hollow.body = [ast.Expr(ast.Name(BODY_MARK, ast.Load()))]
    opening, _, closing = ast.unparse(hollow).partition(f"    {BODY_MARK}")
    return opening.rstrip("\n"), closing.strip("\n")


class BlockAction(Action):
    """
    Consecutive statements that get a block around them, or lose it.
    """

    place: BlockPlace
    """
    The place before the first of them, or before the block they leave.
    """

    count: int
    """
    How many they are.
    """

    opening: str
    """
    The lines before them, not indented.
    """

    closing: str
    """
    The lines after them, not indented; empty for none.
    """

    @staticmethod
    def changed_statements(
        block: AlignedBlock,
    ) -> tuple[list[tuple[int, ast.stmt]], list[tuple[int, ast.stmt]]]:
        """
        :param block: A block of both versions.
        :return: The statements of each version without one of the same code in the other,
            by their index.
        """
        same = {
            (first, second)
            for first, second in block.pairs
            if code_of(block.before[first]) == code_of(block.after[second])
        }
        firsts, seconds = {one for one, _ in same}, {one for _, one in same}
        return (
            [(n, one) for n, one in enumerate(block.before) if n not in firsts],
            [(n, one) for n, one in enumerate(block.after) if n not in seconds],
        )

    @staticmethod
    def runs(
        statements: list[tuple[int, ast.stmt]], wanted: list[ast.stmt]
    ) -> Iterator[int]:
        """
        :param statements: Changed statements of a block by their index.
        :param wanted: The statements in the body of a block of the other version.
        :return: Where the block holds as many consecutive ones, most of them the same.
        """
        by_index = dict(statements)
        codes = [code_of(one) for one in wanted]
        for index in by_index:
            run = [by_index.get(index + offset) for offset in range(len(wanted))]
            if None in run:
                continue
            same = sum(
                code_of(one) == code for one, code in zip(run, codes, strict=True)
            )
            if 2 * same > len(codes):
                yield index

    @property
    def block_text(self) -> str:
        """
        The block with a hole for the statements.
        """
        return quoted(f"{self.opening} … {self.closing}")

    @property
    def subject(self) -> str:
        """
        The statements as a sentence names them.
        """
        return f"{counted(self.count, 'statement')} of {self.place.holder.label}"

    def judge(self, transition: Transition) -> Judgement:
        statement = ast.parse(
            f"{self.opening}\n    pass\n{self.closing}"
        ).body[0]
        if isinstance(statement, CONDITIONAL_NODES):
            return Judgement(Effect.CHANGES, "it decides whether the statements run")
        return Judgement(Effect.UNKNOWN, "what the block does around them is not read")


class WrapStatements(BlockAction):
    """
    Statements that get a block around them.
    """

    @classproperty
    def order(cls) -> int:
        return 44

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        for block in recognition.aligned.blocks:
            before, after = cls.changed_statements(block)
            for _, statement in reversed(after):
                if not isinstance(statement, BLOCK_NODES):
                    continue
                for index in cls.runs(before, statement.body):
                    place = block.before_place
                    yield cls(
                        BlockPlace(place.file, place.address, place.steps, index),
                        len(statement.body),
                        *block_around(statement),
                    )

    def apply(self, code: CodeBase) -> CodeBase | None:
        block = code.block(self.place)
        if block is None or self.place.index + self.count > len(block):
            return None
        moved = block[self.place.index : self.place.index + self.count]
        source = code.files[self.place.file]
        margin = " " * block[0].col_offset
        spans = code.removal_edits(self.place.file, block, moved)
        if spans is None:
            return None
        text = code.lines_of(self.place.file, moved, INDENTATION)
        opening = "".join(f"{margin}{line}\n" for line in self.opening.split("\n"))
        closing = (
            "".join(f"{margin}{line}\n" for line in self.closing.split("\n"))
            if self.closing
            else ""
        )
        start = source.line_starts[source.first_line_with_comments(moved[0]) - 1]
        end = source.line_starts[moved[-1].end_lineno]
        span = type(spans[0].span)(start, end)
        return code.edited(
            {self.place.file: [CharacterEdit(span, f"{opening}{text}{closing}")]}
        )

    @property
    def sentence(self) -> str:
        return f"Put {self.subject} into {self.block_text}"


class UnwrapStatements(BlockAction):
    """
    Statements that lose the block around them.
    """

    @classproperty
    def order(cls) -> int:
        return 43

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        for block in recognition.aligned.blocks:
            before, after = cls.changed_statements(block)
            for index, statement in reversed(before):
                if not isinstance(statement, BLOCK_NODES):
                    continue
                if any(True for _ in cls.runs(after, statement.body)):
                    place = block.before_place
                    yield cls(
                        BlockPlace(place.file, place.address, place.steps, index),
                        len(statement.body),
                        *block_around(statement),
                    )

    def apply(self, code: CodeBase) -> CodeBase | None:
        block = code.block(self.place)
        if block is None or self.place.index >= len(block):
            return None
        statement = block[self.place.index]
        if (
            not isinstance(statement, BLOCK_NODES)
            or block_around(statement) != (self.opening, self.closing)
            or len(statement.body) != self.count
        ):
            return None
        source: SourceFile = code.files[self.place.file]
        shift = statement.col_offset - statement.body[0].col_offset
        text = code.lines_of(self.place.file, statement.body, shift)
        edits = code.removal_edits(self.place.file, block, [statement])
        if edits is None or statement.body[0].lineno == statement.lineno:
            return None
        start = source.line_starts[statement.lineno - 1]
        span = type(edits[0].span)(start, source.line_starts[statement.end_lineno])
        return code.edited({self.place.file: [CharacterEdit(span, text)]})

    @property
    def sentence(self) -> str:
        return f"Take {self.subject} out of {self.block_text}"
