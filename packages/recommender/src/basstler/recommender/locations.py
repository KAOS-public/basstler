"""
The files and directories the recommender names.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import (
    INSTALLED_PACKAGE,
    PathEnumeration,
    ProjectFile,
    ProjectLocation,
)


class RecommenderProjectLocation(ProjectFile):
    """
    The recommender's files on the personal-notes branch.
    """

    PRIORITY_POLICY = ProjectLocation.PLANS / "_priorities.yaml"
    """
    The priority policy, kept beside the hub file on a registry's notes.

    Mirrors ``PRIORITY_POLICY_PATH`` in ``resolve-personal-notes-config.sh``.
    """


class RecommenderPageFile(PathEnumeration):
    """
    The web pages the recommender ships.
    """

    TRIAL = INSTALLED_PACKAGE.shipped(
        path=Path("recommender") / "trial_page" / "index.html"
    )
    """
    The first trial of the work recommender: a day's list and the answers to it.
    """
