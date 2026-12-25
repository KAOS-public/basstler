"""
What was noticed about how the owner works, which their page shows one at a time.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, ConfigDict, Field

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.page_documents import HIDDEN_WHEN_EMPTY, PageLink
from basstler.recommender.priority_policy import NamedPolicyEntry
from basstler.recommender.private_inputs import CalendarDayText, PrivateInputs


class FindingBasis(StrEnum):
    """
    How something about the owner's work was noticed.
    """

    MEASURED = "measured"
    OBSERVED = "observed"


class FindingConfidence(StrEnum):
    """
    How sure a finding is.
    """

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class WorkFinding(NamedPolicyEntry):
    """
    One thing noticed.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    Its name, the same on the page.
    """

    week: Annotated[date, CalendarDayText()]
    """
    The Monday of the week it was noticed in.
    """

    title: str
    """
    The finding in a few words.
    """

    text: str
    """
    The finding.
    """

    evidence: str
    """
    What it rests on.
    """

    basis: FindingBasis
    """
    How it was noticed.
    """

    confidence: FindingConfidence
    """
    How sure it is.
    """

    try_this: str
    """
    What the owner could try.
    """

    links: Annotated[tuple[PageLink, ...], HIDDEN_WHEN_EMPTY] = ()
    """
    The work :attr:`try_this` is about, where it can be opened.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.identifier


class WorkFindings(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.FINDINGS.name)
):
    """
    Everything noticed so far, the best first.
    """

    findings: Annotated[
        tuple[WorkFinding, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each finding once.
    """
