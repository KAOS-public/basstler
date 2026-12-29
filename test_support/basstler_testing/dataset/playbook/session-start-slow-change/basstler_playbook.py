"""
A project's playbook of a step whose change of the checkout takes a while.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.session_start_steps import CheckoutChange

BASSTLER_PLAYBOOK = Playbook(
    components=(CheckoutChange(line="changed", changing_seconds=3.0),)
)
"""
The playbook the project runs basstler with.
"""
