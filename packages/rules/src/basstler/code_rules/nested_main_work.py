"""
Finds the main work of a block nested in a condition whose other case only leaves the
block, and fixes it by leaving early instead.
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
    UnfixablePlace,
)
from basstler.code_rules.prose_length import SourceProse

# %% the patterns


class CompoundStatement(CodePattern):
    """
    A statement that holds others in a block of its own.

        >>> source = '''
        ... if a:
        ...     b()
        ... for c in d:
        ...     e()
        ... f()
        ... '''
        >>> for code in CompoundStatement.sources_in(source=source):
        ...     print(code.strip())
        if a:
            b()
        for c in d:
            e()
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

        >>> source = '''
        ... if a:
        ...     b()
        ... '''
        >>> for code in LoneCondition.sources_in(source=source):
        ...     print(code.strip())
        if a:
            b()

        >>> source = '''
        ... if a:
        ...     b()
        ... else:
        ...     c()
        ... '''
        >>> LoneCondition.sources_in(source=source)
        []
    """

    @classproperty
    def matcher(cls) -> matchers.If:
        return matchers.If(body=matchers.IndentedBlock(), orelse=None)


class LeavingLine(CodePattern):
    """
    A line whose last statement always leaves the block.

        >>> source = '''
        ... while a:
        ...     b()
        ...     break
        ... '''
        >>> for code in LeavingLine.sources_in(source=source):
        ...     print(code.strip())
        break

        >>> source = '''
        ... while a:
        ...     b()
        ... '''
        >>> LeavingLine.sources_in(source=source)
        []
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
    An ``if`` whose ``else`` holds at most two lines, the last of which leaves the
    block.

        >>> source = '''
        ... if a:
        ...     b()
        ... else:
        ...     raise c
        ... '''
        >>> for code in LateExit.sources_in(source=source):
        ...     print(code.strip())
        if a:
            b()
        else:
            raise c

        >>> source = '''
        ... if a:
        ...     b()
        ... else:
        ...     c()
        ... '''
        >>> LateExit.sources_in(source=source)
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

        >>> from textwrap import dedent
        >>> source = '''
        ... if a:
        ...     b()
        ...     c()
        ... '''
        >>> for code in IndentedStatements.sources_in(source=source):
        ...     print(dedent(code).strip())
        b()
        c()

        >>> source = '''
        ... if a: b()
        ... '''
        >>> IndentedStatements.sources_in(source=source)
        []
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
            return self.with_brackets_over_lines(expression=condition.expression)
        if isinstance(condition, libcst.Comparison) and len(condition.comparisons) == 1:
            (target,) = condition.comparisons
            opposite = self.opposite_operator(comparison=target)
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

    def with_brackets_over_lines(
        self, *, expression: libcst.BaseExpression
    ) -> libcst.BaseExpression:
        """
        :param expression: What :attr:`condition` negates.
        :return: It, in the condition's own brackets where the condition spans lines,
            since a line inside no bracket ends its statement.
        """
        condition = self.condition
        if "\n" not in libcst.Module(body=()).code_for_node(condition):
            return expression
        return expression.with_changes(
            lpar=[*condition.lpar, *expression.lpar],
            rpar=[*expression.rpar, *condition.rpar],
        )

    @staticmethod
    def opposite_operator(
        *, comparison: libcst.ComparisonTarget
    ) -> libcst.BaseCompOp | None:
        """
        :param comparison: An operator and what is compared by it.
        :return: The operator Python defines as its negation, with the same whitespace
            and comments around it; none when there is none.
        """
        operator = comparison.operator
        opposites = {
            libcst.Is: libcst.IsNot,
            libcst.IsNot: libcst.Is,
            libcst.In: libcst.NotIn,
            libcst.NotIn: libcst.In,
        }
        opposite = opposites.get(type(operator))
        if opposite is None:
            return None
        return opposite(
            whitespace_before=operator.whitespace_before,
            whitespace_after=operator.whitespace_after,
        )


# %% the block


@dataclass(frozen=True, kw_only=True)
class BlockSyntax:
    """
    An indented block, searched for conditions that hold its main work.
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
        The first of :attr:`nesting_conditions` that the fix can replace; none when
        there is none.
        """
        return next(
            (
                condition
                for condition in self.nesting_conditions
                if self.reason_to_leave(condition=condition) is None
            ),
            None,
        )

    @staticmethod
    def reason_to_leave(*, condition: libcst.If) -> str | None:
        """
        :param condition: A condition whose statements are on lines of their own.
        :return: Why leaving early would change what the code means to Python or to a
            tool, as one clause; none when it would not.
        """
        if condition.orelse is not None and matchers.findall(
            condition.body, matchers.OneOf(matchers.Global(), matchers.Nonlocal())
        ):
            return "it declares a name that its other case would then use first"
        headers = [condition.body.header]
        if condition.orelse is not None:
            headers.append(condition.orelse.body.header)
        if any(
            SourceProse.tool_directive.match(f"#{part}")
            for header in headers
            if header.comment is not None
            for part in header.comment.value.split("#")[1:]
        ):
            return (
                "a tool applies the comment on its `if` or `else` line to the code "
                "below that line"
            )
        return None

    @cached_property
    def nesting_conditions(self) -> tuple[libcst.If, ...]:
        """
        Every condition in the block that holds main work and whose other case leaves
        the block.

        A last condition after another one is a case among equals, not the main work.
        """
        conditions = []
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
                conditions.append(statement)
        return tuple(conditions)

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
            half of the block's or more, and is still easy to read once negated.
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
        This block once every condition the fix can replace is replaced.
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
class NestedMainWork(Specification):
    """
    A block of a function in which a condition holds the main work.
    """

    node: libcst.IndentedBlock
    """
    The block.
    """

    syntax: BlockSyntax
    """
    What is known of the block, from which its replacement is built.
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


class GuardClauseFix(CodeFix[NestedMainWork]):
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

    def replacement(self, *, specification: NestedMainWork) -> libcst.IndentedBlock:
        return specification.syntax.leaving_early.block


# %% the check


@dataclass(frozen=True, kw_only=True)
class NestedMainWorkChecker(FixableChecker[NestedMainWork]):
    """
    Finds the conditions that hold the main work of their block, though their other case
    only leaves it.
    """

    fewest_statements: int = 4
    """
    How many statements, at any depth, make what a condition holds the main work.
    """

    @classproperty
    def fix(cls) -> CodeFix[NestedMainWork]:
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
    ) -> Iterator[NestedMainWork]:
        for syntax in self.blocks(module=module):
            if syntax.nesting_condition is not None:
                yield NestedMainWork(
                    location=module.positions[syntax.block],
                    node=syntax.block,
                    syntax=syntax,
                    condition_location=module.positions[syntax.nesting_condition],
                )

    @override
    def unfixable_places(self, *, module: PositionedModule) -> Iterator[UnfixablePlace]:
        """
        :meth:`FixableChecker.unfixable_places`: conditions that leaving early would
        change the meaning of.
        """
        for syntax in self.blocks(module=module):
            for condition in syntax.nesting_conditions:
                reason = syntax.reason_to_leave(condition=condition)
                if reason is not None:
                    yield UnfixablePlace(
                        location=module.positions[condition], reason=reason
                    )

    def blocks(self, *, module: PositionedModule) -> Iterator[BlockSyntax]:
        """
        :param module: A module to check.
        :return: Every indented block in it.
        """
        early_exits: dict[libcst.CSTNode, libcst.Return | libcst.Continue] = {}
        for node in module.positions:
            if isinstance(node, libcst.FunctionDef):
                value = libcst.Name("None") if self.gives_a_value(node=node) else None
                early_exits[node.body] = libcst.Return(value=value)
            if isinstance(node, libcst.For | libcst.While):
                early_exits[node.body] = libcst.Continue()
        for occurrence in IndentedStatements.found_in(module=module):
            yield BlockSyntax(
                block=occurrence.node,
                early_exit=early_exits.get(occurrence.node),
                fewest_statements=self.fewest_statements,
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
