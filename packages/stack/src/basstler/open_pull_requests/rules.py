"""
The rules that sort one open pull request into its group; the first that applies wins.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from basstler.github.states import CheckOutcome
from basstler.open_pull_requests.examination import ExaminedPullRequest
from basstler.open_pull_requests.folder_cut import FolderCut
from basstler.open_pull_requests.groups import Finding, PileGroup
from basstler.open_pull_requests.model import OpenPullRequest
from basstler.open_pull_requests.wording import NamedFew
from basstler.regular_expression import CharacterClass, RegularExpression

# %% the rule


class SortingRule(ABC):
    """
    One reason to put a pull request into a group.
    """

    @abstractmethod
    def find(self, *, examined: ExaminedPullRequest) -> Finding | None:
        """
        :param examined: An open pull request no earlier rule applied to.
        :return: Its group and why, ``None`` when the rule does not apply.
        """


@dataclass(frozen=True, kw_only=True)
class NamesMostAlike(SortingRule, ABC):
    """
    A rule whose finding names the open pull request that holds much of the same work.
    """

    telling_likeness: float = 0.5
    """
    The share of its lines another pull request has to hold to be named.
    """

    def most_alike(self, *, examined: ExaminedPullRequest) -> tuple[str, ...]:
        """
        :param examined: An open pull request.
        :return: A sentence naming the other one, none when no other holds enough.
        """
        likeness = examined.most_alike
        if likeness is None or likeness.share < self.telling_likeness:
            return ()
        return (
            f"Of its lines that {examined.pile.default_branch.name} lacks, "
            f"{likeness.share:.0%} are in #{likeness.other.number}, which is open.",
        )


# %% it is there already


class AlreadyThereRule(SortingRule):
    """
    Everything the pull request changes is somewhere else, as git shows.
    """

    def find(self, *, examined: ExaminedPullRequest) -> Finding | None:
        evidence = self._place_of(examined=examined)
        if evidence is None:
            return None
        return Finding(group=PileGroup.ALREADY_THERE, evidence=(evidence,))

    @staticmethod
    def _place_of(*, examined: ExaminedPullRequest) -> str | None:
        """
        :param examined: An open pull request.
        :return: A sentence naming where its change is, ``None`` when it is nowhere else.
        """
        branch_name = examined.pile.default_branch.name
        if examined.has_landed:
            return f"Merging it into {branch_name} changes no file."
        collection = examined.pile.collections.get(examined.pull_request.number)
        if collection is not None:
            return f"Every one of its commits is in #{collection.number}."
        if examined.holder is not None:
            return f"Merging it into #{examined.holder.number} changes no file."
        return None


# %% it is not meant to land


class NeverMergesRule(SortingRule):
    """
    The description says before its first heading that the pull request does not merge.
    """

    def find(self, *, examined: ExaminedPullRequest) -> Finding | None:
        refusal = examined.pull_request.refusal_to_merge
        if refusal is None:
            return None
        return Finding(
            group=PileGroup.NEVER_MERGES,
            evidence=(f"Its description says: “{refusal}”",),
        )


# %% it waits


class WaitsRule(SortingRule):
    """
    Another open pull request has to land first.
    """

    def find(self, *, examined: ExaminedPullRequest) -> Finding | None:
        ancestors = examined.pile.ancestors_of(pull_request=examined.pull_request)
        if not ancestors:
            return None
        reason = self._reason(examined=examined, awaited=ancestors[0])
        if len(ancestors) == 1:
            return Finding(group=PileGroup.WAITS, evidence=(reason,))
        return Finding(
            group=PileGroup.WAITS,
            evidence=(
                reason,
                f"{len(ancestors)} have to land before it, #{ancestors[-1].number} "
                "first.",
            ),
        )

    @staticmethod
    def _reason(*, examined: ExaminedPullRequest, awaited: OpenPullRequest) -> str:
        """
        :param examined: A pull request that waits.
        :param awaited: The one it waits for directly.
        :return: Why it does.
        """
        pull_request, pile = examined.pull_request, examined.pile
        if pile.declared_parent_of(pull_request=pull_request) is not None:
            return f"Opened on the branch of #{awaited.number}."
        return (
            f"Holds the commits of #{awaited.number}, though it is opened on "
            f"{pull_request.base.name}."
        )


# %% what it was built on is gone


class AbandonedBaseRule(SortingRule):
    """
    The pull request is opened on a branch nobody proposes to land.
    """

    def find(self, *, examined: ExaminedPullRequest) -> Finding | None:
        base = examined.pull_request.base
        commit_count = examined.pile.commits_of_abandoned_base(
            pull_request=examined.pull_request
        )
        if not commit_count:
            return None
        return Finding(
            group=PileGroup.OVERTAKEN,
            evidence=(
                f"Opened on {base.name}, which has {commit_count} commits "
                f"{examined.pile.default_branch.name} lacks and no open pull request.",
                f"Its own part is {examined.change.line_count:,} lines in "
                f"{len(examined.change.changed_files)} files.",
            ),
        )


# %% it was overtaken


@dataclass(frozen=True, kw_only=True)
class OvertakenRule(NamesMostAlike):
    """
    Much of what the pull request changes conflicts with what landed since.
    """

    largest_share: float = 0.2
    """
    The share of its lines that may conflict before it counts as overtaken.
    """

    most_lines: int = 50
    """
    How many of its lines may conflict before it counts as overtaken, whatever share of
    a small change they are.
    """

    def find(self, *, examined: ExaminedPullRequest) -> Finding | None:
        if (
            examined.conflicting_share <= self.largest_share
            or examined.conflicting_line_count <= self.most_lines
        ):
            return None
        change, branch = examined.change, examined.pile.default_branch
        conflicts = examined.conflicts_to_think_about
        evidence = [
            f"Conflicts with {branch.name} in {len(conflicts)} of the "
            f"{len(change.changed_files)} files it changes, and in "
            f"{examined.conflicting_share:.0%} of its lines."
        ]
        landings = self._landings(examined=examined)
        if landings:
            evidence.append(f"Landed there since: {NamedFew(names=landings)}.")
        evidence.append(
            f"Dropping it loses {len(examined.lines_only_here):,} lines that "
            f"{branch.name} has nowhere, of the {len(change.new_lines):,} it brought."
        )
        evidence += self.most_alike(examined=examined)
        return Finding(group=PileGroup.OVERTAKEN, evidence=tuple(evidence))

    @staticmethod
    def _landings(*, examined: ExaminedPullRequest) -> tuple[str, ...]:
        """
        :param examined: A pull request with conflicts.
        :return: The pull requests, as ``#`` and their number, whose landing changed a
            file it conflicts in, the latest first.
        """
        number = RegularExpression.sequence(
            "#", CharacterClass.DIGIT.one_or_more()
        ).compiled()
        subjects = examined.pile.landed_since(
            commit=examined.change.base_commit,
            paths=tuple(
                conflict.path.as_posix()
                for conflict in examined.conflicts_to_think_about
            ),
        )
        found = (number.search(subject) for subject in subjects)
        return tuple(dict.fromkeys(match[0] for match in found if match is not None))


# %% it is too long


@dataclass(frozen=True, kw_only=True)
class TooLargeRule(NamesMostAlike):
    """
    The pull request is too long to be read in one sitting.
    """

    longest_reading: int = 1500
    """
    How many changed lines are read in one sitting, an hour at 25 lines a minute.
    """

    def find(self, *, examined: ExaminedPullRequest) -> Finding | None:
        change = examined.change
        if change.line_count <= self.longest_reading:
            return None
        return Finding(
            group=PileGroup.TOO_LARGE,
            evidence=(
                f"{change.line_count:,} lines in {len(change.changed_files)} files; one "
                f"sitting is about {self.longest_reading:,}.",
                *self.most_alike(examined=examined),
                self._parts(examined=examined),
                *RemainingWork(examined=examined).conflicts,
            ),
        )

    def _parts(self, *, examined: ExaminedPullRequest) -> str:
        """
        :param examined: A pull request that is too long.
        :return: Where it can be cut.
        """
        collected = tuple(
            f"#{number}"
            for number, collection in examined.pile.collections.items()
            if collection is examined.pull_request
        )
        if collected:
            names = NamedFew(names=collected, shown_count=20)
            return f"It collects {names}, whose branches are its parts."
        parts = FolderCut(
            changed_lines={
                changed.path: changed.changed_lines
                for changed in examined.change.changed_files
            },
            longest_part=self.longest_reading,
        ).parts
        described = NamedFew(names=tuple(map(str, parts)), shown_count=6)
        return (
            f"Its folders cut it into {len(parts)} parts: {described}. Which part needs "
            "which is not known."
        )


# %% a session can finish it


@dataclass(frozen=True, kw_only=True)
class RemainingWork:
    """
    What is left to do on a pull request before it can land, as sentences.
    """

    examined: ExaminedPullRequest
    """
    The pull request.
    """

    @property
    def conflicts(self) -> tuple[str, ...]:
        """
        What it conflicts in, nothing when it merges cleanly.
        """
        conflicts = self.examined.landing.conflicts
        if not conflicts:
            return ()
        branch_name = self.examined.pile.default_branch.name
        hard = self.examined.conflicts_to_think_about
        if not hard:
            names = NamedFew(names=tuple(conflict.path.name for conflict in conflicts))
            return (
                f"Conflicts with {branch_name} only where both sides add lines, a "
                f"folder was moved or a script writes the file: {names}.",
            )
        names = NamedFew(names=tuple(conflict.path.name for conflict in hard))
        return (
            f"Conflicts with {branch_name} in {self.examined.conflicting_line_count} of "
            f"its {self.examined.change.line_count:,} lines: {names}.",
        )

    @property
    def checks(self) -> tuple[str, ...]:
        """
        What keeps its checks from having passed, nothing when they have.
        """
        checks = self.examined.check_status
        if checks is None:
            return ("No check has run on its last commit.",)
        stopped = {CheckOutcome.CANCELLED}
        unfinished = {CheckOutcome.PENDING, CheckOutcome.EXPECTED}
        named = (
            ("Failed checks", set(CheckOutcome) - stopped - unfinished),
            ("Checks stopped before they finished", stopped),
            ("Checks not finished yet", unfinished),
        )
        sentences = []
        for description, outcomes in named:
            names = tuple(
                check.name
                for check in checks.holding_back
                if CheckOutcome(check.outcome) in outcomes
            )
            if names:
                sentences.append(f"{description}: {NamedFew(names=names)}.")
        return tuple(sentences)


class SessionCanFinishRule(SortingRule):
    """
    Only work without a decision is left: checks to run or repair, or a small conflict.
    """

    def find(self, *, examined: ExaminedPullRequest) -> Finding | None:
        if not examined.change.changed_files:
            evidence: tuple[str, ...] = ("It changes no file yet.",)
        else:
            work = RemainingWork(examined=examined)
            evidence = (*work.conflicts, *work.checks)
        if not evidence:
            return None
        return Finding(group=PileGroup.SESSION_CAN_FINISH, evidence=evidence)


# %% nothing is left


class ReadyRule(SortingRule):
    """
    Nothing stands against landing the pull request.
    """

    def find(self, *, examined: ExaminedPullRequest) -> Finding | None:
        branch_name = examined.pile.default_branch.name
        landings = examined.pile.landed_since(
            commit=examined.change.base_commit, paths=()
        )
        return Finding(
            group=PileGroup.READY,
            evidence=(
                f"Merges cleanly into {branch_name}, and its checks passed.",
                f"Landed on {branch_name} after the state they ran on: "
                f"{len(landings)}.",
            ),
        )
