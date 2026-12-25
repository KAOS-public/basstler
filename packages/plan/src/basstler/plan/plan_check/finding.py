"""
What a plan check reports.
"""

from __future__ import annotations

import hashlib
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

    FOLDED_WORK_LANDED = "it was folded into work that landed"
    """
    The item says another pull request holds its work, and that one merged.
    """

    LANDED_AS_ANOTHER_CHANGE = "a change with its title landed"
    """
    The default branch holds a change titled as the item is.
    """

    PLANNED_TWICE = "another plan has the same item"
    """
    Two plans hold an item of one name about the same code.
    """

    WAIT_IS_OVER = "it waits for something that landed"
    """
    The item says it waits for a change the default branch holds.
    """

    NAME_GONE = "it names code that is gone"
    """
    The item names code or a file the default branch no longer has.
    """

    DROPPED_ITEM_KEPT = "it was dropped or folded and is still listed"
    """
    The item says no one is going to do it.
    """

    ITEM_GONE = "it names an item no plan holds any more"
    """
    The text names an item that left the plans without landing.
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

    EXACT = "exact"
    """
    What was read says so itself.
    """

    LIKELY = "likely"
    """
    What was read is true, and a reader decides whether it makes the item wrong.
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


# %% what was not looked at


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


class FailedRead(NotChecked):
    """
    Something that should have been read and could not be.
    """


type Outcome = Finding | NotChecked
"""
What a finder says of what it looked at.
"""
