"""
Tests for learning a rule from corrections and applying it elsewhere.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from basstler.code_learning.checks import ExampleOutcome, FileChange, RepositoryRun
from basstler.code_learning.edits import CodeVersions
from basstler.code_learning.generalisation import LearnedRewrites
from basstler.code_learning.rewrites import Rewrite, RewriteRule
from basstler.code_learning.rule_file import RuleFile, RuleSource
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeLearningExample, RuleFixExampleFile


def versions(directory: Path) -> CodeVersions:
    """
    :return: The files of the example in *directory*.
    """
    return CodeVersions.from_paths(
        before=directory / RuleFixExampleFile.BEFORE,
        after=directory / RuleFixExampleFile.AFTER,
    )


def learned(*directories: Path) -> RewriteRule:
    """
    :return: The rule learned from the examples in *directories*.
    """
    return LearnedRewrites.from_examples(
        examples=[versions(directory) for directory in directories]
    ).rule


ALL_EXAMPLES = (
    CodeLearningExample.TWO_JOINED_PARTS,
    CodeLearningExample.THREE_JOINED_PARTS,
    CodeLearningExample.ADDED_KEYWORD,
    CodeLearningExample.WRAPPED_VALUE,
    CodeLearningExample.TEXT_IN_TWO_LINES,
    CodeLearningExample.UNPACKED_ITEMS,
)
"""
Every example, which one rule is learned from.
"""


# %% what a rule looks like


def test_what_a_correction_passes_on_becomes_a_hole():
    """
    One correction keeps what it calls and opens the values it passes on.
    """
    (rewrite,) = learned(CodeLearningExample.TWO_JOINED_PARTS).rewrites

    assert (rewrite.before, rewrite.after) == (
        "os.path.join(DIRECTORY, VALUE)",
        "Path(DIRECTORY, VALUE)",
    )


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("print(page, name)", "print(name)"),
        ("print(page)", "print(page, 1)"),
        ("print(page, name, sep=mark)", "print(name, page, page, sep=mark)"),
    ],
)
def test_a_call_gets_the_arguments_the_example_leaves_it(before, after):
    """
    Arguments the correction drops go and those it adds come.
    """
    versions = CodeVersions.from_sources(before=before, after=after)
    (rewrite,) = LearnedRewrites.from_examples(examples=[versions]).rule.rewrites

    assert rewrite.rewritten(source=before) == after


def test_a_value_both_unpacked_and_passed_whole_is_kept_as_written():
    """
    ``*names`` stands for any number of arguments, ``names`` for one: no hole is both.
    """
    versions = CodeVersions.from_sources(
        before="print(*names)", after="print([*names], names)"
    )
    (rewrite,) = LearnedRewrites.from_examples(examples=[versions]).rule.rewrites

    assert rewrite.rewritten(source="print(*names, sep=mark)") == (
        "print([*names], names, sep=mark)"
    )
    assert rewrite.rewritten(source="print(*others)") is None


def test_two_corrections_of_different_length_give_any_number_of_arguments():
    """
    Two and three joined parts come to one rewrite of any number of them.
    """
    (rewrite,) = learned(
        CodeLearningExample.TWO_JOINED_PARTS, CodeLearningExample.THREE_JOINED_PARTS
    ).rewrites

    assert (rewrite.before, rewrite.after) == (
        "os.path.join(*ARGUMENTS)",
        "Path(*ARGUMENTS)",
    )


def test_keywords_a_correction_does_not_touch_may_be_any():
    """
    A call that gains a keyword is found whatever other keywords it passes.
    """
    (rewrite,) = learned(CodeLearningExample.ADDED_KEYWORD).rewrites

    assert rewrite.after == "urllib.request.urlopen(VALUE, timeout=30, **OTHERS)"


def test_a_wrapped_value_is_found_by_the_code_around_it():
    """
    A value that gains a method call says nothing by itself, so the rule keeps the
    string it stands in.
    """
    (rewrite,) = learned(CodeLearningExample.WRAPPED_VALUE).rewrites

    assert rewrite.before == 'f"{PAGE} is missing"'
    assert rewrite.assumptions == ("PAGE has as_posix",)


# %% what a rule does


@pytest.mark.parametrize("directory", ALL_EXAMPLES, ids=lambda path: path.name)
def test_a_rule_makes_every_correction_it_was_learned_from(directory):
    """
    The rule of all examples turns each before into its after and leaves after alone.
    """
    outcome = ExampleOutcome.from_example(
        name=directory.name, rule=learned(*ALL_EXAMPLES), versions=versions(directory)
    )

    assert outcome.is_right


def test_a_rule_corrects_code_no_example_shows():
    """
    Nested, renamed and unpacked arguments are corrected; what cannot be decided stays.
    """
    change = FileChange.from_file(
        rule=learned(*ALL_EXAMPLES), path=CodeLearningExample.ELSEWHERE_BEFORE
    )

    assert change.after == TextFile(path=CodeLearningExample.ELSEWHERE_AFTER).read()
    assert {(place.code.split(" = ")[0], place.reason) for place in change.refused} == {
        ("commented", "a comment in it would be lost"),
        ("third", "it unpacks keywords that may pass timeout"),
        ("fourth", "it passes other arguments than the examples show"),
    }


def test_a_rule_refuses_a_file_where_a_name_it_needs_is_taken():
    """
    A module with a class of its own named like the import is listed, not changed.
    """
    change = FileChange.from_file(
        rule=learned(CodeLearningExample.TWO_JOINED_PARTS),
        path=CodeLearningExample.NAME_TAKEN,
    )

    assert change.after == change.before
    assert [place.reason for place in change.refused] == [
        "Path means something else in this file"
    ]


@pytest.mark.parametrize(
    ("value", "expected"),
    [("self.options", "send(self.options, self.options)"), ("next(items)", None)],
)
def test_code_that_does_something_is_never_written_twice(value, expected):
    """
    A hole the new code repeats takes a name, never a call.
    """
    rewrite = Rewrite(
        before="post(VALUE)", after="send(VALUE, VALUE)", holes=("VALUE",)
    )
    source = "def send(*values): ...\n{call}"

    assert rewrite.rewritten(source=source.format(call=f"post({value})")) == (
        source.format(call=expected) if expected else None
    )


# %% checking a repository


def test_code_over_several_lines_keeps_parentheses_when_its_call_goes():
    """
    A value that only the parentheses of the old call let go over several lines gets
    parentheses of its own.
    """
    rewrite = Rewrite(before="str(PAGE)", after="PAGE.as_posix()", holes=("PAGE",))

    result = rewrite.rewritten(source="address = str(\n    page\n    .parent\n)\n")

    assert ast.dump(ast.parse(result)) == ast.dump(
        ast.parse("address = page.parent.as_posix()")
    )


def test_a_name_the_new_code_leaves_undefined_is_a_problem(tmp_path):
    """
    A rule that forgets what its new code needs is told by the check.
    """
    path = tmp_path / "module.py"
    TextFile(path=path).write(text="value = str(1)\n")

    class ForgetfulRewrite(Rewrite):
        """
        A rewrite that does not notice the names it leaves undefined.
        """

        new_names = frozenset()

    rule = RewriteRule(
        rewrites=(ForgetfulRewrite(before="str(X)", after="text(X)", holes=("X",)),)
    )
    run = RepositoryRun.from_paths(rule=rule, paths=[path])

    assert run.problems() == [f"{path.as_posix()}: F821: Undefined name `text`"]


def test_an_import_of_something_that_is_not_there_is_a_problem(tmp_path):
    """
    A repository without the class the new code uses is told so.
    """
    path = tmp_path / "module.py"
    TextFile(path=path).write(text="value = str(page)\n")
    rewrite = Rewrite(
        before="str(PAGE)",
        after="Page.address(PAGE)",
        holes=("PAGE",),
        imports=("from pages import Page",),
    )
    run = RepositoryRun.from_paths(rule=RewriteRule(rewrites=(rewrite,)), paths=[path])

    assert run.problems() == [
        f"{path.as_posix()}: nothing provides `from pages import Page`"
    ]


def test_a_rule_written_to_a_file_reads_back_the_same(tmp_path):
    """
    The printed rule is the rule.
    """
    rule = learned(*ALL_EXAMPLES)
    path = tmp_path / "rule.py"
    TextFile(path=path).write(text=RuleSource(rule=rule, correction_count=4).text)

    assert RuleFile(path=path).load() == rule
