"""
Tests for :mod:`basstler.plan.claims`: the claims a save changes.
"""

from __future__ import annotations

import pytest

from basstler.plan.claims import ClaimChange, SavedClaims
from basstler.plan.exceptions import ClaimOnReleasedItem, PlanValidationError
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


# %% the claims a save writes


def test_the_claims_a_save_writes_are_those_it_adds_or_changes():
    claims = SavedClaims(
        held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(TAKEN_OVER_CLAIM)
    )

    assert claims.written == tuple(plan_claiming(TAKEN_OVER_CLAIM).items)


def test_a_claim_the_save_leaves_as_it_was_is_not_written():
    held = plan_claiming(ITEM_CLAIM)

    assert SavedClaims(held=held, saved=held).written == ()


RELEASING_STATUSES = [status for status in ItemStatus if status.releases_claim]
"""
The statuses whose item holds no claim.
"""


@pytest.mark.parametrize("status", RELEASING_STATUSES)
def test_a_claim_added_to_an_item_whose_status_releases_it_is_refused(
    status: ItemStatus,
):
    claims = SavedClaims(
        held=plan_claiming(None, status=status.value),
        saved=plan_claiming(ITEM_CLAIM, status=status.value),
    )

    with pytest.raises(PlanValidationError) as error:
        claims.refuse_claims_on_released_items()

    assert error.value.problems == [ClaimOnReleasedItem("a", status)]


@pytest.mark.parametrize("status", RELEASING_STATUSES)
def test_a_held_claim_left_on_an_item_set_to_a_releasing_status_is_released(
    status: ItemStatus,
):
    claims = SavedClaims(
        held=plan_claiming(ITEM_CLAIM, status=ItemStatus.IN_PROGRESS.value),
        saved=plan_claiming(ITEM_CLAIM, status=status.value),
    )

    claims.refuse_claims_on_released_items()  # must not raise


# %% releasing a claim by the item's status


def test_only_a_done_item_releases_its_claim():
    """
    A claim on an item not started is kept, so an item can be claimed ahead of its work.
    """
    assert [status for status in ItemStatus if status.releases_claim] == [
        ItemStatus.DONE
    ]


def test_an_item_set_done_releases_its_claim():
    claimed = plan_claiming(ITEM_CLAIM, status=ItemStatus.DONE.value)

    assert claimed.with_claims_released() == plan_claiming(
        None, status=ItemStatus.DONE.value
    )


@pytest.mark.parametrize(
    "status", [status for status in ItemStatus if not status.releases_claim]
)
def test_an_item_not_done_keeps_its_claim(status: ItemStatus):
    claimed = plan_claiming(ITEM_CLAIM, status=status.value)

    assert claimed.with_claims_released() == claimed
