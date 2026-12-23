"""
Finds the main work of a function or loop nested in a condition, and fixes it by leaving
early instead.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import cached_property
from typing import override

import libcst
from libcst import matchers
from libcst.metadata import CodeRange

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.specification import Specification
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CodeFix,
    FixableChecker,
)
from basstler.code_rules.source_checker import SurveyedChecker

# %% the patterns


class CompoundStatement(CodePattern):
    """
    A statement that holds others in a block of its own.

        >>> [code.splitlines()[0] for code in CompoundStatement.sources_in(
        ...     source="if a:\\n    b()\\nfor c in d:\\n    e()\\nf()\\n"
        ... )]
        ['if a:', 'for c in d:']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        return matchers.OneOf(
            matchers.If(),
            matchers.For(),
            matchers.While(),
            matchers.With(),
            matchers.Try(),
            matchers.TryStar(),
            matchers.Match(),
        )


class LoneCondition(CodePattern):
    """
    An ``if`` without an ``else``, whose statements are on lines of their own.

        >>> LoneCondition.sources_in(source="if a:\\n    b()\\n")
        ['if a:\\n    b()\\n']
        >>> LoneCondition.sources_in(source="if a:\\n    b()\\nelse:\\n    c()\\n")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.If:
        return matchers.If(body=matchers.IndentedBlock(), orelse=None)


class LeavingLine(CodePattern):
    """
    A line whose last statement always leaves the block.

        >>> LeavingLine.sources_in(source="while a:\\n    b()\\n    break\\n")
        ['break\\n']
    """

    @classproperty
    def matcher(cls) -> matchers.SimpleStatementLine:
        return matchers.SimpleStatementLine(
            body=[
                matchers.ZeroOrMore(),
                matchers.OneOf(
                    matchers.Return(),
                    matchers.Raise(),
                    matchers.Continue(),
                    matchers.Break(),
                ),
            ]
        )


class LateExit(CodePattern):
    """
    An ``if`` whose ``else`` does at most two things and then always leaves the block.

        >>> LateExit.sources_in(source="if a:\\n    b()\\nelse:\\n    raise c\\n")
        ['if a:\\n    b()\\nelse:\\n    raise c\\n']
        >>> LateExit.sources_in(source="if a:\\n    b()\\nelse:\\n    c()\\n")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.If:
        return matchers.If(
            body=matchers.IndentedBlock(),
            orelse=matchers.Else(
                body=matchers.IndentedBlock(
                    body=[
                        matchers.ZeroOrOne(matchers.SimpleStatementLine()),
                        LeavingLine.matcher,
                    ]
                )
            ),
        )


class ValueReturn(CodePattern):
    """
    A ``return`` that gives a value.

        >>> ValueReturn.sources_in(source="def a():\\n    return 1\\n")
        ['return 1']
        >>> ValueReturn.sources_in(source="def a():\\n    return\\n")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.Return:
        return matchers.Return(
            value=matchers.MatchIfTrue(lambda value: value is not None)
        )


class IndentedStatements(CodePattern):
    """
    An indented block, whatever holds it.

        >>> IndentedStatements.sources_in(source="if a:\\n    b()\\n")
        ['\\n    b()\\n']
    """

    @classproperty
    def matcher(cls) -> matchers.IndentedBlock:
        return matchers.IndentedBlock()


# %% negating a condition


@dataclass(frozen=True, kw_only=True)
class NegatedCondition:
    """
    The condition that holds exactly when another does not, evaluating the same parts in
    the same order.
    """

    condition: libcst.BaseExpression
    """
    The other condition.
    """

    @property
    def syntax_tree(self) -> libcst.BaseExpression:
        """
        The negated condition: the opposite operator for ``not``, ``is`` and ``in``,
        else ``not`` before the condition, since a class may define ``!=`` apart from
        ``==``.
        """
        condition = self.condition
        if isinstance(condition, libcst.UnaryOperation) and isinstance(
            condition.operator, libcst.Not
        ):
            return condition.expression
        if isinstance(condition, libcst.Comparison) and len(condition.comparisons) == 1:
            (target,) = condition.comparisons
            opposite = self.opposite_operator(operator=target.operator)
            if opposite is not None:
                return condition.with_changes(
                    comparisons=[target.with_changes(operator=opposite)]
                )
        needs_parentheses = not condition.lpar and isinstance(
            condition,
            libcst.BooleanOperation
            | libcst.Comparison
            | libcst.IfExp
            | libcst.Lambda
            | libcst.NamedExpr,
        )
        operand = (
            condition.with_changes(
                lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()]
            )
            if needs_parentheses
            else condition
        )
        return libcst.UnaryOperation(operator=libcst.Not(), expression=operand)

    @staticmethod
    def opposite_operator(*, operator: libcst.BaseCompOp) -> libcst.BaseCompOp | None:
        """
        :param operator: The operator of a comparison.
        :return: The operator Python defines as its negation; none when there is none.
        """
        if isinstance(operator, libcst.Is):
            return libcst.IsNot()
        if isinstance(operator, libcst.IsNot):
            return libcst.Is()
        if isinstance(operator, libcst.In):
            return libcst.NotIn()
        if isinstance(operator, libcst.NotIn):
            return libcst.In()
        return None


# %% the block


@dataclass(frozen=True, kw_only=True)
class BlockSyntax:
    """
    A block of a function, and what leaves it early.
    """

    block: libcst.IndentedBlock
    """
    The block.
    """

    early_exit: libcst.Return | libcst.Continue | None
    """
    The statement that does what running past the block's end does; ``None`` where no
    statement does.
    """

    fewest_statements: int
    """
    How many statements, at any depth, make what a condition holds the main work.
    """

    @cached_property
    def nesting_condition(self) -> libcst.If | None:
        """
        The first condition in the block that holds main work and that leaving early
        replaces; none when there is none.

        A last condition after another one is a case among equals, not the main work.
        """
        previous = None
        for statement in self.block.body:
            is_last = statement is self.block.body[-1] and not self.is_a_case(
                statement=previous
            )
            previous = statement
            if (
                LateExit.matches(node=statement)
                or (
                    is_last
                    and self.early_exit is not None
                    and LoneCondition.matches(node=statement)
                )
            ) and self.holds_main_work(condition=statement):
                return statement
        return None

    @staticmethod
    def is_a_case(*, statement: libcst.BaseStatement | None) -> bool:
        """
        :param statement: The statement before a condition, ``None`` for none.
        :return: Whether it is a condition that does its work and goes on.
        """
        return (
            statement is not None
            and LoneCondition.matches(node=statement)
            and not LeavingLine.matches(node=statement.body.body[-1])
        )

    def holds_main_work(self, *, condition: libcst.If) -> bool:
        """
        :param condition: A condition whose statements are on lines of their own.
        :return: Whether it holds enough statements, one of them holding others and
            most of the block's own, and is still easy to read once negated.
        """
        held = self.count_statements(node=condition.body)
        parts = matchers.findall(condition.test, matchers.BooleanOperation())
        return (
            held >= self.fewest_statements
            and 2 * held >= self.count_statements(node=self.block)
            and len(parts) <= 1
            and not isinstance(condition.test, libcst.IfExp)
            and any(
                CompoundStatement.matches(node=statement)
                for statement in condition.body.body
            )
        )

    @staticmethod
    def count_statements(*, node: libcst.IndentedBlock) -> int:
        """
        :param node: A block.
        :return: How many statements it holds, at any depth.
        """
        return len(
            matchers.findall(
                node,
                matchers.OneOf(
                    CompoundStatement.matcher, matchers.SimpleStatementLine()
                ),
            )
        )

    @property
    def leaving_early(self) -> BlockSyntax:
        """
        The block with nothing left that :attr:`nesting_condition` names.
        """
        flattened = self
        while flattened.nesting_condition is not None:
            flattened = replace(flattened, block=flattened.with_guard())
        return flattened

    def with_guard(self) -> libcst.IndentedBlock:
        """
        :return: The block with what :attr:`nesting_condition` holds after a guard that
            leaves where the condition does not hold.
        """
        condition = self.nesting_condition
        held = condition.body
        place = self.block.body.index(condition)
        guard = condition.with_changes(
            test=NegatedCondition(condition=condition.test).syntax_tree,
            whitespace_before_test=libcst.SimpleWhitespace(" "),
            orelse=None,
        )
        first, *others = held.body
        if condition.orelse is None:
            guard = guard.with_changes(
                body=held.with_changes(
                    body=[libcst.SimpleStatementLine(body=[self.early_exit])],
                    footer=(),
                )
            )
        else:
            guard = guard.with_changes(
                body=condition.orelse.body,
                leading_lines=[
                    *condition.leading_lines,
                    *condition.orelse.leading_lines,
                ],
            )
            if held.header.comment is not None:
                first = first.with_changes(
                    leading_lines=[
                        libcst.EmptyLine(comment=held.header.comment),
                        *first.leading_lines,
                    ]
                )
        following = self.block.body[place + 1 :]
        if following and held.footer:
            following = [
                following[0].with_changes(
                    leading_lines=[*held.footer, *following[0].leading_lines]
                ),
                *following[1:],
            ]
        return self.block.with_changes(
            body=[*self.block.body[:place], guard, first, *others, *following],
            footer=self.block.footer
            if following
            else [*held.footer, *self.block.footer],
        )


# %% the fix


@dataclass(frozen=True, kw_only=True)
class NestedMainBranch(Specification):
    """
    A block of a function in which a condition holds the main work.
    """

    node: libcst.IndentedBlock
    """
    The block.
    """

    syntax: BlockSyntax
    """
    The block with what leaves it early.
    """

    condition_location: CodeRange
    """
    The code range of the first such condition.
    """

    @property
    @override
    def reported_location(self) -> CodeRange:
        """
        :meth:`Specification.reported_location`, of the condition alone.
        """
        return self.condition_location


class GuardClauseFix(CodeFix[NestedMainBranch]):
    """
    Leaves the block where the condition does not hold, and puts what the condition held
    after it.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            effect=BehaviourEffect.PRESERVED,
            explanation="Only a condition is moved whose other case leaves the block "
            "anyway, by its own statement or because nothing follows, and the negated "
            "condition evaluates the same parts in the same order.",
        )

    def replacement(self, *, specification: NestedMainBranch) -> libcst.IndentedBlock:
        return specification.syntax.leaving_early.block


# %% the check


@dataclass(frozen=True, kw_only=True)
class NestedMainBranchChecker(FixableChecker[NestedMainBranch], SurveyedChecker):
    """
    Finds each block of a function whose main work a condition holds, though its other
    case only leaves the function or the round of the loop.
    """

    fewest_statements: int = 4
    """
    How many statements, at any depth, make what a condition holds the main work.
    """

    @classproperty
    def fix(cls) -> CodeFix[NestedMainBranch]:
        return GuardClauseFix()

    @classproperty
    def violation_description(cls) -> str:
        return (
            "nests the main work in a condition whose other case only leaves; leave "
            "first, and keep the main work unnested"
        )

    @override
    def specifications_of_module(
        self, *, module: PositionedModule
    ) -> Iterator[NestedMainBranch]:
        early_exits: dict[libcst.CSTNode, libcst.Return | libcst.Continue] = {}
        for node in module.positions:
            if isinstance(node, libcst.FunctionDef):
                value = libcst.Name("None") if self.gives_a_value(node=node) else None
                early_exits[node.body] = libcst.Return(value=value)
            if isinstance(node, libcst.For | libcst.While):
                early_exits[node.body] = libcst.Continue()
        for occurrence in IndentedStatements.found_in(module=module):
            syntax = BlockSyntax(
                block=occurrence.node,
                early_exit=early_exits.get(occurrence.node),
                fewest_statements=self.fewest_statements,
            )
            if syntax.nesting_condition is not None:
                yield NestedMainBranch(
                    location=occurrence.location,
                    node=occurrence.node,
                    syntax=syntax,
                    condition_location=module.positions[syntax.nesting_condition],
                )

    @staticmethod
    def gives_a_value(*, node: libcst.FunctionDef) -> bool:
        """
        :param node: A function.
        :return: Whether it returns a value anywhere, functions in it aside.
        """
        waiting: list[libcst.CSTNode] = list(node.body.children)
        while waiting:
            part = waiting.pop()
            if ValueReturn.matches(node=part):
                return True
            if not isinstance(
                part, libcst.FunctionDef | libcst.ClassDef | libcst.Lambda
            ):
                waiting.extend(part.children)
        return False
