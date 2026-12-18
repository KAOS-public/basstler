"""
Tests for :mod:`basstler.plan.claim_report`: the claims session start lists.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta

from basstler.plan.claim_report import ClaimReport, ClaimReportLine
from basstler.plan.claim_staleness import ClaimLife, ClaimStaleness
from basstler.plan.model import ClaimHolder, ItemClaim, PlanManifest

from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.manifest_builders import (
    CLAIM_HOLDER,
    manifest_item,
    minimal_plan,
)
from basstler_testing.plan.claims import saving_as, saving_unknown

# %% a plan whose items are held, live, stale and not checked

CHECKED_AT = datetime(2026, 12, 18, 9, tzinfo=UTC)
"""
When session start lists the claims.
"""

ANOTHER_SESSION = ClaimHolder(login=CLAIM_HOLDER.login, session_or_machine="session_99")
"""
The person session start runs for, working in another session.
"""

ANOTHER_HOLDER = ClaimHolder(login="another-holder", session_or_machine="session_02")
"""
Someone other than the person session start runs for.
"""


def claim_renewed(holder: ClaimHolder, before_check: timedelta) -> ItemClaim:
    """
    :param holder: Who holds the claim.
    :param before_check: How long before :data:`CHECKED_AT` it was claimed and renewed.
    :return: The claim.
    """
    at = CHECKED_AT - before_check
    return ItemClaim(holder=holder, claimed_at=at, renewed_at=at)


HELD_PLAN = PlanManifest(
    minimal_plan(
        items=[
            manifest_item(
                "mine",
                claim=claim_renewed(CLAIM_HOLDER, timedelta(hours=1)).manifest_entry,
            ),
            manifest_item(
                "mine-elsewhere",
                claim=claim_renewed(ANOTHER_SESSION, timedelta(hours=1)).manifest_entry,
            ),
            manifest_item(
                "theirs",
                claim=claim_renewed(ANOTHER_HOLDER, timedelta(hours=1)).manifest_entry,
            ),
            manifest_item(
                "stale",
                branch=None,
                claim=claim_renewed(ANOTHER_HOLDER, timedelta(days=30)).manifest_entry,
            ),
            manifest_item(
                "unread",
                claim=claim_renewed(ANOTHER_HOLDER, timedelta(days=30)).manifest_entry,
            ),
            manifest_item("free"),
        ]
    )
)
"""
A plan of one item held by each kind of claim, and one item no one holds.
"""


def staleness() -> ClaimStaleness:
    """
    :return: A check at :data:`CHECKED_AT` that GitHub answers nothing for.
    """
    return ClaimStaleness(client=PathAnsweringClient(), checked_at=CHECKED_AT)


def identifiers(claimed_items) -> list[str]:
    """
    :return: The ids of *claimed_items*' items, in order.
    """
    return [claimed.item.identifier for claimed in claimed_items]


# %% the lists


def test_session_start_lists_the_items_this_session_holds():
    report = ClaimReport.of_plans([HELD_PLAN], saving_as(CLAIM_HOLDER), staleness())

    assert identifiers(report.lists[ClaimReportLine.YOURS_THIS_SESSION]) == ["mine"]


def test_session_start_lists_apart_the_items_this_person_holds_in_another_session():
    """
    A save from this session may not change them while they are live.
    """
    report = ClaimReport.of_plans([HELD_PLAN], saving_as(CLAIM_HOLDER), staleness())

    assert identifiers(report.lists[ClaimReportLine.YOURS_ANOTHER_SESSION]) == [
        "mine-elsewhere"
    ]


def test_session_start_lists_the_items_others_hold():
    report = ClaimReport.of_plans([HELD_PLAN], saving_as(CLAIM_HOLDER), staleness())

    assert identifiers(report.lists[ClaimReportLine.HELD_BY_OTHERS]) == ["theirs"]


def test_which_of_this_persons_items_are_this_sessions_follows_the_session():
    report = ClaimReport.of_plans([HELD_PLAN], saving_as(ANOTHER_SESSION), staleness())

    assert (
        identifiers(report.lists[ClaimReportLine.YOURS_THIS_SESSION]),
        identifiers(report.lists[ClaimReportLine.YOURS_ANOTHER_SESSION]),
    ) == (["mine-elsewhere"], ["mine"])


def test_this_persons_items_include_those_held_under_the_login_in_another_case():
    recased = dataclasses.replace(CLAIM_HOLDER, login=CLAIM_HOLDER.login.upper())
    report = ClaimReport.of_plans([HELD_PLAN], saving_as(recased), staleness())

    assert identifiers(report.lists[ClaimReportLine.YOURS_THIS_SESSION]) == ["mine"]


def test_session_start_lists_stale_claims_and_claims_it_could_not_check():
    report = ClaimReport.of_plans([HELD_PLAN], saving_as(CLAIM_HOLDER), staleness())

    assert [
        (claimed.item.identifier, claimed.state.life)
        for claimed in report.claimed_items
        if claimed.state.life is not ClaimLife.LIVE
    ] == [("stale", ClaimLife.STALE), ("unread", ClaimLife.NOT_CHECKED)]


def test_live_claims_are_not_told_apart_when_github_does_not_say_who_this_is():
    report = ClaimReport.of_plans(
        [HELD_PLAN], saving_unknown(CLAIM_HOLDER.session_or_machine), staleness()
    )

    assert (
        identifiers(report.lists[ClaimReportLine.YOURS_THIS_SESSION]),
        identifiers(report.lists[ClaimReportLine.HELD_BY_ANYONE]),
    ) == (
        [],
        ["mine", "mine-elsewhere", "theirs"],
    )


def test_no_one_is_asked_who_this_is_when_no_claim_is_live():
    free = PlanManifest(minimal_plan(items=[manifest_item("free")]))
    report = ClaimReport.of_plans(
        [free], saving_unknown(CLAIM_HOLDER.session_or_machine), staleness()
    )

    assert report.reader is None


# %% the line


def test_the_line_says_no_item_is_claimed_when_none_is():
    free = PlanManifest(minimal_plan(items=[manifest_item("free")]))
    report = ClaimReport.of_plans([free], saving_as(CLAIM_HOLDER), staleness())

    assert report.line == ClaimReportLine.NONE


def test_the_line_names_each_list_with_its_items():
    report = ClaimReport.of_plans([HELD_PLAN], saving_as(CLAIM_HOLDER), staleness())

    assert report.line == "; ".join(
        [
            ClaimReportLine.YOURS_THIS_SESSION.format(
                items=report.lists[ClaimReportLine.YOURS_THIS_SESSION][0].description
            ),
            ClaimReportLine.YOURS_ANOTHER_SESSION.format(
                items=report.lists[ClaimReportLine.YOURS_ANOTHER_SESSION][0].description
            ),
            ClaimReportLine.HELD_BY_OTHERS.format(
                items=report.lists[ClaimReportLine.HELD_BY_OTHERS][0].description
            ),
            ClaimReportLine.STALE.format(
                items=report.lists[ClaimReportLine.STALE][0].description
            ),
            ClaimReportLine.NOT_CHECKED.format(
                items=report.lists[ClaimReportLine.NOT_CHECKED][0].description
            ),
        ]
    )
