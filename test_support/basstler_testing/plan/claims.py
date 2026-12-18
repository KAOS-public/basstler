"""
Plans whose items are claimed, for the tests of what a save does with claims.
"""

from __future__ import annotations

from typing import Any

from basstler.plan.model import ItemClaim, PlanManifest

from ..manifest_builders import manifest_item, minimal_plan

# %% claimed plans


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
