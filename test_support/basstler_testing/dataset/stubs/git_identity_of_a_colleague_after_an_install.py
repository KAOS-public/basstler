"""
Stands in for :mod:`basstler.personal_notes.git_identity` in an environment lacking what
it imports, until the file :attr:`SessionStartStepVariable.CHECKED_FILE` names is there;
prints the identity path of a colleague then.
"""

from __future__ import annotations

import os
from pathlib import Path

from basstler.personal_notes.locations import PersonalNotesProjectLocation

from basstler_testing.constants.environment import SessionStartStepVariable

if not Path(os.environ[SessionStartStepVariable.CHECKED_FILE]).exists():
    raise ModuleNotFoundError("No module named 'pydantic'")

print(
    (PersonalNotesProjectLocation.CONTRIBUTOR_GIT_IDENTITIES / "a-colleague").as_posix()
)
