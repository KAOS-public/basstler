"""
What the owner wants of the run that makes their day.
"""

from __future__ import annotations

from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import ConfigDict

from basstler.git.commit import GitCommit
from basstler.github.repository import Repository
from basstler.github.wire_form import CommitObjectHash, RepositoryFullName
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.private_inputs import PrivateInputs


class MorningSettings(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.MORNING.name)
):
    """
    How a morning looks at the owner's work.
    """

    time_zone: ZoneInfo | None = None
    """
    Where the owner's days begin; ``None`` for the computer's own time zone.
    """

    landing_repositories: tuple[Annotated[Repository, RepositoryFullName()], ...] = ()
    """
    Each repository the work of its forks ends up in.
    """

    skipped_plan_versions: tuple[Annotated[GitCommit, CommitObjectHash()], ...] = ()
    """
    Each commit whose saved plans are left out, such as one that saved a broken file.
    """
