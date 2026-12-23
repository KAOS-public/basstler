"""
Reading a question about functions from its text.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from functools import singledispatchmethod

from basstler.code_catalogue.effects.facts import FactsOfCommit
from basstler.code_questions.conditions import (
    Condition,
    Conjunction,
    Disjunction,
    FunctionCondition,
    Negation,
)
from basstler.code_questions.exceptions import ConditionNotUnderstood


@dataclass(frozen=True)
class ConditionText:
    """
    Conditions as a person writes them: ``changes(files) and not raises(ValueError)``.
    """

    commit: FactsOfCommit
    """
    What the functions of the commit asked about do.
    """

    text: str
    """
    The text, whose ``and``, ``or``, ``not`` and brackets mean what they do in Python.
    """

    @property
    def condition(self) -> Condition:
        """
        The condition it describes.

        :raises SyntaxError: If it is no expression.
        :raises ConditionNotUnderstood: If a part of it is no condition.
        """
        return self.read(ast.parse(self.text.strip(), mode="eval").body)

    @singledispatchmethod
    def read(self, node: ast.expr) -> Condition:
        """
        :param node: A part of the text.
        :return: The condition it describes.
        """
        raise self.refusal_of(node)

    @staticmethod
    def refusal_of(node: ast.expr) -> ConditionNotUnderstood:
        """
        :param node: A part of the text that is no condition.
        :return: The error saying so.
        """
        return ConditionNotUnderstood(
            ast.unparse(node),
            tuple(f"{kind.word}({kind.about})" for kind in FunctionCondition.kinds()),
        )

    @read.register
    def read_combination(self, node: ast.BoolOp) -> Condition:
        """
        As :meth:`read`.
        """
        kind = Conjunction if isinstance(node.op, ast.And) else Disjunction
        return kind(tuple(map(self.read, node.values)))

    @read.register
    def read_negation(self, node: ast.UnaryOp) -> Condition:
        """
        As :meth:`read`.
        """
        if not isinstance(node.op, ast.Not):
            raise self.refusal_of(node)
        return Negation(self.read(node.operand))

    @read.register
    def read_word(self, node: ast.Call) -> Condition:
        """
        As :meth:`read`.
        """
        for kind in FunctionCondition.kinds():
            if (
                ast.unparse(node.func) == kind.word
                and len(node.args) == 1
                and not node.keywords
            ):
                (about,) = node.args
                is_text = isinstance(about, ast.Constant) and isinstance(
                    about.value, str
                )
                return kind(self.commit, about.value if is_text else ast.unparse(about))
        raise self.refusal_of(node)
