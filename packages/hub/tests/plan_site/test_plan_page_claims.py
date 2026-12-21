"""
Tests for :mod:`basstler.plan_site.plan_page`: who holds each item, on its card.
"""

from __future__ import annotations

from basstler.plan.model import ItemStatus
from basstler.plan.structure import Item
from basstler.plan_site.chip_tone import ChipTone

from basstler_testing.manifest_builders import ITEM_CLAIM, manifest_item

from .plan_page_builders import renderer_with_cards

# %% the claim chip


def claimed_card_html() -> str:
    """
    :return: The page of a plan whose one item :data:`ITEM_CLAIM` holds.
    """
    claimed = Item.from_mapping(
        manifest_item(
            "a",
            status=ItemStatus.IN_PROGRESS.value,
            claim=ITEM_CLAIM.manifest_entry,
        )
    )
    return renderer_with_cards([claimed]).render().html


def test_a_card_shows_who_holds_its_item_and_since_when():
    chip = (
        f'<span class="chip {ChipTone.IDLE}" '
        f'title="{ITEM_CLAIM.holder.session_or_machine}">{ITEM_CLAIM.label}</span>'
    )

    assert chip in claimed_card_html()


def test_a_card_of_an_item_no_one_holds_shows_no_holder():
    unclaimed = Item.from_mapping(manifest_item("a"))

    page = renderer_with_cards([unclaimed]).render().html

    assert ITEM_CLAIM.label not in page
