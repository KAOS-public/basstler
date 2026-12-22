"""
Finds tests that move the home directory by setting ``HOME``, which
:meth:`pathlib.Path.home` ignores on Windows.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import override

from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.syntax_tree_checker import SyntaxTreeChecker
from basstler.code_rules.environment_variable_setting import SetenvCall
from basstler.environment import OperatingSystemVariable

# %% the pattern


class HomeVariableSetting(CodePattern):
    """
    A :class:`~basstler.code_rules.environment_variable_setting.SetenvCall` whose first argument is
    the literal name ``HOME``.

        >>> source = "patch.setenv('HOME', home); patch.setenv('PATH', path)"
        >>> HomeVariableSetting.sources_in(source=source)
        ["patch.setenv('HOME', home)"]
    """

    @classproperty
    def matcher(cls) -> matchers.AllOf:
        variable = OperatingSystemVariable.HOME
        name = matchers.SimpleString(
            value=matchers.MatchIfTrue(lambda text: ast.literal_eval(text) == variable)
        )
        return matchers.AllOf(
            SetenvCall.matcher,
            matchers.Call(args=[matchers.Arg(value=name), matchers.ZeroOrMore()]),
        )


# %% the check


@dataclass(frozen=True, kw_only=True)
class HomeVariableChecker(SyntaxTreeChecker):
    """
    Finds code setting ``HOME`` to move the home directory: Windows reads
    ``USERPROFILE``, so there the code under test still reads the real home.
    """

    @override
    def violations_of_module(
        self, *, path: Path, module: PositionedModule
    ) -> Iterator[CodeRuleViolation]:
        for occurrence in HomeVariableSetting.found_in(module=module):
            yield CodeRuleViolation(
                path=path,
                first_line=occurrence.location.start.line,
                last_line=occurrence.location.end.line,
                description=f"sets {OperatingSystemVariable.HOME} to move the home directory, which "
                f"{Path.__name__}.{Path.home.__name__}() ignores on Windows; patch "
                f"{Path.__name__}.{Path.home.__name__} instead",
            )
