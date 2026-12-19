"""
The failures of reading a catalogue of review criteria.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from krrood.exceptions import DataclassException

# %% a link that names no comment


@dataclass
class MalformedCommentLinkError(DataclassException, ValueError):
    """
    Raised when evidence links to no comment on an issue or pull request.
    """

    url: str
    """
    The link as the catalogue gives it.
    """

    def error_message(self) -> str:
        return f"{self.url!r} links to no comment on a GitHub issue or pull request."

    def suggest_correction(self) -> str:
        return (
            "Cite the comment by the link GitHub copies for it, the issue's or pull "
            "request's page anchored at the comment."
        )


# %% a catalogue that does not hold together


class CatalogueFault(StrEnum):
    """
    The ways a catalogue's entries contradict one another.
    """

    DUPLICATE_SLUG = "another entry has the same slug"
    """
    Two entries share a slug.
    """

    UNKNOWN_PARENT = "it refines an entry the catalogue does not hold"
    """
    An entry refines a slug no entry has.
    """

    RETIREMENT_WITHOUT_PARENT = "it retires an entry without refining one"
    """
    An entry retires its parent but refines none.
    """

    REFINEMENT_CYCLE = "following what it refines leads back to it"
    """
    An entry refines itself, directly or through other refinements.
    """


@dataclass
class InconsistentCatalogueError(DataclassException, ValueError):
    """
    Raised when a catalogue's entries contradict one another.
    """

    fault: CatalogueFault
    """
    How they contradict one another.
    """

    slug: str
    """
    The slug of the entry found at fault.
    """

    def error_message(self) -> str:
        return f"The catalogue's entry {self.slug!r} is refused: {self.fault}."

    def suggest_correction(self) -> str:
        return (
            "Change a confirmed entry only by adding a refinement that names it, under "
            "a slug of its own."
        )
