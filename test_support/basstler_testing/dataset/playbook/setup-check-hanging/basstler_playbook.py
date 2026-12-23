"""
A project's playbook of the default components, with a check that hangs in place of the
one of the plugin's updates.
"""

from __future__ import annotations

from basstler.playbook.playbook import DefaultPlaybook
from basstler.setup.release_checks import PluginUpdatesCheck

from basstler_testing.setup_checks import AnnouncedHangingCheck

BASSTLER_PLAYBOOK = (
    DefaultPlaybook()
    .without_components(PluginUpdatesCheck())
    .add_components(AnnouncedHangingCheck())
)
"""
The playbook the project runs basstler with.
"""
