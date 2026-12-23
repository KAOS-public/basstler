"""
Writing statements the way the head does where their code is the same already.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import PurePosixPath

from basstler.json_model import ValidatedJSONModel

from semantic_diff.code_base import CodeBase
from semantic_diff.distance import FileDifference
from semantic_diff.source_file import (
    DEFINITION_NODES,
    CharacterEdit,
    CharacterSpan,
    SourceFile,
    code_of,
)

COMMENT_SIGN = "#"
"""
What starts a comment.
"""


class LaidOutLines(ValidatedJSONModel):
    """
    Lines of a file written differently with the same code and comments.
    """

    file: PurePosixPath
    """
    The file.
    """

    first: int
    """
    The first line replaced, counted from one, in the code the layout is applied to.
    """

    last: int
    """
    The last line replaced.
    """

    text: str
    """
    The lines put there, each ended.
    """


class Layout(ValidatedJSONModel):
    """
    A new layout of some statements, which leaves their code alone.
    """

    lines: tuple[LaidOutLines, ...] = ()
    """
    The lines written differently.
    """

    def apply(self, code: CodeBase) -> CodeBase | None:
        """
        :param code: The code the lines are counted in.
        :return: The code laid out, ``None`` when that would change more than layout.
        """
        edits: dict[PurePosixPath, list[CharacterEdit]] = {}
        for one in self.lines:
            starts = code.files[one.file].line_starts
            span = CharacterSpan(starts[one.first - 1], starts[one.last])
            edits.setdefault(one.file, []).append(CharacterEdit(span, one.text))
        changed = code.edited(edits)
        if changed is None or any(
            code_of(changed.files[path].tree) != code_of(code.files[path].tree)
            for path in edits
        ):
            return None
        return changed


@dataclass(frozen=True)
class LaidOutUnit:
    """
    The lines of one statement, or of the header of a statement holding others.
    """

    code: str
    """
    Its code and comments, equal for two units that differ only in layout.
    """

    first: int
    """
    Its first line.
    """

    last: int
    """
    Its last line.
    """

    text: str
    """
    Its lines.
    """


@dataclass(frozen=True)
class LayoutFinder:
    """
    Finds the statements two versions of a file write differently with the same code.
    """

    state: SourceFile
    """
    The version to lay out again.
    """

    head: SourceFile
    """
    The version whose layout is taken.
    """

    def found(self) -> Iterator[LaidOutLines]:
        """
        :return: The lines to write as the head does.
        """
        blocks = FileDifference(self.state.text, self.head.text).blocks
        before = list(self.units(self.state, {n for b in blocks for n in b.before}))
        after = list(self.units(self.head, {n for b in blocks for n in b.after}))
        matcher = SequenceMatcher(
            None,
            [unit.code for unit in before],
            [unit.code for unit in after],
            autojunk=False,
        )
        for match in matcher.get_matching_blocks():
            for offset in range(match.size):
                old, new = before[match.a + offset], after[match.b + offset]
                if old.text != new.text:
                    yield LaidOutLines(self.state.path, old.first, old.last, new.text)

    def units(self, source: SourceFile, changed: set[int]) -> Iterator[LaidOutUnit]:
        """
        :param source: One of the two versions.
        :param changed: The numbers of its lines the other does not have.
        :return: The units of it holding such a line, in the order written, those sharing
            a line with another statement left out.
        """
        pending: list[tuple[ast.stmt, int]] = [
            (statement, 0) for statement in reversed(source.tree.body)
        ]
        while pending:
            statement, depth = pending.pop()
            if not isinstance(statement, ast.match_case) and changed.isdisjoint(
                range(source.first_line_of(statement), statement.end_lineno + 1)
            ):
                continue
            inner = [
                child
                for child in ast.iter_child_nodes(statement)
                if isinstance(child, ast.stmt | ast.ExceptHandler | ast.match_case)
            ]
            unit = self.unit(source, statement, inner)
            if unit and changed.intersection(range(unit.first, unit.last + 1)):
                yield unit
            pending += [(child, depth + 1) for child in reversed(inner)]

    def unit(
        self, source: SourceFile, statement: ast.stmt, inner: list[ast.AST]
    ) -> LaidOutUnit | None:
        """
        :param source: One of the two versions.
        :param statement: A statement or clause of it.
        :param inner: The statements and clauses it holds.
        :return: Its unit, ``None`` when it has no place or shares its last line.
        """
        if isinstance(statement, ast.match_case):
            return None
        first = source.first_line_of(statement)
        last = statement.end_lineno
        if inner:
            child = inner[0]
            if isinstance(child, ast.match_case):
                return None
            last = source.first_line_of(child) - 1
            while last > first and (
                not source.line(last).strip()
                or source.line(last).lstrip().startswith(COMMENT_SIGN)
            ):
                last -= 1
            if last < first or last < statement.lineno:
                return None
        text = "".join(source.line(number) for number in range(first, last + 1))
        indentation = len(text) - len(text.lstrip(" \t"))
        comments = tuple(
            " ".join(source.comment_lines[number].split())
            for number in range(first, last + 1)
            if COMMENT_SIGN in source.line(number) and number in source.comment_lines
        )
        code = self.header_code(statement) if inner else code_of(statement)
        if not text.endswith("\n"):
            return None
        return LaidOutUnit(f"{indentation} {comments} {code}", first, last, text)

    @staticmethod
    def header_code(statement: ast.stmt | ast.ExceptHandler) -> str:
        """
        :param statement: A statement or clause holding others.
        :return: The code of its header.
        """
        parts = [type(statement).__name__]
        for name, value in ast.iter_fields(statement):
            if (
                isinstance(value, list)
                and value
                and isinstance(value[0], ast.stmt | ast.ExceptHandler | ast.match_case)
            ):
                continue
            values = value if isinstance(value, list) else [value]
            parts += [
                name,
                *(
                    code_of(one) if isinstance(one, ast.AST) else repr(one)
                    for one in values
                ),
            ]
        if isinstance(statement, DEFINITION_NODES):
            parts.append(statement.name)
        return " ".join(parts)


def layout_towards(
    code: CodeBase, head: CodeBase, files: frozenset[PurePosixPath]
) -> Layout:
    """
    :param code: The code to lay out.
    :param head: The code whose layout is taken.
    :param files: The files to look at.
    :return: The layout of every statement of them the head writes differently with the
        same code.
    """
    return Layout(
        tuple(
            lines
            for path in sorted(files)
            if path in code.files
            and path in head.files
            and code.files[path].parses
            and head.files[path].parses
            for lines in LayoutFinder(code.files[path], head.files[path]).found()
        )
    )
