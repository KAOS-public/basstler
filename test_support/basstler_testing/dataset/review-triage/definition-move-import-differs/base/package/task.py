"""
Finishing a task.
"""

from __future__ import annotations

from package.task_status import Status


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
