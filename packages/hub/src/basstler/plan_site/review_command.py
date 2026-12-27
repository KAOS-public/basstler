"""
The commands that build the review page of a pull request, and the buttons copying them.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.github.repository import PullRequestReference

# %% the command


class ReviewProgram(StrEnum):
    """
    What builds the review page, by where its command is pasted.
    """

    SESSION = "/review-page"
    TERMINAL = "review-page"


class ReviewFlag(StrEnum):
    """
    The options of the review page's command.
    """

    SERVE = "--serve"
    VALUES = "--values"
    NO_AGENTS = "--no-agents"


@dataclass(frozen=True, kw_only=True)
class ReviewCopyButton:
    """
    One button copying a review command, whichever boxes are ticked.
    """

    label: str
    """
    What the button reads.
    """

    explanation: str
    """
    Where the command goes.
    """

    commands: tuple[tuple[str, str], tuple[str, str]]
    """
    The command without and with values, each without and with agents.
    """


@dataclass(frozen=True, kw_only=True)
class PullRequestReview:
    """
    Reviewing one pull request on its review page.
    """

    pull_request: PullRequestReference
    """
    The pull request.
    """

    @classproperty
    def label(cls) -> str:
        """
        What the button offering the review reads.
        """
        return "Review page"

    def command(
        self, *, program: ReviewProgram, with_values: bool, with_agents: bool
    ) -> str:
        """
        :param program: What builds the page.
        :param with_values: Whether the pull request's tests are run for their values.
        :param with_agents: Whether agents are used.
        :return: The command.
        """
        pull_request = self.pull_request
        words = [
            program,
            f"{pull_request.repository.full_name}#{pull_request.number}",
        ]
        if program is ReviewProgram.TERMINAL:
            words.append(ReviewFlag.SERVE)
        if with_values:
            words.append(ReviewFlag.VALUES)
        if not with_agents:
            words.append(ReviewFlag.NO_AGENTS)
        return " ".join(words)

    @property
    def copy_buttons(self) -> tuple[ReviewCopyButton, ...]:
        """
        One button for a session and one for a terminal.
        """
        return tuple(
            ReviewCopyButton(
                label=label,
                explanation=explanation,
                commands=tuple(
                    tuple(
                        self.command(
                            program=program,
                            with_values=with_values,
                            with_agents=with_agents,
                        )
                        for with_agents in (False, True)
                    )
                    for with_values in (False, True)
                ),
            )
            for program, label, explanation in (
                (
                    ReviewProgram.SESSION,
                    "Copy for a session",
                    "Paste it in any Claude Code session",
                ),
                (
                    ReviewProgram.TERMINAL,
                    "Copy for a terminal",
                    "Paste it in a terminal that has review-page; it opens the page in "
                    "your browser",
                ),
            )
        )
