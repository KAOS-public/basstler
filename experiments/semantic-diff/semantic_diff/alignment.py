"""
The statements of matched definitions side by side, down to the smallest expressions
that differ.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.python_source import ParsedSource

from semantic_diff.code_base import BlockPlace, CodeBase, DefinitionPlace
from semantic_diff.definitions import MODULE_ADDRESS
from semantic_diff.matching import DefinitionMatcher
from semantic_diff.source_file import (
    DEFINITION_NODES,
    FUNCTION_NODES,
    code_of,
    code_tokens,
)

IMPORT_NODES = (ast.Import, ast.ImportFrom)
"""
The import statements.
"""


def assigned_name(statement: ast.stmt) -> str | None:
    """
    :param statement: A statement.
    :return: The one name it gives a value or type, ``None`` when it does something else.
    """
    match statement:
        case (
            ast.Assign(targets=[ast.Name(id=name)])
            | ast.AnnAssign(target=ast.Name(id=name))
        ):
            return name
    return None


# %% differences


@dataclass(frozen=True)
class NodeDifference:
    """
    Two nodes standing in the same place with different code.
    """

    holder: DefinitionPlace
    """
    The innermost definition of the state holding the first.
    """

    before: ast.expr
    """
    The node of the state.
    """

    after: ast.expr
    """
    The node of the head.
    """

    statement: ast.stmt
    """
    The statement of the state holding the first.
    """

    head_statement: ast.stmt
    """
    The statement of the head holding the second.
    """


@dataclass(frozen=True)
class ElementDifference:
    """
    Two nodes of one kind holding different lists of elements, such as the arguments of
    a call.
    """

    holder: DefinitionPlace
    """
    The innermost definition of the state holding the first.
    """

    before: ast.expr
    """
    The node of the state.
    """

    after: ast.expr
    """
    The node of the head.
    """


@dataclass(frozen=True)
class DefinitionPairNodes:
    """
    A matched function or class at both sides.
    """

    before_place: DefinitionPlace
    """
    Where it is in the state.
    """

    after_place: DefinitionPlace
    """
    Where it is in the head.
    """


@dataclass(frozen=True)
class AlignedBlock:
    """
    One block of statements of the state beside its block of the head.
    """

    before_place: BlockPlace
    """
    The start of the state's block.
    """

    after_place: BlockPlace
    """
    The start of the head's block.
    """

    before: list[ast.stmt]
    """
    The state's statements.
    """

    after: list[ast.stmt]
    """
    The head's statements.
    """

    pairs: tuple[tuple[int, int], ...]
    """
    The indexes of the statements taken for each other, in order.
    """

    @cached_property
    def only_before(self) -> tuple[int, ...]:
        """
        The indexes of the state's statements without a counterpart.
        """
        paired = {first for first, _ in self.pairs}
        return tuple(one for one in range(len(self.before)) if one not in paired)

    @cached_property
    def only_after(self) -> tuple[int, ...]:
        """
        The indexes of the head's statements without a counterpart.
        """
        paired = {second for _, second in self.pairs}
        return tuple(one for one in range(len(self.after)) if one not in paired)

    @cached_property
    def changed_pairs(self) -> tuple[tuple[int, int], ...]:
        """
        Those of :attr:`pairs` whose two statements differ.
        """
        return tuple(
            (first, second)
            for first, second in self.pairs
            if code_of(self.before[first]) != code_of(self.after[second])
        )

    @cached_property
    def differing_before(self) -> tuple[int, ...]:
        """
        The indexes of the state's statements the head's block does not hold as they
        are.
        """
        changed = {first for first, _ in self.changed_pairs}
        return tuple(sorted({*self.only_before, *changed}))

    @cached_property
    def differing_after(self) -> tuple[int, ...]:
        """
        The indexes of the head's statements the state's block does not hold as they
        are.
        """
        changed = {second for _, second in self.changed_pairs}
        return tuple(sorted({*self.only_after, *changed}))

    def insertion_index(self, index: int) -> int:
        """
        :param index: The index of a statement of the head.
        :return: Where it would stand in the state's block: right after the counterpart of
            the nearest statement before it that has one.
        """
        previous = [first for first, second in self.pairs if second < index]
        return max(previous) + 1 if previous else self.first_free_index

    @property
    def first_free_index(self) -> int:
        """
        The index right after the state's documentation, if it has any.
        """
        has_documentation = bool(self.before) and ParsedSource.is_documentation(
            self.before[0]
        )
        return int(has_documentation)

    def insertion_place(self, index: int) -> BlockPlace:
        """
        :param index: The index of a statement of the head.
        :return: Its place in the state's block.
        """
        place = self.before_place
        return BlockPlace(
            place.file, place.address, place.steps, self.insertion_index(index)
        )


# %% aligning


@dataclass(frozen=True)
class StatementPairing:
    """
    Pairs the statements of two blocks in order.
    """

    before: list[ast.stmt]
    """
    The state's statements.
    """

    after: list[ast.stmt]
    """
    The head's statements.
    """

    lowest_similarity: float = 0.5
    """
    The share of words two different statements must have in common to be taken for each
    other.
    """

    largest_gap: int = 3600
    """
    The most comparisons made in one gap between equal statements.
    """

    def pairs(self) -> tuple[tuple[int, int], ...]:
        """
        :return: The indexes of the statements taken for each other: those with the same
            code first, then in the gaps between them definitions by name, assignments by
            target and others by likeness.
        """
        matcher = SequenceMatcher(
            None,
            [code_of(one) for one in self.before],
            [code_of(one) for one in self.after],
            autojunk=False,
        )
        found: list[tuple[int, int]] = []
        for tag, first, last, other_first, other_last in matcher.get_opcodes():
            if tag == "equal":
                found += zip(
                    range(first, last), range(other_first, other_last), strict=True
                )
            elif tag == "replace":
                found += self.gap_pairs(
                    range(first, last), range(other_first, other_last)
                )
        return tuple(sorted(found))

    def gap_pairs(self, before: range, after: range) -> list[tuple[int, int]]:
        """
        :param before: Statements of the state between two equal ones.
        :param after: The head's statements in the same gap.
        :return: The pairs with the highest likeness in total that keep the order.
        """
        if len(before) * len(after) > self.largest_gap:
            return []
        best: dict[tuple[int, int], tuple[float, tuple[tuple[int, int], ...]]] = {}
        for first in range(len(before) + 1):
            for second in range(len(after) + 1):
                if not (first and second):
                    best[first, second] = (0.0, ())
                    continue
                options = [best[first - 1, second], best[first, second - 1]]
                likeness = self.likeness(before[first - 1], after[second - 1])
                if likeness >= self.lowest_similarity:
                    score, pairs = best[first - 1, second - 1]
                    pair = (before[first - 1], after[second - 1])
                    options.append((score + likeness, (*pairs, pair)))
                best[first, second] = max(options, key=lambda option: option[0])
        return list(best[len(before), len(after)][1])

    def likeness(self, first: int, second: int) -> float:
        """
        :param first: The index of a statement of the state.
        :param second: The index of a statement of the head.
        :return: One for two definitions or assignments of the same name, zero for two that
            cannot be the same, otherwise the share of words in common.
        """
        before, after = self.before[first], self.after[second]
        before_name, after_name = self.bound_name(before), self.bound_name(after)
        if before_name is not None and before_name == after_name:
            return 1.0
        if type(before) is not type(after) or isinstance(
            before, (*DEFINITION_NODES, *IMPORT_NODES)
        ):
            return 0.0
        if isinstance(before, ast.Expr) and (
            ParsedSource.is_documentation(before)
            != ParsedSource.is_documentation(after)
        ):
            return 0.0
        matcher = SequenceMatcher(
            None, self.header_words(before), self.header_words(after), autojunk=False
        )
        return matcher.ratio()

    @staticmethod
    def header_words(statement: ast.stmt) -> list[str]:
        """
        :param statement: A statement.
        :return: The words of it, only of its first line when it holds others.
        """
        text = ast.unparse(statement)
        holds_others = "body" in statement._fields
        tokens = code_tokens(text.split("\n")[0] if holds_others else text)
        return [token for token in tokens if token[0].isalnum() or token[0] == "_"]

    @staticmethod
    def bound_name(statement: ast.stmt) -> str | None:
        """
        :param statement: A statement.
        :return: The name it defines or assigns, with what kind of statement it is;
            ``None`` for any other statement.
        """
        if isinstance(statement, FUNCTION_NODES):
            return f"def {statement.name}"
        if isinstance(statement, ast.ClassDef):
            return f"class {statement.name}"
        if isinstance(statement, ast.AnnAssign):
            return ast.unparse(statement.target)
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            return ast.unparse(statement.targets[0])
        return None


@dataclass
class ExpressionComparison:
    """
    Finds the smallest expressions two statements hold differently.
    """

    holder: DefinitionPlace
    """
    The innermost definition of the state holding the statement.
    """

    statement: ast.stmt
    """
    The statement of the state.
    """

    head_statement: ast.stmt
    """
    The statement of the head.
    """

    head_file: PurePosixPath
    """
    The file of the head holding it.
    """

    nodes: list[NodeDifference] = field(default_factory=list)
    """
    The expressions found to differ.
    """

    elements: list[ElementDifference] = field(default_factory=list)
    """
    The calls and literals found to hold different elements.
    """

    def compare(self, before: ast.AST, after: ast.AST) -> None:
        """
        Add what differs between two nodes standing in the same place.

        :param before: The node of the state.
        :param after: The node of the head.
        """
        if code_of(before) == code_of(after):
            return
        if self.is_inside(before, after) or self.is_inside(after, before):
            self.add_node(before, after)
            return
        if not self.has_same_shape(before, after):
            if type(before) is type(after) and isinstance(
                before, ast.Call | ast.List | ast.Tuple | ast.Set | ast.Dict
            ):
                self.compare_elements(before, after)
            else:
                self.add_node(before, after)
            return
        pairs = [
            (first, second)
            for first, second in zip(
                self.children(before), self.children(after), strict=True
            )
            if code_of(first) != code_of(second)
        ]
        if len(pairs) > 1 and isinstance(before, ast.List | ast.Tuple | ast.Set):
            self.add_node(before, after)
        for first, second in pairs:
            self.compare(first, second)

    @staticmethod
    def is_inside(node: ast.AST, other: ast.AST) -> bool:
        """
        :param node: An expression, or anything else.
        :param other: Another node.
        :return: Whether the other is an expression holding the same code as the first.
        """
        if not (isinstance(node, ast.expr) and isinstance(other, ast.expr)):
            return False
        code = code_of(node)
        return any(
            isinstance(one, type(node)) and code_of(one) == code
            for one in ast.walk(other)
        )

    def add_node(self, before: ast.AST, after: ast.AST) -> None:
        """
        Add two expressions that differ.

        :param before: The node of the state.
        :param after: The node of the head.
        """
        if isinstance(before, ast.expr) and isinstance(after, ast.expr):
            self.nodes.append(
                NodeDifference(
                    self.holder, before, after, self.statement, self.head_statement
                )
            )

    @staticmethod
    def children(node: ast.AST) -> list[ast.AST]:
        """
        :param node: A node.
        :return: The nodes it holds directly, statements left out.
        """
        return [
            child
            for child in ast.iter_child_nodes(node)
            if not isinstance(child, ast.stmt | ast.ExceptHandler | ast.match_case)
        ]

    @classmethod
    def has_same_shape(cls, before: ast.AST, after: ast.AST) -> bool:
        """
        :param before: A node of the state.
        :param after: A node of the head.
        :return: Whether both are of one kind and differ only inside the nodes they hold.
        """
        if type(before) is not type(after):
            return False
        for name in before._fields:
            first, second = (
                dict(ast.iter_fields(one)).get(name) for one in (before, after)
            )
            if isinstance(first, list) and isinstance(second, list):
                if len(first) != len(second) and not (
                    isinstance(before, ast.stmt) and name in {"body", "orelse"}
                ):
                    return False
                if [type(one) for one in first if not isinstance(one, ast.AST)] and (
                    first != second
                ):
                    return False
            elif isinstance(first, ast.AST) != isinstance(second, ast.AST):
                return False
            elif not isinstance(first, ast.AST) and first != second:
                return False
            elif isinstance(first, ast.operator | ast.unaryop | ast.boolop | ast.cmpop):
                if type(first) is not type(second):
                    return False
        if isinstance(before, ast.keyword):
            return before.arg == after.arg
        if isinstance(before, ast.Compare):
            return [type(one) for one in before.ops] == [type(one) for one in after.ops]
        return len(cls.children(before)) == len(cls.children(after))

    def compare_elements(self, before: ast.expr, after: ast.expr) -> None:
        """
        Add two nodes with different lists of elements, and the two as a whole when they
        also call different things.

        :param before: A call or literal of the state.
        :param after: One of the same type of the head.
        """
        if isinstance(before, ast.Call) and code_of(before.func) != code_of(after.func):
            self.add_node(before, after)
            self.compare(before.func, after.func)
        self.elements.append(ElementDifference(self.holder, before, after))


# %% the whole code


@dataclass(frozen=True)
class AlignedCode:
    """
    The statements of every matched definition and module of the state beside those of
    the head.
    """

    state: CodeBase
    """
    The code after the actions found so far.
    """

    head: CodeBase
    """
    The code of the head commit.
    """

    matcher: DefinitionMatcher
    """
    Which definition of the state is which of the head.
    """

    @cached_property
    def definition_pairs(self) -> tuple[DefinitionPairNodes, ...]:
        """
        Every module both versions have, and every certainly matched definition.
        """
        modules = [
            DefinitionPairNodes(place, place)
            for path in sorted(self.state.files)
            if self.state.definitions(path) and self.head.definitions(path)
            for place in (DefinitionPlace(path, MODULE_ADDRESS),)
        ]
        return (
            *modules,
            *(
                DefinitionPairNodes(pair.before, pair.after)
                for pair in self.matcher.pairs
            ),
        )

    def node(self, code: CodeBase, place: DefinitionPlace) -> ast.AST:
        """
        :param code: One of the two versions.
        :param place: A definition of it.
        :return: The definition's node.
        """
        return code.definitions(place.file).node_at(place.address)

    @cached_property
    def blocks(self) -> tuple[AlignedBlock, ...]:
        """
        Every block of statements of a matched definition whose two versions differ,
        with the blocks inside matched statements.
        """
        found: list[AlignedBlock] = []
        for pair in self.definition_pairs:
            before = self.node(self.state, pair.before_place)
            after = self.node(self.head, pair.after_place)
            if code_of(before) == code_of(after):
                continue
            pending = [(("body",), before.body, ("body",), after.body)]
            while pending:
                steps, block, head_steps, head_block = pending.pop(0)
                aligned = AlignedBlock(
                    BlockPlace(
                        pair.before_place.file, pair.before_place.address, steps, 0
                    ),
                    BlockPlace(
                        pair.after_place.file, pair.after_place.address, head_steps, 0
                    ),
                    block,
                    head_block,
                    StatementPairing(block, head_block).pairs(),
                )
                found.append(aligned)
                for first, second in aligned.pairs:
                    pending += [
                        (
                            (*steps, first, *inner),
                            one,
                            (*head_steps, second, *inner),
                            other,
                        )
                        for inner, one, other in self.inner_blocks(
                            block[first], head_block[second]
                        )
                    ]
        return tuple(found)

    @staticmethod
    def inner_blocks(
        before: ast.stmt, after: ast.stmt
    ) -> Iterator[tuple[tuple[int | str, ...], list[ast.stmt], list[ast.stmt]]]:
        """
        :param before: A statement of the state.
        :param after: The statement of the head taken for it.
        :return: The blocks both hold in the same place, each with the steps to it from
            the statement; none of a definition, which is matched on its own.
        """
        if (
            isinstance(before, DEFINITION_NODES)
            or type(before) is not type(after)
            or code_of(before) == code_of(after)
        ):
            return
        fields, others = dict(ast.iter_fields(before)), dict(ast.iter_fields(after))
        for name, value in fields.items():
            other = others.get(name)
            if not (isinstance(value, list) and isinstance(other, list)):
                continue
            if value and other and isinstance(value[0], ast.stmt):
                yield (name,), value, other
            elif value and isinstance(value[0], ast.ExceptHandler | ast.match_case):
                for index, (clause, second) in enumerate(
                    zip(value, other, strict=False)
                ):
                    yield (name, index, "body"), clause.body, second.body

    @cached_property
    def comparisons(self) -> tuple[ExpressionComparison, ...]:
        """
        What the matched statements hold differently, headers of definitions left out.
        """
        found: list[ExpressionComparison] = [*self.decorator_comparisons()]
        for block in self.blocks:
            for first, second in block.pairs:
                before, after = block.before[first], block.after[second]
                if (
                    isinstance(before, (*DEFINITION_NODES, *IMPORT_NODES))
                    or ParsedSource.is_documentation(before)
                    or type(before) is not type(after)
                    or code_of(before) == code_of(after)
                ):
                    continue
                comparison = ExpressionComparison(
                    block.before_place.holder, before, after, block.after_place.file
                )
                if comparison.has_same_shape(before, after):
                    for one, other in zip(
                        comparison.children(before),
                        comparison.children(after),
                        strict=True,
                    ):
                        comparison.compare(one, other)
                else:
                    self.compare_changed_shape(comparison, before, after)
                found.append(comparison)
        return tuple(found)

    def decorator_comparisons(self) -> Iterator[ExpressionComparison]:
        """
        :return: What the decorators of the same function hold differently on matched
            definitions, when they come in the same order.
        """
        for pair in self.matcher.pairs:
            before = self.node(self.state, pair.before)
            after = self.node(self.head, pair.after)
            if list(map(code_of, before.decorator_list)) == list(
                map(code_of, after.decorator_list)
            ):
                continue
            names, head_names = (
                [
                    ast.unparse(one.func if isinstance(one, ast.Call) else one)
                    for one in node.decorator_list
                ]
                for node in (before, after)
            )
            if names != head_names:
                continue
            comparison = ExpressionComparison(
                pair.before, before, after, pair.after.file
            )
            for one, other in zip(
                before.decorator_list, after.decorator_list, strict=True
            ):
                comparison.compare(one, other)
            yield comparison

    @staticmethod
    def compare_changed_shape(
        comparison: ExpressionComparison, before: ast.stmt, after: ast.stmt
    ) -> None:
        """
        Compare the parts of two statements of one kind that have different parts, such
        as an assignment that gained an annotation.

        :param comparison: Where to add what differs.
        :param before: The statement of the state.
        :param after: The statement of the head.
        """
        first, second = dict(ast.iter_fields(before)), dict(ast.iter_fields(after))
        for name in before._fields:
            one, other = first.get(name), second.get(name)
            if isinstance(one, ast.expr) and isinstance(other, ast.expr):
                comparison.compare(one, other)
