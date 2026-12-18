"""
Plans whose items are claimed, and the sessions that save them, for the tests of what a
save does with claims.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from basstler.github.client import GitHubPath
from basstler.github.pull_request_record import AccountField
from basstler.plan.claim_staleness import ClaimStaleness
from basstler.plan.claims import RunningSession
from basstler.plan.model import ClaimHolder, ItemClaim, PlanManifest

from ..github.path_answering_client import PathAnsweringClient
from ..manifest_builders import ITEM_CLAIM, manifest_item, minimal_plan

# %% claimed plans and the sessions saving them


def plan_claiming(claim: ItemClaim | None, **item_overrides: Any) -> PlanManifest:
    """
    :param claim: The claim on the plan's one item, ``None`` for none.
    :param item_overrides: Further keys of the item, as :func:`manifest_item` takes
        them.
    :return: A plan of one item, ``a``, holding *claim*.
    """
    entry = None if claim is None else claim.manifest_entry
    return PlanManifest(
        minimal_plan(items=[manifest_item("a", claim=entry, **item_overrides)])
    )


def saving_as(holder: ClaimHolder) -> RunningSession:
    """
    :param holder: Who saves.
    :return: A session GitHub says *holder* is signed in to.
    """
    return RunningSession(
        client=PathAnsweringClient(
            answers={
                str(GitHubPath.AUTHENTICATED_USER): {AccountField.LOGIN: holder.login}
            }
        ),
        session_or_machine=holder.session_or_machine,
    )


def saving_unknown(session_or_machine: str) -> RunningSession:
    """
    :param session_or_machine: The session or machine saving.
    :return: A session GitHub does not say who is signed in to.
    """
    return RunningSession(
        client=PathAnsweringClient(), session_or_machine=session_or_machine
    )


def checked_while_live() -> ClaimStaleness:
    """
    :return: A check an hour after :data:`ITEM_CLAIM` was renewed, finding it live.
    """
    return ClaimStaleness(
        client=PathAnsweringClient(),
        checked_at=ITEM_CLAIM.renewed_at + timedelta(hours=1),
    )


def checked_once_stale() -> ClaimStaleness:
    """
    :return: A check a month after :data:`ITEM_CLAIM` was renewed, on a repository
        GitHub reads but which holds no branch of the claimed item, finding it stale.
    """
    repository = plan_claiming(None).default_repository
    return ClaimStaleness(
        client=PathAnsweringClient(answers={repository.api_path: {}}),
        checked_at=ITEM_CLAIM.renewed_at + timedelta(days=30),
    )


def checked_unread() -> ClaimStaleness:
    """
    :return: A check a month after :data:`ITEM_CLAIM` was renewed, which GitHub does
        not answer, leaving it not checked.
    """
    return ClaimStaleness(
        client=PathAnsweringClient(),
        checked_at=ITEM_CLAIM.renewed_at + timedelta(days=30),
    )
