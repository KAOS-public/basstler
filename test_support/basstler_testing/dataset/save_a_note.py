"""
Saves a text to a file of the notes branch, as the package's commands do.

Usage: save_a_note.py <path on the notes branch> <text>
"""

from __future__ import annotations

import sys
from pathlib import Path, PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.personal_notes.branch import NotesBranchWriter, NotesFileChanges

path, text = sys.argv[1:]
NotesBranchWriter(
    branch=PersonalNotesBranch.from_clone(
        git=GitCommandRunner(working_directory=Path.cwd()), environment={}
    )
).write(
    edit=NotesFileChanges(changes={PurePosixPath(path): text}), message="Save a note"
)
