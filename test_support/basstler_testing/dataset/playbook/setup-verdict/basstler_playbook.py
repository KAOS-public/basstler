"""
A project's playbook holding only the setup verdict and the checks it lists.
"""

from __future__ import annotations

from basstler.personal_notes.contribution import NotesContribution
from basstler.playbook.playbook import Playbook
from basstler.setup.checks import SetupCheck
from basstler.setup.session_start_steps import SetupVerdict

BASSTLER_PLAYBOOK = Playbook(
    components=(
        SetupVerdict(),
        *Playbook(components=NotesContribution.playbook_components).components_of(
            kind=SetupCheck
        ),
    )
)
"""
The playbook the project runs basstler with.
"""
