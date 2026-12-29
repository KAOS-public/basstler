"""
A project's playbook of the default components without the checks of the notes branch
and the notes file.
"""

from __future__ import annotations

from basstler.playbook.playbook import DefaultPlaybook
from basstler.setup.notes_checks import NotesBranchCheck, NotesFileCheck

BASSTLER_PLAYBOOK = DefaultPlaybook().without_components(
    NotesBranchCheck(), NotesFileCheck()
)
"""
The playbook the project runs basstler with.
"""
