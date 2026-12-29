"""
Stands in for :mod:`basstler.personal_notes.git_identity` in an environment another
session completes after its first run, which leaves the file
:attr:`SessionStartStepVariable.CHECKED_FILE` names; prints the identity path of a
colleague from then on.
"""

from __future__ import annotations

import os
from pathlib import Path

from basstler.personal_notes.locations import PersonalNotesProjectLocation

from basstler_testing.constants.environment import SessionStartStepVariable

completed = Path(os.environ[SessionStartStepVariable.CHECKED_FILE])
if not completed.exists():
    completed.touch()
    raise ModuleNotFoundError("No module named 'pydantic'")

print(
    (PersonalNotesProjectLocation.CONTRIBUTOR_GIT_IDENTITIES / "a-colleague").as_posix()
)
