"""
The post of an issue holding work a change left for later.
"""

from __future__ import annotations

from typing import Annotated

from basstler.github.post import GitHubPost, PostSection

# %% the post


class FollowUpPost(GitHubPost):
    """
    The body of an issue holding work left for later.
    """

    remaining_work: Annotated[str, PostSection(label="What is left")]
    """
    What is still to be done.
    """

    origin: Annotated[str, PostSection(label="Where it comes from")]
    """
    The change that left the work, and why it did.
    """
