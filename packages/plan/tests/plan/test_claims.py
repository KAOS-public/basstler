"""
Tests for :mod:`basstler.plan.claims`: the claims a save changes, and that a save
changes no claim another holder holds.
"""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest

from basstler.plan.claims import ClaimChange, SavedClaims
from basstler.plan.exceptions import (
    ClaimDatedAfterSave,
    ClaimHeldError,
    ClaimInAnotherName,
    ClaimNotCheckedError,
    ClaimOnReleasedItem,
    PlanValidationError,
)
from basstler.plan.model import ClaimHolder, ItemStatus, PlanManifest

from basstler_testing.manifest_builders import (
    CLAIM_HOLDER,
    ITEM_CLAIM,
    TAKEN_OVER_CLAIM,
    minimal_plan,
)
from basstler_testing.plan.claims import (
    checked_once_stale,
    checked_unread,
    checked_while_live,
    plan_claiming,
    saving_as,
    saving_unknown,
)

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


# %% who may change a claim


def test_a_save_leaving_every_claim_as_it_was_asks_no_one_who_saves():
    held = plan_claiming(ITEM_CLAIM)

    recorded = SavedClaims(held=held, saved=held).as_saved_by(
        saving_unknown(CLAIM_HOLDER.session_or_machine), checked_while_live()
    )

    assert recorded == held


def test_the_holder_may_renew_its_own_claim():
    renewed = dataclasses.replace(
        ITEM_CLAIM, renewed_at=ITEM_CLAIM.renewed_at + timedelta(hours=1)
    )
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(renewed))

    assert claims.as_saved_by(
        saving_as(CLAIM_HOLDER), checked_while_live()
    ) == plan_claiming(renewed)


def test_the_holder_may_release_its_own_claim():
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(None))

    assert claims.as_saved_by(
        saving_as(CLAIM_HOLDER), checked_while_live()
    ) == plan_claiming(None)


# %% another holder's claim


@pytest.mark.parametrize(
    "saved",
    [
        plan_claiming(TAKEN_OVER_CLAIM),
        plan_claiming(None),
        PlanManifest(minimal_plan(items=[])),
    ],
    ids=["claim taken", "claim removed", "item removed"],
)
def test_a_save_changing_another_holders_claim_is_refused(saved: PlanManifest):
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=saved)

    with pytest.raises(ClaimHeldError) as error:
        claims.as_saved_by(saving_as(TAKEN_OVER_CLAIM.holder), checked_while_live())

    assert error.value.changes == claims.changes


def test_the_holders_login_in_another_session_is_another_holder():
    another_session = ClaimHolder(
        login=CLAIM_HOLDER.login, session_or_machine="session_99"
    )
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(None))

    with pytest.raises(ClaimHeldError):
        claims.as_saved_by(saving_as(another_session), checked_while_live())


def test_the_holders_login_in_another_case_is_the_same_holder():
    """
    GitHub compares logins without regard to case.
    """
    recased = dataclasses.replace(CLAIM_HOLDER, login=CLAIM_HOLDER.login.upper())
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(None))

    assert claims.as_saved_by(
        saving_as(recased), checked_while_live()
    ) == plan_claiming(None)


# %% the holder of a claim a save writes


@pytest.mark.parametrize(
    "written_holder",
    [
        ClaimHolder(
            login=CLAIM_HOLDER.login,
            session_or_machine=f"https://claude.ai/code/{CLAIM_HOLDER.session_or_machine}",
        ),
        dataclasses.replace(CLAIM_HOLDER, login=CLAIM_HOLDER.login.upper()),
    ],
    ids=["the session's address", "the login in another case"],
)
def test_a_claim_the_save_writes_is_held_by_the_saving_session(
    written_holder: ClaimHolder,
):
    written = dataclasses.replace(ITEM_CLAIM, holder=written_holder)
    claims = SavedClaims(held=plan_claiming(None), saved=plan_claiming(written))

    assert claims.as_saved_by(
        saving_as(CLAIM_HOLDER), checked_while_live()
    ) == plan_claiming(ITEM_CLAIM)


def test_a_claim_written_in_another_persons_name_is_refused():
    in_another_name = dataclasses.replace(ITEM_CLAIM, holder=TAKEN_OVER_CLAIM.holder)
    claims = SavedClaims(held=plan_claiming(None), saved=plan_claiming(in_another_name))

    with pytest.raises(PlanValidationError) as error:
        claims.as_saved_by(saving_as(CLAIM_HOLDER), checked_while_live())

    assert error.value.problems == [
        ClaimInAnotherName("a", TAKEN_OVER_CLAIM.holder, CLAIM_HOLDER)
    ]


def test_a_claim_written_when_github_does_not_say_who_saves_is_not_checked():
    claims = SavedClaims(held=plan_claiming(None), saved=plan_claiming(ITEM_CLAIM))

    with pytest.raises(ClaimNotCheckedError) as error:
        claims.as_saved_by(
            saving_unknown(CLAIM_HOLDER.session_or_machine), checked_while_live()
        )

    assert error.value.item_identifiers == ("a",)


# %% another holder's stale claim


def test_a_save_taking_a_stale_claim_records_the_claim_it_took():
    taking = dataclasses.replace(TAKEN_OVER_CLAIM, taken_from=None)
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(taking))

    recorded = claims.as_saved_by(
        saving_as(TAKEN_OVER_CLAIM.holder), checked_once_stale()
    )

    assert recorded == plan_claiming(TAKEN_OVER_CLAIM)


def test_a_takeover_records_the_claim_taken_whatever_the_session_wrote():
    misrecorded = dataclasses.replace(
        TAKEN_OVER_CLAIM,
        taken_from=dataclasses.replace(
            TAKEN_OVER_CLAIM.taken_from, holder=TAKEN_OVER_CLAIM.holder
        ),
    )
    claims = SavedClaims(
        held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(misrecorded)
    )

    recorded = claims.as_saved_by(
        saving_as(TAKEN_OVER_CLAIM.holder), checked_once_stale()
    )

    assert recorded == plan_claiming(TAKEN_OVER_CLAIM)


def test_a_takeover_written_in_another_persons_name_is_refused():
    third_person = ClaimHolder(login="third-person", session_or_machine="session_03")
    taking = dataclasses.replace(TAKEN_OVER_CLAIM, holder=third_person, taken_from=None)
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(taking))

    with pytest.raises(PlanValidationError) as error:
        claims.as_saved_by(saving_as(TAKEN_OVER_CLAIM.holder), checked_once_stale())

    assert error.value.problems == [
        ClaimInAnotherName("a", third_person, TAKEN_OVER_CLAIM.holder)
    ]


def test_a_save_may_release_a_stale_claim_of_another_holder():
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(None))

    recorded = claims.as_saved_by(
        saving_as(TAKEN_OVER_CLAIM.holder), checked_once_stale()
    )

    assert recorded == plan_claiming(None)


def test_a_claim_of_another_holder_github_cannot_check_is_not_taken():
    claims = SavedClaims(
        held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(TAKEN_OVER_CLAIM)
    )

    with pytest.raises(ClaimNotCheckedError) as error:
        claims.as_saved_by(saving_as(TAKEN_OVER_CLAIM.holder), checked_unread())

    assert error.value.item_identifiers == ("a",)


# %% claims dated after the save


def test_a_claim_the_save_writes_dated_after_the_save_is_refused():
    check = checked_while_live()
    future = dataclasses.replace(
        ITEM_CLAIM, renewed_at=check.checked_at + timedelta(days=365)
    )
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(future))

    with pytest.raises(PlanValidationError) as error:
        claims.as_saved_by(saving_as(CLAIM_HOLDER), check)

    assert error.value.problems == [ClaimDatedAfterSave("a", future, check.checked_at)]


# %% who saves, when it cannot be told


def test_a_claim_change_is_not_checked_when_github_does_not_say_who_saves():
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(None))

    with pytest.raises(ClaimNotCheckedError):
        claims.as_saved_by(
            saving_unknown(CLAIM_HOLDER.session_or_machine), checked_while_live()
        )


def test_a_claim_change_is_not_checked_from_a_machine_whose_name_no_claim_holds():
    saver = dataclasses.replace(
        saving_as(CLAIM_HOLDER), session_or_machine="a machine\nnamed oddly"
    )
    claims = SavedClaims(held=plan_claiming(ITEM_CLAIM), saved=plan_claiming(None))

    with pytest.raises(ClaimNotCheckedError):
        claims.as_saved_by(saver, checked_while_live())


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
