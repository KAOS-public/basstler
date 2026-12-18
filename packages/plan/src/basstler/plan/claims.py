"""
The claims a plan's save changes or writes.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.plan.exceptions import ClaimOnReleasedItem, PlanValidationError
from basstler.plan.model import ItemClaim, PlanItem, PlanManifest

# %% the claims a save changes


@dataclass(frozen=True)
class ClaimChange:
    """
    A claim the notes branch holds on an item, and the claim a save leaves on it.
    """

    item_identifier: str
    """
    The claimed item's id.
    """

    held: ItemClaim
    """
    The claim as the notes branch holds it.
    """

    saved: ItemClaim | None
    """
    The claim the save leaves, ``None`` when it leaves the item unclaimed or removes it.
    """

    @property
    def description(self) -> str:
        """
        The item and its holder, as a refusal names them.
        """
        return (
            f"{self.item_identifier!r}, held by {self.held.holder.description} since "
            f"{self.held.claimed_at.isoformat()}"
        )


@dataclass(frozen=True, kw_only=True)
class SavedClaims:
    """
    The claims a save changes, against the plan as the notes branch holds it.
    """

    held: PlanManifest
    """
    The plan as the notes branch holds it, empty when it holds none yet.
    """

    saved: PlanManifest
    """
    The plan as the save writes it.
    """

    @property
    def changes(self) -> tuple[ClaimChange, ...]:
        """
        Every claim the notes branch holds that the save changes, in the order the plan
        holds them.
        """
        saved_claims = {item.identifier: item.claim for item in self.saved.items}
        return tuple(
            ClaimChange(item.identifier, item.claim, saved_claims.get(item.identifier))
            for item in self.held.items
            if item.claim is not None
            and saved_claims.get(item.identifier) != item.claim
        )

    @property
    def written(self) -> tuple[PlanItem, ...]:
        """
        Every item of the saved plan whose claim the save adds or changes, in the order
        the plan holds them.
        """
        held_claims = {item.identifier: item.claim for item in self.held.items}
        return tuple(
            item
            for item in self.saved.items
            if item.claim is not None and item.claim != held_claims.get(item.identifier)
        )

    def refuse_claims_on_released_items(self) -> None:
        """
        :raises PlanValidationError: If the save adds or changes a claim on an item
            whose status releases it, which the save would otherwise drop unseen.
        """
        problems = [
            ClaimOnReleasedItem(item.identifier, item.status)
            for item in self.written
            if item.status.releases_claim
        ]
        if problems:
            raise PlanValidationError(problems)
