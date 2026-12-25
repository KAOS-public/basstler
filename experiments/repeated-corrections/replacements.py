"""
The small expressions replaced between two versions of a Python file, found by comparing
their syntax trees.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from copy import copy
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cached_property
from itertools import chain

UNCOUNTED_NODES = (
    ast.expr_context,
    ast.operator,
    ast.unaryop,
    ast.boolop,
    ast.cmpop,
)
"""
The nodes that say how another node is used, not counted in the size of an expression.
"""


def field_values(node: ast.AST) -> list[list[object]]:
    """
    :return: The values of each field of a node, a single value as a list of one.
    """
    return [
        value if isinstance(value, list) else [value]
        for _, value in ast.iter_fields(node)
    ]


# %% comparing nodes


@dataclass(frozen=True, kw_only=True)
class Replacement:
    """
    The smallest expression that holds one difference, on both sides.
    """

    old: ast.expr
    """
    The expression that was there.
    """

    new: ast.expr
    """
    The expression that took its place.
    """

    old_statement: str = ""
    """
    The statement it was in, without the statements inside that one.
    """

    new_statement: str = ""
    """
    What the statement became.
    """

    @property
    def larger_size(self) -> int:
        """
        The number of syntax tree nodes of the larger side.
        """
        return max(
            sum(not isinstance(node, UNCOUNTED_NODES) for node in ast.walk(side))
            for side in (self.old, self.new)
        )


@dataclass(frozen=True, kw_only=True)
class Difference:
    """
    What two nodes at the same place differ in.
    """

    replacements: tuple[Replacement, ...] = ()
    """
    The differences an expression holds.
    """

    is_complete: bool = True
    """
    Whether the replacements say the whole difference; otherwise the expression around
    the nodes, when there is one, says it.
    """

    @classmethod
    def between(cls, *, old: ast.AST, new: ast.AST) -> Difference:
        """
        :return: The replacements between two nodes, each as small as it can be.
        """
        if ast.dump(old) == ast.dump(new):
            return cls()
        if all(
            isinstance(side, ast.Constant) and not isinstance(side.value, str | bytes)
            for side in (old, new)
        ):
            return cls(replacements=(Replacement(old=old, new=new),), is_complete=False)
        inside = cls.between_children(old=old, new=new)
        if inside.is_complete or not (
            isinstance(old, ast.expr) and isinstance(new, ast.expr)
        ):
            return inside
        return cls(replacements=(Replacement(old=old, new=new),))

    @classmethod
    def between_children(cls, *, old: ast.AST, new: ast.AST) -> Difference:
        """
        :return: The replacements below two nodes, incomplete when the two are not built
            the same.
        """
        old_fields, new_fields = field_values(old), field_values(new)
        if type(old) is not type(new) or [*map(len, old_fields)] != [
            *map(len, new_fields)
        ]:
            return cls(is_complete=False)
        parts: list[Difference] = []
        for old_value, new_value in zip(
            chain(*old_fields), chain(*new_fields), strict=True
        ):
            if isinstance(old_value, ast.AST) and isinstance(new_value, ast.AST):
                parts.append(cls.between(old=old_value, new=new_value))
            elif old_value != new_value:
                return cls(is_complete=False)
        return cls(
            replacements=tuple(chain(*(part.replacements for part in parts))),
            is_complete=all(part.is_complete for part in parts),
        )


# %% comparing statements


@dataclass(frozen=True, kw_only=True)
class ComparedStatement:
    """
    A statement with what it is matched by.
    """

    node: ast.stmt
    """
    The statement.
    """

    @cached_property
    def opening_text(self) -> str:
        """
        The start of the statement's code, enough to tell how alike two are.
        """
        return ast.unparse(self.node)[:1000]

    @property
    def is_text_or_import(self) -> bool:
        """
        Whether it is an import, a docstring or another text standing alone.
        """
        match self.node:
            case ast.Import() | ast.ImportFrom():
                return True
            case ast.Expr(value=ast.Constant(value=str())):
                return True
        return False

    def likeness(self, *, other: ComparedStatement, least: float) -> float:
        """
        :param other: A statement of the new version.
        :param least: How alike the two must be to count.
        :return: Between 0 and 1, and 0 when they are no pair.
        """
        match self.node, other.node:
            case (old, new) if type(old) is not type(new):
                return 0
            case (
                ast.FunctionDef(name=old_name)
                | ast.AsyncFunctionDef(name=old_name)
                | ast.ClassDef(name=old_name),
                ast.stmt(name=new_name),
            ) if old_name == new_name:
                return 1
        matcher = SequenceMatcher(
            None, self.opening_text, other.opening_text, autojunk=False
        )
        if min(matcher.real_quick_ratio(), matcher.quick_ratio()) < least:
            return 0
        ratio = matcher.ratio()
        return ratio if ratio >= least else 0


@dataclass(frozen=True, kw_only=True)
class FileComparison:
    """
    The comparison of two versions of one file.
    """

    old: ast.Module
    """
    The old version.
    """

    new: ast.Module
    """
    The new version.
    """

    least_likeness: float = 0.5
    """
    How alike two statements must be to be taken for one statement changed.
    """

    most_nodes: int = 30
    """
    The size above which a replacement is not small.
    """

    def small_replacements(self) -> Iterator[Replacement]:
        """
        :return: Every small replacement inside one statement, in the file's order.
        """
        for replacement in self.inside(old=self.old, new=self.new):
            if replacement.larger_size <= self.most_nodes:
                yield replacement

    def inside(self, *, old: ast.AST, new: ast.AST) -> Iterator[Replacement]:
        """
        :param old: A module, a statement, or a branch of one.
        :param new: What the same became.
        :return: The replacements in it and in the statements it holds.
        """
        for old_values, new_values in zip(
            field_values(old), field_values(new), strict=True
        ):
            if any(isinstance(value, ast.stmt) for value in (*old_values, *new_values)):
                for old_statement, new_statement in self.pairs(
                    old=old_values, new=new_values
                ):
                    yield from self.inside(old=old_statement, new=new_statement)
                continue
            if len(old_values) != len(new_values):
                continue
            for old_part, new_part in zip(old_values, new_values, strict=True):
                if isinstance(old_part, ast.excepthandler | ast.match_case):
                    yield from self.inside(old=old_part, new=new_part)
                elif isinstance(old_part, ast.AST) and isinstance(new_part, ast.AST):
                    for found in Difference.between(
                        old=old_part, new=new_part
                    ).replacements:
                        yield Replacement(
                            old=found.old,
                            new=found.new,
                            old_statement=self.heading(node=old),
                            new_statement=self.heading(node=new),
                        )

    @staticmethod
    def heading(*, node: ast.AST) -> str:
        """
        :return: The code of a statement without the statements it holds.
        """
        alone = copy(node)
        for name, value in ast.iter_fields(node):
            if isinstance(value, list) and any(
                isinstance(it, ast.stmt) for it in value
            ):
                vars(alone)[name] = []
        return ast.unparse(alone)

    def pairs(
        self, *, old: Sequence[ast.stmt], new: Sequence[ast.stmt]
    ) -> Iterator[tuple[ast.stmt, ast.stmt]]:
        """
        :return: The statements that changed, each with what it became, in order.
        """
        matcher = SequenceMatcher(
            None, [*map(ast.dump, old)], [*map(ast.dump, new)], autojunk=False
        )
        for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
            if tag == "replace":
                yield from self.stretch_pairs(
                    old=self.compared(old[old_start:old_end]),
                    new=self.compared(new[new_start:new_end]),
                )

    @staticmethod
    def compared(statements: Sequence[ast.stmt]) -> list[ComparedStatement]:
        """
        :return: The statements in which a replacement counts.
        """
        compared = [ComparedStatement(node=statement) for statement in statements]
        return [statement for statement in compared if not statement.is_text_or_import]

    def stretch_pairs(
        self, *, old: list[ComparedStatement], new: list[ComparedStatement]
    ) -> Iterator[tuple[ast.stmt, ast.stmt]]:
        """
        :param old: The old statements between two equal ones.
        :param new: The new statements between the same two.
        :return: The pairs that are together as alike as the order allows.
        """
        likeness = [
            [here.likeness(other=there, least=self.least_likeness) for there in new]
            for here in old
        ]
        best = [[0.0] * (len(new) + 1) for _ in range(len(old) + 1)]
        for row in reversed(range(len(old))):
            for column in reversed(range(len(new))):
                best[row][column] = max(
                    best[row + 1][column],
                    best[row][column + 1],
                    best[row + 1][column + 1] + likeness[row][column],
                )
        row = column = 0
        while row < len(old) and column < len(new):
            if best[row][column] == best[row + 1][column]:
                row += 1
            elif best[row][column] == best[row][column + 1]:
                column += 1
            else:
                yield old[row].node, new[column].node
                row += 1
                column += 1
