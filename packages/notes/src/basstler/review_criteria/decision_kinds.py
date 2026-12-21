"""
The kinds of decision the owner confirmed, and the catalogue of them a repository's
notes keep.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pydantic import ConfigDict

from basstler.json_model import ValidatedJSONModel
from basstler.review_criteria.catalogue import Catalogue, CatalogueEntry
from basstler.review_criteria.locations import ReviewCriterionLocation

# %% a decision kind


class Decider(StrEnum):
    """
    Who settles a point of a decision kind.
    """

    OWNER = "owner"
    """
    The owner, who is asked with options.
    """

    JUDGE = "judge"
    """
    The judge, who says which kind let it.
    """


class DecisionKindWording(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    A kind of decision, and whether the owner or the judge takes it.
    """

    recognised_by: str
    """
    The question that tells whether a point is of this kind.
    """

    settled_by: Decider
    """
    Who settles a point of this kind.
    """


class DecisionKind(DecisionKindWording, CatalogueEntry):
    """
    A kind of decision the owner confirmed.
    """


# %% a catalogue


@dataclass(frozen=True)
class DecisionKindCatalogue(Catalogue[DecisionKind]):
    """
    The decision kinds a repository's notes keep.
    """

    catalogue_file = ReviewCriterionLocation.DECISION_KINDS
