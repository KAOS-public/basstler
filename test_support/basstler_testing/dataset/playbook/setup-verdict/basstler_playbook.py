"""
A project's playbook holding only the setup verdict, the checks it lists and the command
printing them.
"""

from __future__ import annotations

from basstler.playbook.command_group import CommandGroup
from basstler.playbook.playbook import DefaultPlaybook, Playbook
from basstler.setup.checks import SetupCheck
from basstler.setup.inspection import setup_app
from basstler.setup.session_start_steps import SetupVerdict

BASSTLER_PLAYBOOK = Playbook(
    components=(
        SetupVerdict(),
        CommandGroup(app=setup_app),
        *DefaultPlaybook().components_of(kind=SetupCheck),
    )
)
"""
The playbook the project runs basstler with.
"""
