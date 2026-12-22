"""
A project's playbook holding only the session start's steps that bring something up to
date.
"""

from __future__ import annotations

from basstler.playbook.playbook import Playbook
from basstler.upstream_reviews.session_start_steps import UpstreamReviewsActionUpdate

BASSTLER_PLAYBOOK = Playbook((UpstreamReviewsActionUpdate(),))
"""
The playbook the project runs basstler with.
"""
