"""
What a plan check reports.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from enum import StrEnum

from pydantic import computed_field

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import UTF_8

# %% the vocabulary


class FaultKind(StrEnum):
    """
    What is wrong with a part of a plan. A member's name tells reports apart, so what a
    person said no to outlives a change of its wording.
    """

    PULL_REQUEST_CLOSED = "its pull request was closed without merging"
    """
    The item is underway on a pull request that is over.
    """

    LANDED_AS_ANOTHER_CHANGE = "a change with its title landed"
    """
    The default branch holds a change titled as the item is.
    """

    PLANNED_TWICE = "another plan has the same item"
    """
    Two plans hold an item of one name about the same code.
    """

    HELD_BY_ENDED_WORK = "it names work that has ended"
    """
    The part counts on a pull request, an issue or an item that is over.
    """

    NAME_GONE = "it names code that is gone"
    """
    The item names code or a file the default branch no longer has.
    """

    DROPPED_ITEM_KEPT = "it was dropped or folded and is still listed"
    """
    The item says no one is going to do it.
    """

    DATE_PASSED = "its date passed"
    """
    A date that was ahead when the text was written has passed, and the work is open.
    """

    TRACKING_ISSUE_CLOSED = "its tracking issue is not open"
    """
    The plan has open items and records an issue that is closed.
    """

    TRACKING_ISSUE_WITHOUT_PLAN = "its tracking issue is open and no plan records it"
    """
    The issue tracks a plan that is finished, renamed or kept elsewhere.
    """


class Certainty(StrEnum):
    """
    How sure a finding is.
    """

    CERTAIN = "certain"
    """
    A field of the plan with a fixed form says so itself.
    """

    TO_READ = "to read"
    """
    What was read is true, and a reader decides whether it makes the text wrong.
    """


# %% the findings


class Evidence(ValidatedJSONModel):
    """
    One thing read that shows a fault.
    """

    quote: str
    """
    What it says.
    """

    address: str | None = None
    """
    The web page showing it, ``None`` for the plan's own text.
    """

    identity: str | None = None
    """
    What makes it this evidence however it is worded, ``None`` where that is its address
    or, without one, its quote.
    """

    @property
    def distinguishing_text(self) -> str:
        """
        The text that differs only where this is other evidence.
        """
        return self.identity or self.address or self.quote


class HasFingerprint(ValidatedJSONModel):
    """
    Something reported about a part of a plan, which a person can say no to.
    """

    part: str
    """
    The item, as ``<plan-id>/<item-id>``, or the plan, with the name of its part.
    """

    evidence: tuple[Evidence, ...]
    """
    What was read.
    """

    @computed_field
    @property
    def fingerprint(self) -> str:
        """
        What names this report until its evidence changes.
        """
        texts = [self.part, *self.fingerprinted_texts]
        return hashlib.sha256("\0".join(texts).encode(UTF_8)).hexdigest()[:12]

    @property
    def heading(self) -> str:
        """
        The line that opens the report.
        """
        return f"{self.part} [{self.fingerprint}]"

    @property
    def text(self) -> str:
        """
        The report as printed.
        """
        return "\n".join(
            (
                self.heading,
                *(
                    f"  - {evidence.quote} {evidence.address or ''}".rstrip()
                    for evidence in self.evidence
                ),
            )
        )

    @property
    def fingerprinted_texts(self) -> tuple[str, ...]:
        """
        The texts that make this another report when one changes.
        """
        return tuple(evidence.distinguishing_text for evidence in self.evidence)


class Finding(HasFingerprint):
    """
    One fault found in a part of a plan.
    """

    kind: FaultKind
    """
    What is wrong.
    """

    certainty: Certainty
    """
    How sure that is.
    """

    proposal: str
    """
    What to do about it.
    """

    @property
    def heading(self) -> str:
        """
        :attr:`HasFingerprint.heading`, with what is wrong.
        """
        return f"{super().heading} {self.kind} ({self.certainty})"

    @property
    def text(self) -> str:
        """
        :attr:`HasFingerprint.text`, with what to do about it.
        """
        return f"{super().text}\n  Proposal: {self.proposal}"

    @property
    def fingerprinted_texts(self) -> tuple[str, ...]:
        """
        :attr:`HasFingerprint.fingerprinted_texts`, and what is wrong.
        """
        return (self.kind.name, *super().fingerprinted_texts)


class SimilarChange(HasFingerprint):
    """
    An item and the landed change most like it, for a reader to tell whether the change
    did some of the item's work: a question, not a finding.
    """


class EndedWorkMention(HasFingerprint):
    """
    A sentence naming ended work without a word that says it waits for it, which is
    counted, and listed only when asked.
    """


# %% what was not looked at


class NotCheckedReason(StrEnum):
    """
    Why nothing is said about work a plan names.
    """

    OTHER_REPOSITORY = "as it may be of another repository"
    """
    Only one repository is read.
    """

    OTHER_NOTES = "as another repository's notes hold it"
    """
    Only one notes branch is read.
    """

    OTHER_PERSONS_NOTES = "as another person's notes hold it"
    """
    The text says so itself, and only one person's notes are read.
    """

    UNREADABLE_PLAN = "as the plan that may hold it cannot be read"
    """
    Its manifest breaks the rules of one.
    """

    UNKNOWN_NUMBER = "as GitHub shows no pull request or closed issue with the number"
    """
    It may be mistyped, or not readable.
    """


class NotChecked(ValidatedJSONModel):
    """
    Something a check says nothing about, so its silence is not taken for a pass.
    """

    subject: str
    """
    What was not looked at.
    """

    reason: str
    """
    Why not.
    """

    def named_in(self, *, part: str) -> NotChecked:
        """
        :param part: The name of a part of a plan.
        :return: This, said of that part.
        """
        return replace(self, subject=f"{self.subject} of {part}")


class FailedRead(NotChecked):
    """
    Something that should have been read and could not be.
    """


type Outcome = Finding | EndedWorkMention | NotChecked
"""
What a finder says of what it looked at.
"""
