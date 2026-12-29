"""
Finds the main work of a block nested in a condition whose other case only leaves the
block.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import override

import libcst
from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.syntax_tree_checker import SyntaxTreeChecker

# %% the patterns


@dataclass(frozen=True, kw_only=True)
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


@dataclass(frozen=True, kw_only=True)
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


@dataclass(frozen=True, kw_only=True)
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


@dataclass(frozen=True, kw_only=True)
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


@dataclass(frozen=True, kw_only=True)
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

    ends_function_or_round: bool
    """
    Whether running past its end leaves a function or a round of a loop.
    """

    fewest_statements: int
    """
    How many statements, at any depth, make what a condition holds the main work.
    """

    @property
    def nesting_conditions(self) -> Iterator[libcst.If]:
        """
        Every condition in the block that holds main work and whose other case leaves
        the block.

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
                    and self.ends_function_or_round
                    and LoneCondition.matches(node=statement)
                )
            ) and self.holds_main_work(condition=statement):
                yield statement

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


# %% the check


@dataclass(frozen=True, kw_only=True)
class NestedMainWorkChecker(SyntaxTreeChecker):
    """
    Finds the conditions that hold the main work of their block, though their other case
    only leaves it.
    """

    fewest_statements: int = 4
    """
    How many statements, at any depth, make what a condition holds the main work.
    """

    @override
    def violations_of_module(
        self, *, path: Path, module: PositionedModule
    ) -> Iterator[CodeRuleViolation]:
        bodies = {
            node.body
            for node in module.positions
            if isinstance(node, libcst.FunctionDef | libcst.For | libcst.While)
        }
        for occurrence in IndentedStatements.found_in(module=module):
            syntax = BlockSyntax(
                block=occurrence.node,
                ends_function_or_round=occurrence.node in bodies,
                fewest_statements=self.fewest_statements,
            )
            for condition in syntax.nesting_conditions:
                location = module.positions[condition]
                yield CodeRuleViolation(
                    path=path,
                    first_line=location.start.line,
                    last_line=location.end.line,
                    description="nests the main work in a condition whose other case "
                    "only leaves; leave first, and keep the main work unnested",
                )
