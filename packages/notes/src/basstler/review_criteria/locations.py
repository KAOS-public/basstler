"""
The files the review criteria are kept in on the personal-notes branch.
"""

from __future__ import annotations

from basstler.locations import ProjectFile, ProjectLocation


class ReviewCriterionLocation(ProjectFile):
    """
    Where the personal-notes branch keeps the review criteria of its repository.
    """

    CRITERIA = ProjectLocation.PERSONAL_NOTES / "review-criteria" / "criteria.yaml"
    """
    The criteria the owner confirmed, in the order they were confirmed.
    """

    DECISION_KINDS = (
        ProjectLocation.PERSONAL_NOTES / "review-criteria" / "decision-kinds.yaml"
    )
    """
    The kinds of decision the owner confirmed, in the order they were confirmed.
    """
