"""
Covers how a description is taken apart, and how alike two texts are found to be.
"""

from __future__ import annotations

import pytest

from basstler.plan.collision_forecast.wording import WordRarity, Wording, overlap


@pytest.mark.parametrize(
    ("text", "code_names"),
    [
        ("Rename PlanItem soon", {"PlanItem"}),
        ("Change plan/model.py.", {"plan/model.py"}),
        ("Speed up `plan` pages", {"plan"}),
        ("Run save-plan first", {"save-plan"}),
        ("Speed up the plan pages", set()),
    ],
)
def test_only_names_written_like_code_are_code_names(text, code_names):
    """
    A plain word counts as a name only when it is quoted as code.
    """
    assert Wording(text=text).code_names == code_names


def test_a_name_counts_as_the_words_it_joins():
    """
    Names in either style are taken apart into their words.
    """
    assert Wording(text="PlanItem in plan_model.py").words == {
        "plan": 2,
        "item": 1,
        "model": 1,
    }


def test_a_text_is_most_like_the_one_sharing_its_rare_words():
    """
    A word every text holds makes none of them alike.
    """
    rarity = WordRarity(
        (
            Wording(text="plan page theme"),
            Wording(text="plan handover export"),
            Wording(text="plan save conflict"),
        )
    )

    similarities = rarity.similarities(wording=Wording(text="plan theme colours"))

    assert similarities.index(max(similarities)) == 0
    assert similarities[1:] == [0.0, 0.0]


def test_a_text_without_known_rare_words_is_like_none():
    """
    No word that says anything means no likeness, not an error.
    """
    rarity = WordRarity((Wording(text="plan"), Wording(text="plan")))

    assert rarity.similarities(wording=Wording(text="plan")) == [0.0, 0.0]


def test_overlap_sums_the_products_of_shared_keys():
    """
    Keys only one side holds add nothing.
    """
    assert overlap(first={"a": 0.5, "b": 1.0}, second={"a": 0.5, "c": 1.0}) == 0.25
