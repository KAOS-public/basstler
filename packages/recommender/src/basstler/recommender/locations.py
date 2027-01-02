"""
The files and directories the recommender names.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import (
    INSTALLED_PACKAGE,
    PackageFile,
    PathEnumeration,
    ProjectFile,
    ProjectLocation,
)


class RecommenderPackageLocation(PackageFile):
    """
    The files the recommender distribution ships.
    """

    DEFAULT_PRIORITY_POLICY = INSTALLED_PACKAGE.shipped(
        path=Path("recommender") / "default-priorities.yaml"
    )
    """
    The policy ranking for an owner without a
    :attr:`RecommenderProjectLocation.PRIORITY_POLICY`.
    """

    DAY_LIST_SCHEMA = INSTALLED_PACKAGE.shipped(
        path=Path("recommender") / "day-list.schema.json"
    )
    """
    The JSON schema of :class:`~basstler.recommender.day_list.DayList`, for programs
    that read it: what :meth:`~basstler.recommender.day_list.DayList.json_schema` gives.
    """

    ANSWERED_DAY_LIST_SCHEMA = INSTALLED_PACKAGE.shipped(
        path=Path("recommender") / "answered-day-list.schema.json"
    )
    """
    The JSON schema of :class:`~basstler.recommender.answered_day_list.AnsweredDayList`.
    """

    ANSWER_LOG_SCHEMA = INSTALLED_PACKAGE.shipped(
        path=Path("recommender") / "answer-log.schema.json"
    )
    """
    The JSON schema of :class:`~basstler.recommender.work_answer.AnswerLog`, for
    programs that write or read one.
    """


class RecommenderProjectLocation(ProjectFile):
    """
    The recommender's files on the personal-notes branch.
    """

    PRIORITY_POLICY = ProjectLocation.PLANS / "_priorities.yaml"
    """
    The priority policy, kept beside the hub file on a registry's notes.

    Mirrors ``PRIORITY_POLICY_PATH`` in ``resolve-personal-notes-config.sh``.
    """


class RecommenderUserLocation(PathEnumeration):
    """
    What the recommender keeps for one person on their computer.
    """

    FOLDER = Path("basstler") / "recommender"
    """
    Where it keeps it, relative to the user's configuration directory.
    """

    ANSWER_LOG = Path("answers.json")
    """
    The log of the person's answers, in :attr:`FOLDER` or another they choose.
    """

    ANSWER_LOG_LOCK = Path("answers.json.lock")
    """
    The lock on :attr:`ANSWER_LOG`, beside it.
    """
