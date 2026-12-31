"""
Tests for the post of an issue holding work left for later.
"""

from __future__ import annotations

from basstler.github.follow_up import FollowUpPost

# %% the post


def test_a_follow_up_is_read_back_from_what_it_renders():
    """
    The body of a follow-up's issue says what is left and where it came from.
    """
    post = FollowUpPost(
        remaining_work="Read the upstream reviews.", origin="Left out of #753."
    )

    assert FollowUpPost.opens_with_marker(markdown=post.markdown)
    assert FollowUpPost.from_markdown(markdown=post.markdown) == post
