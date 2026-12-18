"""
The claims a plan's save changes, and who is saving, so a save changes no claim another
holder holds.
"""

from __future__ import annotations

import socket
from dataclasses import dataclass

from basstler.github.client import GitHubAttemptReader, GitHubPath, GitHubRestClient
from basstler.github.pull_request_record import AccountField
from basstler.locations import ClaudeCodeVariable
from basstler.plan.exceptions import ClaimHeldError, ClaimNotCheckedError
from basstler.plan.model import ClaimHolder, ItemClaim, PlanManifest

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

    def holder(self, changes: tuple[ClaimChange, ...]) -> ClaimHolder:
        """
        :param changes: The claims the save changes, which the refusal names.
        :raises ClaimNotCheckedError: If GitHub does not say which account the session
            works as, or no claim can name where it runs.
        :return: The session as the holder of a claim.
        """
        if not ClaimHolder.session_or_machine_pattern.fullmatch(
            self.session_or_machine
        ):
            raise ClaimNotCheckedError(
                changes,
                f"{self.session_or_machine!r} is no session id, address or machine "
                "name a claim can hold",
            )
        account = self.client.attempt_get(str(GitHubPath.AUTHENTICATED_USER))
        if account.failure is not None:
            raise ClaimNotCheckedError(
                changes, f"GitHub did not say who is saving: {account.failure}"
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

    def refuse_changes_by_another(self, saver: SavingSession) -> None:
        """
        :param saver: The session saving; asked who it is only when a claim changes.
        :raises ClaimHeldError: If the save changes a claim another holder holds.
        :raises ClaimNotCheckedError: If a claim changes and who saves cannot be told.
        """
        changes = self.changes
        if not changes:
            return
        holder = saver.holder(changes)
        changed_by_another = tuple(
            change for change in changes if change.held.holder != holder
        )
        if changed_by_another:
            raise ClaimHeldError(holder, changed_by_another)
