"""
Finds commands that start bash by its name instead of through
:class:`basstler.bash.Bash`, and fixes them.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from types import ModuleType
from typing import override

import libcst
from libcst import matchers

from basstler.bash import Bash, LocatedProgram
from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.specification import Specification
from basstler.code_modification.symbolic_expression import SymbolicExpression
from basstler.code_modification.syntax import ExpressionSyntax
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CodeFix,
    FixableChecker,
    UnfixablePlace,
)
from basstler.code_rules.subprocess_function import SubprocessFunction

ENVIRONMENT_KEYWORD = "env"
"""
The keyword every :mod:`subprocess` function takes its environment by.
"""

# %% the patterns


class BashCommandLine(CodePattern):
    """
    A list or tuple whose first element is the bare name of bash.

        >>> BashCommandLine.sources_in("[['bash', script], ('bash',), ['sh', 'bash']]")
        ["['bash', script]", "('bash',)"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        bash_first = [
            matchers.Element(
                value=matchers.MatchIfTrue(
                    lambda value: (
                        ExpressionSyntax(value).literal_text == LocatedProgram.BASH
                    )
                )
            ),
            matchers.ZeroOrMore(),
        ]
        return matchers.OneOf(
            matchers.List(elements=bash_first), matchers.Tuple(elements=bash_first)
        )


class ReturnedBashCommand(CodePattern):
    """
    A return of a command line starting bash by its name.

        >>> ReturnedBashCommand.sources_in("def command(): return ['bash', script]")
        ["return ['bash', script]"]
    """

    @classproperty
    def matcher(cls) -> matchers.Return:
        return matchers.Return(value=BashCommandLine.matcher)


class BashRun(CodePattern):
    """
    A call to a :mod:`subprocess` function running a command line that starts bash by
    its name.

        >>> BashRun.sources_in("import subprocess; subprocess.run(['bash', script])")
        ["subprocess.run(['bash', script])"]
        >>> BashRun.sources_in("print(['bash', script])")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=SubprocessFunction.matcher,
            args=[
                matchers.Arg(value=BashCommandLine.matcher),
                matchers.ZeroOrMore(),
            ],
        )


class NamedEnvironmentArgument(CodePattern):
    """
    The argument passing a :mod:`subprocess` function its environment by a name, which
    the fix can write a second time.

        >>> NamedEnvironmentArgument.sources_in("run(a, env=self.variables, cwd=b)")
        ['env=self.variables, ']
        >>> NamedEnvironmentArgument.sources_in("run(a, env=dict(variables))")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(
            keyword=matchers.Name(ENVIRONMENT_KEYWORD),
            value=matchers.MatchIfTrue(
                lambda value: ExpressionSyntax(value).is_dotted_name
            ),
        )


class BashRunInKnownEnvironment(CodePattern):
    """
    A :class:`BashRun` that passes its environment by a name, or shows it passes none.

        >>> start = "import subprocess; subprocess.run(['bash'], "
        >>> [len(BashRunInKnownEnvironment.sources_in(f"{start}{rest})"))
        ...     for rest in ("check=True", "env=variables", "env={}", "**options")]
        [1, 1, 0, 0]
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        other_keyword = matchers.Arg(
            keyword=matchers.AllOf(
                matchers.Name(),
                matchers.DoesNotMatch(matchers.Name(ENVIRONMENT_KEYWORD)),
            )
        )
        return matchers.Call(
            func=BashRun.matcher.func,
            args=[
                matchers.Arg(value=BashCommandLine.matcher),
                matchers.ZeroOrMore(
                    matchers.OneOf(NamedEnvironmentArgument.matcher, other_keyword)
                ),
            ],
        )


# %% the places


@dataclass(frozen=True)
class StartedCommandLine(Specification):
    """
    A command line starting bash by its name, and the environment it runs in.
    """

    node: libcst.List | libcst.Tuple
    """
    The command line.
    """

    environment: libcst.BaseExpression | None
    """
    The environment the call passes; ``None`` where bash inherits the process's.
    """

    @classmethod
    def of_run(cls, run: libcst.Call, module: PositionedModule) -> StartedCommandLine:
        """
        :param run: A :class:`BashRunInKnownEnvironment` in *module*.
        :return: The command line it runs.
        """
        command, *options = run.args
        environment = next(
            (
                option.value
                for option in options
                if NamedEnvironmentArgument.matches(option)
                and not ExpressionSyntax(option.value).is_constant
            ),
            None,
        )
        return cls(module.positions[command.value], command.value, environment)


# %% the fix


class LocatedBashFix(CodeFix[StartedCommandLine]):
    """
    Builds the command line with the bash :class:`basstler.bash.Bash` locates in the
    environment the command runs in.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            BehaviourEffect.CHANGED,
            "The command starts the bash located in the environment, never WSL's "
            "launcher; nothing changes where the bash found by name is the located "
            "one.",
        )

    def required_imports(
        self, specification: StartedCommandLine
    ) -> tuple[type | ModuleType, ...]:
        return (Bash,) if specification.environment is not None else (os, Bash)

    def replacement(self, specification: StartedCommandLine) -> libcst.BaseExpression:
        environment = (
            SymbolicExpression.naming(os).environ.syntax_tree
            if specification.environment is None
            else specification.environment.deep_clone()
        )
        arguments = [
            libcst.Arg(
                value=element.value,
                star="*" if isinstance(element, libcst.StarredElement) else "",
                comma=element.comma,
            )
            for element in specification.node.elements[1:]
        ]
        bash = SymbolicExpression.naming(Bash).locate(environment)
        return bash.command(*arguments).syntax_tree


# %% the check


@dataclass(frozen=True)
class BashByNameChecker(FixableChecker[StartedCommandLine]):
    """
    Finds command lines whose program is bash given by its name, which Windows resolves
    to WSL's launcher: those passed to a :mod:`subprocess` function, and those returned.
    """

    @classproperty
    def fix(cls) -> CodeFix[StartedCommandLine]:
        return LocatedBashFix()

    @classproperty
    def violation_description(cls) -> str:
        return (
            f"starts {LocatedProgram.BASH} by its name, which Windows resolves to "
            f"WSL's launcher; build the command with {Bash.__name__}.locate(...)"
            f".{Bash.command.__name__}(...)"
        )

    @override
    def specifications_of_module(
        self, module: PositionedModule
    ) -> Iterator[StartedCommandLine]:
        for occurrence in BashRunInKnownEnvironment.found_in(module):
            yield StartedCommandLine.of_run(
                libcst.ensure_type(occurrence.node, libcst.Call), module
            )

    @override
    def unfixable_places(self, module: PositionedModule) -> Iterator[UnfixablePlace]:
        for occurrence in BashRun.found_in(module):
            if not BashRunInKnownEnvironment.matches(occurrence.node, module.metadata):
                yield UnfixablePlace(
                    occurrence.location, "the call does not name its environment"
                )
        for occurrence in ReturnedBashCommand.found_in(module):
            yield UnfixablePlace(
                occurrence.location, "whoever runs it chooses its environment"
            )
