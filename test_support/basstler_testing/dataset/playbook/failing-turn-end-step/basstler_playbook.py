"""
A project's playbook whose one turn-end step cannot reach the pull request it reviews.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook

from basstler_testing.turn_end_steps import UnreachablePullRequestReview

BASSTLER_PLAYBOOK = Playbook((UnreachablePullRequestReview(),))
"""
The playbook the project runs basstler with.
"""
