"""
What a session asks the fork's Action and what the Action answers, whatever the read.
"""

from __future__ import annotations

from abc import ABC
from enum import StrEnum

from basstler.json_model import ValidatedJSONModel

# %% vocabulary


class ActionRequestKind(StrEnum):
    """
    The reads the fork's Action answers.
    """

    OPEN_PULL_REQUESTS = "open-pull-requests"
    """
    The upstream's open pull requests opened from the fork's branches.
    """


# %% the exchange


class HasRequestIdentifier(ValidatedJSONModel):
    """
    What the session and the Action send each other about one request.
    """

    request_identifier: str
    """
    A random token telling this request's answer apart from any other's.
    """


class ActionAnswer(HasRequestIdentifier, ABC):
    """
    What the Action commits for one request.
    """


class ActionRequest(HasRequestIdentifier, ABC):
    """
    One read a session pushes to the Action branch, which starts a run answering it.
    """

    kind: ActionRequestKind
    """
    The read it asks for, which the run dispatches on.
    """
