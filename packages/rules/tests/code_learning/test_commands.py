"""
Tests for the commands that learn a rule and show its places.
"""

from __future__ import annotations

import shutil

import pytest

from basstler.code_learning.checks import RepositoryRun
from basstler.code_learning.edits import CodeVersions
from basstler.code_learning.exceptions import (
    NothingLearnedError,
    UnpairedExampleError,
)
from basstler.code_learning.generalisation import LearnedRewrites
from basstler.code_learning.page import RulePlacesPage
from basstler.code_learning.rule_file import RuleFile, RuleSource
from basstler.code_rules.command_line import (
    CodeRulesExitCode,
    learn,
    show_rule_places,
)
from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeLearningExample, RuleFixExampleFile

BEFORE = CodeLearningExample.ADDED_KEYWORD / RuleFixExampleFile.BEFORE
"""
A call before its correction.
"""

AFTER = CodeLearningExample.ADDED_KEYWORD / RuleFixExampleFile.AFTER
"""
The call after it.
"""


@pytest.fixture
def rule_source():
    """
    :return: The text of the rule the example gives.
    """
    versions = CodeVersions.from_paths(before=BEFORE, after=AFTER)
    learned = LearnedRewrites.from_examples(examples=[versions])
    return RuleSource(rule=learned.rule, correction_count=1).text


@pytest.fixture
def repository(tmp_path, monkeypatch):
    """
    :return: A git repository holding the example as it was before, the current
        directory.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Tester")
    git.run("config", "user.email", "tester@example.com")
    shutil.copy(BEFORE, tmp_path / "module.py")
    git.run("add", "module.py")
    git.run("commit", "--quiet", "-m", "Add")
    monkeypatch.chdir(tmp_path)
    return git


# %% learning


def test_learning_prints_the_rule(rule_source, caplog):
    """
    A file before and the same file after give the rule as code.
    """
    assert learn(BEFORE, AFTER) == CodeRulesExitCode.SUCCESS

    assert rule_source in caplog.messages


def test_learning_from_a_commit_gives_the_rule_of_its_files(
    repository, rule_source, caplog
):
    """
    A commit that made the correction is an example like the two files.
    """
    shutil.copy(AFTER, repository.working_directory / "module.py")
    repository.run("commit", "--quiet", "--all", "-m", "Correct")

    learn(commit="HEAD")

    assert rule_source in caplog.messages


def test_a_file_without_its_after_is_refused():
    """
    One file alone shows no correction.
    """
    with pytest.raises(UnpairedExampleError):
        learn(BEFORE)


def test_two_equal_files_teach_nothing():
    """
    A file that was not changed gives no rule.
    """
    with pytest.raises(NothingLearnedError):
        learn(BEFORE, BEFORE)


# %% showing the places


def test_places_are_shown_and_left_as_they_are(repository, rule_source):
    """
    Without being told to, the command changes no file it looks in.
    """
    directory = repository.working_directory
    TextFile(path=directory / "rule.py").write(text=rule_source)

    exit_code = show_rule_places(directory / "rule.py", page=directory / "page.html")

    assert exit_code == CodeRulesExitCode.SUCCESS
    assert (directory / "page.html").exists()
    assert TextFile(path=directory / "module.py").read() == TextFile(path=BEFORE).read()


def test_places_are_changed_on_request(repository, rule_source):
    """
    The files git tracks get the correction the example shows.
    """
    directory = repository.working_directory
    TextFile(path=directory / "rule.py").write(text=rule_source)

    show_rule_places(directory / "rule.py", page=directory / "page.html", apply=True)

    assert TextFile(path=directory / "module.py").read() == TextFile(path=AFTER).read()


def test_places_that_look_alike_stand_together_the_rarest_first(tmp_path, rule_source):
    """
    One call with a name among many with a text is a group of its own, before theirs.
    """
    TextFile(path=tmp_path / "rule.py").write(text=rule_source)
    calls = [f"urllib.request.urlopen('address {number}')" for number in range(20)]
    TextFile(path=tmp_path / "module.py").write(
        text="\n".join(
            ["import urllib.request", *calls, "urllib.request.urlopen(address)"]
        )
    )
    page = RulePlacesPage(
        title="Places",
        rule_source=rule_source,
        run=RepositoryRun.from_paths(
            rule=RuleFile(path=tmp_path / "rule.py").load(),
            paths=[tmp_path / "module.py"],
        ),
    )

    assert [
        (group.outline, len(group.places), group.is_rare) for group in page.groups
    ] == [("_.request.urlopen(_)", 1, True), ('_.request.urlopen("_")', 20, False)]
