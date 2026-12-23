"""
The rule that a call names the arguments whose position does not say what they mean.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Sequence

from krrood.entity_query_language.factories import (
    an,
    and_,
    entity,
    not_,
    or_,
    variable,
    variable_from,
)

from basstler.class_property import classproperty
from basstler.code_catalogue.python_source import LineSpan
from basstler.cross_file_rules.calls import CallReader, CallSite
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import CrossFileRule, Hit, HitPlace


class PositionalCallRule(CrossFileRule[CallSite, CallSite]):
    """
    Finds a call outside the tests that passes by position two arguments a mistake could
    swap unnoticed, or a constant that says nothing by itself.
    """

    @classproperty
    def name(cls) -> str:
        return "positional-call"

    @classproperty
    def statement(cls) -> str:
        return (
            "A call to a function or class of this project passes its arguments by "
            "keyword when their position does not say what they mean: when two of "
            "them have parameters of the same type, so swapping them would go "
            "unnoticed, or when one is a bare `None`, truth value or number."
        )

    def records(self, code: RepositoryCode) -> list[CallSite]:
        return [
            call
            for call in CallReader(code).calls()
            if call.gap is None and not code.is_test_file(call.file)
        ]

    def found_in_python(self, records: Sequence[CallSite]) -> list[CallSite]:
        return [call for call in records if self.hides_a_meaning(call)]

    @staticmethod
    def hides_a_meaning(call: CallSite) -> bool:
        """
        :param call: A call.
        :return: Whether it breaks the rule.
        """
        unexplained = [
            one
            for one in call.arguments
            if one.is_nameable and not one.says_its_parameter
        ]
        types = Counter(
            one.parameter.type_text for one in unexplained if one.parameter.type_text
        )
        return any(number > 1 for number in types.values()) or any(
            one.is_bare_constant for one in unexplained
        )

    def found_by_query(self, records: Sequence[CallSite]) -> list[CallSite]:
        call = variable(CallSite, domain=records)
        one = variable_from(call.arguments)
        other = variable_from(call.arguments)
        swapped = an(
            entity(call)
            .where(
                one.is_nameable,
                not_(one.says_its_parameter),
                or_(
                    one.is_bare_constant,
                    and_(
                        one.position < other.position,
                        one.parameter.type_text,
                        one.parameter.type_text == other.parameter.type_text,
                        other.is_nameable,
                        not_(other.says_its_parameter),
                    ),
                ),
            )
            .distinct(call)
        )
        return list(swapped.evaluate())

    def hit(self, found: CallSite) -> Hit:
        names = ", ".join(
            f"{one.parameter.name}={one.text}" for one in found.nameable_arguments
        )
        return Hit(
            ast.unparse(found.node),
            f"the arguments are {names}",
            (
                HitPlace(
                    found.file,
                    LineSpan(found.node.lineno, found.node.end_lineno),
                    found.caller,
                ),
            ),
        )
