"""
Tests for :mod:`basstler.code_rules.fixes`: every rule's fix, run on its examples, and
fixing until nothing breaks a rule.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator

import libcst
import pytest

from basstler.class_property import classproperty
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.specification import Specification
from basstler.code_rules import rules
from basstler.code_rules.exceptions import (
    FixDoesNotConvergeError,
    FixedCodeDoesNotCompileError,
)
from basstler.code_rules.fixes import (
    BehaviourDeclaration,
    BehaviourEffect,
    CodeFix,
    FixableChecker,
    SourceFixer,
)
from basstler.code_rules.rule_module import RuleModule

from basstler_testing.constants.paths import (
    CodeModificationSnippet,
    DatasetLocation,
    ProgramToFix,
)
from .fix_example import FixExample
from .program_run import ProgramRun

FIXABLE_CHECKERS = RuleModule(module=rules).fixable_checkers
"""
Every checker of the repository's rules that has a fix.
"""

EXAMPLES = [
    example
    for checker in FIXABLE_CHECKERS
    for example in FixExample.all_of(checker=checker)
]
"""
The examples of every fix.
"""


def fixed(example: FixExample) -> libcst.Module:
    """
    :return: The example's code breaking the rule, fixed.
    """
    return (
        SourceFixer(checkers=(example.checker,))
        .fix_module(source_file=EditablePythonSourceFile(path=example.before))
        .result
    )


# %% every fix on its examples


@pytest.mark.parametrize(
    "checker", FIXABLE_CHECKERS, ids=lambda checker: type(checker).__name__
)
def test_every_fix_has_an_example(checker):
    """
    A fix is declared together with code it is shown to fix.
    """
    assert FixExample.all_of(checker=checker) != []


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example.identifier)
def test_a_fix_turns_each_example_into_its_fixed_code(example):
    """
    Fixing the code breaking the rule gives the fixed code, character for character.
    """
    assert fixed(example).code == EditablePythonSourceFile(path=example.after).read()


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example.identifier)
def test_undoing_a_fix_restores_each_example_exactly(example):
    """
    The inverse of a fix turns the fixed code back into the code it fixed.
    """
    before = EditablePythonSourceFile(path=example.before)
    applied = SourceFixer(checkers=(example.checker,)).fix_module(source_file=before)

    assert applied.inverse.apply(target=applied.result).result.code == before.read()


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example.identifier)
def test_fixed_code_breaks_the_rule_no_longer(example):
    """
    The checker reports nothing in an example's fixed code.
    """
    assert list(example.checker.violations(path=example.after)) == []


# %% what fixed code does

FIXES_CHANGE_PATHS = pytest.mark.skipif(
    sys.platform == "win32",
    reason="the fixes are there to write a Windows path differently",
)
"""
Skips a test where fixed code is meant to give another text than before.
"""


@FIXES_CHANGE_PATHS
@pytest.mark.parametrize(
    "program",
    [
        *(example.before for example in EXAMPLES),
        ProgramToFix.TEXT_FILES,
        ProgramToFix.FILE_URLS,
        ProgramToFix.UNPROVED_NAMES,
        ProgramToFix.OWN_MODULES,
    ],
    ids=lambda program: program.relative_to(DatasetLocation.DIRECTORY).as_posix(),
)
def test_a_fixed_program_does_what_it_did(program, tmp_path):
    """
    Where text is UTF-8 already, every fix together changes neither what a program
    prints nor the kind of error that ends it.
    """
    fixed_program = SourceFixer(checkers=FIXABLE_CHECKERS).fix_module(
        source_file=EditablePythonSourceFile(path=program)
    )
    before = ProgramRun.from_source(
        source=EditablePythonSourceFile(path=program).read(), directory=tmp_path
    )
    after = ProgramRun.from_source(source=fixed_program.result.code, directory=tmp_path)

    assert after == before


@FIXES_CHANGE_PATHS
@pytest.mark.parametrize(
    "program",
    [
        ProgramToFix.TEXT_FILES,
        ProgramToFix.FILE_URLS,
        ProgramToFix.UNPROVED_NAMES,
        ProgramToFix.OWN_MODULES,
    ],
)
def test_a_program_to_fix_runs_to_its_end(program, tmp_path):
    """
    A program that stopped early would show nothing of what comes after.
    """
    run = ProgramRun.from_source(
        source=EditablePythonSourceFile(path=program).read(), directory=tmp_path
    )
    assert run.error is None


# %% fixing that goes wrong


class UnchangingFix(CodeFix[Specification]):
    """
    A fix that puts each place's node back as it was.
    """

    @classproperty
    def behaviour(cls) -> BehaviourDeclaration:
        return BehaviourDeclaration(
            effect=BehaviourEffect.PRESERVED, explanation="The code is left as it is."
        )

    def replacement(self, *, specification: Specification) -> libcst.CSTNode:
        return specification.node


class PrintCallChecker(FixableChecker[Specification]):
    """
    Reports every call of :func:`print`, with a fix that leaves it in place.
    """

    @classproperty
    def fix(cls) -> CodeFix[Specification]:
        return UnchangingFix()

    @classproperty
    def violation_description(cls) -> str:
        return "calls print"

    def specifications_of_module(
        self, *, module: PositionedModule
    ) -> Iterator[Specification]:
        for node, location in module.positions.items():
            if isinstance(node, libcst.Call) and node.func.deep_equals(
                libcst.Name(print.__name__)
            ):
                yield Specification(location=location, node=node)


def test_a_fix_leaving_its_rule_broken_raises():
    """
    A round of fixes that removes no place stops with an error instead of repeating
    forever.
    """
    with pytest.raises(FixDoesNotConvergeError):
        SourceFixer(checkers=(PrintCallChecker(),)).fix_module(
            source_file=EditablePythonSourceFile(
                path=CodeModificationSnippet.PRINT_CALL
            )
        )


class InvalidCodeFix(UnchangingFix):
    """
    A fix that puts code that is not valid Python in each place.
    """

    def replacement(self, *, specification: Specification) -> libcst.CSTNode:
        return libcst.Name("if")


class InvalidlyFixedPrintCallChecker(PrintCallChecker):
    """
    Reports every call of :func:`print`, with a fix that breaks the module.
    """

    @classproperty
    def fix(cls) -> CodeFix[Specification]:
        return InvalidCodeFix()


def test_a_fix_whose_result_is_not_valid_python_raises():
    """
    Code that no longer parses is refused, so it is never written, and the error names
    the file.
    """
    path = CodeModificationSnippet.PRINT_CALL
    with pytest.raises(FixedCodeDoesNotCompileError) as refusal:
        SourceFixer(checkers=(InvalidlyFixedPrintCallChecker(),)).fix_module(
            source_file=EditablePythonSourceFile(path=path)
        )
    assert refusal.value.path == path


class MisplacedYieldFix(UnchangingFix):
    """
    A fix whose result has a syntax tree but cannot be compiled.
    """

    def replacement(self, *, specification: Specification) -> libcst.CSTNode:
        return libcst.Yield()


class MisplacedYieldChecker(PrintCallChecker):
    """
    Reports every call of :func:`print`, with a fix that yields outside a function.
    """

    @classproperty
    def fix(cls) -> CodeFix[Specification]:
        return MisplacedYieldFix()


def test_a_fix_whose_result_cannot_be_compiled_raises():
    """
    Code Python refuses to compile is not valid, though it parses.
    """
    with pytest.raises(FixedCodeDoesNotCompileError):
        SourceFixer(checkers=(MisplacedYieldChecker(),)).fix_module(
            source_file=EditablePythonSourceFile(
                path=CodeModificationSnippet.PRINT_CALL
            )
        )
