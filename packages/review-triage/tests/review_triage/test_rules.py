"""
Choosing which rules a triage applies: the project's settings and the options.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from basstler.review_triage.command_line import TriagePublication
from basstler.review_triage.declaration import TriageDeclaration
from basstler.review_triage.rules import (
    ReviewTriageSettings,
    RuleSelection,
    TriageRule,
)

from .samples import ReviewTriageDataset

# %% the settings of a checkout


@pytest.fixture
def module_documentation() -> frozenset[TriageRule]:
    """
    :return: The module documentation rule, as a set.
    """
    return frozenset({TriageRule.MODULE_DOCUMENTATION})


@pytest.fixture
def docstrings_added_or_removed() -> frozenset[TriageRule]:
    """
    :return: A rule off by default, as a set.
    """
    return frozenset({TriageRule.DOCSTRINGS_ADDED_OR_REMOVED})


def test_a_project_selects_rules_in_its_pyproject(
    module_documentation: frozenset[TriageRule],
):
    """
    The rules a project's ``pyproject.toml`` selects are read from its checkout.
    """
    settings = ReviewTriageSettings.from_checkout(
        root=ReviewTriageDataset.RULE_SETTINGS / "selecting"
    )
    assert settings.selection == RuleSelection(select=module_documentation)


def test_a_project_without_settings_selects_no_rule():
    """
    A ``pyproject.toml`` without the settings table chooses no rule.
    """
    settings = ReviewTriageSettings.from_checkout(
        root=ReviewTriageDataset.RULE_SETTINGS / "without-table"
    )
    assert settings.selection == RuleSelection()


def test_a_checkout_without_a_pyproject_selects_no_rule(tmp_path):
    """
    A checkout holding no ``pyproject.toml`` chooses no rule.
    """
    assert (
        ReviewTriageSettings.from_checkout(root=tmp_path).selection == RuleSelection()
    )


def test_an_unknown_rule_in_the_settings_is_refused():
    """
    A rule that does not exist is an error, never silently ignored.
    """
    with pytest.raises(ValidationError):
        ReviewTriageSettings.from_checkout(
            root=ReviewTriageDataset.RULE_SETTINGS / "unknown-rule"
        )


# %% combining the project's choice with the options


def test_the_default_rules_are_on_when_nothing_chooses():
    """
    With no choice made by the project or the options, the default rules are on.
    """
    assert RuleSelection().applied_to(base=RuleSelection()) == TriageRule.on_by_default


def test_a_project_ignores_a_default_rule():
    """
    A project ignoring a default rule turns it off.
    """
    project = RuleSelection(ignore=TriageRule.on_by_default)
    assert RuleSelection().applied_to(base=project) == frozenset()


def test_an_option_selects_a_rule_the_project_does_not(
    docstrings_added_or_removed: frozenset[TriageRule],
):
    """
    Selecting a rule on the command line enables it.
    """
    options = RuleSelection(select=docstrings_added_or_removed)
    assert (
        options.applied_to(base=RuleSelection())
        == TriageRule.on_by_default | docstrings_added_or_removed
    )


def test_an_option_ignores_a_rule_the_project_selects(
    docstrings_added_or_removed: frozenset[TriageRule],
):
    """
    Ignoring a rule on the command line disables it, outranking the project.
    """
    project = RuleSelection(select=docstrings_added_or_removed)
    options = RuleSelection(ignore=docstrings_added_or_removed)
    assert options.applied_to(base=project) == TriageRule.on_by_default


def test_a_rule_the_project_both_selects_and_ignores_is_off(
    docstrings_added_or_removed: frozenset[TriageRule],
):
    """
    A project's own ignore outranks its select.
    """
    project = RuleSelection(
        select=docstrings_added_or_removed, ignore=docstrings_added_or_removed
    )
    assert RuleSelection().applied_to(base=project) == TriageRule.on_by_default


# %% the options


def test_the_options_choose_the_rules_of_a_publication(
    module_documentation: frozenset[TriageRule],
):
    """
    The selected and ignored rules of the command line reach the publication.
    """
    publication = TriagePublication.from_arguments(
        pull_request=7,
        repository=None,
        declaration=TriageDeclaration(),
        since=None,
        last=None,
        select_rules=(TriageRule.MODULE_DOCUMENTATION,),
        ignore_rules=(),
    )
    assert publication.rule_options == RuleSelection(select=module_documentation)
