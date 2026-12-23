"""
The rule that no code is written twice, for whole functions.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby

from krrood.entity_query_language.factories import (
    an,
    count,
    entity,
    in_,
    set_of,
    variable,
)

from basstler.class_property import classproperty
from basstler.code_catalogue.definitions import FunctionDefinition
from basstler.code_catalogue.python_source import ParsedSource
from basstler.cross_file_rules.code_bodies import CodeBody
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import CrossFileRule, Hit, HitPlace


@dataclass(frozen=True)
class FunctionCode:
    """
    What a function does, apart from where it is and what it is called.
    """

    body_hash: str
    """
    The hash of its body.
    """

    parameters: tuple[str, ...]
    """
    The names of its parameters.
    """

    decorators: tuple[str, ...]
    """
    Its decorators, as written.
    """


@dataclass(frozen=True)
class SizedFunction:
    """
    A function with how much code it holds.
    """

    definition: FunctionDefinition
    """
    The function.
    """

    code: FunctionCode
    """
    What it does.
    """

    size: int
    """
    How many nodes the syntax tree of its body has, documentation left out.
    """


@dataclass(frozen=True)
class RepeatedBodyRule(CrossFileRule[SizedFunction, tuple[SizedFunction, ...]]):
    """
    Finds functions with the same parameters, decorators and body.
    """

    smallest_size: int = 10
    """
    How many nodes a body has at least to be reported; one returning a constant or a
    field has fewer.
    """

    @classproperty
    def name(cls) -> str:
        return "repeated-body"

    @classproperty
    def statement(cls) -> str:
        return (
            "Never duplicate code: a function or method whose body does the same as "
            "another's is written once, on the class or base that owns the behaviour, "
            "or as one shared function."
        )

    def records(self, code: RepositoryCode) -> list[SizedFunction]:
        sizes = {
            (body.module.file, body.function.lineno): self.size_of(body)
            for body in code.bodies
            if body.function is not None
        }
        return [
            SizedFunction(
                function,
                FunctionCode(
                    function.body_hash,
                    tuple(one.name for one in function.signature.parameters),
                    tuple(one.text for one in function.decorators),
                ),
                next(
                    sizes[function.file, line]
                    for line in function.lines.numbers
                    if (function.file, line) in sizes
                ),
            )
            for function in code.functions
        ]

    @staticmethod
    def size_of(body: CodeBody) -> int:
        """
        :param body: A function's body.
        :return: As :attr:`SizedFunction.size`.
        """
        return sum(
            1
            for statement in body.statements
            if not ParsedSource.is_documentation(statement)
            for _ in ast.walk(statement)
        )

    def found_in_python(
        self, records: Sequence[SizedFunction]
    ) -> list[tuple[SizedFunction, ...]]:
        groups: dict[FunctionCode, list[SizedFunction]] = {}
        for one in records:
            if one.size >= self.smallest_size:
                groups.setdefault(one.code, []).append(one)
        return [tuple(group) for group in groups.values() if len(group) > 1]

    def found_by_query(
        self, records: Sequence[SizedFunction]
    ) -> list[tuple[SizedFunction, ...]]:
        function = variable(SizedFunction, domain=records)
        number = count(function)
        repeated = an(
            set_of(function.code, number)
            .where(function.size >= self.smallest_size)
            .grouped_by(function.code)
            .having(number > 1)
        )
        codes = {row[function.code] for row in repeated.evaluate()}
        member = variable(SizedFunction, domain=records)
        members = an(entity(member).where(in_(member.code, codes))).evaluate()
        by_code = sorted(members, key=lambda one: hash(one.code))
        return [tuple(group) for _, group in groupby(by_code, key=lambda one: one.code)]

    def hit(self, found: tuple[SizedFunction, ...]) -> Hit:
        places = sorted(
            (HitPlace.from_definition(one.definition) for one in found),
            key=lambda place: (place.file, place.lines.first),
        )
        return Hit(
            found[0].definition.name,
            f"{len(found)} functions have the same parameters and body",
            tuple(places),
        )
