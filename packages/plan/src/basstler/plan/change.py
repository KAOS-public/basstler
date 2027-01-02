"""
What changed in a plan between two of its versions, part by part.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.old_and_new import OldAndNew
from basstler.plan.merge import Absence, PlanPart, PlanVersion

# %% one part's change


class PartChangeKind(StrEnum):
    """
    How a part of a plan differs between two versions.
    """

    ADDED = "added"
    """
    Only the later version holds the part.
    """

    REMOVED = "removed"
    """
    Only the earlier version holds the part.
    """

    CHANGED = "changed"
    """
    Both versions hold the part, with different values.
    """


@dataclass(frozen=True, kw_only=True)
class PartChange:
    """
    One part of a plan that differs between two versions, and how.
    """

    part: PlanPart
    """
    The part that differs.
    """

    kind: PartChangeKind
    """
    Whether the part was added, removed or changed.
    """

    changed_fields: tuple[str, ...] = ()
    """
    The part's fields whose values differ, for a changed part that has fields.
    """

    @classmethod
    def between(cls, *, part: PlanPart, versions: OldAndNew[PlanVersion]) -> PartChange:
        """
        :param part: A part whose value differs between the versions.
        :param versions: The plan before and after the change.
        :return: How the part differs.
        """
        values = part.values_in(versions=versions)
        if values.old is Absence.ABSENT:
            return cls(part=part, kind=PartChangeKind.ADDED)
        if values.new is Absence.ABSENT:
            return cls(part=part, kind=PartChangeKind.REMOVED)
        return cls(
            part=part,
            kind=PartChangeKind.CHANGED,
            changed_fields=part.changed_fields(versions=versions),
        )

    @property
    def markdown(self) -> str:
        """
        The change as one Markdown list entry: its kind, its part and any changed
        fields.
        """
        entry = f"- {self.kind} {self.part.description}"
        if not self.changed_fields:
            return entry
        return f"{entry}: {', '.join(f'`{field}`' for field in self.changed_fields)}"


# %% a whole plan's change


@dataclass(frozen=True, kw_only=True)
class PlanChange:
    """
    Every part of a plan that differs between two versions.
    """

    parts: tuple[PartChange, ...]
    """
    Each differing part, in the later version's order, then the earlier one's.
    """

    @classmethod
    def between(cls, *, versions: OldAndNew[PlanVersion]) -> PlanChange:
        """
        :param versions: The plan before and after the change.
        :return: The parts that differ between them.
        """
        return cls(
            parts=tuple(
                PartChange.between(part=part, versions=versions)
                for part in PlanPart.every_part_of(versions.new, versions.old)
                for values in (part.values_in(versions=versions),)
                if values.old != values.new
            )
        )

    @property
    def markdown(self) -> str:
        """
        The change as a Markdown list, one entry per part.
        """
        return "\n".join(part.markdown for part in self.parts)
