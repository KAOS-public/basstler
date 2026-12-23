"""
The sorted open pull requests as text for a terminal, as data, and as one page.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from basstler.class_property import classproperty
from basstler.github.repository import HasRepository
from basstler.json_model import JSONSerializable
from basstler.open_pull_requests.groups import AnswerCount, PileGroup
from basstler.open_pull_requests.sorting import SortedPile
from basstler.render_common import TemplatePage

# %% who acts


class PileMover(StrEnum):
    """
    Who has to act for a group to be settled, by the words a reader sees.
    """

    YOU = "you"
    """
    The owner, whose answer it needs.
    """

    SESSIONS = "sessions, without you"
    """
    Work that needs no answer.
    """

    NOBODY = "nobody yet"
    """
    It moves by itself once another one does.
    """

    @classmethod
    def of_group(cls, *, group: PileGroup) -> PileMover:
        """
        :param group: A group.
        :return: Who acts on it.
        """
        if group is PileGroup.WAITS:
            return cls.NOBODY
        if group.answers is AnswerCount.NONE:
            return cls.SESSIONS
        return cls.YOU


# %% the report


@dataclass(frozen=True, kw_only=True)
class PileReport(JSONSerializable, HasRepository, TemplatePage):
    """
    What to do about the open pull requests of :attr:`repository`, group by group.
    """

    pile: SortedPile
    """
    The sorted pull requests.
    """

    read_at: datetime
    """
    When they were read.
    """

    @classproperty
    def template(cls) -> str:
        return "open_pull_requests.html"

    @property
    def headline(self) -> str:
        """
        The whole finding in one sentence.
        """
        return (
            f"{len(self.pile.pull_requests)} open pull requests need "
            f"{self.pile.answer_count} answers from you"
        )

    @staticmethod
    def mover_of(group: PileGroup) -> PileMover:
        """
        :param group: A group of the report.
        :return: Who acts on it.
        """
        return PileMover.of_group(group=group)

    def release_sentence(self, group: PileGroup) -> str:
        """
        :param group: A group of the report.
        :return: What settling it lets go, in words.
        """
        release = self.pile.release(group=group)
        sentence = f"Done, it takes {release.member_count} off the pile"
        if release.next_count:
            sentence += f" and frees {release.next_count} more to go on"
        if release.later_count:
            sentence += f"; {release.later_count} wait behind those"
        return f"{sentence}."

    # %% the three forms

    @property
    def text(self) -> str:
        """
        A paragraph a group, the one that frees the most lines first.
        """
        lines = [f"{self.headline}."]
        for group in self.pile.groups:
            members = self.pile.members(group=group)
            lines += ["", f"{group.action} ({len(members)}): {group.reason}"]
            if group is not PileGroup.WAITS:
                lines.append(
                    f"{self.release_sentence(group)} "
                    f"{self.pile.freed_in(group=group):,} lines."
                )
            for member in members:
                lines.append(f"  #{member.number} {member.title}")
                lines += [f"      {found}" for found in member.evidence]
        return "\n".join(lines)

    def to_json(self) -> dict[str, Any]:
        return {
            "repository": self.repository.full_name,
            "read_at": self.read_at.isoformat(timespec="seconds"),
            "answers": self.pile.answer_count,
            "pull_requests": [one.to_json() for one in self.pile.pull_requests],
        }

    @property
    def html(self) -> str:
        """
        One page that loads nothing from elsewhere.
        """
        return self.render_template(
            report=self, movers=list(PileMover), waits=PileGroup.WAITS
        )
