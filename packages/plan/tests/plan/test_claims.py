"""
Tests for :mod:`basstler.plan.claims`: the claims a save changes.
"""

from __future__ import annotations

import pytest

from basstler.plan.claims import ClaimChange, SavedClaims
from basstler.plan.model import ItemStatus, PlanManifest

from basstler_testing.manifest_builders import (
    ITEM_CLAIM,
    TAKEN_OVER_CLAIM,
    minimal_plan,
)
from basstler_testing.plan.claims import plan_claiming

# %% the claims a save changes


def test_a_save_leaving_every_claim_as_it_was_changes_none():
    held = plan_claiming(ITEM_CLAIM)

    assert SavedClaims(held=held, saved=held).changes == ()


def test_a_save_of_a_plan_the_notes_branch_does_not_hold_yet_changes_no_claim():
    saved = plan_claiming(ITEM_CLAIM)

    assert SavedClaims(held=PlanManifest({}), saved=saved).changes == ()


@pytest.mark.parametrize(
    ("saved", "saved_claim"),
    [
        (plan_claiming(TAKEN_OVER_CLAIM), TAKEN_OVER_CLAIM),
        (plan_claiming(None), None),
        (PlanManifest(minimal_plan(items=[])), None),
    ],
    ids=["claim taken", "claim removed", "item removed"],
)
def test_a_change_names_the_item_its_claim_and_the_claim_saved(
    saved: PlanManifest, saved_claim
):
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=saved)

    assert claims.changes == (ClaimChange("a", ITEM_CLAIM, saved_claim),)


# %% releasing a claim by the item's status


@pytest.mark.parametrize("status", [ItemStatus.NOT_STARTED, ItemStatus.DONE])
def test_an_item_set_back_to_not_started_or_done_releases_its_claim(
    status: ItemStatus,
):
    claimed = plan_claiming(ITEM_CLAIM, status=status.value)

    assert claimed.with_claims_released() == plan_claiming(None, status=status.value)


@pytest.mark.parametrize(
    "status", [ItemStatus.IN_PROGRESS, ItemStatus.BLOCKED, ItemStatus.DEFERRED]
)
def test_an_item_being_worked_on_keeps_its_claim(status: ItemStatus):
    claimed = plan_claiming(ITEM_CLAIM, status=status.value)

    assert claimed.with_claims_released() == claimed
