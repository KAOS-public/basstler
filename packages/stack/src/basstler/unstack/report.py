"""
What each stacked pull request needs, as text for a terminal, as data and as one page.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from basstler.class_property import classproperty
from basstler.git.commit import GitCommit
from basstler.github.repository import HasRepository
from basstler.json_model import JSONSerializable
from basstler.render_common import TemplatePage
from basstler.unstack.answer import LandingOrder, Standing, UnstackAnswer


@dataclass(frozen=True, kw_only=True)
class UnstackReport(JSONSerializable, HasRepository, TemplatePage):
    """
    Which stacked pull requests of :attr:`repository` can go to its default branch now.
    """

    answers: tuple[UnstackAnswer, ...]
    """
    What each needs, by number.
    """

    target: GitCommit
    """
    The commit of the default branch they were put on.
    """

    read_at: datetime
    """
    When they were read.
    """

    @classproperty
    def template(cls) -> str:
        return "unstack.html"

    @property
    def order(self) -> LandingOrder:
        """
        Those that can go now, in the order to take them.
        """
        return LandingOrder.of_answers(target=self.target, answers=self.answers)

    @property
    def headline(self) -> str:
        """
        The whole finding in one sentence.
        """
        proven = len(self.members(Standing.PROVEN))
        untested = len(self.members(Standing.UNTESTED))
        more = f"; {untested} more apply, but were not tested" if untested else ""
        return (
            f"{proven} of {len(self.answers)} stacked pull requests are proven to stand "
            f"on the default branch without the ones below them{more}"
        )

    def members(self, standing: Standing) -> tuple[UnstackAnswer, ...]:
        """
        :param standing: One standing.
        :return: The answers with it: in landing order, or by the length of the change.
        """
        return tuple(
            sorted(
                (answer for answer in self.answers if answer.standing is standing),
                key=lambda answer: answer.change.own_change.line_count,
            )
        )

    # %% the three forms

    @property
    def text(self) -> str:
        """
        A paragraph for each standing that occurs, the readiest first.
        """
        lines = [f"{self.headline}."]
        for standing in Standing:
            members = self.members(standing)
            if members:
                lines += ["", f"{standing.value} ({len(members)}):"]
            for answer in members:
                change = answer.change
                lines.append(
                    f"  #{change.number} {change.pull_request.title} "
                    f"({change.own_change.line_count:,} lines)"
                )
                lines += [f"      {reason}" for reason in answer.reasons]
        return "\n".join(lines)

    def to_json(self) -> dict[str, Any]:
        return {
            "repository": self.repository.full_name,
            "read_at": self.read_at.isoformat(timespec="seconds"),
            "default_branch_commit": self.target.object_hash,
            "order": [answer.change.number for answer in self.order.answers],
            "pull_requests": [answer.to_json() for answer in self.answers],
        }

    @property
    def html(self) -> str:
        """
        One page that loads nothing from elsewhere.
        """
        return self.render_template(report=self, standings=list(Standing))
