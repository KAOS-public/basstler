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


def is_done(status: Status) -> bool:
    """
    :param status: A state.
    :return: Whether nothing follows it.
    """
    return status is Status.DONE
