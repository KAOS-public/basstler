"""
The fixes that remove what a checker reports, the behaviour each declares, and applying
them to a module.
"""

from __future__ import annotations

import inspect
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from types import ModuleType

import libcst
from libcst.metadata import CodeRange

from basstler.class_property import classproperty
from basstler.code_modification.actions import (
    Action,
    ActionPlan,
    AppliedAction,
    ImportInsertion,
    NodeReplacement,
)
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.specification import Specification
from basstler.code_modification.syntax import CallSyntax
from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.code_rules.commands import CodeRulesCommand
from basstler.code_rules.exceptions import (
    FixDoesNotConvergeError,
    FixedCodeDoesNotCompileError,
)
from basstler.code_rules.compile_attempt import CompileAttempt
from basstler.code_rules.source_project import SourceProject
from basstler.locations import PackageLocation, WorkspaceLocation
from basstler.python_module import PythonModule

# %% behaviour


class BehaviourEffect(StrEnum):
    """
    Whether fixed code behaves as the code it replaces.
    """

    PRESERVED = "preserved"
    """
    The fixed code does what the code it replaces did.
    """

    CHANGED = "changed"
    """
    The fixed code does something else, which the declaration explains.
    """


@dataclass(frozen=True, kw_only=True)
class BehaviourDeclaration:
    """
    How a fix changes what the code it fixes does.
    """

    effect: BehaviourEffect
    """
    Whether the behaviour changes.
    """

    explanation: str
    """
    What the fixed code does differently, or why it does the same.
    """


# %% fixes


class CodeFix[SpecificationType: Specification](ABC):
    """
    The one change that removes a place a checker specifies.
    """

    @classproperty
    @abstractmethod
    def behaviour(cls) -> BehaviourDeclaration:
        """
        How the fixed code behaves compared with the code it replaces.
        """

    def required_imports(
        self, *, specification: SpecificationType
    ) -> tuple[type | ModuleType, ...]:
        """
        :param specification: A place breaking the fix's rule.
        :return: The classes and modules its replacement needs imported in the module.
        """
        return ()

    @abstractmethod
    def replacement(self, *, specification: SpecificationType) -> libcst.CSTNode:
        """
        :param specification: A place breaking the fix's rule.
        :return: The node taking the place of the specification's node, which no
            longer breaks the rule.
        """


@dataclass(frozen=True, kw_only=True)
class CallLackingKeywordArgument(Specification):
    """
    A call that has to pass one more keyword argument.
    """

    node: libcst.Call
    """
    The call.
    """

    superseded_argument: libcst.Arg | None = None
    """
    The argument of the call the keyword argument takes the place of, if any.
    """


class KeywordArgumentFix(CodeFix[CallLackingKeywordArgument], ABC):
    """
    Passes a call one keyword argument, in place of the argument it supersedes where
    the call has one.
    """

    @classproperty
    @abstractmethod
    def keyword(cls) -> str:
        """
        The keyword the argument is passed by.
        """

    @classproperty
    @abstractmethod
    def value(cls) -> libcst.BaseExpression:
        """
        The value passed.
        """

    def replacement(self, *, specification: CallLackingKeywordArgument) -> libcst.Call:
        call = CallSyntax(call=specification.node)
        argument = CallSyntax.keyword_argument(keyword=self.keyword, value=self.value)
        if specification.superseded_argument is None:
            return call.append_argument(argument=argument)
        return call.replace_argument(
            original=specification.superseded_argument, replacement=argument
        )


@dataclass(frozen=True, kw_only=True)
class UnfixablePlace:
    """
    A place breaking a rule that its fix leaves to a person or an agent.
    """

    location: CodeRange
    """
    The code range of the offending code.
    """

    reason: str
    """
    Why the fix leaves it, as one clause.
    """


class FixableChecker[SpecificationType: Specification](CodeRuleChecker, ABC):
    """
    A checker whose fix changes the places it reports, but for the ones it leaves to a
    person or an agent.
    """

    @classproperty
    @abstractmethod
    def fix(cls) -> CodeFix[SpecificationType]:
        """
        The fix removing each place the checker reports.
        """

    @classproperty
    @abstractmethod
    def violation_description(cls) -> str:
        """
        What is wrong with each place the checker reports, as one sentence fragment.
        """

    @abstractmethod
    def specifications_of_module(
        self, *, module: PositionedModule
    ) -> Iterator[SpecificationType]:
        """
        :param module: A module to check.
        :return: Every place in it that breaks the rule and that the fix removes.
        """

    def unfixable_places(self, *, module: PositionedModule) -> Iterator[UnfixablePlace]:
        """
        :param module: A module to check.
        :return: Every place in it that breaks the rule and that the fix leaves.
        """
        yield from ()

    def checks(self, *, path: Path) -> bool:
        """
        :param path: A Python source file.
        :return: Whether the checker reports places in it.
        """
        return True

    def fix_applies(self, *, specification: SpecificationType, path: Path) -> bool:
        """
        :param specification: A place in *path* that breaks the rule.
        :param path: A Python source file.
        :return: Whether the project holding the file can import what the fix needs.
        """
        needs_basstler = any(
            PythonModule.from_dotted_name(
                dotted_name=inspect.getmodule(imported).__name__
            ).is_within(
                root=PythonModule.from_dotted_name(
                    dotted_name=PackageLocation.DIRECTORY.name
                )
            )
            for imported in self.fix.required_imports(specification=specification)
        )
        if not needs_basstler:
            return True
        project = SourceProject.from_source_file(path=path)
        return project is not None and project.depends_on_basstler

    def fix_outcome(self, *, specification: SpecificationType, path: Path) -> str:
        """
        :param specification: A place in *path* that breaks the rule.
        :param path: A Python source file.
        :return: What the fix does with the place, as one clause.
        """
        if self.fix_applies(specification=specification, path=path):
            return f"`{CodeRulesCommand.FIX.invocation}` fixes it"
        return (
            "the replacement needs basstler, and no [project] dependencies in a "
            f"{WorkspaceLocation.METADATA.as_posix()} of this project name it without a "
            f"condition, so `{CodeRulesCommand.FIX.invocation}` leaves it"
        )

    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        source_file = EditablePythonSourceFile(path=path)
        if not self.checks(path=path) or not self.may_be_broken_in(
            source_file=source_file
        ):
            return
        module = PositionedModule(module=source_file.parse())
        fixable = [
            CodeRuleViolation(
                path=path,
                first_line=specification.reported_location.start.line,
                last_line=specification.reported_location.end.line,
                description=f"{self.violation_description}; "
                f"{self.fix_outcome(specification=specification, path=path)}",
            )
            for specification in self.specifications_of_module(module=module)
        ]
        unfixable = [
            CodeRuleViolation(
                path=path,
                first_line=place.location.start.line,
                last_line=place.location.end.line,
                description=f"{self.violation_description}; {place.reason}, so "
                f"`{CodeRulesCommand.FIX.invocation}` leaves it",
            )
            for place in self.unfixable_places(module=module)
        ]
        yield from sorted(
            [*fixable, *unfixable], key=lambda violation: violation.first_line
        )


# %% fixing a module


@dataclass(frozen=True, kw_only=True)
class FixablePlace:
    """
    A place breaking a rule, and the fix that removes it.
    """

    fix: CodeFix
    """
    The fix of the checker that found the place.
    """

    specification: Specification
    """
    The place.
    """

    @property
    def action(self) -> Action[libcst.Module]:
        """
        The action making the fix's change at the place.
        """
        return NodeReplacement(
            location=self.specification.location,
            original=self.specification.node,
            replacement=self.fix.replacement(specification=self.specification),
        )


@dataclass(frozen=True, kw_only=True)
class ModuleFix:
    """
    How far the fixes of a set of checkers got with a module.
    """

    applied: AppliedAction[libcst.Module]
    """
    The module once fixed, and the action restoring it exactly.
    """

    unsettled_lines: tuple[int, ...] = ()
    """
    The first line of each place still breaking a rule after a round of fixes that left
    no fewer of them, counting from one; none if every place is fixed.
    """

    compile_error: SyntaxError | ValueError | None = None
    """
    What makes the fixed module invalid Python; none when it is valid.
    """


@dataclass(frozen=True, kw_only=True)
class SourceFixer:
    """
    Applies the fixes of a set of checkers to a module until no checker reports
    anything.
    """

    checkers: tuple[FixableChecker, ...]
    """
    The checkers whose fixes are applied.
    """

    def fix_module(
        self, *, source_file: EditablePythonSourceFile
    ) -> AppliedAction[libcst.Module]:
        """
        :param source_file: The module to fix, which is left as it is.
        :return: The module with every place the checkers report fixed, and the action
            restoring the module exactly.
        :raises FixDoesNotConvergeError: If a round of fixes leaves at least as many
            places breaking a rule as there were before it.
        :raises FixedCodeDoesNotCompileError: If the fixed module is not valid Python.
        """
        module_fix = self.attempt_module(source_file=source_file)
        if module_fix.unsettled_lines:
            raise FixDoesNotConvergeError(lines=module_fix.unsettled_lines)
        if module_fix.compile_error is not None:
            raise FixedCodeDoesNotCompileError(
                path=source_file.path, compile_error=module_fix.compile_error
            )
        return module_fix.applied

    def attempt_module(self, *, source_file: EditablePythonSourceFile) -> ModuleFix:
        """
        :param source_file: The module to fix, which is left as it is.
        :return: The module with every place the checkers report fixed, or as far as the
            fixes got before a round of them left no fewer places.
        """
        unsettled_lines: tuple[int, ...] = ()
        inverses: list[Action[libcst.Module]] = []
        imports: list[type | ModuleType] = []
        module = source_file.parse()
        places = self.places(module=module, path=source_file.path)
        while places and not unsettled_lines:
            imports.extend(
                imported
                for place in places
                for imported in place.fix.required_imports(
                    specification=place.specification
                )
            )
            applied = self.round_of_fixes(places=places).apply(target=module)
            module = applied.result
            inverses.append(applied.inverse)
            remaining = self.places(module=module, path=source_file.path)
            if len(remaining) >= len(places):
                unsettled_lines = tuple(
                    place.specification.location.start.line for place in remaining
                )
            places = remaining
        for imported in dict.fromkeys(imports):
            applied = ImportInsertion(imported=imported).apply(target=module)
            module = applied.result
            inverses.append(applied.inverse)
        return ModuleFix(
            applied=AppliedAction(
                result=module, inverse=ActionPlan(actions=tuple(reversed(inverses)))
            ),
            unsettled_lines=unsettled_lines,
            compile_error=CompileAttempt(source_code=module.code).error,
        )

    def places(self, *, module: libcst.Module, path: Path) -> list[FixablePlace]:
        """
        :param path: The file *module* was parsed from.
        :return: Every place in *module* that one of :attr:`checkers` that checks *path*
            reports and its fix applies to.
        """
        positioned = PositionedModule(module=module)
        return [
            FixablePlace(fix=checker.fix, specification=specification)
            for checker in self.checkers
            if checker.checks(path=path)
            for specification in checker.specifications_of_module(module=positioned)
            if checker.fix_applies(specification=specification, path=path)
        ]

    @staticmethod
    def round_of_fixes(*, places: list[FixablePlace]) -> ActionPlan[libcst.Module]:
        """
        :param places: Places breaking a rule, some perhaps inside others.
        :return: The fixes of every place that overlaps no place before it, outermost
            first, applied from the end of the module towards its start so that each
            leaves the location of the next unchanged.
        """
        chosen: list[FixablePlace] = []
        for place in sorted(
            places,
            key=lambda place: (
                place.specification.location.start.line,
                place.specification.location.start.column,
                -place.specification.location.end.line,
                -place.specification.location.end.column,
            ),
        ):
            if not any(
                place.specification.overlaps(other=other.specification)
                for other in chosen
            ):
                chosen.append(place)
        return ActionPlan(actions=tuple(place.action for place in reversed(chosen)))
