"""
The claims a plan's save changes or writes, and who the running session is, so a save
writes claims only in the saving session's name and changes no live claim another holder
holds.
"""

from __future__ import annotations

import socket
from dataclasses import dataclass
from datetime import datetime

from basstler.github.client import GitHubAttemptReader, GitHubPath
from basstler.github.pull_request_record import AccountField
from basstler.locations import ClaudeCodeVariable
from basstler.plan.claim_staleness import ClaimLife, ClaimStaleness
from basstler.plan.exceptions import (
    ClaimDatedAfterSave,
    ClaimHeldError,
    ClaimInAnotherName,
    ClaimNotCheckedError,
    ClaimOnReleasedItem,
    PlanValidationError,
)
from basstler.plan.model import ClaimHolder, ItemClaim, PlanItem, PlanManifest

# %% who the running session is


@dataclass(frozen=True)
class HolderReading:
    """
    Who the running session is as the holder of a claim, as far as it could be told.
    """

    holder: ClaimHolder | None
    """
    The session as a holder, ``None`` when it could not be told.
    """

    unread: str | None = None
    """
    Why it could not be told, ``None`` when it could.
    """


@dataclass(frozen=True, kw_only=True)
class RunningSession:
    """
    The session this process runs in: the GitHub account it works as, and where it runs.
    """

    client: GitHubAttemptReader
    """
    Asks GitHub which account the session works as.
    """

    session_or_machine: str
    """
    The Claude Code session, or the machine's name where no session is known.
    """

    @staticmethod
    def session_or_machine_from_environment() -> str:
        """
        :return: This process's Claude Code session, or the machine's name where it
            runs in none.
        """
        return ClaudeCodeVariable.SESSION_IDENTIFIER.read() or socket.gethostname()

    def holder_reading(self) -> HolderReading:
        """
        :return: The session as the holder of a claim; none when GitHub does not say
            which account it works as, or no claim can name where it runs.
        """
        if not ClaimHolder.session_or_machine_pattern.fullmatch(
            self.session_or_machine
        ):
            return HolderReading(
                None,
                f"{self.session_or_machine!r} is no session id, address or machine "
                "name a claim can hold",
            )
        account = self.client.attempt_get(str(GitHubPath.AUTHENTICATED_USER))
        if account.failure is not None:
            return HolderReading(
                None, f"GitHub did not say who this session is: {account.failure}"
            )
        return HolderReading(
            ClaimHolder(
                login=account.body[AccountField.LOGIN],
                session_or_machine=self.session_or_machine,
            )
        )

    def holder(self, item_identifiers: tuple[str, ...]) -> ClaimHolder:
        """
        :param item_identifiers: The items whose claims a save changes or writes, which
            the refusal names.
        :raises ClaimNotCheckedError: If who the session is cannot be told.
        :return: The session as the holder of a claim.
        """
        reading = self.holder_reading()
        if reading.holder is None:
            raise ClaimNotCheckedError(item_identifiers, reading.unread)
        return reading.holder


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

    def as_saved_by(
        self, saver: RunningSession, staleness: ClaimStaleness
    ) -> PlanManifest:
        """
        :param saver: The session saving; asked who it is only when a claim changes or
            is written.
        :param staleness: Checks another holder's claim the save changes.
        :raises ClaimHeldError: If the save changes a live claim another holder holds.
        :raises PlanValidationError: If the save writes a claim in another person's
            name, or one dated after the save.
        :raises ClaimNotCheckedError: If a claim changes or is written and who saves, or
            whether another holder's claim is stale, cannot be told.
        :return: The saved plan, each claim it writes held by the saving session and
            each stale claim it takes recorded as taken.
        """
        written = self.written
        if not self.changes and not written:
            return self.saved
        holder = saver.holder(self.changed_or_written_identifiers)
        taken = self.stale_claims_taken(holder, staleness)
        self.refuse_claims_in_another_name(holder)
        self.refuse_claims_dated_after(staleness.checked_at)
        return self.saved.with_claims_held_by(
            holder, {item.identifier for item in written}
        ).with_claims_taken(taken)

    @property
    def changed_or_written_identifiers(self) -> tuple[str, ...]:
        """
        The ids of the items whose claim the save changes or writes, each once.
        """
        return tuple(
            dict.fromkeys(
                [change.item_identifier for change in self.changes]
                + [item.identifier for item in self.written]
            )
        )

    def stale_claims_taken(
        self, holder: ClaimHolder, staleness: ClaimStaleness
    ) -> dict[str, ItemClaim]:
        """
        :param holder: Who saves.
        :param staleness: Checks another holder's claim the save changes.
        :raises ClaimHeldError: If the save changes a live claim another holder holds.
        :raises ClaimNotCheckedError: If whether another holder's claim is stale cannot
            be told.
        :return: Each stale claim of another holder the save puts a claim in place of,
            by the id of its item.
        """
        states = {
            change: staleness.state_of(
                self.held, self.held.item_named(change.item_identifier)
            )
            for change in self.changes
            if not change.held.holder.is_same_holder(holder)
        }
        live = tuple(
            change for change, state in states.items() if state.life is ClaimLife.LIVE
        )
        if live:
            raise ClaimHeldError(holder, live)
        unread = {
            change: state
            for change, state in states.items()
            if state.life is ClaimLife.NOT_CHECKED
        }
        if unread:
            raise ClaimNotCheckedError(
                tuple(change.item_identifier for change in unread),
                "; ".join(
                    f"{change.item_identifier!r}: {state.unread}"
                    for change, state in unread.items()
                ),
            )
        return {
            change.item_identifier: change.held
            for change in states
            if change.saved is not None
        }

    def refuse_claims_in_another_name(self, holder: ClaimHolder) -> None:
        """
        :param holder: Who saves.
        :raises PlanValidationError: If a claim the save writes names another person.
        """
        problems = [
            ClaimInAnotherName(item.identifier, item.claim.holder, holder)
            for item in self.written
            if not item.claim.holder.is_same_person(holder)
        ]
        if problems:
            raise PlanValidationError(problems)

    def refuse_claims_dated_after(self, saved_at: datetime) -> None:
        """
        :param saved_at: When the save runs.
        :raises PlanValidationError: If a claim the save writes was claimed or renewed
            after *saved_at*.
        """
        problems = [
            ClaimDatedAfterSave(item.identifier, item.claim, saved_at)
            for item in self.written
            if item.claim.renewed_at > saved_at
        ]
        if problems:
            raise PlanValidationError(problems)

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
