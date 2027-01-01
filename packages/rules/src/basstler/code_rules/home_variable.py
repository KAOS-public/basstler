"""
Finds tests that move the home directory by setting ``HOME``, which
:meth:`pathlib.Path.home` ignores on Windows.
"""

from __future__ import annotations

import ast
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import override

from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.references import ReferenceTo
from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.syntax_tree_checker import SyntaxTreeChecker
from basstler.environment import OperatingSystemVariable

# %% the patterns


@dataclass(frozen=True, kw_only=True)
class HomeVariableName(CodePattern):
    """
    The literal name ``HOME``, or the member of
    :class:`~basstler.environment.OperatingSystemVariable` that is it.

        >>> source = "'HOME'; 'HOMEBREW'; OperatingSystemVariable.HOME; OtherVariable.HOME"
        >>> HomeVariableName.sources_in(source=source)
        ["'HOME'", 'OperatingSystemVariable.HOME']
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        variable = OperatingSystemVariable.HOME
        return matchers.OneOf(
            matchers.SimpleString(
                value=matchers.MatchIfTrue(
                    lambda text: ast.literal_eval(text) == variable
                )
            ),
            matchers.Attribute(
                value=matchers.Name(OperatingSystemVariable.__name__),
                attr=matchers.Name(variable.name),
            ),
        )


@dataclass(frozen=True, kw_only=True)
class HomeVariableSetting(CodePattern):
    """
    Code setting ``HOME`` in this process: a call of a method named ``setenv``, as
    :meth:`pytest.MonkeyPatch.setenv` is, or of one named ``setitem`` on
    :data:`os.environ`, or an assignment to its item.

        >>> source = "patch.setenv('HOME', home); patch.setenv('PATH', path)"
        >>> HomeVariableSetting.sources_in(source=source)
        ["patch.setenv('HOME', home)"]
        >>> source = "import os; settings['HOME'] = home; os.environ['HOME'] = home"
        >>> HomeVariableSetting.sources_in(source=source)
        ["os.environ['HOME'] = home"]
        >>> HomeVariableSetting.sources_in(source="import os; os.environ.copy()['HOME'] = home")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        environment = ReferenceTo(qualified_name=f"{os.__name__}.environ").exact_matcher
        variable = HomeVariableName.matcher
        return matchers.OneOf(
            matchers.Call(
                func=matchers.Attribute(attr=matchers.Name("setenv")),
                args=[matchers.Arg(value=variable), matchers.ZeroOrMore()],
            ),
            matchers.Call(
                func=matchers.Attribute(attr=matchers.Name("setitem")),
                args=[
                    matchers.Arg(value=environment),
                    matchers.Arg(value=variable),
                    matchers.ZeroOrMore(),
                ],
            ),
            matchers.Assign(
                targets=[
                    matchers.ZeroOrMore(),
                    matchers.AssignTarget(
                        target=matchers.Subscript(
                            value=environment,
                            slice=[
                                matchers.SubscriptElement(
                                    slice=matchers.Index(value=variable)
                                )
                            ],
                        )
                    ),
                    matchers.ZeroOrMore(),
                ]
            ),
        )


# %% the check


@dataclass(frozen=True, kw_only=True)
class HomeVariableChecker(SyntaxTreeChecker):
    """
    Finds code setting ``HOME`` to move the home directory: Windows reads
    ``USERPROFILE``, so there the code under test still reads the real home.
    """

    @classproperty
    @override
    def required_texts(cls) -> tuple[str, ...]:
        """
        :attr:`CodeRuleChecker.required_texts`: the variable's name.
        """
        return (OperatingSystemVariable.HOME,)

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
