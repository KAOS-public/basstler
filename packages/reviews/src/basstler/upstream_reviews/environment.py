"""
The environment variables the upstream review reader reads.
"""

from __future__ import annotations

from basstler.environment import EnvironmentVariable


class UpstreamReviewsVariable(EnvironmentVariable):
    """
    The variables the mirror's run reads beside the runner's own.
    """

    UPSTREAM_READ_TOKEN = "BASSTLER_UPSTREAM_READ_TOKEN"
    """
    A user's token the fork may store as an Actions secret of this name, which reads the
    upstream's job logs the runner's own token is refused.
    """
