"""
What a save says of sentences only a field lets a program act on.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from basstler.plan.model import ManifestKey, PlanManifest
from basstler.plan.plan_check.field_advice import FieldAdvice, FieldAdvisor

# %% a save


def advice(
    *, before: list[dict[str, Any]], after: list[dict[str, Any]]
) -> tuple[FieldAdvice, ...]:
    """
    :param before: The items of a plan as a session read them, without their ids.
    :param after: The items as it wrote them.
    :return: What its save says on 1 June 2030.
    """
    read, written = (
        PlanManifest(
            content={
                "id": "counter",
                "items": [
                    {"id": f"item-{number}", **item}
                    for number, item in enumerate(items)
                ],
            }
        )
        for items in (before, after)
    )
    return FieldAdvisor(
        read=read, written=written, moment=datetime(2030, 6, 1, tzinfo=UTC)
    ).advice


def test_a_new_sentence_a_field_can_hold_is_named_with_the_field():
    """
    Any other is the person's own business.
    """
    expected = {
        "Starts after #7 merges.": ManifestKey.WAITS_FOR,
        "Waits for cook/bakery#7.": ManifestKey.WAITS_FOR,
        "Folded into dough-mixer.": ManifestKey.FOLDED_INTO,
        "Absorbed by #7.": ManifestKey.FOLDED_INTO,
        "Serve by 13 Nov.": ManifestKey.DUE,
        "Agreed on 13 May.": None,
        "As #7 shows, bake.": None,
        "Waits for the owner.": None,
        "Scones were folded into it.": None,
    }

    found = {
        each.sentence: each.manifest_key
        for each in advice(before=[], after=[{"notes": text} for text in expected])
    }

    assert {sentence: found.get(sentence) for sentence in expected} == expected


def test_a_sentence_that_was_there_or_has_its_field_is_not_named():
    """
    A save warns only of what it adds, wherever in the plan the sentence stood.
    """
    before = [{"notes": "Bake. Starts after #7 merges."}, {}]
    after = [
        {},
        {"notes": "Starts after #7 merges."},
        {"notes": "Starts after #8 merges.", "waits_for": ["#8"]},
        {"notes": "Folded into rolls.", "folded_into": "counter/rolls"},
        {"notes": "Serve by 13 Nov.", "due": "2030-11-13"},
    ]

    assert advice(before=before, after=after) == ()


def test_a_blocker_is_read_as_notes_are():
    """
    What an item says blocks it is a wait whatever its words.
    """
    (found,) = advice(before=[{}], after=[{"blockers": ["#7 has not landed"]}])

    assert found.manifest_key is ManifestKey.WAITS_FOR
    assert found.text == (
        'item-0 says "#7 has not landed": in its field `waits_for` a program ends or '
        "asks about it by itself"
    )
