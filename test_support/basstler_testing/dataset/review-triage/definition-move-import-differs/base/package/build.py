"""
Finishing a build.
"""

from __future__ import annotations

from package.build_status import Status


def final_status() -> Status:
    """
    :return: The state nothing follows.
    """
    return Status.DONE
