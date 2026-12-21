"""
Tests for :mod:`basstler.code_rules.parameter_shadowed_by_module_value`: finding
parameters a module value stands in for.
"""

from __future__ import annotations

from basstler.code_rules.parameter_shadowed_by_module_value import (
    ParameterShadowedByModuleValueChecker,
)

from basstler_testing.constants.paths import ParameterShadowedByModuleValueSnippet

from .marked_snippet import MarkedSnippet

# %% finding them


def test_every_parameter_beside_a_module_value_of_its_class_is_reported():
    snippet = MarkedSnippet(ParameterShadowedByModuleValueSnippet.SHADOWED_PARAMETERS)
    assert (
        sorted(snippet.reported_lines(ParameterShadowedByModuleValueChecker()))
        == snippet.marked_lines
    )


def test_values_of_another_concept_and_hidden_values_are_not_reported():
    snippet = MarkedSnippet(ParameterShadowedByModuleValueSnippet.SEPARATE_VALUES)
    assert snippet.reported_lines(ParameterShadowedByModuleValueChecker()) == []


def test_a_finding_shows_the_source_text_it_is_about():
    descriptions = [
        violation.description
        for violation in ParameterShadowedByModuleValueChecker().violations(
            ParameterShadowedByModuleValueSnippet.SHADOWED_PARAMETERS
        )
    ]
    assert any("`NUMBER`" in description for description in descriptions)
