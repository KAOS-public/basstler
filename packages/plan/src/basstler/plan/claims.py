"""
The claims a plan's save changes or writes, and who is saving, so a save writes claims
only in the saving session's name and changes no claim another holder holds.
"""

from __future__ import annotations

import socket
from dataclasses import dataclass

from basstler.github.client import GitHubAttemptReader, GitHubPath, GitHubRestClient
from basstler.github.pull_request_record import AccountField
from basstler.locations import ClaudeCodeVariable
from basstler.plan.exceptions import (
    ClaimHeldError,
    ClaimInAnotherName,
    ClaimNotCheckedError,
    ClaimOnReleasedItem,
    PlanValidationError,
)
from basstler.plan.model import ClaimHolder, ItemClaim, PlanItem, PlanManifest

# %% who is saving


@dataclass(frozen=True, kw_only=True)
class SavingSession:
    """
    The session saving a plan: the GitHub account it works as, and where it runs.
    """

    client: GitHubAttemptReader
    """
    Asks GitHub which account the session works as.
    """

    session_or_machine: str
    """
    The Claude Code session saving, or the machine's name where no session is known.
    """

    @classmethod
    def from_environment(cls) -> SavingSession:
        """
        :return: This process's session, reading GitHub with the credential it finds.
        """
        return cls(
            client=GitHubRestClient(),
            session_or_machine=ClaudeCodeVariable.SESSION_IDENTIFIER.read()
            or socket.gethostname(),
        )

    def holder(self, item_identifiers: tuple[str, ...]) -> ClaimHolder:
        """
        :param item_identifiers: The items whose claims the save changes or writes,
            which the refusal names.
        :raises ClaimNotCheckedError: If GitHub does not say which account the session
            works as, or no claim can name where it runs.
        :return: The session as the holder of a claim.
        """
        if not ClaimHolder.session_or_machine_pattern.fullmatch(
            self.session_or_machine
        ):
            raise ClaimNotCheckedError(
                item_identifiers,
                f"{self.session_or_machine!r} is no session id, address or machine "
                "name a claim can hold",
            )
        account = self.client.attempt_get(str(GitHubPath.AUTHENTICATED_USER))
        if account.failure is not None:
            raise ClaimNotCheckedError(
                item_identifiers, f"GitHub did not say who is saving: {account.failure}"
            )
        return ClaimHolder(
            login=account.body[AccountField.LOGIN],
            session_or_machine=self.session_or_machine,
        )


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

    def as_saved_by(self, saver: SavingSession) -> PlanManifest:
        """
        :param saver: The session saving; asked who it is only when a claim changes or
            is written.
        :raises ClaimHeldError: If the save changes a claim another holder holds.
        :raises PlanValidationError: If the save writes a claim in another person's
            name.
        :raises ClaimNotCheckedError: If a claim changes or is written and who saves
            cannot be told.
        :return: The saved plan, each claim it writes held by the saving session.
        """
        changes = self.changes
        written = self.written
        if not changes and not written:
            return self.saved
        holder = saver.holder(
            tuple(
                dict.fromkeys(
                    [change.item_identifier for change in changes]
                    + [item.identifier for item in written]
                )
            )
        )
        changed_by_another = tuple(
            change
            for change in changes
            if not change.held.holder.is_same_holder(holder)
        )
        if changed_by_another:
            raise ClaimHeldError(holder, changed_by_another)
        in_another_name = [
            ClaimInAnotherName(item.identifier, item.claim.holder, holder)
            for item in written
            if not item.claim.holder.is_same_person(holder)
        ]
        if in_another_name:
            raise PlanValidationError(in_another_name)
        return self.saved.with_claims_held_by(
            holder, {item.identifier for item in written}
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
