"""
Finds code patterns whose docstring shows no example of the code they match.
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

EXAMPLE_PROMPT = ">>> "
"""
What starts an example :mod:`doctest` runs.
"""

# %% the pattern


@dataclass(frozen=True, kw_only=True)
class PatternDefinition(CodePattern):
    """
    A definition of a class directly below
    :class:`~basstler.code_modification.patterns.CodePattern`.

        >>> PatternDefinition.sources_in(source="class A(CodePattern): ...")
        ['class A(CodePattern): ...\\n']
        >>> PatternDefinition.sources_in(source="class A(Base): ...")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.ClassDef:
        return matchers.ClassDef(
            bases=[
                matchers.ZeroOrMore(),
                matchers.Arg(value=matchers.Name(CodePattern.__name__)),
                matchers.ZeroOrMore(),
            ]
        )


# %% the check


@dataclass(frozen=True, kw_only=True)
class PatternExampleChecker(SyntaxTreeChecker):
    """
    Finds each :class:`PatternDefinition` whose docstring holds no example.
    """

    @classproperty
    @override
    def required_texts(cls) -> tuple[str, ...]:
        """
        :attr:`CodeRuleChecker.required_texts`: the name of the base class.
        """
        return (CodePattern.__name__,)

    @override
    def violations_of_module(
        self, *, path: Path, module: PositionedModule
    ) -> Iterator[CodeRuleViolation]:
        for occurrence in PatternDefinition.found_in(module=module):
            definition = libcst.ensure_type(occurrence.node, libcst.ClassDef)
            if EXAMPLE_PROMPT in (definition.get_docstring() or ""):
                continue
            yield CodeRuleViolation(
                path=path,
                first_line=occurrence.location.start.line,
                last_line=occurrence.location.end.line,
                description=f"{definition.name.value} shows no example of what it matches; add a "
                "doctest to its docstring",
            )
