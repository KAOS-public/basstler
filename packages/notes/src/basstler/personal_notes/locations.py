"""
The files and directories the personal notes name.
"""

from __future__ import annotations

from basstler.locations import ProjectFile, ProjectLocation


class PersonalNotesProjectLocation(ProjectFile):
    """
    The progress notes and the git identities of contributors the personal-notes branch
    keeps.
    """

    PULL_REQUEST_PROGRESS = ProjectLocation.PERSONAL_NOTES / "pr-progress"
    """
    Where the personal-notes branch keeps each branch's progress note, named after the
    branch.

    Mirrors ``PR_PROGRESS_DIRECTORY`` in ``resolve-personal-notes-config.sh``.
    """

    CONTRIBUTOR_GIT_IDENTITIES = ProjectLocation.PERSONAL_NOTES / "git-identities"
    """
    The git identities of everyone else who shares the notes branch, one file per GitHub
    login.

    Mirrors ``CONTRIBUTOR_GIT_IDENTITIES_DIRECTORY`` in ``resolve-personal-notes-
    config.sh``.
    """
