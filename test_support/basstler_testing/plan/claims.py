"""
Plans whose items are claimed, and the sessions that save them, for the tests of what a
save does with claims.
"""

from __future__ import annotations

from typing import Any

from basstler.github.client import GitHubPath
from basstler.github.pull_request_record import AccountField
from basstler.plan.claims import SavingSession
from basstler.plan.model import ClaimHolder, ItemClaim, PlanManifest

from ..github.path_answering_client import PathAnsweringClient
from ..manifest_builders import manifest_item, minimal_plan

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


def saving_as(holder: ClaimHolder) -> SavingSession:
    """
    :param holder: Who saves.
    :return: A session GitHub says *holder* is signed in to.
    """
    return SavingSession(
        client=PathAnsweringClient(
            answers={
                str(GitHubPath.AUTHENTICATED_USER): {AccountField.LOGIN: holder.login}
            }
        ),
        session_or_machine=holder.session_or_machine,
    )


def saving_unknown(session_or_machine: str) -> SavingSession:
    """
    :param session_or_machine: The session or machine saving.
    :return: A session GitHub does not say who is signed in to.
    """
    return SavingSession(
        client=PathAnsweringClient(), session_or_machine=session_or_machine
    )
