"""
The release a change asks for, and the named things that ask for it.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.git.commit_range import CommitRange
from basstler.github.release_decision.readers import SurfaceReading
from basstler.github.release_decision.surface import (
    SurfaceDifference,
    SurfaceEntry,
    SurfaceKind,
)
from basstler.github.release_decision.version_files import ChangedVersions
from basstler.github.release_version import VersionPart

# %% the reasons


@dataclass(frozen=True, kw_only=True)
class ReleaseReason:
    """
    One named thing a change adds or removes that asks for more than a patch.
    """

    part: VersionPart
    """
    The part of the version it asks to increment.
    """

    entry: SurfaceEntry
    """
    The named thing, where it is declared: in the base when the change removes it, in
    the head when it adds it.
    """

    @property
    def sentence(self) -> str:
        """
        What the change does and where to read it.
        """
        verb, version = (
            ("removes or renames", "base")
            if self.part is VersionPart.MAJOR
            else ("adds", "head")
        )
        return (
            f"{verb} the {self.entry.kind} `{self.entry.full_name}` "
            f"({self.entry.location} in the {version})"
        )


# %% the decision


@dataclass(frozen=True, kw_only=True)
class ReleaseDecision:
    """
    The part of the version a change increments, with every reason for it.
    """

    part: VersionPart
    """
    The part.
    """

    reasons: tuple[ReleaseReason, ...]
    """
    What asks for that part, empty for a patch.
    """

    @property
    def text(self) -> str:
        """
        The decision and its reasons in words, one reason to a line.
        """
        if self.part is VersionPart.PATCH:
            return (
                "patch: put no release label on the pull request.\n"
                "It neither adds nor removes a named thing users rely on. Behaviour "
                "that changes under an unchanged name is not seen."
            )
        return "\n".join(
            (
                f"{self.part}: label the pull request {self.part.label}, because it",
                *(f"- {reason.sentence}" for reason in self.reasons),
            )
        )


@dataclass(frozen=True, kw_only=True)
class ReleasePolicy:
    """
    Which kinds of named things decide a release.
    """

    major_when_removed: frozenset[SurfaceKind] = frozenset(
        {
            SurfaceKind.COMMAND_GROUP,
            SurfaceKind.COMMAND,
            SurfaceKind.FLAG,
            SurfaceKind.SCRIPT,
            SurfaceKind.SCRIPT_FLAG,
            SurfaceKind.SKILL,
            SurfaceKind.ENVIRONMENT_VARIABLE,
            SurfaceKind.CONFIGURATION_FIELD,
            SurfaceKind.WORKFLOW_INPUT,
            SurfaceKind.PLAYBOOK_COMPONENT,
            SurfaceKind.DISTRIBUTION,
        }
    )
    """
    The kinds whose removal breaks what users wrote or typed.
    """

    minor_when_added: frozenset[SurfaceKind] = frozenset(
        {
            SurfaceKind.COMMAND_GROUP,
            SurfaceKind.COMMAND,
            SurfaceKind.FLAG,
            SurfaceKind.SCRIPT,
            SurfaceKind.SCRIPT_FLAG,
            SurfaceKind.SKILL,
            SurfaceKind.HOOK,
            SurfaceKind.ENVIRONMENT_VARIABLE,
            SurfaceKind.CONFIGURATION_FIELD,
            SurfaceKind.SETUP_STEP,
            SurfaceKind.PLAYBOOK_COMPONENT,
            SurfaceKind.CODE_RULE_CHECKER,
            SurfaceKind.DISTRIBUTION,
            SurfaceKind.TEMPLATE,
        }
    )
    """
    The kinds whose addition is a new capability.
    """

    def decide(self, *, difference: SurfaceDifference) -> ReleaseDecision:
        """
        :param difference: What a change adds and removes.
        :return: The release it asks for.
        """
        removed = self.outermost(
            entries=difference.removed, kinds=self.major_when_removed
        )
        added = self.outermost(entries=difference.added, kinds=self.minor_when_added)
        part, entries = (
            (VersionPart.MAJOR, removed)
            if removed
            else (VersionPart.MINOR, added)
            if added
            else (VersionPart.PATCH, ())
        )
        return ReleaseDecision(
            part=part,
            reasons=tuple(ReleaseReason(part=part, entry=entry) for entry in entries),
        )

    @staticmethod
    def outermost(
        *, entries: tuple[SurfaceEntry, ...], kinds: frozenset[SurfaceKind]
    ) -> tuple[SurfaceEntry, ...]:
        """
        :param entries: Named things.
        :param kinds: The kinds that count.
        :return: Those that count, without the ones whose owner counts as well, such as
            the flags of a new command.
        """
        counted = [entry for entry in entries if entry.kind in kinds]
        names = {entry.full_name for entry in counted}
        return tuple(entry for entry in counted if entry.owner not in names)

    def decide_for_commits(self, *, commits: CommitRange) -> ReleaseDecision:
        """
        :param commits: The change, from its base to its head.
        :return: The release it asks for, read without running any of its code.
        """
        versions = ChangedVersions(commits=commits)
        reading = SurfaceReading()
        base = reading.surface_of(files=versions.base)
        head = reading.surface_of(files=versions.head)
        return self.decide(difference=base.difference_to(head=head))
