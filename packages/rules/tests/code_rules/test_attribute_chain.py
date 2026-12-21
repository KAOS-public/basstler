"""
Tests for :mod:`basstler.code_rules.attribute_chain`: finding chains that reach through
an input.
"""

from __future__ import annotations

from basstler.code_rules.attribute_chain import AttributeChainChecker

from basstler_testing.constants.paths import AttributeChainSnippet

from .marked_snippet import MarkedSnippet

# %% finding them


def test_every_chain_reaching_through_an_input_is_reported_once():
    snippet = MarkedSnippet(AttributeChainSnippet.REACHING_CHAINS)
    assert (
        sorted(snippet.reported_lines(AttributeChainChecker())) == snippet.marked_lines
    )


def test_short_chains_and_chains_from_no_input_are_not_reported():
    snippet = MarkedSnippet(AttributeChainSnippet.REACHABLE_VALUES)
    assert snippet.reported_lines(AttributeChainChecker()) == []


def test_a_finding_shows_the_source_text_it_is_about():
    descriptions = [
        violation.description
        for violation in AttributeChainChecker().violations(
            AttributeChainSnippet.REACHING_CHAINS
        )
    ]
    assert any(
        "`self.owner.address.street`" in description for description in descriptions
    )
