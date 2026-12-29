"""
Finds commands that start bash by its name instead of through
:class:`basstler.bash.Bash`, and fixes them.
"""

from __future__ import annotations

import os
import subprocess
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
from basstler.code_modification.references import ReferenceTo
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

COMMAND_LINE_KEYWORD = "args"
"""
The keyword every :mod:`subprocess` function takes its command line by.
"""

FINISHED_RUN_CLASS = f"{subprocess.__name__}.{subprocess.CompletedProcess.__name__}"
"""
The full name of the class that records the command line of a finished run.
"""

# %% the patterns


@dataclass(frozen=True, kw_only=True)
class BashCommandLine(CodePattern):
    """
    A list or tuple whose first element is the bare name of bash.

        >>> BashCommandLine.sources_in(source="[['bash', script], ('bash',), ['sh', 'bash']]")
        ["['bash', script]", "('bash',)"]
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        bash_first = [
            matchers.Element(
                value=matchers.MatchIfTrue(
                    lambda value: (
                        ExpressionSyntax(expression=value).literal_text
                        == LocatedProgram.BASH
                    )
                )
            ),
            matchers.ZeroOrMore(),
        ]
        return matchers.OneOf(
            matchers.List(elements=bash_first), matchers.Tuple(elements=bash_first)
        )


@dataclass(frozen=True, kw_only=True)
class ReturnedBashCommand(CodePattern):
    """
    A return of a command line starting bash by its name.

        >>> ReturnedBashCommand.sources_in(source="def command(): return ['bash', script]")
        ["return ['bash', script]"]
    """

    @classproperty
    def matcher(cls) -> matchers.Return:
        return matchers.Return(value=BashCommandLine.matcher)


@dataclass(frozen=True, kw_only=True)
class BashCommandLineArgument(CodePattern):
    """
    The argument passing a :mod:`subprocess` function a :class:`BashCommandLine`.

        >>> BashCommandLineArgument.sources_in(source="run(cwd=a, args=['bash', script])")
        ["args=['bash', script]"]
        >>> BashCommandLineArgument.sources_in(source="run(cwd=a, names=['bash', script])")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.OneOf:
        command_line = BashCommandLine.matcher
        return matchers.OneOf(
            matchers.Arg(keyword=None, value=command_line),
            matchers.Arg(
                keyword=matchers.Name(COMMAND_LINE_KEYWORD), value=command_line
            ),
        )


@dataclass(frozen=True, kw_only=True)
class BashRun(CodePattern):
    """
    A call to a :mod:`subprocess` function running a command line that starts bash by
    its name.

        >>> BashRun.sources_in(source="import subprocess; subprocess.run(['bash', script])")
        ["subprocess.run(['bash', script])"]
        >>> BashRun.sources_in(source="print(['bash', script])")
        []
        >>> source = "from subprocess import CompletedProcess; CompletedProcess(['bash'], 0)"
        >>> BashRun.sources_in(source=source)
        []
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.AllOf(
                SubprocessFunction.matcher,
                matchers.DoesNotMatch(
                    ReferenceTo(qualified_name=FINISHED_RUN_CLASS).matcher
                ),
            ),
            args=[
                matchers.ZeroOrMore(matchers.Arg(keyword=matchers.Name())),
                BashCommandLineArgument.matcher,
                matchers.ZeroOrMore(),
            ],
        )


@dataclass(frozen=True, kw_only=True)
class NamedEnvironmentArgument(CodePattern):
    """
    The argument passing a :mod:`subprocess` function its environment by a name, which
    the fix can write a second time.

        >>> NamedEnvironmentArgument.sources_in(source="run(a, env=self.variables, cwd=b)")
        ['env=self.variables, ']
        >>> NamedEnvironmentArgument.sources_in(source="run(a, env=dict(variables))")
        []
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(
            keyword=matchers.Name(ENVIRONMENT_KEYWORD),
            value=matchers.MatchIfTrue(
                lambda value: ExpressionSyntax(expression=value).is_dotted_name
            ),
        )


@dataclass(frozen=True, kw_only=True)
class BashRunInKnownEnvironment(CodePattern):
    """
    A :class:`BashRun` that passes its environment by a name, or shows it passes none.

        >>> start = "import subprocess; subprocess.run(['bash'], "
        >>> [len(BashRunInKnownEnvironment.sources_in(source=f"{start}{rest})"))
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
        options = matchers.ZeroOrMore(
            matchers.OneOf(NamedEnvironmentArgument.matcher, other_keyword)
        )
        return matchers.Call(
            func=BashRun.matcher.func,
            args=[options, BashCommandLineArgument.matcher, options],
        )


# %% the places


@dataclass(frozen=True, kw_only=True)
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
    def from_run(
        cls, *, run: libcst.Call, module: PositionedModule
    ) -> StartedCommandLine:
        """
        :param run: A :class:`BashRunInKnownEnvironment` in *module*.
        :return: The command line it runs.
        """
        command = next(
            argument
            for argument in run.args
            if BashCommandLineArgument.matches(node=argument)
        )
        environment = next(
            (
                option.value
                for option in run.args
                if NamedEnvironmentArgument.matches(node=option)
                and not ExpressionSyntax(expression=option.value).is_constant
            ),
            None,
        )
        return cls(
            location=module.positions[command.value],
            node=command.value,
            environment=environment,
        )


# %% the fix


@dataclass(frozen=True, kw_only=True)
class LocatedBashFix(CodeFix[StartedCommandLine]):
    """
    Builds the command line with the bash :class:`basstler.bash.Bash` locates in the
    environment the command runs in.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            effect=BehaviourEffect.CHANGED,
            explanation="The command starts the bash located in the environment, never WSL's "
            "launcher; nothing changes where the bash found by name is the located "
            "one.",
        )

    def required_imports(
        self, *, specification: StartedCommandLine
    ) -> tuple[type | ModuleType, ...]:
        """
        :meth:`CodeFix.required_imports`: :class:`Bash`, and :mod:`os` where the call
        names no environment.
        """
        return (Bash,) if specification.environment is not None else (os, Bash)

    def replacement(
        self, *, specification: StartedCommandLine
    ) -> libcst.BaseExpression:
        environment = (
            SymbolicExpression.naming(named=os).environ.syntax_tree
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
        bash = SymbolicExpression.naming(named=Bash).locate(environment=environment)
        return bash.command(*arguments).syntax_tree


# %% the check


@dataclass(frozen=True, kw_only=True)
class BashByNameChecker(FixableChecker[StartedCommandLine]):
    """
    Finds command lines whose program is bash given by its name, which Windows resolves
    to WSL's launcher: those passed to a :mod:`subprocess` function, and those returned.
    """

    @classproperty
    @override
    def required_texts(cls) -> tuple[str, ...]:
        """
        :attr:`CodeRuleChecker.required_texts`: the name of bash.
        """
        return (LocatedProgram.BASH,)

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
        self, *, module: PositionedModule
    ) -> Iterator[StartedCommandLine]:
        for occurrence in BashRunInKnownEnvironment.found_in(module=module):
            yield StartedCommandLine.from_run(
                run=libcst.ensure_type(occurrence.node, libcst.Call), module=module
            )

    @override
    def unfixable_places(self, *, module: PositionedModule) -> Iterator[UnfixablePlace]:
        """
        :meth:`FixableChecker.unfixable_places`: bash runs whose environment is not
        named.
        """
        for occurrence in BashRun.found_in(module=module):
            if not BashRunInKnownEnvironment.matches(
                node=occurrence.node, metadata=module.metadata
            ):
                yield UnfixablePlace(
                    location=occurrence.location,
                    reason="the call does not name its environment",
                )
        for occurrence in ReturnedBashCommand.found_in(module=module):
            yield UnfixablePlace(
                location=occurrence.location,
                reason="whoever runs it chooses its environment",
            )
