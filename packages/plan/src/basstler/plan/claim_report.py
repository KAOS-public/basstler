"""
List the claims on every plan of the fetched notes branch: the items this session holds,
the items this person holds from another session, the items others hold, stale claims and
claims that could not be checked.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.plan.claim_report --project-root DIRECTORY
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath

from cyclopts import App
from cyclopts.types import ExistingDirectory

from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubRestClient
from basstler.locations import ProjectLocation
from basstler.plan.claim_staleness import ClaimLife, ClaimStaleness, ClaimState
from basstler.plan.claims import HolderReading, RunningSession
from basstler.plan.model import PlanDocument, PlanItem, PlanManifest
from basstler.shell_configuration import FetchedBranchReference
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% the report


class ClaimReportLine(StrEnum):
    """
    The parts of the line session start lists the claims in.
    """

    NONE = "none - no item of any plan is claimed"
    """
    No item of any plan is claimed.
    """

    YOURS_THIS_SESSION = "yours, this session: {items}"
    """
    The live claims the running session holds, which its saves may renew or release.
    """

    YOURS_ANOTHER_SESSION = (
        "yours, another session (only it may renew or release them until stale): "
        "{items}"
    )
    """
    The live claims this person holds from another session, which a save from the
    running session may not change while they are live.
    """

    HELD_BY_OTHERS = "held by others: {items}"
    """
    The live claims someone else holds.
    """

    HELD_BY_ANYONE = "held, yours not told apart ({reason}): {items}"
    """
    The live claims, when who this person is could not be told.
    """

    STALE = "stale, for the holder to renew or let go: {items}"
    """
    The claims whose holder shows no sign of life, which anyone may take.
    """

    NOT_CHECKED = "not checked: {items}"
    """
    The claims a read that failed left neither live nor stale.
    """


@dataclass(frozen=True)
class ClaimedItem:
    """
    A claimed item of a plan, and what the check found of its claim.
    """

    plan_identifier: str
    """
    The id of the plan holding the item.
    """

    item: PlanItem
    """
    The claimed item.
    """

    state: ClaimState
    """
    Whether its claim is live, stale or not checked.
    """

    @property
    def description(self) -> str:
        """
        The item, its holder and since when, as the line names it.
        """
        about = self.item.claim.label
        if self.state.unread is not None:
            about = f"{about}; {self.state.unread}"
        return f"{self.plan_identifier}/{self.item.identifier} ({about})"


@dataclass(frozen=True, kw_only=True)
class ClaimReport:
    """
    The claims on a set of plans, sorted into the lists session start shows.
    """

    claimed_items: tuple[ClaimedItem, ...]
    """
    Every claimed item, in plan and manifest order.
    """

    reader: HolderReading | None
    """
    Who the running session is, ``None`` when no claim is live and it was not asked.
    """

    @classmethod
    def of_plans(
        cls,
        plans: list[PlanManifest],
        session: RunningSession,
        staleness: ClaimStaleness,
    ) -> ClaimReport:
        """
        :param plans: The plans to list the claims of.
        :param session: The running session, asked who it is only when a claim is live.
        :param staleness: Checks each claim.
        :return: The report.
        """
        claimed_items = tuple(
            ClaimedItem(plan.identifier, item, staleness.state_of(plan, item))
            for plan in plans
            for item in plan.items
            if item.claim is not None
        )
        is_any_live = any(
            claimed.state.life is ClaimLife.LIVE for claimed in claimed_items
        )
        return cls(
            claimed_items=claimed_items,
            reader=session.holder_reading() if is_any_live else None,
        )

    @property
    def lists(self) -> dict[ClaimReportLine, tuple[ClaimedItem, ...]]:
        """
        The claimed items of each list session start shows, by the list's line.

        A live claim is this session's when its holder is the running session, and
        another session's when its holder is the same person elsewhere, as a save tells
        them apart; when who the session is could not be told, every live claim is held
        by anyone.
        """
        live = self.claimed_items_with(ClaimLife.LIVE)
        reader = None if self.reader is None else self.reader.holder
        holders = (
            []
            if reader is None
            else [(claimed, claimed.item.claim.holder) for claimed in live]
        )
        return {
            ClaimReportLine.YOURS_THIS_SESSION: tuple(
                claimed for claimed, holder in holders if holder.is_same_holder(reader)
            ),
            ClaimReportLine.YOURS_ANOTHER_SESSION: tuple(
                claimed
                for claimed, holder in holders
                if holder.is_same_person(reader) and not holder.is_same_holder(reader)
            ),
            ClaimReportLine.HELD_BY_OTHERS: tuple(
                claimed
                for claimed, holder in holders
                if not holder.is_same_person(reader)
            ),
            ClaimReportLine.HELD_BY_ANYONE: live if reader is None else (),
            **self.lists_not_live,
        }

    @property
    def lists_not_live(self) -> dict[ClaimReportLine, tuple[ClaimedItem, ...]]:
        """
        The claims that are not live, stale or not checked, by their list's line.
        """
        return {
            ClaimReportLine.STALE: self.claimed_items_with(ClaimLife.STALE),
            ClaimReportLine.NOT_CHECKED: self.claimed_items_with(ClaimLife.NOT_CHECKED),
        }

    def claimed_items_with(self, life: ClaimLife) -> tuple[ClaimedItem, ...]:
        """
        :return: The claimed items whose claim the check found to have *life*.
        """
        return tuple(
            claimed for claimed in self.claimed_items if claimed.state.life is life
        )

    @property
    def line(self) -> str:
        """
        Every list that holds an item, in one line.
        """
        if not self.claimed_items:
            return ClaimReportLine.NONE
        reason = None if self.reader is None else self.reader.unread
        return "; ".join(
            line.format(
                items=", ".join(claimed.description for claimed in claimed_items),
                reason=reason,
            )
            for line, claimed_items in self.lists.items()
            if claimed_items
        )


# %% the command line


def plans_on_fetched_notes(project_root: Path) -> list[PlanManifest]:
    """
    :param project_root: A clone that fetched its notes branch.
    :return: Every plan the notes branch held when last fetched, by path.
    """
    git = GitCommandRunner(project_root)
    notes = FetchedBranchReference.PERSONAL_NOTES
    listed = git.run(
        "ls-tree", "-r", "--name-only", notes, "--", ProjectLocation.PLANS.as_posix()
    )
    return [
        PlanManifest.from_yaml(git.file_at(notes, path))
        for path in sorted(listed.splitlines())
        if PurePosixPath(path).name == PlanDocument.MANIFEST
    ]


app = App(help=__doc__)
"""
The command, which prints the claims line.
"""


@app.default
def print_claims(*, project_root: ExistingDirectory = Path()) -> None:
    """
    Print the claims on every plan of the fetched notes branch in one line.

    :param project_root: The clone whose notes branch was fetched.
    """
    client = GitHubRestClient()
    report = ClaimReport.of_plans(
        plans_on_fetched_notes(project_root),
        RunningSession(
            client=client,
            session_or_machine=RunningSession.session_or_machine_from_environment(),
        ),
        ClaimStaleness(client=client, checked_at=datetime.now(UTC)),
    )
    logger.info(report.line)


if __name__ == "__main__":
    app()
