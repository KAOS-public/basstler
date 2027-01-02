"""
Tests for :mod:`basstler.review_triage.rule_fixes`: a change proven mechanical by
recomputing a code rule's fix on the base.
"""

from __future__ import annotations

import pickle
from enum import Enum
from pathlib import PurePosixPath

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.code_rules import rules
from basstler.code_rules.rule import Section
from basstler.code_rules.rule_module import RuleModule
from basstler.code_rules.rules.project import PortabilityRules
from basstler.git.commit_range import FileVersions
from basstler.old_and_new import OldAndNew
from basstler.review_triage.comparison import (
    ChangeKind,
    FileNeedingReview,
    FileVerdict,
    JudgmentContext,
    MechanicalChange,
    MechanicalFile,
)
from basstler.review_triage.rule_fixes import RuleFixChange
from basstler.review_triage.triage import FileTriager
from basstler.text_file import TextFile

from basstler_testing.code_rules.fix_example import FixExample
from .samples import FileSample

# %% the changes judged


class ExpectedRuleFix(Enum):
    """
    The changes the fixes made in the samples are.
    """

    UTF_8 = RuleFixChange.from_rule(rule=PortabilityRules.READ_AND_WRITE_TEXT_AS_UTF_8)
    BASH = RuleFixChange.from_rule(rule=PortabilityRules.START_BASH_THROUGH_ITS_LOCATOR)
    POSIX_PATH = RuleFixChange.from_rule(
        rule=PortabilityRules.WRITE_PATHS_AS_POSIX_TEXT
    )
    FILE_URL = RuleFixChange.from_rule(
        rule=PortabilityRules.BUILD_FILE_URLS_WITH_AS_URI
    )
    TREE_REMOVAL = RuleFixChange.from_rule(
        rule=PortabilityRules.REMOVE_TREES_THROUGH_DIRECTORY_TREE
    )


def fix_examples() -> list[FixExample]:
    """
    :return: Every example of every rule's fix.
    """
    return [
        example
        for rule in RuleModule(module=rules).fixable_rules
        for example in FixExample.all_of(checker=rule.checker)
    ]


def rules_fixed_by(example: FixExample) -> frozenset[Section]:
    """
    :return: The rules the example's code breaking its rule breaks and its fixed code no
        longer does, as their checkers report them.
    """
    return frozenset(
        rule
        for rule in RuleModule(module=rules).fixable_rules
        if any(rule.checker.violations(path=example.before))
        and not any(rule.checker.violations(path=example.after))
    )


def triaged(change: FileVersions) -> FileVerdict:
    """
    :return: The verdict on *change* of a pull request that changes nothing else.
    """
    return FileTriager(context=JudgmentContext()).triage(change=change)


def example_change(example: FixExample) -> FileVersions:
    """
    :return: The change from the example's code breaking the rule to its fixed code.
    """
    return FileVersions(
        paths=OldAndNew.from_unchanged(side=PurePosixPath("sample.py")),
        texts=BaseAndHead(
            base=TextFile(path=example.before).read(),
            head=TextFile(path=example.after).read(),
        ),
    )


# %% every rule's fix


@pytest.mark.parametrize(
    "example", fix_examples(), ids=lambda example: example.identifier
)
def test_each_example_of_a_fix_is_mechanical_as_the_fixes_it_makes(
    example: FixExample,
):
    """
    Recomputing the fixes of the rules the example stops breaking on its code reproduces
    its fixed code, so the change is those fixes and nothing else.
    """
    change = example_change(example)
    assert triaged(change) == MechanicalFile(
        change=change,
        kinds=frozenset(
            RuleFixChange.from_rule(rule=rule) for rule in rules_fixed_by(example)
        ),
    )


@pytest.mark.parametrize(
    ("sample", "kinds"),
    [
        (
            FileSample.UTF_8_AND_TREE_REMOVAL_FIXES,
            {ExpectedRuleFix.TREE_REMOVAL.value, MechanicalChange.FORMATTING},
        ),
        (
            FileSample.BASH_AND_UTF_8_FIXES,
            {ExpectedRuleFix.BASH.value, MechanicalChange.IMPORTS},
        ),
        (
            FileSample.POSIX_PATH_AND_UTF_8_FIXES,
            {ExpectedRuleFix.POSIX_PATH.value, MechanicalChange.FORMATTING},
        ),
        (
            FileSample.BASH_POSIX_PATH_AND_UTF_8_FIXES,
            {
                ExpectedRuleFix.BASH.value,
                ExpectedRuleFix.POSIX_PATH.value,
                MechanicalChange.IMPORTS,
            },
        ),
        (
            FileSample.FILE_URI_AND_UTF_8_FIXES,
            {ExpectedRuleFix.FILE_URL.value, MechanicalChange.FORMATTING},
        ),
        (FileSample.UTF_8_FIX_REFORMATTED, {MechanicalChange.FORMATTING}),
    ],
)
def test_the_fixes_of_several_rules_laid_out_again_are_mechanical(
    sample: FileSample, kinds: set[ChangeKind]
):
    """
    A file carrying the UTF-8 fix and those of other rules is the fixes and nothing
    else, whether its imports were sorted or a formatter laid it out again.
    """
    change = sample.change()
    assert triaged(change) == MechanicalFile(
        change=change, kinds=frozenset({ExpectedRuleFix.UTF_8.value, *kinds})
    )


# %% what else the head may differ by


@pytest.mark.parametrize(
    "sample", [FileSample.UTF_8_FIX_AND_CODE_CHANGED, FileSample.UTF_8_FIX_PARTIAL]
)
def test_a_head_the_fix_does_not_reproduce_needs_review(sample: FileSample):
    """
    A head changing code beyond the fix, or fixing only some places of the rule, needs
    review.
    """
    change = sample.change()
    assert triaged(change) == FileNeedingReview(change=change)


# %% where the triage runs


def test_a_fix_is_recomputed_outside_a_project_that_depends_on_basstler(
    tmp_path, monkeypatch
):
    """
    The triage may run in any directory, so whether the fix's import of basstler is
    available is not read from the disk.
    """
    monkeypatch.chdir(tmp_path)
    change = FileSample.BASH_AND_UTF_8_FIXES.change()
    assert isinstance(triaged(change), MechanicalFile)


@pytest.mark.parametrize(
    "rule", RuleModule(module=rules).fixable_rules, ids=lambda rule: rule.name
)
def test_a_rule_fix_is_the_same_change_in_another_process(rule: Section):
    """
    Files are judged by several processes, which hand their verdicts over pickled.
    """
    change = RuleFixChange.from_rule(rule=rule)
    assert pickle.loads(pickle.dumps(change)) == change
